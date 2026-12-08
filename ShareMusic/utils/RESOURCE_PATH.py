"""插件运行时路径常量"""

from pathlib import Path

from gsuid_core.data_store import get_res_path

PLUGIN_NAME = "ShareMusic"

# data/ShareMusic/
MAIN_PATH: Path = get_res_path(PLUGIN_NAME)
CONFIG_PATH: Path = MAIN_PATH / "config"
TEMP_PATH: Path = MAIN_PATH / "temp"
CACHE_PATH: Path = MAIN_PATH / "cache"

# 插件包内静态资源（随插件分发，只读）
PACKAGE_PATH: Path = Path(__file__).resolve().parent.parent
RESOURCE_PATH: Path = PACKAGE_PATH / "resources"
DEFAULT_CONFIG_PATH: Path = RESOURCE_PATH / "default_config"


def ensure_dir() -> None:
    for path in (MAIN_PATH, CONFIG_PATH, TEMP_PATH, CACHE_PATH):
        path.mkdir(parents=True, exist_ok=True)
