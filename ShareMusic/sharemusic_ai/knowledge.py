"""点歌插件的 AI 知识库条目"""

from gsuid_core.ai_core.models import KnowledgePoint

PLUGIN = "ShareMusic"


def knowledge_points() -> list[KnowledgePoint]:
    return [
        KnowledgePoint(
            id="sharemusic_overview",
            plugin=PLUGIN,
            title="点歌：插件能做什么",
            entity="点歌",
            tags=["点歌", "音乐", "搜歌", "选歌", "语音", "唱片图", "ShareMusic"],
            content=(
                "点歌插件（ShareMusic）负责搜歌、选歌、发语音和出图。\n"
                "- 搜歌：#点歌 歌名（可写平台别名，如 #点歌酷我 晴天）。\n"
                "- 多选模式（默认开启）：先返回歌曲列表图，60 秒内发 #听序号 选歌；"
                "关闭后直接播放第 1 首。\n"
                "- 选歌成功会依次发送点歌分享卡、原音频语音、唱片/歌词图。\n"
                "- 平台由 api.yaml 配置，别名由 aliases.yaml 配置，"
                "可配置多套接口并指定 default_api。\n"
                "搜索与播放使用「点歌」触发器工具或 search_song_text 工具；"
                "不要在没调用工具时编造歌名、时长或播放地址。"
            ),
        ),
        KnowledgePoint(
            id="sharemusic_commands",
            plugin=PLUGIN,
            title="点歌：全部命令",
            entity="点歌",
            tags=["点歌", "命令", "音乐帮助", "音乐设置", "音乐状态", "音乐测试"],
            content=(
                "所有人可用：\n"
                "#点歌 歌名 —— 搜歌；#点歌平台 歌名 —— 指定平台搜歌\n"
                "#听1 / #听2 …… —— 播放列表第 N 首（列表保留 60 秒）\n"
                "#音乐帮助 —— 帮助图\n"
                "仅主人可用：\n"
                "#音乐设置 —— 设置图（默认平台、多选、高清语音、各平台接口）\n"
                "#开启多选点歌 / #关闭多选点歌\n"
                "#开启高清语音 / #关闭高清语音\n"
                "#设置默认点歌平台别名（如 #设置默认点歌酷我）\n"
                "#音乐测试 [平台] [歌名] —— 检测接口（60 秒一次）\n"
                "#音乐状态 —— 上次检测结果\n"
                "#重载点歌配置 —— 改完 api.yaml 后热加载"
            ),
        ),
        KnowledgePoint(
            id="sharemusic_platforms",
            plugin=PLUGIN,
            title="点歌：支持的平台与别名",
            entity="点歌",
            tags=["点歌", "平台", "别名", "酷狗", "酷我", "网易云", "咪咕", "QQ音乐", "波点"],
            content=(
                "默认平台：kuwo（酷我 / kuwo）。\n"
                "内置别名：qq（qq / QQ）、kugou（kugou / 酷狗）、kuwo（kuwo / 酷我）、"
                "netease（netease / 网易云 / 网抑云）、migu（migu / 咪咕）、"
                "5sing（5sing / 原创）、bodian（bodian / 波点）。\n"
                "kugou_concept（酷狗概念版）、bilibili（哔哩哔哩）在部分接口里可用。\n"
                "每个平台可配置多套接口，用 default_api 指定默认接口；"
                "接口结构见插件 resources/default_config/api.yaml 与 docs 里的第三方接口说明。\n"
                "平台是否可用用 music_platform_list 工具查询，不要凭印象回答。"
            ),
        ),
        KnowledgePoint(
            id="sharemusic_settings",
            plugin=PLUGIN,
            title="点歌：开关与配置项",
            entity="点歌",
            tags=["点歌", "配置", "高清语音", "多选", "分享卡"],
            content=(
                "插件配置（网页控制台可改）：\n"
                "- multi_select 多选点歌：开=先出列表；关=直接播放第 1 首。\n"
                "- default_source 默认点歌平台：不写平台名时使用。\n"
                "- high_voice 高清语音：开=原音频直接作语音；关=转 32k 单声道 mp3 再发。\n"
                "- send_music_card 点歌分享卡：发送 OneBot music 段（需适配器支持）。\n"
                "- custom_template_id QQBot Markdown 模板 ID；custom_title 音卡标题带平台后缀。\n"
                "- search_count 搜索结果上限（默认 10）。\n"
                "api.yaml / aliases.yaml / musicSign.yaml 位于 data/ShareMusic/config/，改完发 #重载点歌配置。"
            ),
        ),
    ]


def aliases() -> list[tuple[str, list[str]]]:
    return [
        ("点歌", ["点歌插件", "音乐插件", "shareMusic", "搜歌", "放首歌"]),
        ("音乐帮助", ["点歌帮助", "点歌怎么用", "点歌命令"]),
        ("音乐设置", ["点歌设置", "点歌配置"]),
        ("音乐状态", ["点歌接口状态", "点歌接口正常吗"]),
        ("音乐测试", ["点歌接口检测", "测试点歌接口"]),
    ]
