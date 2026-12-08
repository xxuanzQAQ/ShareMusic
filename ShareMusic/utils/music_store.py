"""点歌接口配置存储（api.yaml / aliases.yaml / musicSign.yaml）"""

import shutil
from typing import TypedDict
from pathlib import Path

import yaml

from gsuid_core.logger import logger

from ..utils.RESOURCE_PATH import CONFIG_PATH, DEFAULT_CONFIG_PATH

YAML_FILES: tuple[str, ...] = ("api.yaml", "aliases.yaml", "musicSign.yaml")

_cache: dict[str, tuple[float, dict[str, object]]] = {}


class MusicConfigError(Exception):
    """配置缺失或格式错误"""


def _ensure_files() -> None:
    CONFIG_PATH.mkdir(parents=True, exist_ok=True)
    for name in YAML_FILES:
        target = CONFIG_PATH / name
        if target.exists():
            continue
        source = DEFAULT_CONFIG_PATH / name
        if source.exists():
            shutil.copyfile(source, target)
            logger.info(f"[ShareMusic] 已生成默认配置 {target}")


def _as_dict(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def load_yaml(name: str) -> dict[str, object]:
    """按修改时间缓存读取 yaml"""
    _ensure_files()
    path = CONFIG_PATH / name
    if not path.exists():
        raise MusicConfigError(f"缺少配置文件 {name}，请检查 {CONFIG_PATH}")
    mtime = path.stat().st_mtime
    cached = _cache.get(name)
    if cached is not None and cached[0] == mtime:
        return cached[1]
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    data = _as_dict(loaded)
    _cache[name] = (mtime, data)
    return data


def invalidate() -> None:
    _cache.clear()


def _str_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def apis() -> dict[str, list[dict[str, object]]]:
    """平台 → 接口列表"""
    raw = load_yaml("api.yaml")
    result: dict[str, list[dict[str, object]]] = {}
    for platform, items in _as_dict(raw.get("apis")).items():
        if not isinstance(platform, str) or not isinstance(items, list):
            continue
        parsed = [item for item in items if isinstance(item, dict)]
        if parsed:
            result[platform] = parsed
    return result


def default_apis() -> dict[str, str]:
    raw = load_yaml("api.yaml")
    result: dict[str, str] = {}
    for platform, api_id in _as_dict(raw.get("default_api")).items():
        if isinstance(platform, str) and isinstance(api_id, str):
            result[platform] = api_id
    return result


def aliases() -> dict[str, list[str]]:
    raw = load_yaml("aliases.yaml")
    result: dict[str, list[str]] = {}
    for platform, words in _as_dict(raw.get("aliases")).items():
        if isinstance(platform, str):
            result[platform] = _str_list(words)
    return result


def music_sign() -> dict[str, object]:
    return load_yaml("musicSign.yaml")


def service_map() -> dict[str, str]:
    """别名 → 平台 key"""
    mapping: dict[str, str] = {}
    for platform, words in aliases().items():
        for word in words:
            mapping[word] = platform
    return mapping


def resolve_platform(word: str) -> str:
    """把平台别名（或本身）解析成平台 key，未知则原样返回"""
    if not word:
        return ""
    mapping = service_map()
    if word in mapping:
        return mapping[word]
    if word in apis():
        return word
    lowered = word.lower()
    for alias, platform in mapping.items():
        if alias.lower() == lowered:
            return platform
    for platform in apis():
        if platform.lower() == lowered:
            return platform
    return word


def platform_display_alias(platform: str) -> str:
    """展示用别名（优先用中文名里最短的）"""
    words = aliases().get(platform)
    if not words:
        return platform
    return words[0]


class ApiEntry(TypedDict):
    platform: str
    id: str
    name: str
    api: dict[str, object]


def entries() -> list[ApiEntry]:
    """所有平台下的每个接口，扁平展开"""
    result: list[ApiEntry] = []
    for platform, providers in apis().items():
        for index, api in enumerate(providers):
            api_id = api.get("id")
            api_name = api.get("name")
            result.append(
                ApiEntry(
                    platform=platform,
                    id=api_id if isinstance(api_id, str) and api_id else f"{platform}-{index + 1}",
                    name=api_name
                    if isinstance(api_name, str) and api_name
                    else (api_id if isinstance(api_id, str) else platform),
                    api=api,
                )
            )
    return result


def get_api(platform: str) -> dict[str, object]:
    """取平台当前默认接口"""
    providers = apis().get(platform)
    if not providers:
        raise MusicConfigError(f"{platform} 没有配置可用接口，请在 {CONFIG_PATH / 'api.yaml'} 中补充")
    default_id = default_apis().get(platform)
    if default_id is None:
        return providers[0]
    for provider in providers:
        if provider.get("id") == default_id:
            return provider
    raise MusicConfigError(f"{platform} 的 default_api 未匹配到接口 id：{default_id}")


def set_default_api(platform: str, api_id: str) -> None:
    """写回 default_api（保留 api.yaml 其余内容）"""
    raw = load_yaml("api.yaml")
    defaults = dict(_as_dict(raw.get("default_api")))
    defaults[platform] = api_id
    raw["default_api"] = defaults
    path = CONFIG_PATH / "api.yaml"
    path.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")
    invalidate()


def config_dir() -> Path:
    return CONFIG_PATH
