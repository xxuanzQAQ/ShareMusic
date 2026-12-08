"""HTTP 请求执行器（移植自 getData.js）

校验顺序、互斥规则与报错文案与 JS 完全一致；与 JS 的差异只有两处：
1. 超时按 httpx 的连接/读取阶段计算，JS 的 AbortSignal 覆盖整个请求；
2. request.json 无法序列化时抛中文 MusicRequestError（JS 抛英文 TypeError）。
"""

import re
import json
import math
from typing import Final
from urllib.parse import SplitResult, quote, urlsplit, parse_qsl, urlunsplit
from collections.abc import Mapping, Sequence

import httpx

from .music_duration import js_trim, js_string

__all__ = ["MusicRequestError", "request_data"]

_ALLOWED_METHODS: Final = ("GET", "POST", "PUT", "PATCH", "DELETE")
_DEFAULT_TIMEOUT_MS: Final = 15000
_MAX_TIMEOUT_MS: Final = 600000
_HEADER_NAME = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+\Z")
_PARAMS_ERROR: Final = "query/form/multipart 必须是参数对象"
_TIMEOUT_ERROR: Final = "request.timeout 必须是 1～600000 毫秒的整数"
_HEADER_ERROR: Final = "请求头无效，请检查 request.headers 的名称和值"
_JSON_ERROR: Final = "接口未返回有效 JSON；纯文本接口请配置 response.format: text"
_NETWORK_ERROR: Final = "接口网络请求失败，请检查网络或接口地址"


class MusicRequestError(Exception):
    """请求配置或网络层错误，message 直接展示给用户"""


async def request_data(request: Mapping[str, object], fmt: str = "json") -> object:
    """执行一次接口请求；fmt 为 json 返回解析后的对象，text 返回 trim 后的文本"""
    parts = _split_request_url(request.get("url"))
    if fmt not in ("json", "text"):
        raise MusicRequestError("response.format 只支持 json 或 text")

    has_json = "json" in request
    has_form = "form" in request
    has_multipart = "multipart" in request
    has_raw = "body" in request
    bodies = [has_json, has_form, has_multipart, has_raw].count(True)
    if bodies > 1:
        raise MusicRequestError("json 和 form 不能同时配置；multipart、body 也必须与其他请求体四选一")
    if has_raw and not isinstance(request.get("body"), str):
        raise MusicRequestError("request.body 必须是字符串；对象或数组请使用 json")

    method = _method_of(request.get("method"), bodies > 0)
    if method not in _ALLOWED_METHODS:
        raise MusicRequestError(f"不支持请求方法：{method}")
    if method == "GET" and bodies:
        raise MusicRequestError("GET 请求请使用 query，不要配置 json/form/multipart/body")

    timeout_ms = _timeout_of(request.get("timeout"))
    headers = _headers_of(request.get("headers"))

    query = _apply_params(parse_qsl(parts.query, keep_blank_values=True), request.get("query"))
    url = urlunsplit((parts.scheme.lower(), parts.netloc, parts.path, _form_serialize(query), parts.fragment))

    files: list[tuple[str, tuple[None, str]]] | None = None
    body: bytes | None = None
    if has_json:
        body = _json_body(request.get("json")).encode()
        if "content-type" not in headers:
            headers["content-type"] = "application/json"
    elif has_form:
        body = _form_serialize(_apply_params([], request.get("form"))).encode()
        if "content-type" not in headers:
            headers["content-type"] = "application/x-www-form-urlencoded"
    elif has_multipart:
        files = _multipart_files(_apply_params([], request.get("multipart")))
        headers.pop("content-type", None)
    elif has_raw:
        raw_body = request.get("body")
        if isinstance(raw_body, str):
            body = raw_body.encode()

    try:
        # trust_env=False：JS 的 fetch 不读 HTTP(S)_PROXY，保持一致
        async with httpx.AsyncClient(follow_redirects=True, timeout=timeout_ms / 1000, trust_env=False) as client:
            if files is None:
                response = await client.request(method, url, headers=headers, content=body)
            else:
                response = await client.request(method, url, headers=headers, files=files)
    except httpx.TimeoutException as error:
        raise MusicRequestError(f"接口请求超时（{timeout_ms} 毫秒）") from error
    except httpx.RequestError as error:
        raise MusicRequestError(_NETWORK_ERROR) from error

    if not 200 <= response.status_code < 300:
        raise MusicRequestError(f"HTTP 请求失败，状态码：{response.status_code}")
    if fmt == "text":
        return js_trim(response.content.decode("utf-8", errors="replace"))
    try:
        return json.loads(response.content.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as error:
        raise MusicRequestError(_JSON_ERROR) from error


def _split_request_url(raw: object) -> SplitResult:
    if not isinstance(raw, str) or not raw:
        raise MusicRequestError("request.url 不是有效的网址")
    parts = _try_split(raw)
    if parts is None:
        raise MusicRequestError("request.url 不是有效的网址")
    if parts.scheme.lower() not in ("http", "https"):
        raise MusicRequestError("request.url 仅支持 HTTP/HTTPS")
    if parts.username is not None or parts.password is not None:
        raise MusicRequestError("请把鉴权信息配置在 headers 中，不要写入 URL 用户名和密码")
    return parts


def _try_split(text: str) -> SplitResult | None:
    try:
        parts = urlsplit(text.strip())
        _ = parts.port
    except ValueError:
        return None
    if not parts.scheme or not parts.hostname:
        return None
    return parts


def _method_of(raw: object, has_body: bool) -> str:
    if raw is None:
        return "POST" if has_body else "GET"
    return js_string(raw).upper()


def _timeout_of(raw: object) -> int:
    if raw is None:
        return _DEFAULT_TIMEOUT_MS
    if isinstance(raw, bool):
        raise MusicRequestError(_TIMEOUT_ERROR)
    if isinstance(raw, float) and raw.is_integer():
        raw = int(raw)
    if not isinstance(raw, int) or raw <= 0 or raw > _MAX_TIMEOUT_MS:
        raise MusicRequestError(_TIMEOUT_ERROR)
    return raw


def _headers_of(raw: object) -> dict[str, str]:
    headers: dict[str, str] = {}
    if raw is None:
        return headers
    if not isinstance(raw, Mapping):
        raise MusicRequestError(_HEADER_ERROR)
    for key, value in raw.items():
        if value is None:
            continue
        name = js_string(key)
        text = js_string(value)
        # httpx 的头值按 ASCII 发送，非 ASCII 直接当作配置错误
        if not _HEADER_NAME.match(name) or "\r" in text or "\n" in text or "\0" in text or not text.isascii():
            raise MusicRequestError(_HEADER_ERROR)
        headers[name.lower()] = text
    return headers


def _apply_params(pairs: list[tuple[str, str]], params: object) -> list[tuple[str, str]]:
    """等价 URLSearchParams/FormData 的 delete + append 语义"""
    if params is None:
        return pairs
    if not isinstance(params, Mapping):
        raise MusicRequestError(_PARAMS_ERROR)
    result = list(pairs)
    for key, value in params.items():
        name = js_string(key)
        result = [item for item in result if item[0] != name]
        if value is None:
            continue
        values: Sequence[object] = value if isinstance(value, list) else (value,)
        for item in values:
            if not isinstance(item, (str, int, float, bool)):
                raise MusicRequestError(f"参数 {name} 不能是对象，嵌套数据请使用 json")
            result.append((name, js_string(item)))
    return result


def _form_serialize(pairs: Sequence[tuple[str, str]]) -> str:
    return "&".join(f"{_form_encode(key)}={_form_encode(value)}" for key, value in pairs)


def _form_encode(text: str) -> str:
    """等价 application/x-www-form-urlencoded 序列化（空格 +，~ 被编码）"""
    return quote(text, safe="*-._").replace("~", "%7E").replace("%20", "+")


def _multipart_files(pairs: Sequence[tuple[str, str]]) -> list[tuple[str, tuple[None, str]]]:
    """用 httpx 的 files 语义发 multipart/form-data，文本字段不带 filename"""
    return [(key, (None, value)) for key, value in pairs]


def _json_body(value: object) -> str:
    try:
        return json.dumps(_json_plain(value), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as error:
        raise MusicRequestError("request.json 无法序列化为 JSON，请检查是否包含循环引用或不支持的类型") from error


def _json_plain(value: object) -> object:
    """JSON.stringify 语义：NaN/Infinity 变 null，未知对象直接报错"""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {js_string(key): _json_plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_plain(item) for item in value]
    raise TypeError(f"不可序列化的类型：{type(value).__name__}")
