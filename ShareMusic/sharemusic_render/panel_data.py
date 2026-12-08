"""帮助 / 设置 / 状态面板的数据组织"""

import re
from typing import Literal, TypedDict, NotRequired
from datetime import datetime, timezone, timedelta

from ..utils import music_store
from ..sharemusic_config.prefix import cmd, is_command
from ..sharemusic_health.health import MUSIC_HEALTH, HealthSnapshot
from ..sharemusic_render.platforms import platform_icon, platform_name
from ..sharemusic_config.sharemusic_config import (
    high_voice,
    multi_select,
    default_source,
)

PanelView = Literal["help", "settings", "status"]

STATE_LABELS: dict[str, str] = {
    "ok": "音频可访问",
    "warning": "待确认",
    "error": "检测失败",
    "untested": "未检测",
}
SUMMARY_LABELS: dict[str, str] = {
    "ok": "可访问",
    "warning": "待确认",
    "error": "失败",
    "untested": "未检测",
}
_STAGE_LABELS: tuple[str, str, str] = ("搜索", "选歌", "音频")
_COMMAND_SPLIT = re.compile(r"(#[^\s#，。；、！？（）]+)")


class HintPart(TypedDict):
    text: str
    command: bool


class PanelItem(TypedDict):
    icon: str
    label: str
    hint: str
    platformIcon: NotRequired[str]
    value: NotRequired[str]
    hintParts: NotRequired[list[HintPart]]


class PanelNote(TypedDict):
    label: str
    hint: str
    command: NotRequired[str]
    hintParts: NotRequired[list[HintPart]]


class PanelSection(TypedDict):
    title: str
    icon: str
    tone: str
    audience: str
    columns: int
    items: list[PanelItem]
    notes: list[PanelNote]


class PlatformVisual(TypedDict):
    platformName: str
    platformIcon: str
    platformInitial: str


class SourceOption(PlatformVisual, total=False):
    platform: str
    name: str
    id: str
    valid: bool
    selected: bool


class SourceInfo(PlatformVisual, total=False):
    hint: str
    command: str
    options: list[SourceOption]


class Control(TypedDict):
    key: str
    icon: str
    label: str
    enabled: bool
    hint: str
    command: str


class Stage(TypedDict):
    label: str
    state: str
    result: str


class StatusRow(PlatformVisual):
    name: str
    id: str
    state: str
    label: str
    detail: str
    stages: list[Stage]
    checkedAt: str
    elapsed: int
    keyword: str


class SummaryItem(TypedDict):
    state: str
    label: str
    count: int


class PanelData(TypedDict, total=False):
    pageTitle: str
    pageClass: str
    subtitle: str
    notice: str
    sections: list[PanelSection]
    rows: list[StatusRow]
    summary: list[SummaryItem]
    source: SourceInfo
    controls: list[Control]
    providers: list[SourceOption]
    tip: str
    isHelp: bool
    isSettings: bool
    isStatus: bool


def _visual(platform: str) -> PlatformVisual:
    name = platform_name(platform)
    return PlatformVisual(
        platformName=name,
        platformIcon=platform_icon(platform),
        platformInitial=name[:1],
    )


def _hint_parts(text: str) -> list[HintPart]:
    parts: list[HintPart] = []
    for piece in _COMMAND_SPLIT.split(text):
        if not piece:
            continue
        parts.append(HintPart(text=piece, command=is_command(piece)))
    return parts


def _format_checked_at(checked_at: int) -> str:
    if not checked_at:
        return ""
    tz = timezone(timedelta(hours=8))
    return datetime.fromtimestamp(checked_at / 1000, tz).strftime("%Y/%m/%d %H:%M:%S")


def _platforms() -> list[str]:
    return list(music_store.apis().keys())


def build_settings(data: PanelData) -> PanelData:
    data["pageTitle"] = "音乐设置"
    data["subtitle"] = "点歌偏好 · 主人设置"
    platforms = [platform for platform in _platforms() if music_store.apis().get(platform)]
    aliases = music_store.aliases()
    current = default_source()
    source_platform = current
    for platform, words in aliases.items():
        if current in words:
            source_platform = platform
            break
    alternate = next(
        (platform for platform in platforms if platform != source_platform and aliases.get(platform)),
        "",
    )
    alternate_alias = ""
    if alternate:
        words = aliases.get(alternate, [])
        alternate_alias = platform_name(alternate) if platform_name(alternate) in words else (words[0] if words else "")
    source: SourceInfo = SourceInfo(
        **_visual(source_platform),
        hint=f"换成{platform_name(alternate)}，发送" if alternate else "在 api.yaml 中添加点歌平台",
        command=cmd(f"设置默认点歌{alternate_alias}") if alternate_alias else "",
        options=[],
    )
    high = high_voice()
    multi = multi_select()
    data["controls"] = [
        Control(
            key="multiSelect",
            icon="list",
            label="多选点歌",
            enabled=multi,
            hint="先看列表，再按序号选歌。" if multi else "直接播放搜索结果的第 1 首。",
            command=cmd("关闭多选点歌") if multi else cmd("开启多选点歌"),
        ),
        Control(
            key="highVoice",
            icon="music",
            label="高清语音",
            enabled=high,
            hint="原音频直接作为语音发送。" if high else "转换后作为兼容语音发送。",
            command=cmd("关闭高清语音") if high else cmd("开启高清语音"),
        ),
    ]
    providers: list[SourceOption] = []
    api_map = music_store.apis()
    defaults = music_store.default_apis()
    for platform, apis in api_map.items():
        if not apis:
            continue
        api_id = defaults.get(platform) or str(apis[0].get("id") or "")
        matched = next((api for api in apis if api.get("id") == api_id), None)
        api_name = matched.get("name") if matched is not None else None
        providers.append(
            SourceOption(
                **_visual(platform),
                platform=platform,
                name=str(api_name or api_id or "默认 ID 无效"),
                id=api_id or "未设置 ID",
                valid=matched is not None,
                selected=platform == source_platform,
            )
        )
    data["providers"] = providers
    source["options"] = providers
    data["source"] = source
    data["tip"] = "发送卡片上的指令修改设置。"
    return data


def _stage_rows(row: HealthSnapshot) -> list[Stage]:
    stages: list[Stage] = []
    step_count = len(row["steps"])
    for index, label in enumerate(_STAGE_LABELS):
        if index < step_count:
            state = "ok"
        elif index == step_count:
            state = row["state"]
        else:
            state = "untested"
        stages.append(
            Stage(
                label=label,
                state=state,
                result={
                    "ok": "通过",
                    "warning": "待确认",
                    "error": "失败",
                    "untested": "未进行" if row["checkedAt"] else "未检测",
                }[state],
            )
        )
    return stages


def build_status(data: PanelData) -> PanelData:
    data["pageTitle"] = "API 状态"
    data["subtitle"] = "正在检测 · 最近一次结果" if MUSIC_HEALTH.running else "最近一次样本检测"
    entries: list[tuple[str, str, str, dict[str, object]]] = [
        (entry["platform"], entry["id"], entry["name"], entry["api"]) for entry in music_store.entries()
    ]
    rows: list[StatusRow] = []
    for row in MUSIC_HEALTH.snapshot(entries):
        rows.append(
            StatusRow(
                **_visual(row["platform"]),
                name=row["name"],
                id=row["id"],
                state=row["state"],
                label=STATE_LABELS[row["state"]],
                detail=row["detail"],
                stages=_stage_rows(row),
                checkedAt=_format_checked_at(row["checkedAt"]),
                elapsed=row["elapsed"],
                keyword=row["keyword"],
            )
        )
    data["rows"] = rows
    data["summary"] = [
        SummaryItem(state=state, label=label, count=len([row for row in rows if row["state"] == state]))
        for state, label in SUMMARY_LABELS.items()
    ]
    data["tip"] = "发送 #音乐测试 更新；每次间隔 60 秒。"
    return data


def build_help(data: PanelData) -> PanelData:
    platforms = _platforms()
    sections: list[PanelSection] = [
        PanelSection(
            title="搜歌和选歌",
            icon="search",
            tone="primary",
            audience="所有人",
            columns=3,
            items=[
                PanelItem(icon="search", label=cmd("点歌 晴天"), hint="用默认平台搜歌。"),
                PanelItem(
                    icon="music",
                    platformIcon=platform_icon("kuwo"),
                    label=cmd("点歌酷我 晴天"),
                    hint="用指定的平台搜歌。",
                ),
                PanelItem(icon="play", label=cmd("听1"), hint="播放列表里的第 1 首。"),
            ],
            notes=[PanelNote(label="选歌时限", hint=f"列表保留 60 秒，第 2 首发送 {cmd('听2')}。")],
        ),
        PanelSection(
            title="按习惯设置",
            icon="settings",
            tone="secondary",
            audience="仅主人",
            columns=2,
            items=[
                PanelItem(icon="list", label=cmd("开启多选点歌"), hint="先看歌曲列表，再按序号选。"),
                PanelItem(icon="music", label=cmd("开启高清语音"), hint="原音频直接作为语音发送。"),
                PanelItem(icon="play", label=cmd("关闭多选点歌"), hint="搜到后直接播放第 1 首。"),
                PanelItem(icon="music", label=cmd("关闭高清语音"), hint="转换为兼容语音后发送。"),
                PanelItem(icon="source", label=cmd("设置默认点歌酷我"), hint="不写平台名时，用酷我搜歌。"),
                PanelItem(icon="settings", label=cmd("音乐设置"), hint="查看开关、可选平台和搜歌服务。"),
            ],
            notes=[],
        ),
        PanelSection(
            title="检查音乐接口",
            icon="test",
            tone="mixed",
            audience="仅主人",
            columns=3,
            items=[
                PanelItem(icon="test", label=cmd("音乐测试"), hint=f"检查 {len(platforms)} 个已配置服务。"),
                PanelItem(icon="status", label=cmd("音乐状态"), hint="查看最近一次检测结果。"),
                PanelItem(icon="test", label=cmd("音乐测试 酷我 稻香"), hint="测试酷我，也可换成接口 ID。"),
            ],
            notes=[PanelNote(label="检测歌曲", hint="默认用“晴天”测试，两次测试间隔 60 秒。")],
        ),
    ]
    for section in sections:
        for item in section["items"]:
            item["hintParts"] = _hint_parts(item["hint"])
        for note in section["notes"]:
            note["hintParts"] = _hint_parts(note["hint"])
    data["sections"] = sections
    data["tip"] = "接口就是搜歌服务；接口 ID 在 api.yaml 的 id 中查看。"
    return data


def music_panel_data(view: PanelView, notice: str = "") -> PanelData:
    view_class = {"help": "help-panel", "status": "status-panel", "settings": "settings-panel"}[view]
    data = PanelData(
        pageTitle="音乐帮助",
        pageClass=f"panel {view_class}",
        isHelp=view == "help",
        isSettings=view == "settings",
        isStatus=view == "status",
        subtitle="先搜歌，再按序号选歌",
        notice=notice,
        sections=[],
        rows=[],
        tip="",
    )
    if view == "settings":
        return build_settings(data)
    if view == "status":
        return build_status(data)
    return build_help(data)
