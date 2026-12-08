"""命令前缀：# 与无前缀兼容"""

import re
from typing import Final

COMMAND_PREFIX: Final[str] = "#"
PREFIXES: Final[list[str]] = ["#", ""]

_COMMAND_PIECE: Final[re.Pattern[str]] = re.compile(r"^#[^\s#，。；、！？（）]+")


def cmd(body: str) -> str:
    """拼出带前缀的完整命令文本"""
    return f"{COMMAND_PREFIX}{body}"


def is_command(text: str) -> bool:
    """判断一段文案是不是命令，用于高亮"""
    return bool(_COMMAND_PIECE.match(text))
