"""平台图标与显示名映射"""

from typing import Final

ICON_MAP: Final[dict[str, str]] = {
    "qq": "music/qq.svg",
    "netease": "music/netease.png",
    "kugou": "music/kugou.png",
    "kugou_concept": "music/kugou_concept.png",
    "kuwo": "music/kuwo.svg",
    "migu": "music/migu.png",
    "bodian": "music/bodian.svg",
    "5sing": "music/5sing.png",
    "bilibili": "music/bilibili.jpg",
}

NAME_MAP: Final[dict[str, str]] = {
    "qq": "QQ 音乐",
    "netease": "网易云",
    "kugou": "酷狗",
    "kugou_concept": "酷狗概念版",
    "kuwo": "酷我",
    "migu": "咪咕",
    "bodian": "波点",
    "5sing": "原创音乐基地",
    "bilibili": "哔哩哔哩",
}


def platform_icon(platform: str) -> str:
    return ICON_MAP[platform] if platform in ICON_MAP else ""


def platform_name(platform: str) -> str:
    return NAME_MAP[platform] if platform in NAME_MAP else platform
