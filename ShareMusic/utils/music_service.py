"""点歌业务：搜索 / 选歌 / 歌词"""

from ..utils import music_store
from ..utils.http_client import request_data
from ..utils.music_adapter import (
    build_request,
    get_operation,
    parse_response,
    assert_playable,
)


async def _run(api: dict[str, object], operation: str, context: dict[str, object]) -> object:
    config = get_operation(api, operation)
    request = config.get("request", {})
    if not isinstance(request, dict):
        raise TypeError(f"{operation} 的 request 配置必须是对象")
    response = config.get("response", {})
    if not isinstance(response, dict):
        raise TypeError(f"{operation} 的 response 配置必须是对象")
    built = build_request(request, context)
    fmt = response.get("format")
    data = await request_data(built, fmt if isinstance(fmt, str) else "json")
    previous = context.get("song")
    if isinstance(previous, dict):
        return parse_response(data, response, operation, context, previous)
    return parse_response(data, response, operation, context, None)


async def search_music(platform: str, keyword: str) -> list[dict[str, object]]:
    """按平台搜索歌曲"""
    api = music_store.get_api(platform)
    context: dict[str, object] = {"keyword": keyword, "number": 0, "index": 0}
    result = await _run(api, "search", context)
    if not isinstance(result, list):
        raise TypeError("搜索结果不是列表")
    return [item for item in result if isinstance(item, dict)]


async def select_music(
    api: dict[str, object],
    keyword: str,
    number: int,
    song: dict[str, object] | None = None,
) -> dict[str, object]:
    """取第 number 首的播放地址"""
    context: dict[str, object] = {"keyword": keyword, "number": number, "index": number - 1, "song": song}
    if api.get("select") is None:
        if song is None:
            raise ValueError("选歌缺少歌曲信息")
        return assert_playable(song)
    result = await _run(api, "select", context)
    if not isinstance(result, dict):
        raise TypeError("选歌结果不是对象")
    return result


async def fetch_lyrics(
    api: dict[str, object],
    song: dict[str, object],
    keyword: str,
    number: int,
) -> object:
    """独立歌词接口（可选）"""
    if api.get("lyrics") is None:
        return song.get("lyrics")
    context: dict[str, object] = {"keyword": keyword, "number": number, "index": number - 1, "song": song}
    config = get_operation(api, "lyrics")
    request = config.get("request", {})
    if not isinstance(request, dict):
        raise TypeError("lyrics 的 request 配置必须是对象")
    merged: dict[str, object] = {"timeout": 4000}
    merged.update(request)
    response = config.get("response", {})
    if not isinstance(response, dict):
        raise TypeError("lyrics 的 response 配置必须是对象")
    built = build_request(merged, context)
    fmt = response.get("format")
    data = await request_data(built, fmt if isinstance(fmt, str) else "json")
    return parse_response(data, response, "lyrics", context, song)
