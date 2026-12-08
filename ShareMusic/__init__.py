# ruff: noqa: E402
"""ShareMusic 点歌插件：多平台搜歌、选歌列表、唱片歌词图、语音发送与 AI 工具"""

from gsuid_core.sv import Plugins
from gsuid_core.server import on_core_shutdown, on_core_start_before

from .sharemusic_config.prefix import PREFIXES

Plugins(
    name="ShareMusic",
    prefix=PREFIXES,
    allow_empty_prefix=True,
    alias=["点歌", "音乐"],
)

from .utils import music_store
from .utils.RESOURCE_PATH import ensure_dir
from .sharemusic_render.screenshot import shutdown_browser


@on_core_start_before
async def _prepare_share_music() -> None:
    """启动前准备好数据目录与默认接口配置"""
    ensure_dir()
    music_store.load_yaml("api.yaml")
    music_store.load_yaml("aliases.yaml")


@on_core_shutdown
async def _release_share_music() -> None:
    await shutdown_browser()


from . import (
    sharemusic_ai,  # noqa: E402, F401
    sharemusic_cmd,  # noqa: E402, F401
)
