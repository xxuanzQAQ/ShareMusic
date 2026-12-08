"""面板数据组织测试"""

from pathlib import Path

import pytest
from ShareMusic.utils import music_store
from ShareMusic.sharemusic_config.prefix import COMMAND_PREFIX
from ShareMusic.sharemusic_render.panel_data import music_panel_data


@pytest.fixture(autouse=True)
def _isolate_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(music_store, "CONFIG_PATH", tmp_path)
    music_store.invalidate()


def test_help_panel_sections():
    data = music_panel_data("help")
    assert data["isHelp"] is True
    assert data["pageTitle"] == "音乐帮助"
    sections = data["sections"]
    assert [section["title"] for section in sections] == ["搜歌和选歌", "按习惯设置", "检查音乐接口"]
    items = [item for section in sections for item in section["items"]]
    assert all(item["label"].startswith(COMMAND_PREFIX) for item in items)
    for item in items:
        parts = item["hintParts"]
        assert "".join(part["text"] for part in parts) == item["hint"]


def test_settings_panel_providers():
    data = music_panel_data("settings")
    assert data["isSettings"] is True
    assert data["controls"]
    assert all("command" in control for control in data["controls"])
    assert data["providers"]
    assert data["source"]["options"]


def test_status_panel_untested():
    data = music_panel_data("status")
    assert data["isStatus"] is True
    assert data["rows"]
    assert all(row["state"] == "untested" for row in data["rows"])
    assert len(data["summary"]) == 4
