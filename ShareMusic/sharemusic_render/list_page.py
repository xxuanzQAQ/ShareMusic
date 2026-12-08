"""搜索结果列表图"""

from ..utils.music_duration import format_duration
from ..sharemusic_config.prefix import COMMAND_PREFIX
from ..sharemusic_render.renderer import render_template
from ..sharemusic_render.platforms import platform_icon

INDEX_PALETTE: tuple[str, ...] = ("#d6f8bf", "#cffeff", "#f4d697", "#d8c9f0", "#f2c6ba", "#bde7d9")


async def render_music_list(
    platform: str,
    subtitle: str,
    search_term: str,
    songs: list[dict[str, object]],
    bj: object = None,
) -> bytes:
    titles: list[str] = []
    artists: list[str] = []
    covers: list[str] = []
    durations: list[str] = []
    colors: list[str] = []
    for index, song in enumerate(songs):
        title = song.get("title")
        artist = song.get("artist")
        cover = song.get("cover")
        titles.append(str(title) if isinstance(title, str) else "")
        artists.append(str(artist) if isinstance(artist, str) and artist else "未知歌手")
        covers.append(str(cover) if isinstance(cover, str) else "")
        durations.append(format_duration(song.get("duration")))
        colors.append(INDEX_PALETTE[index % len(INDEX_PALETTE)])
    data: dict[str, object] = {
        "pageTitle": "音乐列表",
        "pageClass": "music-list",
        "subtitle": subtitle,
        "headerIcon": platform_icon(platform) or "common/plugin.svg",
        "searchTerm": search_term,
        "songs": titles,
        "artists": artists,
        "pic": covers,
        "duration": durations,
        "indexColors": colors,
        "cmdPrefix": COMMAND_PREFIX,
    }
    return await render_template("list.html", data, header_icon=str(data["headerIcon"]), bj=bj, catalog_style=True)
