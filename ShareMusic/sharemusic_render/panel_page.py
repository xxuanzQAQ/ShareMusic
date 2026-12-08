"""帮助 / 设置 / 状态面板图"""

from ..sharemusic_render.renderer import render_template
from ..sharemusic_render.panel_data import PanelView, music_panel_data


async def render_music_panel(view: PanelView, notice: str = "", bj: object = None) -> bytes:
    data: dict[str, object] = dict(music_panel_data(view, notice))
    return await render_template("panel.html", data, bj=bj, catalog_style=True)
