"""音乐主题配色：shareMusic models/musicTheme.js 的逐行 Python 移植。

像素入参统一为 Color 序列（RGB），透明像素由取像素的一侧按 alpha>=128 过滤。
"""

import math
import time
import asyncio
from io import BytesIO
from typing import TypedDict
from pathlib import Path
from urllib.parse import quote
from collections.abc import Sequence

from PIL import Image

from gsuid_core.logger import logger

Color = tuple[int, int, int]


class CatalogTheme(TypedDict):
    """主题色派生的 catalog 卡片配色。"""

    title: str
    detail: str
    text: str
    header: str
    tab: str
    card: str


class MusicTheme(TypedDict):
    """整卡主题，键名与 JS 返回对象完全一致。"""

    catalog: CatalogTheme
    bridge: str
    background: str
    backgroundSecondary: str
    backgroundEnd: str
    backgroundFlow: str
    backgroundBridge: str
    tabText: str
    tabAccent: str
    tabDetail: str
    surface: str
    accent: str
    detail: str
    cardAccent: str
    cardDetail: str
    cardAccentOutline: str
    cardDetailOutline: str
    cardOpacity: float
    cardText: str
    tone: str
    cardStateOk: str
    cardStateWarning: str
    cardStateError: str
    text: str
    muted: str
    footerText: str
    accentOutline: str
    detailOutline: str
    stateOk: str
    stateWarning: str
    stateError: str


class _Bucket(TypedDict):
    color: list[int]
    count: int
    weight: float


class _EdgeBucket(TypedDict):
    color: list[int]
    count: int


class _Ranked(TypedDict):
    color: Color
    count: int
    weight: float


_FALLBACK_COLOR: Color = (112, 145, 130)
_TAB_COLOR: Color = (183, 201, 211)
_BLACK: Color = (0, 0, 0)
_WHITE: Color = (255, 255, 255)
_CATALOG_BACKGROUNDS: tuple[Color, Color] = ((0, 0, 0), (78, 78, 78))
_THEME_SCALE = 48
_CACHE_LIMIT = 64
_CACHE_TTL = 60 * 60
_MATERIAL_ANGLES = (30.5, 60.5, 90.5, 150.5, 180.5, 210.5, 240.5, 270.5, 330.5, 360)
_FLOW_FIELDS: tuple[tuple[float, ...], ...] = (
    (0.12, 0.66, 0.3, 0.08, 0.48, 0.86),
    (0.46, 0.16, 0.06, 0.58, 0.96, 0.34),
    (0.88, 0.44, 0.12, 0.26, 0.62, 0.1),
    (0.2, 0.7, 0.94, 0.38, 0.1, 0.5),
    (0.1, 0.3, 0.62, 0.9, 0.4, 0.06),
    (0.76, 0.44, 0.08, 0.28, 0.68, 0.98),
    (0.02, 0.85, 0.46, 0.54, 0.12, 0.98),
)
# 主题缓存：key 为路径字符串，value 为 (任务, 过期时刻)，与 JS 一样缓存 Promise
_THEME_CACHE: dict[str, tuple[asyncio.Future[MusicTheme], float]] = {}

__all__ = [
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
]


def _js_round(value: float) -> int:
    """等价 JS Math.round：0.5 一律向 +∞ 取整。"""
    floor = math.floor(value)
    return floor + 1 if value - floor >= 0.5 else floor


def _number_text(value: float) -> str:
    """等价 JS 数字转字符串：整数不带小数点，浮点取最短往返表示。"""
    if value == int(value):
        return str(int(value))
    return repr(float(value))


def _as_color(value: Sequence[int]) -> Color:
    """把外部传入的颜色（可能是 list/tuple）收窄成 Color。"""
    return (int(value[0]), int(value[1]), int(value[2]))


def _mix(color: Color, target: Color, amount: float) -> Color:
    return (
        _js_round(color[0] * (1 - amount) + target[0] * amount),
        _js_round(color[1] * (1 - amount) + target[1] * amount),
        _js_round(color[2] * (1 - amount) + target[2] * amount),
    )


def hex_color(color: Color) -> str:
    """Color 转 #rrggbb。"""
    return "#" + "".join(f"{channel:02x}" for channel in color)


def luminance(color: Color) -> float:
    """WCAG 相对亮度。"""
    channels: list[float] = []
    for value in color:
        channel = value / 255
        channels.append(channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4)
    return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722


def contrast_ratio(foreground: Color, background: Color) -> float:
    """WCAG 对比度。"""
    values = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (values[0] + 0.05) / (values[1] + 0.05)


def _contrast_color(color: Color) -> str:
    return "#000000" if luminance(color) > 0.179 else "#ffffff"


def _opacity_for_surface(primary: Color, secondary: Color) -> float:
    brightness = min(luminance(primary), luminance(secondary))
    opacity = _js_round(max(0.08, 0.24 - brightness * 0.4) * 100) / 100
    while opacity < 0.52:
        values = [luminance(_mix(color, _BLACK, opacity)) for color in (primary, secondary)]
        if min(values) >= 0.175 or max(values) <= 0.183:
            break
        opacity += 0.02
    return _js_round(opacity * 100) / 100


def hue(color: Color) -> float:
    """色相角，0-360。"""
    high = max(color)
    span = high - min(color)
    if not span:
        return 0.0
    if high == color[0]:
        sector = (color[1] - color[2]) / span
    elif high == color[1]:
        sector = 2 + (color[2] - color[0]) / span
    else:
        sector = 4 + (color[0] - color[1]) / span
    return (sector * 60 + 360) % 360


def _hue_distance(left: Color, right: Color) -> float:
    distance = abs(hue(left) - hue(right))
    return min(distance, 360 - distance)


def palette_from_pixels(pixels: Sequence[Color], *backgrounds: Color) -> tuple[Color, Color]:
    """从像素序列提取主/次色；pixels 需已按 alpha 过滤。"""
    return _palette_core(pixels, None, backgrounds)


def _palette_core(
    pixels: Sequence[Color],
    alphas: Sequence[int] | None,
    backgrounds: Sequence[Color],
) -> tuple[Color, Color]:
    background: Color | None = backgrounds[0] if backgrounds else None
    buckets: dict[str, _Bucket] = {}
    visible_color = [0, 0, 0]
    visible_count = 0
    for index, color in enumerate(pixels):
        if alphas is not None and alphas[index] < 128:
            continue
        for channel in range(3):
            visible_color[channel] += color[channel]
        visible_count += 1
        high = max(color)
        low = min(color)
        if background is None and (high < 60 or low > 235):
            continue
        key = ",".join(str(channel >> 5) for channel in color)
        bucket = buckets.get(key)
        if bucket is None:
            bucket = _Bucket(color=[0, 0, 0], count=0, weight=0.0)
        bucket["count"] += 1
        bucket["weight"] += 1 + (high - low) / 255 * 0.35
        for channel in range(3):
            bucket["color"][channel] += color[channel]
        buckets[key] = bucket
    ranked: list[_Ranked] = []
    for bucket in sorted(buckets.values(), key=lambda item: -item["weight"]):
        count = bucket["count"]
        ranked.append(
            {
                "color": (
                    _js_round(bucket["color"][0] / count),
                    _js_round(bucket["color"][1] / count),
                    _js_round(bucket["color"][2] / count),
                ),
                "count": count,
                "weight": bucket["weight"],
            }
        )
    if ranked:
        dominant = ranked[0]["color"]
    elif visible_count:
        dominant = (
            _js_round(visible_color[0] / visible_count),
            _js_round(visible_color[1] / visible_count),
            _js_round(visible_color[2] / visible_count),
        )
    else:
        dominant = _FALLBACK_COLOR
    if background is not None and ranked:
        background_luminances = [luminance(value) for value in backgrounds]

        def contrast(color: Color) -> float:
            return min(contrast_ratio(color, value) for value in backgrounds)

        if len(ranked) == 1 and contrast(dominant) < 4.5:
            neutral = sorted((_BLACK, _WHITE), key=contrast, reverse=True)[0]
            return neutral, neutral
        foreground_is_dark = _contrast_color(background) == "#000000"
        if foreground_is_dark:
            tone_limit = min(background_luminances)
            same_tone = [item for item in ranked if luminance(item["color"]) < tone_limit]
        else:
            tone_limit = max(background_luminances)
            same_tone = [item for item in ranked if luminance(item["color"]) > tone_limit]
        pool = same_tone or ranked
        readable = [item for item in pool if contrast(item["color"]) >= 5]
        by_contrast = sorted(pool, key=lambda item: contrast(item["color"]), reverse=True)
        if readable:
            candidates = readable
        else:
            best = contrast(by_contrast[0]["color"])
            candidates = [item for item in by_contrast if contrast(item["color"]) >= best * 0.95]
        primary: Color | None = None
        for item in candidates:
            color = item["color"]
            if _hue_distance(color, dominant) < 28 and max(color) - min(color) >= 24:
                primary = color
                break
        if primary is None:
            primary = candidates[0]["color"]
        secondary: Color | None = None
        for item in candidates:
            color = item["color"]
            if _hue_distance(color, primary) >= 28 and max(color) - min(color) >= 24:
                secondary = color
                break
        if secondary is None:
            for item in candidates:
                color = item["color"]
                if sum(abs(color[channel] - primary[channel]) for channel in range(3)) > 32:
                    secondary = color
                    break
        if secondary is None:
            secondary = primary
        return primary, secondary
    family = [
        item
        for item in ranked
        if max(item["color"]) - min(item["color"]) >= 24 and _hue_distance(item["color"], dominant) < 28
    ]
    population = sum(item["count"] for item in family)
    if population and max(dominant) - min(dominant) >= 24:
        primary = (
            _js_round(sum(item["color"][0] * item["count"] for item in family) / population),
            _js_round(sum(item["color"][1] * item["count"] for item in family) / population),
            _js_round(sum(item["color"][2] * item["count"] for item in family) / population),
        )
    else:
        primary = dominant
    colors = [item["color"] for item in ranked]
    secondary = next(
        (color for color in colors if max(color) - min(color) >= 32 and _hue_distance(color, primary) >= 28),
        None,
    )
    if secondary is None:
        secondary = next(
            (color for color in colors if sum(abs(color[channel] - primary[channel]) for channel in range(3)) > 100),
            None,
        )
    if secondary is None:
        secondary = primary
    return primary, secondary


def edge_palette_from_pixels(pixels: Sequence[Color], width: int = 48) -> list[Color]:
    """按列取底部 65% 区域的 5 段边缘色。"""
    return _edge_core(pixels, None, width)


def _edge_core(pixels: Sequence[Color], alphas: Sequence[int] | None, width: int) -> list[Color]:
    buckets: list[_EdgeBucket] = [{"color": [0, 0, 0], "count": 0} for _ in range(5)]
    height = len(pixels) // width
    start = math.floor(height * 0.65) * width
    for index in range(start, len(pixels)):
        if alphas is not None and alphas[index] < 128:
            continue
        bucket = buckets[min(4, (index % width) * 5 // width)]
        bucket["count"] += 1
        for channel in range(3):
            bucket["color"][channel] += pixels[index][channel]
    edges: list[Color] = []
    for bucket in buckets:
        if bucket["count"]:
            count = bucket["count"]
            edges.append(
                (
                    _js_round(bucket["color"][0] / count),
                    _js_round(bucket["color"][1] / count),
                    _js_round(bucket["color"][2] / count),
                )
            )
        else:
            edges.append(_FALLBACK_COLOR)
    return edges


def catalog_theme_from_pixels(pixels: Sequence[Color]) -> CatalogTheme:
    """从像素序列生成 catalog 卡片配色。"""
    return _catalog_core(pixels, None)


def _catalog_core(pixels: Sequence[Color], alphas: Sequence[int] | None) -> CatalogTheme:
    source: Sequence[Color]
    source_alphas: Sequence[int] | None
    if len(pixels):
        source, source_alphas = pixels, alphas
    else:
        source, source_alphas = [_FALLBACK_COLOR], None
    maximum: Color = (0, 0, 0)
    for index, color in enumerate(source):
        if source_alphas is not None and source_alphas[index] < 128:
            continue
        maximum = (
            max(maximum[0], color[0]),
            max(maximum[1], color[1]),
            max(maximum[2], color[2]),
        )
    palette = _palette_core(source, source_alphas, _CATALOG_BACKGROUNDS)
    readable: list[Color] = []
    for color in palette:
        chosen = _WHITE
        amount = 0.0
        while amount <= 1:
            candidate = _mix(color, _WHITE, amount)
            if contrast_ratio(candidate, _CATALOG_BACKGROUNDS[1]) >= 5.4:
                chosen = candidate
                break
            amount += 0.02
        readable.append(chosen)

    def surface(minimum: float, fill: Color, reflection: float) -> str:
        step = _js_round(minimum * 100)
        while step <= 94:
            opacity = step / 100
            lightest = _mix(_mix(maximum, fill, opacity), _WHITE, reflection)
            if all(contrast_ratio(color, lightest) >= 5.2 for color in readable):
                return f"rgb({fill[0]} {fill[1]} {fill[2]} / {_number_text(opacity)})"
            step += 2
        return f"rgb({fill[0]} {fill[1]} {fill[2]} / .94)"

    return {
        "title": hex_color(readable[0]),
        "detail": hex_color(readable[1]),
        "text": "#f5f5f7",
        "header": surface(0.74, (15, 18, 23), 0.04),
        "tab": surface(0.3, (0, 0, 0), 0.04),
        "card": surface(0.24, (0, 0, 0), 0.02),
    }


def _encode_uri(text: str) -> str:
    """等价 JS encodeURIComponent：补回 quote 默认会转义的 !*'() 。"""
    return quote(text, safe="!*'()")


def _flow_svg(primary: Color, secondary: Color, flow_opacity: int) -> str:
    gradients = "".join(
        f'<linearGradient id="field-{row_index}" gradientUnits="userSpaceOnUse" x1="-100" x2="1000">'
        + "".join(
            f'<stop offset="{_number_text(column / (len(row) - 1))}"'
            f' stop-color="{hex_color(_mix(primary, secondary, amount))}"/>'
            for column, amount in enumerate(row)
        )
        + "</linearGradient>"
        for row_index, row in enumerate(_FLOW_FIELDS)
    )
    fields = "".join(
        f'<rect x="-300" y="{index * 300 - 300}" width="1500" height="302" fill="url(#field-{index})"/>'
        for index in range(len(_FLOW_FIELDS))
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 1600" preserveAspectRatio="none">\n'
        "    <defs>\n"
        f"      {gradients}\n"
        '      <filter id="soft" x="-40%" y="-30%" width="180%" height="160%"'
        ' color-interpolation-filters="sRGB">\n'
        '        <feTurbulence type="fractalNoise" baseFrequency=".0023 .0038"'
        ' numOctaves="2" seed="17" result="flow-noise"/>\n'
        '        <feDisplacementMap in="SourceGraphic" in2="flow-noise" scale="180"'
        ' xChannelSelector="R" yChannelSelector="G"/>\n'
        '        <feGaussianBlur stdDeviation="54"/>\n'
        "      </filter>\n"
        "    </defs>\n"
        f'    <rect width="900" height="1600" fill="{hex_color(primary)}"/>\n'
        f'    <g opacity="{flow_opacity}" filter="url(#soft)">\n'
        f"      {fields}\n"
        "    </g>\n"
        "  </svg>"
    )


def _bridge_svg(edges: Sequence[Color]) -> str:
    stops = "".join(
        f'<stop offset="{_number_text(index / (len(edges) - 1))}" stop-color="{hex_color(color)}"/>'
        for index, color in enumerate(edges)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 740" preserveAspectRatio="none">\n'
        "    <defs>\n"
        f'      <linearGradient id="edge">{stops}</linearGradient>\n'
        '      <linearGradient id="fade" x2="0" y2="1"><stop stop-color="#fff"/>'
        '<stop offset=".28" stop-color="#fff" stop-opacity=".85"/>'
        '<stop offset=".62" stop-color="#fff" stop-opacity=".28"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>\n'
        '      <mask id="edge-mask"><rect width="900" height="740" fill="url(#fade)"/></mask>\n'
        '      <filter id="edge-soft" x="-30%" y="-30%" width="160%" height="160%">'
        '<feGaussianBlur stdDeviation="54"/></filter>\n'
        "    </defs>\n"
        '    <g mask="url(#edge-mask)"><rect x="-120" y="-120" width="1140" height="980"'
        ' fill="url(#edge)" filter="url(#edge-soft)"/></g>\n'
        "  </svg>"
    )


def theme_from_palette(
    palette: Sequence[Color] | None = None,
    edge: Color | None = None,
    font_palette: Sequence[Color] | None = None,
    card_palette: Sequence[Color] | None = None,
    selected_opacity: float | None = None,
    edges: Sequence[Color] | None = None,
    tab_palette: Sequence[Color] | None = None,
) -> MusicTheme:
    """按 JS themeFromPalette 的默认值语义组装整卡主题。"""
    if palette is None:
        primary, secondary = _FALLBACK_COLOR, _FALLBACK_COLOR
    else:
        primary, secondary = _as_color(palette[0]), _as_color(palette[1])
    edge_color = primary if edge is None else _as_color(edge)
    if font_palette is None:
        title, artist = (18, 32, 27), (27, 29, 41)
    else:
        title, artist = _as_color(font_palette[0]), _as_color(font_palette[1])
    if card_palette is None:
        card_title, card_artist = (246, 245, 240), (246, 245, 240)
    else:
        card_title, card_artist = _as_color(card_palette[0]), _as_color(card_palette[1])
    edge_colors = [edge_color] * 5 if edges is None else [_as_color(color) for color in edges]
    tab_colors = [title, artist] if tab_palette is None else [_as_color(color) for color in tab_palette]
    background_end = _mix(primary, secondary, 0.5)
    surface_color = background_end
    text = _contrast_color(surface_color)
    card_opacity = selected_opacity if selected_opacity is not None else _opacity_for_surface(primary, secondary)
    card_text = _contrast_color(_mix(surface_color, _BLACK, card_opacity))
    flow_opacity = 1 if any(primary[index] != secondary[index] for index in range(3)) else 0
    flow = _flow_svg(primary, secondary, flow_opacity)
    bridge = _bridge_svg(edge_colors)
    return {
        "catalog": _catalog_core([primary, secondary], None),
        "bridge": hex_color(_mix(edge_color, primary, 0.22)),
        "background": hex_color(primary),
        "backgroundSecondary": hex_color(secondary),
        "backgroundEnd": hex_color(background_end),
        "backgroundFlow": f"data:image/svg+xml,{_encode_uri(flow)}",
        "backgroundBridge": f"data:image/svg+xml,{_encode_uri(bridge)}",
        "tabText": _contrast_color(_mix(surface_color, _TAB_COLOR, 0.86)),
        "tabAccent": hex_color(tab_colors[0]),
        "tabDetail": hex_color(tab_colors[1]),
        "surface": hex_color(surface_color),
        "accent": hex_color(title),
        "detail": hex_color(artist),
        "cardAccent": hex_color(card_title),
        "cardDetail": hex_color(card_artist),
        "cardAccentOutline": _contrast_color(card_title),
        "cardDetailOutline": _contrast_color(card_artist),
        "cardOpacity": card_opacity,
        "cardText": card_text,
        "tone": "light" if text == "#000000" else "dark",
        "cardStateOk": "#175438" if card_text == "#000000" else "#c4f5dc",
        "cardStateWarning": "#624010" if card_text == "#000000" else "#f2d292",
        "cardStateError": "#7c2030" if card_text == "#000000" else "#ffb4ac",
        "text": text,
        "muted": text,
        "footerText": _contrast_color(background_end),
        "accentOutline": _contrast_color(title),
        "detailOutline": _contrast_color(artist),
        "stateOk": "#216a4b" if text == "#000000" else "#c4f5dc",
        "stateWarning": "#86591a" if text == "#000000" else "#f2d292",
        "stateError": "#a53241" if text == "#000000" else "#ffb4ac",
    }


def _decode_pixels(image: bytes | Path) -> tuple[list[Color], list[int]]:
    source = BytesIO(image) if isinstance(image, bytes) else image
    with Image.open(source) as handle:
        data = handle.convert("RGBA").resize((_THEME_SCALE, _THEME_SCALE), Image.Resampling.BICUBIC).tobytes()
    colors: list[Color] = []
    alphas: list[int] = []
    for offset in range(0, len(data), 4):
        colors.append((data[offset], data[offset + 1], data[offset + 2]))
        alphas.append(data[offset + 3])
    return colors, alphas


def _extract_theme(image: bytes | Path) -> MusicTheme:
    try:
        pixels, alphas = _decode_pixels(image)
    except Exception as error:  # 图片解码失败是唯一允许的兜底
        logger.warning(f"[ShareMusic][主题] 图片解码失败，回退默认主题: {error}")
        return theme_from_palette()
    palette = _palette_core(pixels, alphas, ())
    edge_palette = _edge_core(pixels, alphas, _THEME_SCALE)
    edge: Color = (
        _js_round(sum(color[0] for color in edge_palette) / len(edge_palette)),
        _js_round(sum(color[1] for color in edge_palette) / len(edge_palette)),
        _js_round(sum(color[2] for color in edge_palette) / len(edge_palette)),
    )
    background_end = _mix(palette[0], palette[1], 0.5)
    background_colors = [palette[0], background_end, palette[1], *edge_palette]
    initial_opacity = _opacity_for_surface(palette[0], palette[1])
    font_palette = _palette_core(pixels, alphas, background_colors)
    tab_backgrounds: list[Color] = []
    for color in background_colors:
        tab_surface = _mix(color, _TAB_COLOR, 0.86)
        tab_backgrounds.extend((tab_surface, _mix(tab_surface, (39, 52, 64), 0.1)))
    tab_palette = [
        color if all(contrast_ratio(color, item) >= 5 for item in tab_backgrounds) else (0, 0, 0)
        for color in _palette_core(pixels, alphas, tab_backgrounds)
    ]
    opacities = list(dict.fromkeys([initial_opacity, *[(index + 1) * 0.04 for index in range(16)]]))
    opacities.sort(key=lambda value: abs(value - initial_opacity))
    card_opacity = initial_opacity
    card_palette: tuple[Color, Color] | None = None
    best_contrast = 0.0
    card_surfaces: list[Color] = []
    for color in background_colors:
        card_surfaces.extend((color, _mix(color, _BLACK, 0.2)))
    for opacity in opacities:
        backgrounds = [_mix(color, _BLACK, opacity) for color in card_surfaces]
        candidates = _palette_core(pixels, alphas, backgrounds)
        card_text: Color = (0, 0, 0) if luminance(_mix(background_end, _BLACK, opacity)) > 0.179 else (255, 255, 255)
        contrast = min(contrast_ratio(color, item) for color in (*candidates, card_text) for item in backgrounds)
        if contrast > best_contrast:
            card_opacity = opacity
            card_palette = candidates
            best_contrast = contrast
        if contrast >= 5.4:
            break
    theme = theme_from_palette(
        palette,
        edge,
        font_palette,
        card_palette,
        card_opacity,
        edges=edge_palette,
        tab_palette=tab_palette,
    )
    theme["catalog"] = _catalog_core(pixels, alphas)
    return theme


async def music_theme(image: bytes | Path | None) -> MusicTheme:
    """图片二进制不走缓存，路径走 1 小时 / 64 条的缓存。"""
    if image is None:
        return theme_from_palette()
    if isinstance(image, bytes):
        if not image:
            return theme_from_palette()
        return await asyncio.to_thread(_extract_theme, image)
    key = str(image)
    cached = _THEME_CACHE.get(key)
    now = time.monotonic()
    if cached is not None and cached[1] > now:
        return await asyncio.shield(cached[0])
    task = asyncio.ensure_future(asyncio.to_thread(_extract_theme, image))
    _THEME_CACHE.pop(key, None)
    if len(_THEME_CACHE) >= _CACHE_LIMIT:
        _THEME_CACHE.pop(next(iter(_THEME_CACHE)))
    _THEME_CACHE[key] = (task, now + _CACHE_TTL)
    return await asyncio.shield(task)


def player_material_index(color: Color) -> int:
    """色相落在哪个唱片材质区间（JS findIndex 的等价实现，找不到返回 -1）。"""
    channels = _as_color(color)
    if max(channels) - min(channels) < 24:
        return 10
    angle = hue(channels)
    for index, limit in enumerate(_MATERIAL_ANGLES):
        if angle < limit:
            return index
    return -1
