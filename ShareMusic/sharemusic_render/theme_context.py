"""页面上下文：随机背景取色、主题变量、品牌信息"""

import random
from typing import Final, TypedDict
from pathlib import Path

from gsuid_core.version import __version__ as CORE_VERSION

from ..version import ShareMusic_version
from ..utils.theme import MusicTheme, music_theme
from ..utils.RESOURCE_PATH import RESOURCE_PATH

BG_DIR: Final[Path] = RESOURCE_PATH / "music" / "bg"
BG_SUFFIX: Final[tuple[str, ...]] = (".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif")

PLUGIN_NAME: Final[str] = "ShareMusic"


class Branding(TypedDict):
    plugin: str
    version: str
    host: str
    hostVersion: str
    isYunzai: bool


class ThemeContext(TypedDict):
    theme: MusicTheme
    branding: Branding
    containerStyle: str
    backgroundFile: str
    pluResPath: str
    logoClass: str


def _bg_index(name: str) -> int:
    stem = Path(name).stem
    if stem.lower().startswith("bg") and stem[2:].isdigit():
        return int(stem[2:])
    return -1


def list_backgrounds() -> list[Path]:
    """按文件名数字序排列的背景图"""
    if not BG_DIR.is_dir():
        return []
    files = [p for p in BG_DIR.iterdir() if p.is_file() and p.suffix.lower() in BG_SUFFIX]
    return sorted(files, key=lambda p: (_bg_index(p.name), p.name))


def pick_background(bj: object = None) -> Path | None:
    """按编号 / 文件名选择背景，否则随机"""
    backgrounds = list_backgrounds()
    if not backgrounds:
        return None
    if isinstance(bj, str) and bj:
        for path in backgrounds:
            if path.name == bj:
                return path
    if isinstance(bj, int) and not isinstance(bj, bool):
        for path in backgrounds:
            if _bg_index(path.name) == bj:
                return path
    if isinstance(bj, str) and bj.isdigit():
        for path in backgrounds:
            if _bg_index(path.name) == int(bj):
                return path
    return random.choice(backgrounds)


def _style(theme: MusicTheme, background_file: str, background_image: str) -> str:
    bridge = f'url("{theme["backgroundBridge"]}")' if theme["backgroundBridge"] else theme["bridge"]
    if not bridge:
        bridge = f"linear-gradient(180deg, {theme['background']}, transparent)"
    flow = f'url("{theme["backgroundFlow"]}")' if theme["backgroundFlow"] else "none"
    if background_image:
        background_image_value = f'url("{background_image}")'
    elif background_file:
        background_image_value = f'url("{RESOURCE_PATH.as_uri()}/music/bg/{background_file}")'
    else:
        background_image_value = "none"
    pairs: list[tuple[str, str]] = [
        ("--page-bg", theme["background"]),
        ("--page-secondary", theme["backgroundSecondary"] or theme["backgroundEnd"]),
        ("--page-end", theme["backgroundEnd"]),
        ("--page-bridge", bridge),
        ("--page-flow", flow),
        ("--background-image", background_image_value),
        ("--surface", theme["surface"]),
        ("--accent", theme["accent"]),
        ("--detail-ink", theme["detail"] or "#e1dab5"),
        ("--text-ink", theme["text"] or "#f6f5f0"),
        ("--muted", theme["muted"]),
        ("--footer-ink", theme["footerText"] or theme["text"] or "#f6f5f0"),
        ("--tab-text-ink", theme["tabText"] or "#18232c"),
        ("--tab-title-ink", theme["tabAccent"] or "#18232c"),
        ("--tab-detail-ink", theme["tabDetail"] or "#26323b"),
        ("--accent-outline", theme["accentOutline"] or "#000000"),
        ("--detail-outline", theme["detailOutline"] or "#000000"),
        ("--card-opacity", str(theme["cardOpacity"] or 0.24)),
        ("--card-text-ink", theme["cardText"] or "#f6f5f0"),
        ("--card-title-ink", theme["cardAccent"] or "#f6f5f0"),
        ("--card-artist-ink", theme["cardDetail"] or "#f6f5f0"),
        ("--card-title-outline", theme["cardAccentOutline"] or "#000000"),
        ("--card-artist-outline", theme["cardDetailOutline"] or "#000000"),
        ("--card-state-ok", theme["cardStateOk"] or "#c4f5dc"),
        ("--card-state-warning", theme["cardStateWarning"] or "#f2d292"),
        ("--card-state-error", theme["cardStateError"] or "#ffb4ac"),
        ("--state-ok", theme["stateOk"] or "#c4f5dc"),
        ("--state-warning", theme["stateWarning"] or "#f2d292"),
        ("--state-error", theme["stateError"] or "#ffb4ac"),
    ]
    return "; ".join(f"{key}: {value}" for key, value in pairs)


async def build_context(
    header_icon: str = "common/plugin.svg",
    bj: object = None,
    background_image: str = "",
    theme_image: bytes | Path | None = None,
    theme: MusicTheme | None = None,
) -> ThemeContext:
    """组织模板公共上下文（背景、主题、页脚）"""
    background = pick_background(bj)
    if theme is None:
        theme = await music_theme(theme_image if theme_image is not None else background)
    background_file = background.name if background is not None else ""
    if not header_icon:
        header_icon = "common/plugin.svg"
    logo_class = "platform-app-icon" if not header_icon.endswith(".svg") else ""
    branding: Branding = {
        "plugin": PLUGIN_NAME,
        "version": ShareMusic_version,
        "host": "GsCore",
        "hostVersion": CORE_VERSION,
        "isYunzai": False,
    }
    return ThemeContext(
        theme=theme,
        branding=branding,
        containerStyle=_style(theme, background_file, background_image),
        backgroundFile=background_file,
        pluResPath=f"{RESOURCE_PATH.as_uri()}/",
        logoClass=logo_class,
    )
