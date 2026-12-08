"""渲染冒烟测试：模板 + 取色 + playwright 截图"""

from pathlib import Path

import pytest
from ShareMusic.utils import music_store
from ShareMusic.sharemusic_render.list_page import render_music_list
from ShareMusic.sharemusic_render.panel_page import render_music_panel

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


@pytest.fixture(autouse=True)
def _isolate_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(music_store, "CONFIG_PATH", tmp_path)
    music_store.invalidate()


@pytest.mark.asyncio
async def test_render_music_list():
    songs = [
        {"title": "晴天", "artist": "周杰伦", "cover": "", "duration": 269},
        {"title": "稻香", "artist": "周杰伦", "cover": "", "duration": 223},
        {"title": "夜曲", "artist": "周杰伦", "cover": "", "duration": 0},
    ]
    image = await render_music_list("kuwo", "酷我 · 3 首搜索结果", "周杰伦", songs, bj=1)
    assert image.startswith(PNG_MAGIC)
    assert len(image) > 20_000


@pytest.mark.asyncio
async def test_render_panel_help():
    image = await render_music_panel("help", bj=1)
    assert image.startswith(PNG_MAGIC)
    assert len(image) > 20_000
