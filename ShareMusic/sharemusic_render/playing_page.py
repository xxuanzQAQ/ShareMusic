"""选歌后的唱片 / 歌词图"""

import re
import base64
from typing import Final

import httpx

from gsuid_core.logger import logger

from ..utils import music_store
from ..utils.theme import MusicTheme, music_theme, player_material_index
from ..utils.music_audio import BROWSER_HEADERS
from ..utils.music_service import fetch_lyrics
from ..utils.music_duration import format_duration
from ..sharemusic_render.renderer import render_template
from ..sharemusic_render.platforms import platform_icon

COVER_TIMEOUT: Final[float] = 4.0
COVER_MAX_BYTES: Final[int] = 6 * 1024 * 1024
COVER_TYPES: Final[tuple[str, ...]] = (
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/avif",
    "image/gif",
)
_LRC_TAG = re.compile(r"\[\d+:\d+(?:[.:]\d+)?\]|\[\d+,\d+\]|\(\d+,\d+,\d+\)|<\d+:\d+(?:[.:]\d+)?>")
_META_TAG = re.compile(r"^\s*\[(?:ti|ar|al|by|offset|re|ve|length):", re.IGNORECASE)


def parse_lyrics(lyrics: object) -> list[str]:
    """解析 LRC / 数组 / 对象歌词为纯文本行"""
    lines: list[str] = []
    if isinstance(lyrics, dict):
        for key in ("lyric", "decodeContent", "lyrics", "lines"):
            value = lyrics.get(key)
            if isinstance(value, str):
                lyrics = value
                break
        else:
            lrc = lyrics.get("lrc")
            if isinstance(lrc, dict):
                pure = lrc.get("lyric")
                if isinstance(pure, str):
                    lyrics = pure
    if isinstance(lyrics, list):
        for item in lyrics:
            if isinstance(item, str):
                lines.append(item)
            elif isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if isinstance(text, str):
                    lines.append(text)
    elif isinstance(lyrics, str):
        text = lyrics[: 256 * 1024]
        text = text.replace("\\n", "\n")
        text = re.sub(r"\[(?:ti|ar|al|by|offset|re|ve|length):[^\]]*\]", "", text, flags=re.IGNORECASE)
        text = re.sub(r"([^\]\r\n])(?=\[(?:\d+:\d+(?:[.:]\d+)?|\d+,\d+)\])", r"\1\n", text)
        lines = text.splitlines()
    cleaned: list[str] = []
    for line in lines[:1000]:
        if _META_TAG.match(line):
            continue
        value = _LRC_TAG.sub("", line).strip()
        if not value or value.lower().startswith(("http://", "https://")):
            continue
        cleaned.append(value)
    return cleaned


async def _cover_data_uri(url: object) -> tuple[str, bytes | None]:
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return "", None
    try:
        async with httpx.AsyncClient(timeout=COVER_TIMEOUT, follow_redirects=True) as client:
            response = await client.get(url, headers=BROWSER_HEADERS)
    except (httpx.TimeoutException, httpx.HTTPError) as error:
        logger.debug(f"[ShareMusic][封面] 下载失败: {error}")
        return "", None
    if response.status_code >= 400:
        return "", None
    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in COVER_TYPES:
        return "", None
    content = response.content[:COVER_MAX_BYTES]
    encoded = base64.b64encode(content).decode("utf-8")
    return f"data:{content_type};base64,{encoded}", content


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    text = value.lstrip("#")
    return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))


def _material_index(theme: MusicTheme) -> int:
    return player_material_index(_hex_to_rgb(theme["background"]))


async def render_now_playing(
    song: dict[str, object],
    platform: str,
    api: dict[str, object],
    keyword: str,
    number: int,
) -> bytes:
    """渲染唱片 / 歌词图（失败时抛异常由上层兜底）"""
    lyrics = parse_lyrics(song.get("lyrics"))
    if not lyrics and api.get("lyrics") is not None:
        try:
            lyrics = parse_lyrics(await fetch_lyrics(api, song, keyword, number))
        except Exception as error:  # noqa: BLE001 - 歌词接口不可用不应影响点歌
            logger.warning(f"[ShareMusic][歌词] {error}")
    title = song.get("title")
    artist = song.get("artist")
    if lyrics and isinstance(title, str) and lyrics[0] == title:
        lyrics = lyrics[1:]
    if lyrics and isinstance(artist, str) and lyrics[0] == artist:
        lyrics = lyrics[1:]
    lyric_sheet = sum(-(-len(line) // 16) for line in lyrics) > 12
    cover_uri, cover_bytes = await _cover_data_uri(song.get("cover"))
    return await _render_playing_template(
        song=song,
        platform=platform,
        lyrics=lyrics,
        lyric_sheet=lyric_sheet,
        cover_uri=cover_uri,
        cover_bytes=cover_bytes,
    )


async def _render_playing_template(
    song: dict[str, object],
    platform: str,
    lyrics: list[str],
    lyric_sheet: bool,
    cover_uri: str,
    cover_bytes: bytes | None,
) -> bytes:
    aliases = music_store.aliases().get(platform)
    subtitle = aliases[0] if aliases else (platform or "音乐")
    theme = await music_theme(cover_bytes if cover_bytes else None)
    material_index = _material_index(theme) if cover_bytes else 10
    suffix = f"{material_index:02d}"
    title = song.get("title")
    artist = song.get("artist")
    album = song.get("album")
    data: dict[str, object] = {
        "pageTitle": "已选歌曲",
        "pageClass": (
            f"now-playing{' has-cover' if cover_uri else ''}"
            f"{' with-lyrics' if lyrics else ''}{' lyrics-sheet' if lyric_sheet else ''}"
        ),
        "subtitle": subtitle,
        "headerIcon": platform_icon(platform) or "common/plugin.svg",
        "song": {
            "title": title if isinstance(title, str) else "",
            "artist": artist if isinstance(artist, str) and artist else "未知歌手",
            "album": album if isinstance(album, str) else "",
            "duration": format_duration(song.get("duration")),
        },
        "cover": cover_uri,
        "backgroundImage": cover_uri,
        "material": {
            "index": material_index,
            "frame": f"music/player/img_0{suffix}.png",
            "sleeve": f"music/player/img_1{suffix}.png",
        },
        "lyrics": lyrics,
        "lyricSheet": lyric_sheet,
        "hasLyrics": bool(lyrics),
    }
    return await render_template(
        "playing.html",
        data,
        header_icon=str(data["headerIcon"]),
        background_image=cover_uri,
        theme_image=cover_bytes if cover_bytes else None,
        theme=theme,
    )
