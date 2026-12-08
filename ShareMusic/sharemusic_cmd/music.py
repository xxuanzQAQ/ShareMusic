"""点歌与选歌命令"""

import re

from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event, Message
from gsuid_core.segment import MessageSegment
from gsuid_core.message_models import Button
from gsuid_core.ai_core.trigger_bridge import ai_return

from ..utils import music_store
from ..sharemusic_cmd import sv_music
from ..utils.music_card import (
    MusicCardError,
    sign_music_card,
    build_markdown_card,
    build_music_segment,
)
from ..utils.http_client import MusicRequestError
from ..utils.music_audio import MusicAudioError, prepare_voice
from ..utils.music_adapter import MusicAdapterError
from ..utils.music_service import search_music, select_music
from ..sharemusic_cmd.session import (
    MusicSession,
    get_session,
    put_session,
    drop_session,
    purge_expired,
)
from ..sharemusic_config.prefix import cmd
from ..sharemusic_render.list_page import render_music_list
from ..sharemusic_render.playing_page import render_now_playing
from ..sharemusic_config.sharemusic_config import (
    high_voice,
    multi_select,
    search_count,
    default_source,
    send_music_card,
)

ERRORS = (MusicAdapterError, MusicRequestError, music_store.MusicConfigError, MusicAudioError, MusicCardError)


def split_platform(text: str) -> tuple[str, str]:
    """从 "酷我 晴天" 里拆出平台别名与歌名"""
    body = text.strip()
    if not body:
        return "", ""
    services = music_store.service_map()
    for alias in sorted(services, key=len, reverse=True):
        if body[: len(alias)].lower() == alias.lower():
            rest = body[len(alias) :].strip()
            if rest:
                return alias, rest
    return "", body


async def _send_list(bot: Bot, ev: Event, session: MusicSession) -> None:
    subtitle = f"{music_store.platform_display_alias(session.platform)} · {len(session.songs)} 首搜索结果"
    image = await render_music_list(
        platform=session.platform,
        subtitle=subtitle,
        search_term=session.keyword,
        songs=session.songs,
    )
    buttons: list[list[Button]] = []
    row: list[Button] = []
    for index in range(min(len(session.songs), 9)):
        row.append(Button(text=f"听{index + 1}", data=cmd(f"听{index + 1}")))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([Button(text="音乐帮助", data=cmd("音乐帮助"))])
    await bot.send(MessageSegment.image(image))
    await bot.send(MessageSegment.buttons(buttons))
    logger.info(f"[ShareMusic][列表] {ev.user_id} 搜索 {session.keyword}")


async def _send_card(bot: Bot, ev: Event, platform: str, song: dict[str, object]) -> None:
    if not send_music_card():
        return
    title = song.get("title")
    artist = song.get("artist")
    cover = song.get("cover")
    link = song.get("link") or song.get("url")
    audio_url = song.get("url")
    if not isinstance(title, str) or not isinstance(audio_url, str):
        return
    try:
        signed = await sign_music_card(
            platform=platform,
            self_id=ev.bot_self_id,
            title=title,
            artist=artist if isinstance(artist, str) else "",
            link=link if isinstance(link, str) else audio_url,
            audio_url=audio_url,
            cover=cover if isinstance(cover, str) else "",
        )
    except ERRORS as error:
        logger.warning(f"[ShareMusic][音卡] 签名失败，改发 music 段: {error}")
        signed = None
    if signed is not None:
        await bot.send(Message(type="json", data=signed))
        return
    if ev.bot_id.lower().startswith("qqbot"):
        card = build_markdown_card(
            title=title,
            artist=artist if isinstance(artist, str) else "",
            cover=cover if isinstance(cover, str) else "",
            self_id=ev.bot_self_id,
            at_user=ev.user_id,
        )
        if card is not None:
            await bot.send(card)
            return
    await bot.send(
        build_music_segment(
            platform=platform,
            title=title,
            artist=artist if isinstance(artist, str) else "",
            cover=cover if isinstance(cover, str) else "",
            link=link if isinstance(link, str) else audio_url,
            audio_url=audio_url,
        )
    )


async def play_song(bot: Bot, ev: Event, session: MusicSession, number: int) -> bool:
    """播放第 number 首"""
    if number < 1 or number > len(session.songs):
        await bot.send(f"请选择 1～{len(session.songs)} 之间的序号")
        return False
    song = session.songs[number - 1]
    try:
        selected = await select_music(session.api, session.keyword, number, song)
    except ERRORS as error:
        logger.error(f"[ShareMusic][选歌] {error}")
        await bot.send(f"获取音乐信息出错：{error}")
        return False
    title = selected.get("title")
    artist = selected.get("artist")
    audio_url = selected.get("url")
    if not isinstance(title, str) or not isinstance(audio_url, str):
        await bot.send("获取音乐信息出错，请稍后重试")
        return False
    if not isinstance(artist, str) or not artist:
        artist = "未知歌手"
    ai_return(
        f"已为 {session.platform} 选歌：第 {number} 首《{title}》- {artist}"
        f"（关键词：{session.keyword}）\n播放地址：{audio_url}"
    )
    try:
        await _send_card(bot, ev, session.platform, selected)
        await bot.send(f"开始上传[{title}-{artist}]")
        voice = await prepare_voice(audio_url, high_voice())
        await bot.send(MessageSegment.record(voice))
    except ERRORS as error:
        logger.error(f"[ShareMusic][语音] {title} 发送失败: {error}")
        await bot.send(f"语音发送失败：{error}")
        return False
    try:
        image = await render_now_playing(
            song=selected,
            platform=session.platform,
            api=session.api,
            keyword=session.keyword,
            number=number,
        )
        await bot.send(MessageSegment.image(image))
    except Exception as error:  # noqa: BLE001 - 出图失败不能影响已经发出去的语音
        logger.warning(f"[ShareMusic][选歌图片] {error}")
    return True


@sv_music.on_command(
    "点歌",
    block=False,
    to_ai="""按歌名搜索歌曲并返回可选列表（多选模式）或直接播放第 1 首。
    当用户说"点歌"、"放首歌"、"来一首 XXX"、"搜一下这首歌" 时调用。
    支持在歌名前写平台别名（酷狗 / 酷我 / 网易云 / 咪咕 / QQ / 波点 / 原创）指定平台。

    Args:
        text: 歌名，可带平台别名。例如 "晴天"、"周杰伦 晴天"、"酷我 稻香"、"网易云 起风了"
    """,
    covers=["音乐点歌：按歌名在酷狗/酷我/网易云/咪咕/QQ音乐/波点等平台搜歌与播放"],
    aliases=["音乐·点歌", "音乐·搜歌", "音乐·放歌"],
)
async def command_music(bot: Bot, ev: Event) -> None:
    alias, keyword = split_platform(ev.text)
    if not keyword:
        await bot.send(f"请输入要点歌的歌曲名称，例如：{cmd('点歌 晴天')}")
        return
    platform = music_store.resolve_platform(alias) if alias else music_store.resolve_platform(default_source())
    try:
        api = music_store.get_api(platform)
        songs = await search_music(platform, keyword)
    except ERRORS as error:
        logger.error(f"[ShareMusic][搜索] {error}")
        await bot.send(f"点歌接口错误：{error}")
        return
    if not songs:
        await bot.send("没有找到相关歌曲，请换个关键词")
        return
    songs = songs[: search_count()]
    session = MusicSession(platform=platform, keyword=keyword, api=api, songs=songs)
    put_session(ev.group_id, ev.user_id, session)
    ai_return(
        f"{platform} 搜索「{keyword}」得到 {len(songs)} 首：\n"
        + "\n".join(
            f"{index + 1}. {song.get('title')} - {song.get('artist') or '未知歌手'}" for index, song in enumerate(songs)
        )
        + "\n如需播放，用 #听序号 或直接告诉我第几首。"
    )
    if multi_select():
        await _send_list(bot, ev, session)
    else:
        await play_song(bot, ev, session, 1)
    purge_expired()


def parse_listen_number(ev: Event) -> int:
    """从 #听N 里取序号：优先命名分组，其次整段数字兜底"""
    value = ev.regex_dict["num"] if "num" in ev.regex_dict else ""
    if not value.isdigit():
        matched = re.search(r"\d+", ev.text)
        value = matched.group(0) if matched else ""
    return int(value) if value.isdigit() else 0


@sv_music.on_regex(
    r"^听\s*(?P<num>\d+)$",
    block=False,
    to_ai="""从最近一次点歌搜索结果里播放指定序号的歌曲（列表保留 60 秒）。
    当用户说"听第 2 首"、"播放 3"、"就第一个" 时调用，需要 60 秒内点过歌。

    Args:
        text: 序号，纯数字，例如 "1"、"3"
    """,
    covers=["音乐点歌：从上次搜索结果中按序号播放"],
    aliases=["音乐·听第几首", "音乐·选歌"],
)
async def command_listen(bot: Bot, ev: Event) -> None:
    session = get_session(ev.group_id, ev.user_id)
    if session is None:
        await bot.send(f"请先发送 {cmd('点歌')} + 歌名，列表只保留 60 秒")
        return
    number = parse_listen_number(ev)
    if number <= 0:
        await bot.send(f"请输入 1～{len(session.songs)} 之间的序号")
        return
    await play_song(bot, ev, session, number)


@sv_music.on_fullmatch(
    ("清空选歌", "取消点歌"),
    block=False,
)
async def command_clear(bot: Bot, ev: Event) -> None:
    drop_session(ev.group_id, ev.user_id)
    await bot.send("已清空当前选歌列表")
