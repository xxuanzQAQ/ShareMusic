"""点歌分享卡：签名 JSON 卡 / OneBot music 段 / QQBot Markdown"""

from typing import Final

from gsuid_core.logger import logger
from gsuid_core.models import Message
from gsuid_core.segment import MessageSegment

from ..utils import music_store
from ..utils.http_client import request_data
from ..utils.music_adapter import read_path, build_request
from ..sharemusic_config.sharemusic_config import custom_title, custom_template_id

APP_DETAILS: Final[dict[str, dict[str, object]]] = {
    "bilibili": {"appid": 100951776, "appname": "tv.danmaku.bili", "appsign": "7194d531cbe7960a22007b9f6bdaa38b"},
    "netease": {
        "appid": 100495085,
        "appname": "com.netease.cloudmusic",
        "appsign": "da6b069da1e2982db3e386233f68d76d",
    },
    "kuwo": {"appid": 100243533, "appname": "cn.kuwo.player", "appsign": "bf9ff4ffb4c558a34ee3fd52c223ebf5"},
    "kugou": {"appid": 205141, "appname": "com.kugou.android", "appsign": "fe4a24d80fcf253a00676a808f62c2c6"},
    "migu": {"appid": 1101053067, "appname": "cmccwm.mobilemusic", "appsign": "6cdc72a439cef99a3418d2a78aa28c73"},
    "5sing": {"appid": 200079, "appname": "com.sing.client", "appsign": "3fa2b7951bbf704a052bd2364f3e3ee1"},
    "bodian": {"appid": 101904722, "appname": "cn.wenyu.bodian", "appsign": "5380ca99d2bea3173b0b6e52cff44b45"},
    "qq": {"appid": 100497308, "appname": "com.tencent.qqmusic", "appsign": "cbd27cd7c861227d013a25b2d10f0799"},
}


class MusicCardError(Exception):
    """分享卡构建失败"""


def _music_title(title: str, platform: str) -> str:
    if not custom_title():
        return title
    suffix = "163" if platform == "netease" else platform
    return f"{title}_{suffix}"


def build_music_segment(
    platform: str,
    title: str,
    artist: str,
    cover: str,
    link: str,
    audio_url: str,
) -> Message:
    """OneBot v11 music 段（多数适配器可直接发送）"""
    return Message(
        type="music",
        data={
            "type": "custom",
            "url": link or audio_url,
            "audio": audio_url,
            "title": _music_title(title, platform),
            "image": cover,
            "content": artist,
        },
    )


async def sign_music_card(
    platform: str,
    self_id: str,
    title: str,
    artist: str,
    link: str,
    audio_url: str,
    cover: str,
) -> str | None:
    """走 musicSign.yaml 配置的签名接口，返回卡片 JSON 文本"""
    config = music_store.music_sign()
    request = config.get("request")
    if not isinstance(request, dict):
        return None
    url = request.get("url")
    if not isinstance(url, str) or not url.strip():
        return None
    prompt = f"[分享]{title}-{artist}"
    context: dict[str, object] = {
        "platform": platform,
        "selfId": self_id,
        "song": {
            "title": title,
            "artist": artist,
            "link": link,
            "url": audio_url,
            "cover": cover,
            "source": platform,
            "prompt": prompt,
        },
    }
    built = build_request(request, context)
    response = config.get("response")
    response_map = response if isinstance(response, dict) else {}
    fmt = response_map.get("format")
    result = await request_data(built, fmt if isinstance(fmt, str) else "text")
    path = response_map.get("path")
    card: object = result
    if isinstance(path, str) and path not in ("$", ""):
        from json import loads

        root: object = loads(result) if isinstance(result, str) else result
        card = read_path(root, path)
    text = card if isinstance(card, str) else None
    if text is None:
        raise MusicCardError("签名接口返回的卡片不是有效 JSON")
    logger.debug(f"[ShareMusic][音卡] 签名成功 {text[:80]}")
    return text


def build_markdown_card(
    title: str,
    artist: str,
    cover: str,
    self_id: str,
    at_user: str,
) -> list[Message] | None:
    """QQBot 官方 Markdown 卡（需要配置模板 ID）"""
    template_id = custom_template_id()
    if not template_id:
        return None
    return MessageSegment.template_markdown(
        template_id,
        {
            "a": f"<@{at_user}> \r![图片 #0px #0px]",
            "b": f"({cover})  \r",
            "c": "#",
            "d": f"歌曲: {title}  \r",
            "e": f"歌手: {artist}  \r",
        },
    )
