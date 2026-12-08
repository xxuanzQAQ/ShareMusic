# ruff: noqa: E402
"""用户命令：点歌 / 选歌 / 面板 / 设置"""

from gsuid_core.sv import SV

sv_music = SV("点歌", pm=6, priority=5)
sv_music_master = SV("点歌设置", pm=0, priority=5)

from . import (
    music,  # noqa: E402, F401
    panel,  # noqa: E402, F401
)
