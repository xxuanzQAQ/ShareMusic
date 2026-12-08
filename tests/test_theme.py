"""theme.py 的 JS 金标准对照测试：离线可跑，不依赖 node 与插件包初始化。"""

from __future__ import annotations

import sys
import json
import struct
import asyncio
import inspect
import importlib.util
from io import BytesIO
from types import ModuleType
from pathlib import Path

import pytest
from PIL import Image

THEME_SOURCE = Path(__file__).resolve().parents[1] / "ShareMusic" / "utils" / "theme.py"
GOLDEN_PATH = Path(__file__).parent / "golden" / "theme_cases.json"
_MODULE_NAME = "sharemusic_theme_under_test"
# V8 用 fdlibm 的 pow，glibc 用另一套实现，luminance 末位最多差 3 ULP
_MAX_ULP = 4


def _load_theme_module() -> ModuleType:
    """按文件路径加载 theme.py，避免触发插件包 __init__ 的运行时初始化。"""
    spec = importlib.util.spec_from_file_location(_MODULE_NAME, THEME_SOURCE)
    assert spec is not None
    loader = spec.loader
    assert loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[_MODULE_NAME] = module
    loader.exec_module(module)
    return module


_theme = _load_theme_module()


@pytest.fixture(autouse=True)
def _clear_theme_cache() -> None:
    _theme._THEME_CACHE.clear()


def _int(value: object) -> int:
    assert isinstance(value, int) and not isinstance(value, bool)
    return value


def _str(value: object) -> str:
    assert isinstance(value, str)
    return value


def _number(value: object) -> float:
    assert isinstance(value, (int, float)) and not isinstance(value, bool)
    return float(value)


def _mapping(value: object) -> dict[str, object]:
    assert isinstance(value, dict)
    return {_str(key): item for key, item in value.items()}


def _sequence(value: object) -> list[object]:
    assert isinstance(value, list)
    return list(value)


def _color(value: object) -> tuple[int, int, int]:
    channels = [_int(item) for item in _sequence(value)]
    assert len(channels) == 3
    return (channels[0], channels[1], channels[2])


def _color_list(value: object) -> list[tuple[int, int, int]]:
    return [_color(item) for item in _sequence(value)]


def _plain_list(value: object) -> list[list[int]]:
    return [[_int(item) for item in _sequence(row)] for row in _sequence(value)]


def _plain(colors: list[tuple[int, int, int]]) -> list[list[int]]:
    return [[color[0], color[1], color[2]] for color in colors]


def _from_bits(value: str) -> float:
    return struct.unpack(">d", bytes.fromhex(value))[0]


def _ulp_gap(left: float, right: float) -> int:
    """两个 double 之间相隔多少个 ULP。"""
    if left == right:
        return 0
    left_bits = struct.unpack(">q", struct.pack(">d", left))[0]
    right_bits = struct.unpack(">q", struct.pack(">d", right))[0]
    return abs(left_bits - right_bits)


def _load_golden() -> dict[str, object]:
    with GOLDEN_PATH.open(encoding="utf-8") as handle:
        return _mapping(json.load(handle))


_GOLDEN = _load_golden()
_PIXEL_CASES = [_mapping(item) for item in _sequence(_GOLDEN["pixelCases"])]
_THEME_CASES = [_mapping(item) for item in _sequence(_GOLDEN["themeCases"])]
_MATERIAL_CASES = [_mapping(item) for item in _sequence(_GOLDEN["materialCases"])]
_FLOAT_CASES = [_mapping(item) for item in _sequence(_GOLDEN["floatCases"])]
_PIXEL_BY_NAME = {_str(case["name"]): case for case in _PIXEL_CASES}
_THEME_BY_NAME = {_str(case["name"]): case for case in _THEME_CASES}
_EXTRACT_NAMES = [name for name, case in _PIXEL_BY_NAME.items() if "expectExtract" in case]


def _visible_pixels(case: dict[str, object]) -> list[tuple[int, int, int]]:
    """按 JS 的 alpha>=128 规则把 RGBA hex 还原成可见色序列。"""
    raw = bytes.fromhex(_str(case["pixels"]))
    colors: list[tuple[int, int, int]] = []
    for offset in range(0, len(raw), 4):
        if raw[offset + 3] < 128:
            continue
        colors.append((raw[offset], raw[offset + 1], raw[offset + 2]))
    return colors


def _all_pixels(case: dict[str, object]) -> tuple[list[tuple[int, int, int]], list[int]]:
    raw = bytes.fromhex(_str(case["pixels"]))
    colors: list[tuple[int, int, int]] = []
    alphas: list[int] = []
    for offset in range(0, len(raw), 4):
        colors.append((raw[offset], raw[offset + 1], raw[offset + 2]))
        alphas.append(raw[offset + 3])
    return colors, alphas


def _assert_theme_equal(actual: object, expected: object) -> None:
    expected_map = _mapping(expected)
    actual_map = _mapping(actual)
    assert set(actual_map) == set(expected_map)
    for key, value in expected_map.items():
        assert actual_map[key] == value, f"字段 {key} 与 JS 不一致"


def test_public_api_surface() -> None:
    for name in (
        "CatalogTheme",
        "Color",
        "MusicTheme",
        "catalog_theme_from_pixels",
        "contrast_ratio",
        "edge_palette_from_pixels",
        "hex_color",
        "hue",
        "luminance",
        "music_theme",
        "palette_from_pixels",
        "player_material_index",
        "theme_from_palette",
    ):
        assert hasattr(_theme, name), name
    assert inspect.iscoroutinefunction(_theme.music_theme)
    assert _theme.Color == tuple[int, int, int]


def test_golden_fixture_coverage() -> None:
    assert GOLDEN_PATH.is_file()
    assert len(_PIXEL_CASES) >= 14
    assert len(_THEME_CASES) >= 14
    assert len(_MATERIAL_CASES) >= 27
    assert len(_EXTRACT_NAMES) >= 8
    assert len(_FLOAT_CASES) >= 600
    assert THEME_SOURCE.stat().st_size > 0


@pytest.mark.parametrize("name", list(_PIXEL_BY_NAME))
def test_palette_from_pixels_matches_js(name: str) -> None:
    case = _PIXEL_BY_NAME[name]
    actual = _plain(_theme.palette_from_pixels(_visible_pixels(case)))
    assert actual == _plain_list(case["expectPalette"])


@pytest.mark.parametrize("name", list(_PIXEL_BY_NAME))
def test_palette_from_pixels_with_backgrounds_matches_js(name: str) -> None:
    case = _PIXEL_BY_NAME[name]
    colors = _visible_pixels(case)
    variants = [_mapping(item) for item in _sequence(case["expectPaletteWithBackgrounds"])]
    assert variants
    for variant in variants:
        backgrounds = _color_list(variant["backgrounds"])
        actual = _plain(_theme.palette_from_pixels(colors, *backgrounds))
        assert actual == _plain_list(variant["palette"]), f"背景 {backgrounds} 结果不一致"


@pytest.mark.parametrize("name", list(_PIXEL_BY_NAME))
def test_edge_palette_matches_js(name: str) -> None:
    case = _PIXEL_BY_NAME[name]
    if "expectEdges" not in case:
        pytest.skip("含透明像素的用例无法用 Color 序列表达像素位置，JS 侧未产出边缘色")
    width = _int(case["width"])
    actual = _plain(_theme.edge_palette_from_pixels(_visible_pixels(case), width))
    assert actual == _plain_list(case["expectEdges"])


@pytest.mark.parametrize("name", list(_PIXEL_BY_NAME))
def test_catalog_theme_matches_js(name: str) -> None:
    case = _PIXEL_BY_NAME[name]
    actual = dict(_theme.catalog_theme_from_pixels(_visible_pixels(case)))
    assert actual == _mapping(case["expectCatalog"])


@pytest.mark.parametrize("name", list(_THEME_BY_NAME))
def test_theme_from_palette_matches_js(name: str) -> None:
    case = _THEME_BY_NAME[name]
    args = _mapping(case["args"])
    palette = None if args.get("palette") is None else _color_list(args["palette"])
    edge = None if args.get("edge") is None else _color(args["edge"])
    font_palette = None if args.get("fontPalette") is None else _color_list(args["fontPalette"])
    card_palette = None if args.get("cardPalette") is None else _color_list(args["cardPalette"])
    edges = None if args.get("edges") is None else _color_list(args["edges"])
    tab_palette = None if args.get("tabPalette") is None else _color_list(args["tabPalette"])
    raw_opacity = args.get("selectedOpacity")
    selected_opacity = None if raw_opacity is None else _number(raw_opacity)
    theme = _theme.theme_from_palette(palette, edge, font_palette, card_palette, selected_opacity, edges, tab_palette)
    _assert_theme_equal(theme, case["expect"])


@pytest.mark.parametrize("name", _EXTRACT_NAMES)
def test_extract_theme_matches_js(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """把解码边界换成固定像素，对照 JS musicTheme 的完整提取链路（含透明度搜索）。"""
    case = _PIXEL_BY_NAME[name]
    colors, alphas = _all_pixels(case)
    monkeypatch.setattr(_theme, "_decode_pixels", lambda _image: (colors, alphas))
    _assert_theme_equal(_theme._extract_theme(b"stub-image"), case["expectExtract"])


def test_luminance_and_contrast_match_js() -> None:
    """浮点数按 ULP 比对：V8 的 pow 与 glibc 末位不同，实测最大 3 ULP。"""
    for case in _FLOAT_CASES:
        color = _color(case["color"])
        pairs = (
            (_theme.luminance(color), _str(case["luminance"])),
            (_theme.contrast_ratio(color, (0, 0, 0)), _str(case["contrastOnBlack"])),
            (_theme.contrast_ratio(color, (255, 255, 255)), _str(case["contrastOnWhite"])),
        )
        for actual, expected in pairs:
            assert _ulp_gap(actual, _from_bits(expected)) <= _MAX_ULP, color


@pytest.mark.parametrize("case", _MATERIAL_CASES, ids=[_str(item["hex"]) for item in _MATERIAL_CASES])
def test_player_material_index_matches_js(case: dict[str, object]) -> None:
    text = _str(case["hex"])
    assert text.startswith("#") and len(text) == 7
    color = (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
    assert _theme.player_material_index(color) == _int(case["expect"])


def _png_bytes(size: int = 96) -> bytes:
    image = Image.new("RGBA", (size, size))
    for x in range(size):
        for y in range(size):
            image.putpixel((x, y), (x * 3 % 256, y * 5 % 256, (x + y) % 256, 255 if x % 7 else 120))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_music_theme_none_returns_default() -> None:
    assert asyncio.run(_theme.music_theme(None)) == dict(_theme.theme_from_palette())


def test_music_theme_empty_bytes_returns_default() -> None:
    assert asyncio.run(_theme.music_theme(b"")) == dict(_theme.theme_from_palette())


def test_music_theme_bytes_bypass_cache() -> None:
    payload = _png_bytes()
    first = asyncio.run(_theme.music_theme(payload))
    second = asyncio.run(_theme.music_theme(payload))
    assert first == second
    assert first is not second
    assert _theme._THEME_CACHE == {}
    assert set(first) == set(_theme.theme_from_palette())


def test_music_theme_path_uses_cache(tmp_path: Path) -> None:
    path = tmp_path / "cover.png"
    path.write_bytes(_png_bytes())
    first = asyncio.run(_theme.music_theme(path))
    second = asyncio.run(_theme.music_theme(path))
    assert first is second
    assert len(_theme._THEME_CACHE) == 1


def test_music_theme_cache_keeps_at_most_64(tmp_path: Path) -> None:
    payload = _png_bytes(16)
    for index in range(66):
        target = tmp_path / f"cover-{index}.png"
        target.write_bytes(payload)
        asyncio.run(_theme.music_theme(target))
    assert len(_theme._THEME_CACHE) == 64


def test_music_theme_cache_survives_caller_cancel(tmp_path: Path) -> None:
    """调用方被取消时，缓存里的任务不能被连坐取消。"""
    path = tmp_path / "cancel.png"
    path.write_bytes(_png_bytes())

    async def scenario() -> dict[str, object]:
        pending = asyncio.ensure_future(_theme.music_theme(path))
        await asyncio.sleep(0)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        return dict(await asyncio.wait_for(_theme.music_theme(path), timeout=10))

    theme = asyncio.run(scenario())
    assert set(theme) == set(_theme.theme_from_palette())


def test_music_theme_broken_image_falls_back(tmp_path: Path) -> None:
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"not an image")
    assert asyncio.run(_theme.music_theme(broken)) == dict(_theme.theme_from_palette())
