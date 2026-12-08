"""帮助、设置、接口状态与开关命令"""

from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.segment import MessageSegment
from gsuid_core.ai_core.trigger_bridge import ai_return

from ..utils import music_store
from ..sharemusic_cmd import sv_music, sv_music_master
from ..sharemusic_config.prefix import cmd
from ..sharemusic_health.health import MUSIC_HEALTH
from ..sharemusic_render.panel_page import render_music_panel
from ..sharemusic_config.sharemusic_config import (
    SHAREMUSIC_CONFIG,
    high_voice,
    multi_select,
    default_source,
)


async def _send_panel(bot: Bot, view: str, notice: str = "") -> None:
    image = await render_music_panel(view, notice)  # type: ignore[arg-type]
    await bot.send(MessageSegment.image(image))


@sv_music.on_fullmatch(
    "音乐帮助",
    block=True,
    to_ai="""查看点歌插件的用法帮助图（搜歌、选歌、设置、接口检测全部命令）。
    当用户问"点歌怎么用"、"音乐帮助"、"有那些点歌命令" 时调用。无需参数。
    """,
    covers=["音乐点歌：查看点歌用法与全部命令"],
    aliases=["音乐·帮助"],
)
async def command_help(bot: Bot, ev: Event) -> None:
    ai_return("已发送点歌帮助图：搜歌 #点歌 歌名、选歌 #听序号、设置 #音乐设置、检测 #音乐测试")
    await _send_panel(bot, "help")


@sv_music_master.on_fullmatch(
    "音乐设置",
    block=True,
    to_ai="""查看点歌设置图：默认点歌平台、多选点歌开关、高清语音开关、各平台当前接口。
    当用户问"点歌设置"、"看看点歌配置" 时调用。仅主人可用，无需参数。
    """,
    covers=["音乐点歌：查看当前点歌设置"],
    aliases=["音乐·设置"],
)
async def command_settings(bot: Bot, ev: Event) -> None:
    multi = "开" if multi_select() else "关"
    high = "开" if high_voice() else "关"
    ai_return(f"当前默认平台 {default_source()}，多选点歌={multi}，高清语音={high}")
    await _send_panel(bot, "settings")


@sv_music_master.on_fullmatch(
    ("音乐状态", "音乐接口状态"),
    block=True,
    to_ai="""查看各点歌接口最近一次检测结果（搜索 / 选歌 / 音频三段）。
    当用户问"点歌接口正常吗"、"音乐状态" 时调用。仅主人可用，无需参数。
    """,
    covers=["音乐点歌：接口健康状态"],
    aliases=["音乐·状态"],
)
async def command_status(bot: Bot, ev: Event) -> None:
    entries = [(entry["platform"], entry["id"], entry["name"], entry["api"]) for entry in music_store.entries()]
    rows = MUSIC_HEALTH.snapshot(entries)
    summary = ", ".join(f"{row['platform']}:{row['state']}" for row in rows) or "尚未配置接口"
    ai_return(f"接口状态：{summary}")
    await _send_panel(bot, "status")


@sv_music_master.on_command(
    "音乐测试",
    block=True,
    to_ai="""检测点歌接口是否可用（搜索 → 选歌 → 音频）。
    当用户说"测试点歌接口"、"音乐测试" 时调用；60 秒内只能测一次。

    Args:
        text: 可选，平台别名或接口 ID + 可选测试歌名，例如 "酷我"、"kuwo 稻香"；留空测全部
    """,
    covers=["音乐点歌：接口连通性检测"],
    aliases=["音乐·测试接口"],
)
async def command_test(bot: Bot, ev: Event) -> None:
    text = ev.text.strip()
    target_word = ""
    keyword = "晴天"
    if text:
        parts = text.split(maxsplit=1)
        target_word = parts[0]
        if len(parts) > 1 and parts[1].strip():
            keyword = parts[1].strip()
    if target_word in ("全部", "all", "ALL"):
        target_word = ""
    target = music_store.resolve_platform(target_word) if target_word else ""
    entries = [(entry["platform"], entry["id"], entry["name"], entry["api"]) for entry in music_store.entries()]
    try:
        rows = await MUSIC_HEALTH.run(entries, target, keyword)
    except RuntimeError as error:
        ai_return(f"检测未能开始：{error}")
        await bot.send(str(error))
        return
    tested = [row for row in rows if not target or row["platform"] == target]
    detail = "\n".join(f"{row['platform']}·{row['name']}：{row['state']}（{row['detail']}）" for row in tested)
    ai_return(f"本次检测完成：\n{detail}")
    logger.info(f"[ShareMusic][检测] {len(tested)} 个接口")
    await _send_panel(bot, "status", "本次检测完成")


@sv_music_master.on_fullmatch(("开启多选点歌", "关闭多选点歌"), block=True)
async def command_multi_select(bot: Bot, ev: Event) -> None:
    enabled = ev.command.startswith("开启")
    SHAREMUSIC_CONFIG.set_config("multi_select", enabled)
    ai_return(f"多选点歌已{'开启' if enabled else '关闭'}")
    await _send_panel(bot, "settings", f"多选点歌已{'开启' if enabled else '关闭'}")


@sv_music_master.on_fullmatch(("开启高清语音", "关闭高清语音"), block=True)
async def command_high_voice(bot: Bot, ev: Event) -> None:
    enabled = ev.command.startswith("开启")
    SHAREMUSIC_CONFIG.set_config("high_voice", enabled)
    ai_return(f"高清语音已{'开启' if enabled else '关闭'}")
    await _send_panel(bot, "settings", f"高清语音已{'开启' if enabled else '关闭'}")


@sv_music_master.on_regex(
    r"^设置默认点歌\s*(?P<platform>\S+)$",
    block=True,
    to_ai="""把默认点歌平台切换成指定平台。
    当用户说"以后用酷我点歌"、"默认用网易云" 时调用。

    Args:
        text: 平台别名，例如 "酷我"、"网易云"、"kugou"
    """,
    covers=["音乐点歌：切换默认点歌平台"],
    aliases=["音乐·设置默认平台"],
)
async def command_default_source(bot: Bot, ev: Event) -> None:
    word = ev.regex_dict["platform"] if "platform" in ev.regex_dict else ev.text.strip()
    if not word:
        await bot.send(f"请指定平台，例如：{cmd('设置默认点歌酷我')}")
        return
    platform = music_store.resolve_platform(word)
    if platform not in music_store.apis():
        ai_return(f"设置失败：{word} 不是已配置的平台")
        await bot.send(f"{word} 不是已配置的平台，请先到 api.yaml 添加")
        return
    SHAREMUSIC_CONFIG.set_config("default_source", platform)
    ai_return(f"默认点歌平台已设为 {platform}")
    await _send_panel(bot, "settings", f"默认平台已设为{word}")


@sv_music_master.on_fullmatch(("重载点歌配置", "音乐重载配置"), block=True)
async def command_reload(bot: Bot, ev: Event) -> None:
    music_store.invalidate()
    platforms = "、".join(music_store.apis().keys()) or "（空）"
    ai_return(f"已重载点歌配置，当前平台：{platforms}")
    await bot.send(f"已重载点歌配置，当前平台：{platforms}")
