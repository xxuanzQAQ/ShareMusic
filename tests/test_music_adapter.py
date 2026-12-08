"""ShareMusic 适配层移植自检。

golden/adapter_cases.json 由 _golden/adapter_golden.mjs 直接跑 JS 源实现生成，
本文件离线逐字段对比，外加 http_client 的本地服务器行为测试。
"""

import json
import time
import socket
import threading
from typing import ClassVar
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit
from collections.abc import Callable, Iterator

import pytest
from ShareMusic.utils import http_client, music_adapter, music_duration

GOLDEN_PATH = Path(__file__).resolve().parent / "golden" / "adapter_cases.json"
GOLDEN: dict[str, object] = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


def _rows(name: str) -> list[dict[str, object]]:
    raw = GOLDEN[name]
    assert isinstance(raw, list), f"golden.{name} 不是数组"
    rows: list[dict[str, object]] = []
    for item in raw:
        assert isinstance(item, dict), f"golden.{name} 含非对象项"
        rows.append(item)
    return rows


def _mapping(case: dict[str, object], key: str) -> dict[str, object]:
    value = case.get(key)
    assert isinstance(value, dict), f"{case.get('id')} 的 {key} 不是对象"
    result: dict[str, object] = {}
    for name, item in value.items():
        result[str(name)] = item
    return result


def _text(case: dict[str, object], key: str) -> str:
    value = case.get(key)
    assert isinstance(value, str), f"{case.get('id')} 的 {key} 不是字符串"
    return value


def _json_ready(value: object) -> object:
    return json.loads(json.dumps(value, ensure_ascii=False))


def _diff(expected: object, actual: object, where: str = "$") -> str | None:
    if isinstance(expected, dict) and isinstance(actual, dict):
        missing = [key for key in expected if key not in actual]
        extra = [key for key in actual if key not in expected]
        if missing or extra:
            return f"{where} 键不一致：缺少 {missing}，多余 {extra}"
        for key, value in expected.items():
            found = _diff(value, actual[key], f"{where}.{key}")
            if found is not None:
                return found
        return None
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return f"{where} 长度不一致：{len(expected)} != {len(actual)}"
        for index, value in enumerate(expected):
            found = _diff(value, actual[index], f"{where}[{index}]")
            if found is not None:
                return found
        return None
    if isinstance(expected, bool) != isinstance(actual, bool):
        return f"{where} 布尔类型不一致：{expected!r} != {actual!r}"
    if expected != actual:
        return f"{where} 值不一致：{expected!r} != {actual!r}"
    return None


def _assert_equal(case_id: str, expected: object, actual: object) -> None:
    difference = _diff(_json_ready(expected), _json_ready(actual))
    if difference is not None:
        pytest.fail(f"{case_id} {difference}")


def _assert_error(case: dict[str, object], call: Callable[[], object], error_type: type[Exception]) -> None:
    expected = _text(case, "error")
    with pytest.raises(error_type) as info:
        call()
    assert str(info.value) == expected


# ---------------------------------------------------------------- golden 对比


def test_golden_get_operation() -> None:
    for case in _rows("operations"):
        built = music_adapter.get_operation(_mapping(case, "api"), _text(case, "operation"))
        _assert_equal(_text(case, "id"), case["result"], built)


def test_golden_build_request() -> None:
    for case in _rows("builds"):
        request = _mapping(case, "request")
        context = _mapping(case, "context")
        if "error" in case:
            _assert_error(
                case,
                lambda: music_adapter.build_request(request, context),
                music_adapter.MusicAdapterError,
            )
        else:
            _assert_equal(_text(case, "id"), case["result"], music_adapter.build_request(request, context))


def test_golden_parse_response() -> None:
    for case in _rows("responses"):
        response = _mapping(case, "response")
        context = _mapping(case, "context") if "context" in case else {}
        previous = _mapping(case, "previous") if "previous" in case else None
        operation = _text(case, "operation")

        def call(
            data: object = case["data"],
            response: dict[str, object] = response,
            operation: str = operation,
            context: dict[str, object] = context,
            previous: dict[str, object] | None = previous,
        ) -> object:
            return music_adapter.parse_response(data, response, operation, context, previous)

        if "error" in case:
            _assert_error(case, call, music_adapter.MusicAdapterError)
        else:
            _assert_equal(_text(case, "id"), case["result"], call())


def test_golden_read_path() -> None:
    for case in _rows("paths"):
        if "error" in case:
            _assert_error(
                case,
                lambda: music_adapter.read_path(case["data"], case["path"]),
                music_adapter.MusicAdapterError,
            )
        else:
            _assert_equal(_text(case, "id"), case["result"], music_adapter.read_path(case["data"], case["path"]))


def test_golden_assert_playable() -> None:
    for case in _rows("playable"):
        song = _mapping(case, "song")
        if "error" in case:
            _assert_error(case, lambda: music_adapter.assert_playable(song), music_adapter.MusicAdapterError)
        else:
            _assert_equal(_text(case, "id"), song, music_adapter.assert_playable(song))


def test_golden_render_template() -> None:
    for case in _rows("templates"):
        value = case["value"]
        context = _mapping(case, "context")
        encode = case.get("encode") is True
        optional = case.get("optional") is True

        def call(
            value: object = value,
            context: dict[str, object] = context,
            encode: bool = encode,
            optional: bool = optional,
        ) -> object:
            return music_adapter.render_template(value, context, encode=encode, optional=optional)

        if "error" in case:
            _assert_error(case, call, music_adapter.MusicAdapterError)
        else:
            _assert_equal(_text(case, "id"), case["result"], call())


def test_golden_duration() -> None:
    for case in _rows("durations"):
        value = case["value"]
        unit = case.get("unit")
        if "error" in case:
            _assert_error(
                case,
                lambda: music_duration.parse_duration(value, _text(case, "unit")),
                music_duration.MusicAdapterError,
            )
        elif unit is None:
            if case.get("formatOnly") is not True:
                _assert_equal(_text(case, "id"), case["result"], music_duration.parse_duration(value))
        else:
            _assert_equal(_text(case, "id"), case["result"], music_duration.parse_duration(value, _text(case, "unit")))
        _assert_equal(f"{_text(case, 'id')}.format", case["format"], music_duration.format_duration(value))


# ------------------------------------------------------------ 纯函数补充用例


def test_get_operation_merges_headers_and_drops_null() -> None:
    api: dict[str, object] = {
        "request": {
            "url": "https://a.test/x",
            "headers": {"X-Token": "common", "X-Gone": "1"},
            "json": {"a": 1},
            "body": "raw",
        },
        "response": {"fields": {"title": "song"}},
        "select": {
            "request": {"headers": {"X-Token": "specific", "x-gone": None}, "json": {"b": 2}, "body": None},
            "response": {"fields": {"url": "src"}},
        },
    }
    built = music_adapter.get_operation(api, "select")
    assert built["request"] == {
        "url": "https://a.test/x",
        "headers": {"x-token": "specific", "x-gone": None},
        "json": {"a": 1, "b": 2},
    }
    assert built["response"] == {"fields": {"title": "song", "url": "src"}}


def test_get_operation_rejects_non_object_override() -> None:
    with pytest.raises(music_adapter.MusicAdapterError, match="^search 必须是配置对象$"):
        music_adapter.get_operation({"search": "bad"}, "search")


def test_read_path_rejects_bad_path_type() -> None:
    bad_path: object = 5
    with pytest.raises(music_adapter.MusicAdapterError, match="字段路径必须是字符串或路径数组"):
        music_adapter.read_path({"a": 1}, bad_path)


def test_read_path_quoted_key() -> None:
    data = {"a": {"b.c": 7}}
    assert music_adapter.read_path(data, "a['b.c']") == 7
    assert music_adapter.read_path(data, 'a["b.c"]') == 7


def test_render_template_keeps_exact_type_and_mixed_encoding() -> None:
    context = {"n": 12, "q": "a/b c"}
    assert music_adapter.render_template("${n}", context) == 12
    assert music_adapter.render_template("x=${q}", context, encode=True) == "x=a%2Fb%20c"
    assert music_adapter.render_template("${q}", context, encode=True) == "a/b c"
    assert music_adapter.render_template("${missing}", context, optional=True) is None


def test_convert_value_js_number_semantics() -> None:
    assert music_adapter.convert_value("0x10", "number") == 16
    assert music_adapter.convert_value("1e3", "number") == 1000
    assert music_adapter.convert_value("  7  ", "number") == 7
    assert music_adapter.convert_value(1, "boolean") is True
    assert music_adapter.convert_value("0", "boolean") is False
    assert music_adapter.convert_value({"a": 1}, "json") == '{"a":1}'
    for bad in ("1_0", "abc", "", "Infinity"):
        with pytest.raises(music_adapter.MusicAdapterError, match="模板变量无法转换为 number"):
            music_adapter.convert_value(bad, "number")


def test_normalize_song_base_url_and_previous() -> None:
    fields: dict[str, object] = {
        "title": "song",
        "url": {"path": "src", "baseUrl": "https://cdn.test/m/"},
    }
    song = music_adapter.normalize_song({"song": "夜曲", "src": "a.mp3"}, {}, fields, {}, {"album": "旧专辑"})
    assert song == {"album": "旧专辑", "title": "夜曲", "url": "https://cdn.test/m/a.mp3"}


def test_parse_response_search_number_and_link_encode() -> None:
    response: dict[str, object] = {
        "path": "data",
        "fields": {
            "title": "song",
            "url": "src",
            "link": {"template": "https://m.test/${number}/${song.title}"},
        },
    }
    result = music_adapter.parse_response(
        {"data": [{"song": "夜曲", "src": "https://cdn.test/1.mp3"}]}, response, "search"
    )
    assert result == [{"title": "夜曲", "url": "https://cdn.test/1.mp3", "link": "https://m.test/1/%E5%A4%9C%E6%9B%B2"}]


def test_parse_response_lyrics_returns_raw_text_without_fields() -> None:
    response: dict[str, object] = {"path": "$", "success": False, "format": "text"}
    assert music_adapter.parse_response("[00:01]夜曲", response, "lyrics") == "[00:01]夜曲"


def test_parse_response_rejects_unknown_success_rule() -> None:
    with pytest.raises(
        music_adapter.MusicAdapterError,
        match="response.success 需要 path 和 equals",
    ):
        music_adapter.parse_response({}, {"success": {"path": "code", "equals": 1, "in": [1]}}, "select")


# ---------------------------------------------------- http_client 校验与请求体


@pytest.mark.parametrize(
    ("spec", "fmt", "message"),
    [
        ({}, "json", "request.url 不是有效的网址"),
        ({"url": "not a url"}, "json", "request.url 不是有效的网址"),
        ({"url": "ftp://a.test/x"}, "json", "request.url 仅支持 HTTP/HTTPS"),
        ({"url": "https://u:p@a.test/x"}, "json", "请把鉴权信息配置在 headers 中，不要写入 URL 用户名和密码"),
        ({"url": "https://a.test/x"}, "xml", "response.format 只支持 json 或 text"),
        (
            {"url": "https://a.test/x", "json": {}, "form": {}},
            "json",
            "json 和 form 不能同时配置；multipart、body 也必须与其他请求体四选一",
        ),
        ({"url": "https://a.test/x", "body": {"a": 1}}, "json", "request.body 必须是字符串；对象或数组请使用 json"),
        ({"url": "https://a.test/x", "method": "TRACE"}, "json", "不支持请求方法：TRACE"),
        (
            {"url": "https://a.test/x", "method": "get", "json": {}},
            "json",
            "GET 请求请使用 query，不要配置 json/form/multipart/body",
        ),
        ({"url": "https://a.test/x", "timeout": 0}, "json", "request.timeout 必须是 1～600000 毫秒的整数"),
        ({"url": "https://a.test/x", "timeout": 600001}, "json", "request.timeout 必须是 1～600000 毫秒的整数"),
        ({"url": "https://a.test/x", "timeout": 1.5}, "json", "request.timeout 必须是 1～600000 毫秒的整数"),
        (
            {"url": "https://a.test/x", "headers": {"bad name": "x"}},
            "json",
            "请求头无效，请检查 request.headers 的名称和值",
        ),
        (
            {"url": "https://a.test/x", "headers": {"X": "bad\nvalue"}},
            "json",
            "请求头无效，请检查 request.headers 的名称和值",
        ),
        (
            {"url": "https://a.test/x", "headers": {"X": "中文"}},
            "json",
            "请求头无效，请检查 request.headers 的名称和值",
        ),
        ({"url": "https://a.test/x", "query": ["a"]}, "json", "query/form/multipart 必须是参数对象"),
        ({"url": "https://a.test/x", "query": {"a": {"b": 1}}}, "json", "参数 a 不能是对象，嵌套数据请使用 json"),
    ],
)
@pytest.mark.asyncio
async def test_request_data_validation(spec: dict[str, object], fmt: str, message: str) -> None:
    with pytest.raises(http_client.MusicRequestError) as info:
        await http_client.request_data(spec, fmt)
    assert str(info.value) == message


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class _Handler(BaseHTTPRequestHandler):
    received: ClassVar[list[dict[str, object]]] = []

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """静音访问日志"""

    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def do_PUT(self) -> None:
        self._handle()

    def _handle(self) -> None:
        length = int(self.headers.get("content-length") or "0")
        raw = self.rfile.read(length)
        type(self).received.append(
            {
                "method": self.command,
                "path": self.path,
                "content_type": self.headers.get("content-type") or "",
                "token": self.headers.get("x-token") or "",
                "body": raw.decode("utf-8", errors="replace"),
            }
        )
        route = urlsplit(self.path).path
        if route == "/slow":
            time.sleep(0.3)
            self._send(200, b"{}", "application/json")
        elif route == "/missing":
            self._send(404, b'{"code":1}', "application/json")
        elif route == "/text":
            self._send(200, "  你好 世界 \n".encode(), "text/plain; charset=utf-8")
        elif route == "/badjson":
            self._send(200, b"<html>oops</html>", "text/html")
        elif route == "/redirect":
            self.send_response(302)
            self.send_header("location", "/text")
            self.send_header("content-length", "0")
            self.end_headers()
        else:
            payload = json.dumps(
                {"method": self.command, "path": self.path, "body": raw.decode("utf-8", errors="replace")},
                ensure_ascii=False,
            ).encode()
            self._send(200, payload, "application/json")

    def _send(self, status: int, payload: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("content-type", content_type)
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


@pytest.fixture
def server() -> Iterator[str]:
    _Handler.received.clear()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = int(httpd.server_address[1])
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


@pytest.mark.asyncio
async def test_request_data_posts_json_with_query(server: str) -> None:
    payload = await http_client.request_data(
        {
            "url": f"{server}/api?keep=1",
            "method": "POST",
            "headers": {"X-Token": 123},
            "query": {"q": "周杰伦 live&more", "keep": None},
            "json": {"msg": "夜曲", "n": 2},
        }
    )
    recorded = _Handler.received[-1]
    assert recorded["method"] == "POST"
    assert recorded["path"] == "/api?q=%E5%91%A8%E6%9D%B0%E4%BC%A6+live%26more"
    assert recorded["content_type"] == "application/json"
    assert recorded["token"] == "123"
    assert payload == {"method": "POST", "path": recorded["path"], "body": '{"msg":"夜曲","n":2}'}


@pytest.mark.asyncio
async def test_request_data_posts_form(server: str) -> None:
    await http_client.request_data({"url": f"{server}/form", "form": {"a": "1 2", "b": "~", "c": None}})
    recorded = _Handler.received[-1]
    assert recorded["content_type"] == "application/x-www-form-urlencoded"
    assert recorded["body"] == "a=1+2&b=%7E"


@pytest.mark.asyncio
async def test_request_data_posts_multipart(server: str) -> None:
    payload = await http_client.request_data({"url": f"{server}/upload", "multipart": {"a": "1", "b": ["中 文", 2]}})
    recorded = _Handler.received[-1]
    assert recorded["content_type"].startswith("multipart/form-data; boundary=")
    body = recorded["body"]
    assert 'name="a"' in body and body.count('name="b"') == 2 and "中 文" in body
    assert payload == {"method": "POST", "path": "/upload", "body": body}


@pytest.mark.asyncio
async def test_request_data_get_with_query_and_raw_body(server: str) -> None:
    await http_client.request_data({"url": f"{server}/search", "query": {"kw": "夜曲"}})
    recorded = _Handler.received[-1]
    assert recorded["method"] == "GET"
    assert recorded["path"] == "/search?kw=%E5%A4%9C%E6%9B%B2"
    assert recorded["body"] == ""

    await http_client.request_data({"url": f"{server}/raw", "method": "PUT", "body": "plain text"})
    recorded = _Handler.received[-1]
    assert recorded["method"] == "PUT"
    assert recorded["body"] == "plain text"


@pytest.mark.asyncio
async def test_request_data_text_format_trims_and_follows_redirect(server: str) -> None:
    assert await http_client.request_data({"url": f"{server}/text"}, "text") == "你好 世界"
    assert await http_client.request_data({"url": f"{server}/redirect"}, "text") == "你好 世界"


@pytest.mark.asyncio
async def test_request_data_reports_status_and_bad_json(server: str) -> None:
    with pytest.raises(http_client.MusicRequestError) as info:
        await http_client.request_data({"url": f"{server}/missing"})
    assert str(info.value) == "HTTP 请求失败，状态码：404"

    with pytest.raises(http_client.MusicRequestError) as info:
        await http_client.request_data({"url": f"{server}/badjson"})
    assert str(info.value) == "接口未返回有效 JSON；纯文本接口请配置 response.format: text"


@pytest.mark.asyncio
async def test_request_data_reports_timeout(server: str) -> None:
    with pytest.raises(http_client.MusicRequestError) as info:
        await http_client.request_data({"url": f"{server}/slow", "timeout": 50})
    assert str(info.value) == "接口请求超时（50 毫秒）"


@pytest.mark.asyncio
async def test_request_data_reports_network_error() -> None:
    port = _free_port()
    with pytest.raises(http_client.MusicRequestError) as info:
        await http_client.request_data({"url": f"http://127.0.0.1:{port}/x", "timeout": 2000})
    assert str(info.value) == "接口网络请求失败，请检查网络或接口地址"
