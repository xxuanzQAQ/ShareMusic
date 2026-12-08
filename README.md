# ShareMusic 点歌插件（GsCore 移植版）

从 Yunzai / Karin 的 `shareMusic` 插件完整移植而来：多平台搜歌、选歌列表、唱片歌词图、
点歌分享卡、语音发送，以及面向 AI 的知识库与工具。

## 功能

| 命令 | 权限 | 说明 |
| --- | --- | --- |
| `#点歌 歌名` / `#点歌平台 歌名` | 所有人 | 搜歌，多选模式下返回列表图 |
| `#听1` / `#听N` | 所有人 | 播放列表第 N 首（列表保留 60 秒） |
| `#清空选歌` / `#取消点歌` | 所有人 | 清空当前选歌列表 |
| `#音乐帮助` | 所有人 | 帮助图 |
| `#音乐设置` | 主人 | 设置图：默认平台、多选、高清语音、各平台接口 |
| `#开启/关闭多选点歌` | 主人 | 搜到后先出列表 / 直接播放第 1 首 |
| `#开启/关闭高清语音` | 主人 | 原音频直发 / 转 32k mp3 再发 |
| `#设置默认点歌酷我` | 主人 | 切换默认平台（平台别名见 aliases.yaml） |
| `#音乐测试 [平台] [歌名]` | 主人 | 搜索→选歌→音频三段检测，60 秒一次 |
| `#音乐状态` | 主人 | 上次检测结果图 |
| `#重载点歌配置` | 主人 | 修改 api.yaml 后热加载 |

## 命令前缀

`#点歌 青花瓷`；无前缀的 `点歌 青花瓷` 也兼容。
前缀存在 `data/plugins_configs/ShareMusic.json` 的 `prefix` 里，网页控制台插件设置里也能改。

## 配置

- **开关类**（多选点歌 / 默认平台 / 高清语音 / 分享卡 / 搜索上限）在网页控制台的插件配置里改。
- **接口类**在 `data/ShareMusic/config/`：
  - `api.yaml`：平台 → 多套接口 + `default_api`，支持模板变量 `${keyword}` / `${number}`、
    字段路径数组、`baseUrl`、`replace`、`template`、`default` 等；写法见 `docs/第三方音乐API配置.md`。
  - `aliases.yaml`：平台别名（决定 `#点歌酷我 晴天` 里的平台词）。
  - `musicSign.yaml`：点歌卡片签名接口（可选，留空走 OneBot `music` 段）。
  - 改完发 `#重载点歌配置`。
- 首次启动会自动从插件内置默认值生成这三份文件。

## AI 能力

- `to_ai`：`#点歌`、`#听N`、`#音乐帮助`、`#音乐设置`、`#音乐状态`、`#音乐测试`、
  `#设置默认点歌X` 都可被 AI 直接调用。
- `@ai_tools`：`search_song_text`（文本搜歌）、`music_platform_list`（平台与接口状态）、
  `music_settings_text`（当前开关）、`music_health_probe`（接口检测，仅主人）。
- `ai_entity`：点歌能力说明、命令表、平台别名、配置项共 4 篇知识，配合 `ai_alias` 别名组。

## 渲染

列表 / 面板 / 唱片图沿用原插件的 HTML + CSS（`ShareMusic/resources/music`），
取色算法从 `musicTheme.js` 逐行移植到 `utils/theme.py`，截图走 playwright（`sharemusic_render/screenshot.py`）。

## 依赖

`pyproject.toml` 声明 `jsonschema`；playwright、Pillow、httpx、Jinja2 由 Core 环境提供。
需要 Chromium：`playwright install chromium`（Core 的 GsBrowserUse 插件通常已经装好）。
外部命令：`ffmpeg`（高清语音关闭时转码用）。
