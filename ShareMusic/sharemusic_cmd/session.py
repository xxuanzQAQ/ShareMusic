"""选歌会话：点歌列表保留 60 秒"""

import time
from dataclasses import field, dataclass

SESSION_TTL = 60.0


@dataclass
class MusicSession:
    platform: str
    keyword: str
    api: dict[str, object]
    songs: list[dict[str, object]] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)

    def alive(self) -> bool:
        return bool(self.songs) and (time.time() - self.timestamp) <= SESSION_TTL


_sessions: dict[str, MusicSession] = {}


def _key(group_id: str | None, user_id: str) -> str:
    return f"{group_id or 'direct'}-{user_id}"


def get_session(group_id: str | None, user_id: str) -> MusicSession | None:
    key = _key(group_id, user_id)
    session = _sessions.get(key)
    if session is not None and not session.alive():
        _sessions.pop(key, None)
        return None
    return session


def put_session(group_id: str | None, user_id: str, session: MusicSession) -> None:
    _sessions[_key(group_id, user_id)] = session


def drop_session(group_id: str | None, user_id: str) -> None:
    _sessions.pop(_key(group_id, user_id), None)


def purge_expired() -> None:
    now = time.time()
    for key in [key for key, session in _sessions.items() if now - session.timestamp > SESSION_TTL]:
        _sessions.pop(key, None)
