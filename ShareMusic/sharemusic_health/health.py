"""点歌接口健康检测：搜索 → 选歌 → 音频可达性"""

import json
import time
import asyncio
import hashlib
from typing import TypedDict
from datetime import datetime

import httpx

from gsuid_core.logger import logger

from ..utils.http_client import request_data
from ..utils.music_audio import BROWSER_HEADERS
from ..utils.music_adapter import (
    build_request,
    get_operation,
    parse_response,
    assert_playable,
)

AUDIO_TIMEOUT = 8.0
MIN_INTERVAL = 60.0
_STATE_OK = "ok"
_STATE_WARNING = "warning"
_STATE_ERROR = "error"
_STATE_UNTESTED = "untested"


class ProbeResult(TypedDict):
    state: str
    detail: str
    steps: list[str]
    elapsed: int


class SavedResult(TypedDict):
    fingerprint: str
    result: ProbeResult
    keyword: str
    checkedAt: int


class HealthSnapshot(TypedDict):
    platform: str
    id: str
    name: str
    state: str
    detail: str
    steps: list[str]
    elapsed: int
    keyword: str
    checkedAt: int


def _fingerprint(api: dict[str, object]) -> str:
    payload = json.dumps(api, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _failure_reason(error: Exception) -> str:
    message = str(error)
    if "超时" in message:
        return "请求超时"
    if "状态码" in message:
        for token in message.split("："):
            if token.strip().isdigit() and len(token.strip()) == 3:
                return f"HTTP {token.strip()}"
        return "HTTP 错误"
    if "缺少模板变量" in message:
        return "缺少配置变量"
    if "接口返回失败" in message:
        return "接口返回业务错误"
    if "网络" in message or "证书" in message:
        return "网络或证书异常"
    return "配置或返回数据不符合要求"


async def _check_audio(url: str) -> ProbeResult:
    started = int((time.time()) * 1000)
    try:
        async with httpx.AsyncClient(timeout=AUDIO_TIMEOUT, follow_redirects=True) as client:
            response = await client.get(url, headers={**BROWSER_HEADERS, "Range": "bytes=0-0"})
    except httpx.TimeoutException:
        return ProbeResult(
            state=_STATE_ERROR, detail="音频请求超时", steps=[], elapsed=int(time.time() * 1000) - started
        )
    except httpx.HTTPError:
        return ProbeResult(
            state=_STATE_ERROR, detail="音频网络请求失败", steps=[], elapsed=int(time.time() * 1000) - started
        )
    elapsed = int(time.time() * 1000) - started
    if response.status_code >= 400:
        return ProbeResult(state=_STATE_ERROR, detail=f"音频 HTTP {response.status_code}", steps=[], elapsed=elapsed)
    content_type = response.headers.get("content-type", "").lower()
    if not (
        content_type.startswith("audio/")
        or content_type.startswith("application/octet-stream")
        or content_type.startswith("application/ogg")
    ):
        return ProbeResult(state=_STATE_WARNING, detail="地址有响应，但未确认音频类型", steps=[], elapsed=elapsed)
    return ProbeResult(state=_STATE_OK, detail="音频可访问", steps=[], elapsed=elapsed)


async def _fetch(api: dict[str, object], operation: str, context: dict[str, object]) -> object:
    config = get_operation(api, operation)
    request = build_request(config.get("request", {}), context)
    timeout = request.get("timeout")
    if not isinstance(timeout, int) or timeout > 10000:
        request["timeout"] = 10000
    response = config.get("response", {})
    data = await request_data(request, "json")
    previous = context.get("song")
    return parse_response(data, response, operation, context, previous if isinstance(previous, dict) else None)


async def probe_music_api(api: dict[str, object], keyword: str = "晴天") -> ProbeResult:
    """对一个接口跑完整的三段检测"""
    started = time.time()
    steps: list[str] = []
    stage = "搜索"
    context: dict[str, object] = {"keyword": keyword, "number": 0, "index": 0}
    try:
        songs = await _fetch(api, "search", context)
        song_list = songs if isinstance(songs, list) else []
        if not song_list:
            return ProbeResult(
                state=_STATE_WARNING,
                detail="搜索成功但无结果，请换关键词",
                steps=steps,
                elapsed=int((time.time() - started) * 1000),
            )
        steps.append(f"搜索 {len(song_list)} 首")
        first = song_list[0]
        if not isinstance(first, dict):
            raise TypeError("搜索结果不是对象")
        context["song"] = first
        context["number"] = 1
        context["index"] = 0
        stage = "选歌"
        if api.get("select") is not None:
            selected = await _fetch(api, "select", context)
            song = selected if isinstance(selected, dict) else first
        else:
            song = assert_playable(first)
        steps.append("已取得播放地址")
        stage = "音频"
        audio_url = song.get("url")
        if not isinstance(audio_url, str):
            raise TypeError("播放地址缺失")
        result = await _check_audio(audio_url)
        result["steps"] = steps
        result["elapsed"] = int((time.time() - started) * 1000)
        return result
    except Exception as error:  # noqa: BLE001 - 检测需要把任何异常转成面板上的失败原因
        logger.debug(f"[ShareMusic][检测] {stage}失败: {error}")
        return ProbeResult(
            state=_STATE_ERROR,
            detail=f"{stage}失败：{_failure_reason(error)}",
            steps=steps,
            elapsed=int((time.time() - started) * 1000),
        )


class MusicHealth:
    def __init__(self) -> None:
        self.results: dict[str, SavedResult] = {}
        self.running: bool = False
        self.last_started: float = 0.0

    def snapshot(self, entries: list[tuple[str, str, str, dict[str, object]]]) -> list[HealthSnapshot]:
        rows: list[HealthSnapshot] = []
        for platform, api_id, name, api in entries:
            saved = self.results.get(f"{platform}:{api_id}")
            if saved is not None and saved["fingerprint"] == _fingerprint(api):
                rows.append(
                    HealthSnapshot(
                        platform=platform,
                        id=api_id,
                        name=name,
                        state=saved["result"]["state"],
                        detail=saved["result"]["detail"],
                        steps=list(saved["result"]["steps"]),
                        elapsed=saved["result"]["elapsed"],
                        keyword=saved["keyword"],
                        checkedAt=saved["checkedAt"],
                    )
                )
            else:
                rows.append(
                    HealthSnapshot(
                        platform=platform,
                        id=api_id,
                        name=name,
                        state=_STATE_UNTESTED,
                        detail="未检测或配置已变更",
                        steps=[],
                        elapsed=0,
                        keyword="",
                        checkedAt=0,
                    )
                )
        return rows

    async def run(
        self,
        entries: list[tuple[str, str, str, dict[str, object]]],
        target: str = "",
        keyword: str = "晴天",
    ) -> list[HealthSnapshot]:
        if self.running:
            raise RuntimeError("正在检测，请等本轮完成后再试")
        if time.time() - self.last_started < MIN_INTERVAL:
            raise RuntimeError("请间隔 60 秒再测试；#音乐状态 可查看上次结果")
        selected = [entry for entry in entries if not target or entry[0] == target or entry[1] == target]
        if not selected:
            raise RuntimeError("没有匹配的接口，请检查平台名或接口 ID")
        self.running = True
        self.last_started = time.time()
        active_keys = {f"{platform}:{api_id}" for platform, api_id, _, _ in entries}
        for key in list(self.results.keys()):
            if key not in active_keys:
                del self.results[key]
        queue: list[tuple[str, str, str, dict[str, object]]] = list(selected)

        async def worker() -> None:
            while queue:
                platform, api_id, _name, api = queue.pop(0)
                fingerprint = _fingerprint(api)
                result = await probe_music_api(api, keyword)
                self.results[f"{platform}:{api_id}"] = SavedResult(
                    fingerprint=fingerprint,
                    result=result,
                    keyword=keyword,
                    checkedAt=int(time.time() * 1000),
                )

        try:
            await asyncio.gather(worker(), worker())
        finally:
            self.running = False
        return self.snapshot(entries)

    @property
    def checked_text(self) -> str:
        return datetime.now().strftime("%Y/%m/%d %H:%M:%S")


MUSIC_HEALTH = MusicHealth()
