"""AI 工具与知识库注册"""

from gsuid_core.models import Event
from gsuid_core.ai_core.register import ai_alias, ai_tools, ai_entity

from ..utils import music_store
from ..utils.http_client import MusicRequestError
from ..utils.music_adapter import MusicAdapterError
from ..utils.music_service import search_music
from ..utils.music_duration import format_duration
from ..sharemusic_ai.knowledge import aliases, knowledge_points
from ..sharemusic_health.health import MUSIC_HEALTH
from ..sharemusic_config.sharemusic_config import (
    high_voice,
    multi_select,
    search_count,
    default_source,
    send_music_card,
)


def _check_master(ev: Event) -> tuple[bool, str]:
    if ev.user_pm == 0:
        return True, ""
    return False, "❌ 点歌设置与接口检测仅主人可用。"


@ai_tools(
    category="common",
    timeout=45.0,
    capability_domain="音乐点歌",
    covers=["音乐点歌：按歌名在各平台搜索歌曲并返回歌曲列表与时长"],
    aliases=["音乐·文本搜歌", "音乐·搜索歌曲列表"],
)
async def search_song_text(query: str, platform: str = "") -> str:
    """
    按歌名搜索歌曲，返回文本列表（序号、歌名、歌手、时长）。不会发语音、不发图。

    Args:
        query: 歌名或"歌手 歌名"，例如 "晴天"、"周杰伦 稻香"。
        platform: 可选平台别名，例如 "酷我"、"网易云"、"kugou"；留空用默认平台。
    """
    target = music_store.resolve_platform(platform) if platform else music_store.resolve_platform(default_source())
    try:
        songs = await search_music(target, query)
    except (MusicAdapterError, MusicRequestError, music_store.MusicConfigError) as error:
        return f"搜索失败：{error}"
    if not songs:
        return f"{target} 没有搜到「{query}」，建议换个关键词或换平台。"
    limit = search_count()
    lines = [f"{target} 搜索「{query}」得到 {len(songs)} 首（最多展示 {limit} 首）："]
    for index, song in enumerate(songs[:limit], start=1):
        title = song.get("title")
        artist = song.get("artist")
        duration = format_duration(song.get("duration"))
        lines.append(
            f"{index}. {title if isinstance(title, str) else '未知歌曲'}"
            f" - {artist if isinstance(artist, str) and artist else '未知歌手'}"
            f"{f' · {duration}' if duration else ''}"
        )
    lines.append("要播放就说第几首（对应 #听序号），需要 60 秒内点歌。")
    return "\n".join(lines)


@ai_tools(
    category="common",
    capability_domain="音乐点歌",
    covers=["音乐点歌：已配置的平台、默认接口与最近一次检测状态"],
    aliases=["音乐·平台列表", "音乐·接口清单"],
)
async def music_platform_list() -> str:
    """列出已配置的点歌平台、每个平台的默认接口 ID 名称、以及最近一次检测状态。"""
    entries = music_store.entries()
    if not entries:
        return "还没有配置任何点歌平台，请先在 data/ShareMusic/config/api.yaml 中配置。"
    rows = {
        f"{row['platform']}:{row['id']}": row
        for row in MUSIC_HEALTH.snapshot([(e["platform"], e["id"], e["name"], e["api"]) for e in entries])
    }
    lines = [f"已配置 {len(entries)} 个接口，默认平台：{default_source()}"]
    for entry in entries:
        state = rows.get(f"{entry['platform']}:{entry['id']}")
        state_text = state["state"] if state is not None else "untested"
        detail = state["detail"] if state is not None else ""
        lines.append(f"- {entry['platform']} · {entry['name']}（{entry['id']}）状态：{state_text} {detail}")
    return "\n".join(lines)


@ai_tools(
    category="common",
    capability_domain="音乐点歌",
    covers=["音乐点歌：当前开关状态（多选点歌、高清语音、分享卡、搜索上限）"],
    aliases=["音乐·当前设置"],
)
async def music_settings_text() -> str:
    """读取点歌插件的当前设置：默认平台、多选点歌、高清语音、分享卡、搜索上限。"""
    return (
        f"默认平台：{default_source()}\n"
        f"多选点歌：{'开' if multi_select() else '关'}\n"
        f"高清语音：{'开' if high_voice() else '关'}\n"
        f"点歌分享卡：{'开' if send_music_card() else '关'}\n"
        f"搜索结果上限：{search_count()}"
    )


@ai_tools(
    category="common",
    check_func=_check_master,
    timeout=180.0,
    background=True,
    background_grace=5.0,
    capability_domain="音乐点歌",
    covers=["音乐点歌：点歌接口连通性检测（搜索→选歌→音频）"],
    aliases=["音乐·接口检测"],
)
async def music_health_probe(platform: str = "", keyword: str = "晴天") -> str:
    """
    运行点歌接口检测，返回每个接口的搜索、选歌、音频三段结果。60 秒内只能跑一次。

    Args:
        platform: 可选平台别名或接口 ID，例如 "酷我"、"kuwo"；留空检测全部。
        keyword: 检测用的歌名，默认 "晴天"。
    """
    target = music_store.resolve_platform(platform) if platform else ""
    entries = [(entry["platform"], entry["id"], entry["name"], entry["api"]) for entry in music_store.entries()]
    try:
        rows = await MUSIC_HEALTH.run(entries, target, keyword)
    except RuntimeError as error:
        return f"检测未能开始：{error}"
    selected = [row for row in rows if not target or row["platform"] == target]
    if not selected:
        return f"没有匹配 {platform} 的接口，请检查平台名或接口 ID。"
    return "\n".join(
        f"- {row['platform']}·{row['name']}：{row['state']}（{row['detail']}，{row['elapsed']}ms）" for row in selected
    )


for _point in knowledge_points():
    ai_entity(_point)

for _name, _aliases in aliases():
    ai_alias(_name, _aliases, scope="ShareMusic")
