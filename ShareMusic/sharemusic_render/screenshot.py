"""HTML → PNG 截图（playwright 单例 + 页面缩放）"""

import uuid
import asyncio
from asyncio import AbstractEventLoop
from pathlib import Path

from playwright.async_api import Browser, Playwright, async_playwright

from gsuid_core.logger import logger

from ..utils.RESOURCE_PATH import TEMP_PATH

_PW: Playwright | None = None
_BROWSER: Browser | None = None
_LOOP: AbstractEventLoop | None = None
_LOCK = asyncio.Lock()

PAGE_WIDTH = 900
SCREENSHOT_TIMEOUT = 30_000
DEVICE_SCALE = 1.5

# 原模板用 CSS transform 放大 1.5 倍，改成 DPR 缩放才能整页截全
_OVERRIDE_CSS = "<style>body{transform:none!important;width:%dpx!important;}</style>" % PAGE_WIDTH


async def _get_browser() -> Browser:
    global _PW, _BROWSER, _LOOP
    loop = asyncio.get_running_loop()
    async with _LOCK:
        # 事件循环换了（测试/重启）就丢弃旧连接，避免跨循环等待
        if _LOOP is not None and _LOOP is not loop:
            _BROWSER = None
            _PW = None
        _LOOP = loop
        if _BROWSER is not None and _BROWSER.is_connected():
            return _BROWSER
        if _PW is None:
            _PW = await async_playwright().start()
        _BROWSER = await _PW.chromium.launch(
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--font-render-hinting=none",
            ]
        )
        return _BROWSER


async def html_to_image(html: str, width: int = PAGE_WIDTH, scale: float = DEVICE_SCALE) -> bytes:
    """把完整 HTML 文档渲染成透明底 PNG"""
    browser = await _get_browser()
    TEMP_PATH.mkdir(parents=True, exist_ok=True)
    page_path: Path = TEMP_PATH / f"page_{uuid.uuid4().hex}.html"
    page_path.write_text(html, encoding="utf-8")
    context = await browser.new_context(
        viewport={"width": width, "height": 900},
        device_scale_factor=scale,
        java_script_enabled=True,
    )
    context.set_default_timeout(SCREENSHOT_TIMEOUT)
    page = await context.new_page()
    try:
        await page.goto(page_path.as_uri(), wait_until="load")
        await page.add_style_tag(content=_OVERRIDE_CSS)
        await page.evaluate("document.fonts && document.fonts.ready")
        await page.wait_for_timeout(60)
        image = await page.screenshot(full_page=True, omit_background=True, type="png")
    finally:
        await page.close()
        await context.close()
        page_path.unlink(missing_ok=True)
    return image


async def shutdown_browser() -> None:
    """核心关闭时释放浏览器"""
    global _PW, _BROWSER, _LOOP
    async with _LOCK:
        _LOOP = None
        if _BROWSER is not None:
            await _BROWSER.close()
            _BROWSER = None
        if _PW is not None:
            await _PW.stop()
            _PW = None
    logger.debug("[ShareMusic] 截图浏览器已关闭")
