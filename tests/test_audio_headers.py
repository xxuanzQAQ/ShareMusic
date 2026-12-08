"""音频/封面下载请求头：酷我 CDN 会拦 python-httpx 默认 UA 返回 403"""

from ShareMusic.utils.music_audio import BROWSER_HEADERS, _is_compact_audio


def test_browser_headers_look_like_browser():
    ua = BROWSER_HEADERS["User-Agent"]
    assert "Mozilla/5.0" in ua
    assert "python" not in ua.lower()
    assert BROWSER_HEADERS["Accept"] == "*/*"


def test_compact_audio_detection():
    assert _is_compact_audio(b"ID3\x04\x00\x00\x00\x00\x00\x00\x00\x00")
    assert _is_compact_audio(b"\xff\xfb\x90\x00\x00\x00\x00\x00")
    assert _is_compact_audio(b"\x00\x00\x00\x20ftypM4A \x00\x00")
    assert not _is_compact_audio(b"fLaC\x00\x00\x00\x22")
