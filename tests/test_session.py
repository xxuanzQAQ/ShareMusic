"""选歌会话有效期测试"""

import time

from ShareMusic.sharemusic_cmd import session as session_module


def _make(death_after: float = 60.0) -> session_module.MusicSession:
    return session_module.MusicSession(
        platform="kuwo",
        keyword="晴天",
        api={"id": "kuwo-1"},
        songs=[{"title": "晴天", "url": "https://example.com/a.mp3"}],
        timestamp=time.time() - death_after,
    )


def test_session_alive_and_expire():
    session_module._sessions.clear()
    alive = _make(1.0)
    session_module.put_session("group_1", "100000001", alive)
    assert session_module.get_session("group_1", "100000001") is alive

    stale = _make(61.0)
    session_module.put_session("group_1", "100000002", stale)
    assert session_module.get_session("group_1", "100000002") is None


def test_session_purge():
    session_module._sessions.clear()
    session_module.put_session(None, "100000003", _make(120.0))
    session_module.purge_expired()
    assert session_module.get_session(None, "100000003") is None
