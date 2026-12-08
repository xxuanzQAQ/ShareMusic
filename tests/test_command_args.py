"""命令参数提取：走真实触发器（含前缀展开与 get_command），验证命名分组能取到值"""

import pytest
import ShareMusic.sharemusic_cmd.music as music_cmd
from ShareMusic.sharemusic_cmd import sv_music, sv_music_master
from ShareMusic.sharemusic_cmd.session import MusicSession, put_session, drop_session

from gsuid_core.models import Event


def _event(raw: str) -> Event:
    ev = Event("OneBot", "123", "m1", "group", "999", "456", {}, 0)
    ev.raw_text = raw
    ev.text = raw
    return ev


def _triggers(sv):
    for val in sv.TL.values():
        yield from (val.values() if isinstance(val, dict) else [val])


async def _dispatch(sv, raw: str) -> Event:
    """复刻 handler 的做法：命中的触发器再跑 get_command 填充 regex_dict"""
    ev = _event(raw)
    hits = [t for t in _triggers(sv) if t.check_command(ev)]
    assert hits, f"{raw} 没有命中任何触发器"
    await hits[0].get_command(ev)
    return ev


@pytest.mark.asyncio
@pytest.mark.parametrize(("raw", "expected"), [("#听1", 1), ("#听 3", 3), ("听12", 12)])
async def test_listen_number_parsing(raw: str, expected: int):
    ev = await _dispatch(sv_music, raw)
    assert music_cmd.parse_listen_number(ev) == expected


def test_listen_number_fallback_from_text():
    ev = _event("#听7")
    ev.text = "7"
    assert music_cmd.parse_listen_number(ev) == 7

    ev2 = _event("#听")
    ev2.text = ""
    assert music_cmd.parse_listen_number(ev2) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", ["#设置默认点歌咪咕", "设置默认点歌 咪咕"])
async def test_default_platform_word(raw: str):
    ev = await _dispatch(sv_music_master, raw)
    assert ev.regex_dict["platform"] == "咪咕"


@pytest.mark.asyncio
async def test_listen_calls_play_with_number(monkeypatch: pytest.MonkeyPatch):
    calls: list[int] = []

    async def fake_play(bot, ev, session, number: int) -> bool:
        calls.append(number)
        return True

    monkeypatch.setattr(music_cmd, "play_song", fake_play)
    session = MusicSession(
        platform="kuwo",
        keyword="青花瓷",
        api={"id": "kuwo"},
        songs=[{"title": "青花瓷"}, {"title": "稻香"}, {"title": "晴天"}],
    )
    put_session("999", "456", session)
    try:
        ev = await _dispatch(sv_music, "#听 2")

        class FakeBot:
            async def send(self, msg) -> None:
                return None

        await music_cmd.command_listen(FakeBot(), ev)
    finally:
        drop_session("999", "456")
    assert calls == [2]
