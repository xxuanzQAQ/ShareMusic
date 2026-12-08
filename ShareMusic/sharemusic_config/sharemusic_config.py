"""配置实例"""

from gsuid_core.utils.plugins_config.gs_config import StringConfig

from ..utils.RESOURCE_PATH import CONFIG_PATH
from ..sharemusic_config.config_default import CONFIG_DEFAULT

CONFIG_PATH.mkdir(parents=True, exist_ok=True)

SHAREMUSIC_CONFIG = StringConfig(
    "ShareMusic",
    CONFIG_PATH / "config.json",
    CONFIG_DEFAULT,
)


def multi_select() -> bool:
    return bool(SHAREMUSIC_CONFIG.get_config("multi_select").data)


def high_voice() -> bool:
    return bool(SHAREMUSIC_CONFIG.get_config("high_voice").data)


def send_music_card() -> bool:
    return bool(SHAREMUSIC_CONFIG.get_config("send_music_card").data)


def custom_template_id() -> str:
    return str(SHAREMUSIC_CONFIG.get_config("custom_template_id").data)


def custom_title() -> bool:
    return bool(SHAREMUSIC_CONFIG.get_config("custom_title").data)


def search_count() -> int:
    return int(SHAREMUSIC_CONFIG.get_config("search_count").data)


def default_source() -> str:
    return str(SHAREMUSIC_CONFIG.get_config("default_source").data)


def set_switch(key: str, value: bool | str | int) -> None:
    SHAREMUSIC_CONFIG.set_config(key, value)
