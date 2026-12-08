"""Jinja2 模板环境"""

from typing import Final
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..utils.RESOURCE_PATH import RESOURCE_PATH

TEMPLATE_DIR: Final[Path] = RESOURCE_PATH / "templates"

ENV: Final[Environment] = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape(enabled_extensions=("html", "xml"), default=True),
    trim_blocks=True,
    lstrip_blocks=True,
)
