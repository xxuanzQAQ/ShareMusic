"""配置驱动的音乐接口适配层（移植自 musicAdapter.js）

负责模板变量解析、请求构建、响应字段映射与可播放校验；报错文案与 JS 逐字一致。
"""

import re
import json
import math
from typing import Final, TypedDict
from urllib.parse import SplitResult, quote, urljoin, urlsplit, urlunsplit
from collections.abc import Mapping, Sequence

from .music_duration import MusicAdapterError, js_trim, js_string, parse_duration

__all__ = [
    "ApiOperation",
    "FieldRule",
    "MusicAdapterError",
    "SongDict",
    "assert_playable",
    "build_request",
    "convert_value",
    "get_operation",
    "normalize_song",
    "parse_response",
    "read_path",
    "render_template",
]


class ApiOperation(TypedDict):
    """get_operation 的返回值：公共配置与 operation 覆盖层深合并后的结果"""

    request: dict[str, object]
    response: dict[str, object]


class SongDict(TypedDict, total=False):
    """歌曲输出契约；fields 可配置，因此运行时还可能出现额外键"""

    id: object
    title: object
    artist: object
    album: object
    cover: object
    url: object
    link: object
    lyrics: object
    duration: int


# response.fields 里单条字段规则的配置形态（运行时逐项校验类型）
FieldRule = TypedDict(
    "FieldRule",
    {
        "path": str | Sequence[str],
        "from": str,
        "trim": bool,
        "replace": Mapping[str, object],
        "baseUrl": str,
        "template": object,
        "default": object,
        "itemPath": str | Sequence[str],
        "join": str,
        "unit": str,
    },
    total=False,
)

_SUCCESS_RULE_ERROR: Final = "response.success 需要 path 和 equals，或 path 和非空 in 数组；equals 与 in 不能同时使用"
_DURATION_UNIT_ERROR: Final = "时长 unit 只支持 s（秒）或 ms（毫秒）"
_PATH_ERROR: Final = "字段路径必须是字符串或路径数组"
_URL_ERROR: Final = "fields.{field}.baseUrl 或字段值不是有效的 HTTP/HTTPS 地址"
_EXACT_TEMPLATE = re.compile(r"^\$\{([^{}]+)\}\Z")
_INLINE_TEMPLATE = re.compile(r"\$\{([^{}]+)\}")
_CONVERSION = re.compile(r"^(.+)\|\s*([a-zA-Z]+)\s*\Z")
_PROP_NAME = re.compile(
    r"""[^.[\]]+|\[(?:(-?\d+(?:\.\d+)?)|(["'])((?:(?!\2)[^\\]|\\.)*?)\2)\]|(?=(?:\.|\[\])(?:\.|\[\]|$))"""
)
_ESCAPE_CHAR = re.compile(r"\\(\\)?")
_ARRAY_INDEX = re.compile(r"^(?:0|[1-9]\d*)\Z")
_CONVERSION_TYPES: Final = ("string", "number", "boolean", "json")
_TRUTHY_VALUES: Final = (True, 1, "true", "1")
_FALSY_VALUES: Final = (False, 0, "false", "0")
_STRING_FIELDS: Final = ("id", "title", "artist", "album", "cover", "url", "link")


def read_path(data: object, path: str | Sequence[str] = "$") -> object | None:
    """按 $ / $.a.b / $[0] / a[0].b 取值；数组路径按顺序取第一个非空值"""
    return _read_path(data, path)


def render_template(
    value: object,
    context: Mapping[str, object],
    *,
    encode: bool = False,
    optional: bool = False,
) -> object:
    """渲染 ${var} / ${var|number}；整串变量返回原类型，混排返回字符串"""
    if isinstance(value, list):
        return [render_template(item, context, encode=encode, optional=optional) for item in value]
    if isinstance(value, Mapping):
        return {key: render_template(item, context, encode=encode, optional=optional) for key, item in value.items()}
    if not isinstance(value, str):
        return value
    missing = False

    def resolve(raw: str) -> object:
        nonlocal missing
        conversion = _CONVERSION.match(raw)
        path = conversion.group(1).strip() if conversion is not None else raw.strip()
        result = _read_path(context, path)
        if result is None:
            if not optional:
                raise MusicAdapterError(f"缺少模板变量：{raw}")
            missing = True
            return None
        return convert_value(result, conversion.group(2)) if conversion is not None else result

    exact = _EXACT_TEMPLATE.match(value)
    if exact is not None:
        return resolve(exact.group(1))

    def replace(match: re.Match[str]) -> str:
        replacement = resolve(match.group(1))
        text = "" if replacement is None else js_string(replacement)
        return _encode_component(text) if encode else text

    rendered = _INLINE_TEMPLATE.sub(replace, value)
    return None if missing else rendered


def convert_value(value: object, type_name: str) -> object:
    """执行 ${var|string|number|boolean|json} 的类型转换"""
    if type_name == "json":
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if type_name == "string" and not isinstance(value, (Mapping, list)):
        return js_string(value)
    if type_name == "number":
        number = _to_number(value)
        if number is not None:
            return number
    if type_name == "boolean":
        if any(_strict_equals(value, candidate) for candidate in _TRUTHY_VALUES):
            return True
        if any(_strict_equals(value, candidate) for candidate in _FALSY_VALUES):
            return False
    if type_name not in _CONVERSION_TYPES:
        raise MusicAdapterError(f"不支持模板转换：{type_name}")
    raise MusicAdapterError(f"模板变量无法转换为 {type_name}，请检查原始值的类型")


def get_operation(api: Mapping[str, object], operation: str) -> ApiOperation:
    """公共 request/response 与 operation 覆盖层深合并，键为 None 表示删除"""
    raw_override = api.get(operation)
    override: Mapping[str, object]
    if raw_override is None:
        override = {}
    elif isinstance(raw_override, Mapping):
        override = raw_override
    else:
        raise MusicAdapterError(f"{operation} 必须是配置对象")
    base_request = _object_or_empty(api.get("request"))
    override_request = _object_or_empty(override.get("request"))
    request: dict[str, object] = dict(base_request)
    request.update(override_request)

    for key in ("headers", "query", "json", "form", "multipart"):
        common = base_request.get(key)
        specific = override_request.get(key)
        if isinstance(common, Mapping) and isinstance(specific, Mapping):
            merged: dict[str, object] = {}
            for name, value in common.items():
                merged[js_string(name).lower() if key == "headers" else js_string(name)] = value
            for name, value in specific.items():
                merged[js_string(name).lower() if key == "headers" else js_string(name)] = value
            request[key] = merged
        if key in request and request[key] is None:
            del request[key]
    if "body" in request and request["body"] is None:
        del request["body"]

    base_response = _object_or_empty(api.get("response"))
    override_response = _object_or_empty(override.get("response"))
    response: dict[str, object] = dict(base_response)
    response.update(override_response)
    fields: dict[str, object] = {}
    for source in (base_response.get("fields"), override_response.get("fields")):
        if isinstance(source, Mapping):
            fields.update(source)
    response["fields"] = fields
    return {"request": request, "response": response}


def build_request(request: Mapping[str, object], context: Mapping[str, object]) -> dict[str, object]:
    """渲染请求模板；url 里的变量做 URL 编码，其余变量保持原样"""
    url = request.get("url")
    if not isinstance(url, str) or not url:
        raise MusicAdapterError("请配置 request.url")
    rendered: dict[str, object] = {}
    for key, value in request.items():
        if key == "url":
            continue
        rendered[key] = render_template(value, context)
    rendered["url"] = render_template(url, context, encode=True)
    return rendered


def assert_playable(song: Mapping[str, object]) -> dict[str, object]:
    """校验歌名与播放地址可用性"""
    if not _js_truthy(song.get("title")):
        raise MusicAdapterError("缺少歌名，请检查 response.fields.title")
    url = song.get("url")
    if not _js_truthy(url):
        raise MusicAdapterError("接口没有返回播放地址，请检查 response.fields.url")
    parts = _try_split(js_string(url))
    if parts is None:
        raise MusicAdapterError("播放地址不是有效的 HTTP/HTTPS 链接")
    if parts.scheme.lower() not in ("http", "https"):
        raise MusicAdapterError("播放地址仅支持 HTTP/HTTPS")
    return dict(song)


def normalize_song(
    item: object,
    root: object,
    fields: Mapping[str, object],
    context: Mapping[str, object],
    previous: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """按 fields 规则把一条响应数据归一化成歌曲字典"""
    song: dict[str, object] = dict(previous) if previous is not None else {}
    field_context: dict[str, object] = dict(context)
    field_context["item"] = item
    field_context["root"] = root
    field_context["song"] = song

    for field, mapping in fields.items():
        value = _read_field(item, root, mapping, field, field_context)
        if _has_value(value):
            song[field] = value

    for field, mapping in fields.items():
        if not isinstance(mapping, Mapping) or _has_value(song.get(field)):
            continue
        if "template" in mapping:
            value = render_template(mapping.get("template"), field_context, encode=field == "link", optional=True)
        else:
            value = None
        value = _transform_field(value, mapping, field, field_context)
        if not _has_value(value):
            value = _transform_field(
                mapping.get("default") if "default" in mapping else None, mapping, field, field_context
            )
        if _has_value(value):
            song[field] = value

    for field in _STRING_FIELDS:
        value = song.get(field)
        if not _has_value(value):
            continue
        if isinstance(value, (Mapping, list)):
            raise MusicAdapterError(f"fields.{field} 必须指向文字或数字，而不是对象")
        if field != "id":
            song[field] = js_string(value)
    return song


def parse_response(
    data: object,
    response: Mapping[str, object],
    operation: str,
    context: Mapping[str, object] | None = None,
    previous: Mapping[str, object] | None = None,
) -> object:
    """解析接口响应：search 返回 list[dict]，select/lyrics 返回 dict/str"""
    base_context: Mapping[str, object] = context if context is not None else {}
    _check_success(data, response)
    path = response.get("path")
    result = _read_path(data, "$" if path is None else path)
    if result is None:
        raise MusicAdapterError("未找到返回数据，请检查 response.path")
    fields = _object_or_empty(response.get("fields"))

    if operation == "lyrics":
        if "lyrics" not in fields:
            return result
        lyrics_previous: dict[str, object] = {}
        context_song = base_context.get("song")
        if isinstance(context_song, Mapping):
            lyrics_previous.update(context_song)
        if previous is not None:
            lyrics_previous.update(previous)
        lyrics_previous["lyrics"] = None
        song = normalize_song(result, data, {"lyrics": fields["lyrics"]}, base_context, lyrics_previous)
        return song.get("lyrics")

    if operation == "search":
        items: object = [result] if response.get("single") is True else result
        if not isinstance(items, list):
            raise MusicAdapterError("搜索结果不是数组，请检查 search.response.path；单首结果请设置 single: true")
        songs: list[dict[str, object]] = []
        for index, item in enumerate(items):
            item_context = dict(base_context)
            item_context["number"] = index + 1
            item_context["index"] = index
            song = normalize_song(item, data, fields, item_context)
            if not _js_truthy(song.get("title")):
                raise MusicAdapterError(f"第 {index + 1} 首歌曲缺少歌名，请检查 response.fields.title")
            songs.append(song)
        return songs

    select_previous: dict[str, object] = dict(previous) if previous is not None else {}
    select_previous["url"] = None
    return assert_playable(normalize_song(result, data, fields, base_context, select_previous))


def _read_path(data: object, path: object) -> object | None:
    if isinstance(path, str):
        return _read_string_path(data, path)
    if isinstance(path, Sequence) and not isinstance(path, (str, bytes)):
        for candidate in path:
            value = _read_path(data, candidate)
            if _has_value(value):
                return value
        return None
    raise MusicAdapterError(_PATH_ERROR)


def _read_string_path(data: object, path: str) -> object | None:
    if path in ("$", ""):
        return data
    cleaned = re.sub(r"^\$\.", "", path, count=1)
    cleaned = re.sub(r"^\$(?=\[)", "", cleaned, count=1)
    value: object = data
    for key in _to_path(cleaned):
        value = _own_property(value, key)
        if value is None:
            return None
    return value


def _to_path(text: str) -> list[str]:
    """等价 lodash.toPath 的字符串分支（含 a[0].b、引号键、转义）"""
    parts: list[str] = []
    if text.startswith("."):
        parts.append("")
    for match in _PROP_NAME.finditer(text):
        number, quote_char, sub_string = match.group(1), match.group(2), match.group(3)
        if quote_char is not None and sub_string is not None:
            parts.append(_ESCAPE_CHAR.sub(r"\1", sub_string))
        else:
            parts.append(number or match.group(0))
    return parts


def _own_property(value: object, key: str) -> object | None:
    if isinstance(value, Mapping):
        return value.get(key) if key in value else None
    if isinstance(value, (list, tuple)):
        if key == "length":
            return len(value)
        index = _array_index(key)
        return value[index] if index is not None and index < len(value) else None
    if isinstance(value, str):
        if key == "length":
            return len(value)
        index = _array_index(key)
        return value[index] if index is not None and index < len(value) else None
    return None


def _array_index(key: str) -> int | None:
    return int(key) if _ARRAY_INDEX.match(key) is not None else None


def _transform_field(value: object, rule: Mapping[str, object], field: str, context: Mapping[str, object]) -> object:
    if isinstance(value, list) and (field == "artist" or "itemPath" in rule or "join" in rule):
        entries: list[object] = []
        for entry in value:
            entry_value = _read_path(entry, rule.get("itemPath")) if "itemPath" in rule else entry
            if _has_value(entry_value):
                entries.append(entry_value)
        for entry in entries:
            if isinstance(entry, (Mapping, list)):
                raise MusicAdapterError(f"fields.{field} 是对象数组，请配置 itemPath")
        separator = rule.get("join")
        value = _js_join(entries, "/" if separator is None else separator)

    if isinstance(value, str) and rule.get("trim") is True:
        value = js_trim(value)

    if _has_value(value) and _js_truthy(rule.get("replace")):
        replace = rule.get("replace")
        from_text = replace.get("from") if isinstance(replace, Mapping) else None
        if not isinstance(from_text, str) or not from_text:
            raise MusicAdapterError(f"fields.{field}.replace.from 必须是非空字符串")
        to_text = replace.get("to") if isinstance(replace, Mapping) else None
        value = js_string(value).replace(from_text, "" if to_text is None else js_string(to_text))

    if _has_value(value) and "baseUrl" in rule:
        base_value = render_template(rule.get("baseUrl"), context)
        value = _resolve_url(value, js_string(base_value), field)

    if field == "duration":
        if "unit" in rule:
            unit = rule.get("unit")
            if not isinstance(unit, str):
                raise MusicAdapterError(_DURATION_UNIT_ERROR)
            return parse_duration(value, unit)
        return parse_duration(value)
    return value


def _read_field(item: object, root: object, mapping: object, field: str, context: Mapping[str, object]) -> object:
    if mapping is None:
        return None
    rule: Mapping[str, object] = mapping if isinstance(mapping, Mapping) else {"path": mapping}
    if "from" in rule and rule.get("from") not in ("item", "root"):
        raise MusicAdapterError(f"fields.{field}.from 只支持 item 或 root")
    source = root if rule.get("from") == "root" else item
    value = _read_path(source, rule.get("path")) if "path" in rule else None
    return _transform_field(value, rule, field, context)


def _check_success(data: object, response: Mapping[str, object]) -> None:
    success = response.get("success")
    if success is None or success is False:
        return
    if not isinstance(success, Mapping):
        raise MusicAdapterError(_SUCCESS_RULE_ERROR)
    has_equals = "equals" in success
    has_in = "in" in success
    if "path" not in success or has_equals == has_in:
        raise MusicAdapterError(_SUCCESS_RULE_ERROR)
    in_values = success.get("in")
    if has_in and (not isinstance(in_values, list) or not in_values):
        raise MusicAdapterError(_SUCCESS_RULE_ERROR)
    status = _read_path(data, success.get("path"))
    if has_equals:
        matched = _strict_equals(status, success.get("equals"))
    else:
        matched = _includes(in_values, status)
    if matched:
        return
    message = _read_path(data, response.get("message")) if "message" in response else None
    text = message[:200] if isinstance(message, str) else "成功条件未满足，请检查 response.success"
    raise MusicAdapterError(f"接口返回失败：{text}")


def _resolve_url(value: object, base_text: str, field: str) -> str:
    base = _try_split(base_text)
    error = MusicAdapterError(_URL_ERROR.format(field=field))
    if base is None or base.scheme.lower() not in ("http", "https"):
        raise error
    joined = urljoin(js_trim(base_text), js_trim(js_string(value)))
    resolved = _try_split(joined)
    if resolved is None or resolved.scheme.lower() not in ("http", "https"):
        raise error
    return _href(resolved)


def _href(parts: SplitResult) -> str:
    scheme = parts.scheme.lower()
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    port = parts.port
    default_port = 80 if scheme == "http" else 443
    netloc = host if port is None or port == default_port else f"{host}:{port}"
    if parts.username is not None:
        userinfo = parts.username
        if parts.password is not None:
            userinfo = f"{userinfo}:{parts.password}"
        netloc = f"{userinfo}@{netloc}"
    path = quote(parts.path, safe="/:@!$&'()*+,;=-._~%[]")
    query = quote(parts.query, safe="!$&()*+,;=:@/?[]-._~%")
    fragment = quote(parts.fragment, safe="!$&'()*+,;=:@/?[]-._~%")
    return urlunsplit((scheme, netloc, path or "/", query, fragment))


def _try_split(text: str) -> SplitResult | None:
    try:
        parts = urlsplit(text.strip())
        _ = parts.port
    except ValueError:
        return None
    if not parts.scheme or not parts.hostname:
        return None
    return parts


def _encode_component(text: str) -> str:
    """等价 encodeURIComponent"""
    return quote(text, safe="-_.!~*'()")


def _to_number(value: object) -> int | float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or "_" in text:
        return None
    try:
        lowered = text[:2].lower()
        if lowered == "0x":
            number: float | int = int(text, 16)
        elif lowered == "0b":
            number = int(text, 2)
        elif lowered == "0o":
            number = int(text, 8)
        else:
            number = float(text)
    except ValueError:
        return None
    if isinstance(number, float):
        if not math.isfinite(number):
            return None
        if number.is_integer() and abs(number) <= 2**53:
            return int(number)
    return number


def _includes(values: object, status: object) -> bool:
    if not isinstance(values, list):
        return False
    for entry in values:
        if _strict_equals(entry, status):
            return True
        if isinstance(entry, float) and isinstance(status, float) and math.isnan(entry) and math.isnan(status):
            return True
    return False


def _strict_equals(left: object, right: object) -> bool:
    """等价 JS ===：布尔不与数字混同，对象/数组按引用比较"""
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if isinstance(left, str) or isinstance(right, str):
        return isinstance(left, str) and isinstance(right, str) and left == right
    return left is right


def _js_truthy(value: object) -> bool:
    if value is None or value is False:
        return False
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if isinstance(value, float) and math.isnan(value):
            return False
        return value != 0
    if isinstance(value, str):
        return value != ""
    return True


def _has_value(value: object) -> bool:
    return value is not None and value != ""


def _js_join(entries: list[object], separator: object) -> str:
    sep = "" if separator is None else js_string(separator)
    return sep.join(js_string(entry) for entry in entries)


def _object_or_empty(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}
