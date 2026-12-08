"""时长解析/格式化（移植自 musicDuration.js）

本模块同时放三个移植模块共用的 JS 语义小工具与统一异常类：
JS 侧都是 ``throw new Error('中文文案')``，Python 侧共用一个异常类型，
避免 music_duration <-> music_adapter 循环导入。
"""

import re
import math
from decimal import Decimal

__all__ = ["MusicAdapterError", "format_duration", "js_string", "js_trim", "number_to_text", "parse_duration"]

# JS 的 trim 比 Python str.strip() 多认 NBSP/BOM/全角空格
_JS_SPACES = (
    " \t\n\r\v\f\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)
_EXPONENT = re.compile(r"e([+-])0*(\d+)")
_NUMBER = re.compile(r"^\d+(?:\.\d+)?\Z")
_CLOCK = re.compile(r"^\d+:[0-5]\d(?::[0-5]\d)?\Z")
_CHINESE = re.compile(r"^(?:(\d+)时)?(?:(\d+)分)?(?:(\d+(?:\.\d+)?)秒)?\Z")
_SAFE_INTEGER = 2**53 - 1


class MusicAdapterError(Exception):
    """配置或接口响应不合法，message 直接展示给用户"""


def js_trim(text: str) -> str:
    """等价 JS String.prototype.trim"""
    return text.strip(_JS_SPACES)


def number_to_text(value: int | float) -> str:
    """等价 JS String(number)：整数不带 ".0"，指数阈值与 JS 一致"""
    if isinstance(value, int):
        return str(value)
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    if abs(value) == 0:
        return "0"
    text = repr(value)
    # JS 在 1e-6 ~ 1e21 之间用小数形式，之外用指数形式
    if 1e-6 <= abs(value) < 1e21:
        return format(Decimal(text).normalize(), "f")
    return _EXPONENT.sub(lambda match: "e" + match.group(1) + match.group(2), text)


def js_string(value: object) -> str:
    """等价 JS String(value)（数组按逗号拼接，对象为 [object Object]）"""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return number_to_text(value)
    if value is None:
        return "null"
    if isinstance(value, (list, tuple)):
        return ",".join("" if item is None else js_string(item) for item in value)
    return "[object Object]"


def parse_duration(value: object, unit: str = "s") -> int | None:
    """把 "3:46" / "1时2分3秒" / 毫秒数解析成向下取整的秒，非法返回 None"""
    if unit not in ("s", "ms"):
        raise MusicAdapterError("时长 unit 只支持 s（秒）或 ms（毫秒）")
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = js_trim(value)
    elif isinstance(value, (int, float)):
        text = number_to_text(value)
    else:
        return None
    if _NUMBER.match(text):
        seconds = float(text) / (1000 if unit == "ms" else 1)
    elif _CLOCK.match(text):
        seconds = 0.0
        for part in text.split(":"):
            seconds = seconds * 60 + int(part)
    else:
        matched = _CHINESE.match(text)
        if matched is None:
            return None
        hours, minutes, tail = matched.group(1), matched.group(2), matched.group(3)
        if hours is None and minutes is None and tail is None:
            return None
        seconds = int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(tail or 0)
    total = math.floor(seconds)
    return total if 0 < total <= _SAFE_INTEGER else None


def format_duration(value: object) -> str:
    """把秒数格式化成 m:ss 或 h:mm:ss，非法返回空串"""
    seconds = parse_duration(value)
    if seconds is None:
        return ""
    minutes = seconds // 60
    tail = f"{seconds % 60:02d}"
    if minutes < 60:
        return f"{minutes}:{tail}"
    return f"{minutes // 60}:{minutes % 60:02d}:{tail}"
