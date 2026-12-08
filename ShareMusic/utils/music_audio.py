"""音频下载与语音发送"""

import uuid
import shutil
import asyncio
from pathlib import Path

import httpx

from gsuid_core.logger import logger

from ..utils.RESOURCE_PATH import TEMP_PATH

MAX_AUDIO_BYTES = 64 * 1024 * 1024
SEND_RAW_LIMIT = 12 * 1024 * 1024
# 部分平台 CDN（酷我/波点）会拒 python-httpx 默认 UA
BROWSER_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
}

DOWNLOAD_TIMEOUT = 30.0
TRANSCODE_TIMEOUT = 90.0


class MusicAudioError(Exception):
    """音频下载或转码失败"""


async def download_audio(url: str) -> bytes:
    """把音频下载到内存"""
    if not url.startswith(("http://", "https://")):
        raise MusicAudioError("播放地址不是有效的 HTTP/HTTPS 链接")
    try:
        async with httpx.AsyncClient(timeout=DOWNLOAD_TIMEOUT, follow_redirects=True) as client:
            async with client.stream("GET", url, headers=BROWSER_HEADERS) as response:
                if response.status_code >= 400:
                    raise MusicAudioError(f"音频下载失败，状态码：{response.status_code}")
                buffer = bytearray()
                async for chunk in response.aiter_bytes():
                    buffer.extend(chunk)
                    if len(buffer) > MAX_AUDIO_BYTES:
                        raise MusicAudioError("音频超过 64MB，已跳过发送")
                return bytes(buffer)
    except httpx.TimeoutException as error:
        raise MusicAudioError("音频下载超时，请稍后重试") from error
    except httpx.HTTPError as error:
        raise MusicAudioError("音频下载失败，请检查网络或接口地址") from error


def _is_compact_audio(content: bytes) -> bool:
    """已经是 mp3 / m4a 这类小体积语音格式"""
    head = content[:12]
    if head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return True
    return len(head) > 8 and head[4:8] == b"ftyp"


async def transcode_to_mp3(content: bytes, high_voice: bool = True) -> bytes:
    """转成语音用 mp3：高清 192k 立体声，普通 32k 单声道"""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise MusicAudioError("未找到 ffmpeg，无法转换音频")
    TEMP_PATH.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    source = TEMP_PATH / f"audio_{token}.bin"
    target = TEMP_PATH / f"audio_{token}.mp3"
    source.write_bytes(content)
    channels = "2" if high_voice else "1"
    rate = "44100" if high_voice else "24000"
    bitrate = "192k" if high_voice else "32k"
    try:
        process = await asyncio.create_subprocess_exec(
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-i",
            str(source),
            "-vn",
            "-ac",
            channels,
            "-ar",
            rate,
            "-b:a",
            bitrate,
            str(target),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr = await asyncio.wait_for(process.communicate(), timeout=TRANSCODE_TIMEOUT)
        except asyncio.TimeoutError as error:
            process.kill()
            raise MusicAudioError("音频转码超时") from error
        if process.returncode != 0 or not target.exists():
            logger.warning(f"[ShareMusic][转码] {stderr.decode('utf-8', 'ignore')[:200]}")
            raise MusicAudioError("音频转码失败")
        return target.read_bytes()
    finally:
        source.unlink(missing_ok=True)
        target.unlink(missing_ok=True)


async def prepare_voice(url: str, high_voice: bool = True) -> bytes:
    """下载并按清晰度要求准备语音数据"""
    content = await download_audio(url)
    if len(content) <= SEND_RAW_LIMIT and _is_compact_audio(content):
        return content
    return await transcode_to_mp3(content, high_voice)


def audio_path(content: bytes) -> Path:
    """把语音落到临时文件（部分适配器需要文件路径）"""
    TEMP_PATH.mkdir(parents=True, exist_ok=True)
    path = TEMP_PATH / f"voice_{uuid.uuid4().hex}.audio"
    path.write_bytes(content)
    return path
