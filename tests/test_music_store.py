"""接口配置存储测试"""

from pathlib import Path

import pytest
from ShareMusic.utils import music_store


@pytest.fixture()
def store_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(music_store, "CONFIG_PATH", tmp_path)
    music_store.invalidate()
    return tmp_path


def test_seed_default_config(store_dir: Path):
    data = music_store.load_yaml("api.yaml")
    assert "apis" in data
    assert "kuwo" in music_store.apis()


def test_aliases_and_resolve(store_dir: Path):
    music_store.load_yaml("aliases.yaml")
    assert music_store.resolve_platform("酷我") == "kuwo"
    assert music_store.resolve_platform("网抑云") == "netease"
    assert music_store.resolve_platform("kuwo") == "kuwo"
    assert music_store.resolve_platform("不存在") == "不存在"


def test_entries_and_default_api(store_dir: Path):
    entries = music_store.entries()
    assert entries
    kuwo = [entry for entry in entries if entry["platform"] == "kuwo"]
    assert kuwo and kuwo[0]["api"].get("request") is not None

    api = music_store.get_api("kuwo")
    assert api is kuwo[0]["api"]

    music_store.set_default_api("kuwo", "不存在的接口")
    with pytest.raises(music_store.MusicConfigError):
        music_store.get_api("kuwo")


def test_missing_platform_raises(store_dir: Path):
    with pytest.raises(music_store.MusicConfigError):
        music_store.get_api("不存在的平台")
