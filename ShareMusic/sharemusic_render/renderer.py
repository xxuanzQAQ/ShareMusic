"""页面渲染入口：数据 → 模板 → PNG"""

from pathlib import Path

from ..utils.theme import MusicTheme
from ..sharemusic_render.jinja_env import ENV
from ..sharemusic_render.screenshot import html_to_image
from ..sharemusic_render.theme_context import build_context


async def render_template(
    template_name: str,
    data: dict[str, object],
    header_icon: str = "common/plugin.svg",
    bj: object = None,
    background_image: str = "",
    theme_image: bytes | Path | None = None,
    catalog_style: bool = False,
    theme: MusicTheme | None = None,
) -> bytes:
    context = await build_context(
        header_icon=header_icon,
        bj=bj,
        background_image=background_image,
        theme_image=theme_image,
        theme=theme,
    )
    payload: dict[str, object] = dict(context)
    payload["catalogStyle"] = catalog_style
    payload["headerIcon"] = header_icon
    payload.update(data)
    html = ENV.get_template(template_name).render(**payload)
    return await html_to_image(html)
