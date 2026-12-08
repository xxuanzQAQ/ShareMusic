"""插件默认配置项"""

from typing import Dict

from gsuid_core.utils.plugins_config.models import (
    GSC,
    GsIntConfig,
    GsStrConfig,
    GsBoolConfig,
)

CONFIG_DEFAULT: Dict[str, GSC] = {
    "multi_select": GsBoolConfig(
        "多选点歌",
        "开启后先返回歌曲列表，再发送 #听1 选歌；关闭后直接播放搜索结果第 1 首",
        True,
    ),
    "default_source": GsStrConfig(
        "默认点歌平台",
        "不写平台名时使用的平台 key，可用 #音乐设置 查看已配置的平台",
        "kuwo",
    ),
    "high_voice": GsBoolConfig(
        "高清语音",
        "开启后原音频直接作为语音发送；关闭后转成兼容语音再发送",
        True,
    ),
    "send_music_card": GsBoolConfig(
        "点歌分享卡",
        "发送 QQ 点歌分享卡（需要上游适配器支持 music 消息段），失败不影响语音发送",
        True,
    ),
    "custom_template_id": GsStrConfig(
        "QQBot Markdown 模板 ID",
        "仅 QQBot 官方机器人需要，留空则不发 Markdown 卡",
        "",
    ),
    "custom_title": GsBoolConfig(
        "音卡标题带平台后缀",
        "开启后分享卡标题会拼上来源平台，部分平台识别更准",
        False,
    ),
    "search_count": GsIntConfig(
        "搜索结果上限",
        "列表最多展示多少首搜索到的歌曲",
        10,
        options=[5, 10, 15, 20],
    ),
}
