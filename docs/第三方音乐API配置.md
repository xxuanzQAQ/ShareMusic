# 第三方音乐 API：照着例子接入

这份配置负责两件事：**把你要找的歌告诉接口，再把接口返回的信息整理成歌曲。** 接口更换了参数名或字段位置，通常只改配置，不用改点歌代码。

不需要先学编程。先跑通现成接口，遇到不同的返回格式，再查后面的例子。

只想用酷我或咪咕，读第 1～2 节即可。接自己的接口，继续看第 3～5 节；合并规则、平台列表和排错放在第 6～8 节，需要时再查。

## 1. 先知道改哪里

平时修改插件目录里的 `config/config/api.yaml`，不要改默认文件 `config/default_config/api.yaml`。本地配置已被 Git 忽略，避免把自己的密钥提交出去。

先认识几个词：

| 词 | 在这里是什么意思 |
| --- | --- |
| API / 接口 | 一个能接收关键词、返回歌曲信息的网址 |
| 请求 `request` | 你发给接口的内容，例如“搜晴天” |
| 返回 `response` | 接口发回来的内容，例如歌名、歌手、播放地址 |
| 字段 | 数据里的一个名字，例如 `song` 表示歌名 |
| 路径 `path` | 字段的位置，例如 `data.items` 表示先找 `data`，再找里面的 `items` |
| 映射 `fields` | 对照表，告诉插件“对方的 `song`，就是我们要的 `title`” |

可以把配置当成一张点歌单：`request` 填“怎么问”，`response` 填“怎么看答案”。`search` 是搜索，`select` 是选中一首后获取播放地址。

注意 YAML 的缩进：同级对齐，每深入一层用两个空格，不要用 Tab。`1` 是数字，`"1"` 是文字，接口可能会区分。

## 2. 先跑通一个现成接口

以下是完整结构示例。**已有配置不要整份覆盖**，只修改对应平台，保留其他平台。一个文件里只保留一个 `default_api` 和一个 `apis`。

### 酷我

```yaml
default_api:
  kuwo: oiapi-kuwo

apis:
  kuwo:
    - id: oiapi-kuwo
      name: 即点击用
      request:
        url: https://oiapi.net/api/Kuwo
        method: POST
        json:
          msg: "${keyword}"
          br: "1"
          page: 0
          type: ""
          limit: 0
      response:
        success: { path: code, equals: 1 }
        message: message
        fields:
          id:
            path: [id, rid]
            replace: { from: "MUSIC_", to: "" }
          title: song
          artist: singer
          album: album
          lyrics: [lrc.lyric, lyric, lyrics, lrc]
          duration: { path: time, unit: s }
          cover: picture
          url: url
          link:
            path: songurl
            template: "https://kuwo.cn/play_detail/${song.id}"
      search:
        request:
          json: { n: 0 }
        response:
          path: data.items
      select:
        request:
          json: { n: "${number}" }
        response:
          path: data
```

读这份配置，只抓住四点：

1. `default_api.kuwo` 选择 `id` 为 `oiapi-kuwo` 的接口，跟列表顺序无关。
2. `${keyword}` 会换成你输入的歌名。搜索时额外发送 `n: 0`。
3. 搜索结果在 `data.items` 里；每首歌的 `song` 是歌名，`singer` 是歌手。
4. 发送 `#听1` 后，`${number}` 变成 `1`；这次从 `data` 里读取音频地址。

如果接口要求搜索时不传 `n`，删掉整个 `search.request`，保留 `search.response`。不要改成 `"null"`，那是四个字母，不是“省略参数”。

酷我的 `limit: 0` 请先保持不变。2026-11-23 实测：同样传 `page: 0`，`limit: 10` 会返回“歌曲搜索失败”，`limit: 0` 能返回列表。不要把另一个接口的参数值直接套过来。

### 咪咕：即点击用

咪咕使用 `oiapi-migu`。原来的龙珠咪咕接口已在 2026-11-24 的可用性检查后移除。

```yaml
default_api:
  migu: oiapi-migu

apis:
  migu:
    - id: oiapi-migu
      name: 即点击用
      request:
        url: https://oiapi.net/api/MiGu_Music
        method: POST
        json:
          msg: "${keyword}"
          br: "SQ"
          page: 1
          limit: 10
      response:
        success: { path: code, equals: 1 }
        message: message
        fields:
          id: copyrightId
          contentId: contentId
          title: song
          artist: { path: [singers, singer], join: "/" }
          album: [album.name, album]
          lyrics: [lrc.lyric, lyric, lyrics, lrc]
          lyricUrl: lrcUrl
          duration: { path: time, unit: s }
          cover: picture
          url: url
      search:
        response:
          path: [data.items, data]
      select:
        request:
          json: { n: "${number}" }
        response:
          path: data
      lyrics:
        request:
          url: "${song.lyricUrl}"
          method: GET
          json: null
        response:
          format: text
          success: false
          path: "$"
          fields: { lyrics: "$" }
```

这里搜索时不传 `n`，选歌时才传。`br: "SQ"` 请求无损音质，实际返回看接口是否提供该音质。

2026-11-23 实测列表在 `data.items`，官方示例则把列表直接放在 `data`。`[data.items, data]` 表示先试前一个位置，没有再试后一个。即使请求了 `limit: 10`，实测仍返回了 20 首；插件按实际列表显示，不假定接口一定遵守数量。

接口说明：[酷我](https://docs.oiapi.net/apis/legacy-kuwo)、[咪咕](https://docs.oiapi.net/apis/legacy-migu_music)。真实返回与示例不同时，先核对实际返回。

### 保存后怎么验证

1. 首次更新代码后重启机器人；后续只修改配置，保存后会重新读取。
2. 发送 `#点歌酷我 晴天` 或 `#点歌咪咕 晴天`。
3. 开启多选时，看到列表后发送 `#听1`。关闭多选时会自动选第一首。
4. 列表保留 60 秒。修改配置后请重新搜索，再选歌，旧列表仍使用搜索当时的接口配置。

## 3. 接新接口：把 curl 翻译成配置

### 列表时长

搜索列表映射了 `fields.duration`，有有效时长的歌曲就会显示，缺失时留空，没有单独开关。秒、毫秒与路径写法见第 4 节“列表时长怎么配”。

### 选歌后的唱片与歌词

发送 `#听1` 后，机器人会展示所选歌曲的唱片图，音频照常发送。短歌词排在唱片旁；整首歌词排成下方双栏歌页，长句自动换行，不再只取前六行。没有歌词就展示唱片版。关闭多选时，自动选中的第一首也使用这个样式。

唱片图从这首歌的封面取色；搜索列表、帮助、设置和状态图仍从随机背景取色。

歌词已经包含在搜索或选歌结果里时，在对应接口的 `response.fields` 加上对照：

```yaml
response:
  fields:
    album: album
    lyrics: [lrc.lyric, lyric, lyrics]
```

`album` 是专辑名，`lyrics` 是歌词。左边这两个名字保持不变，右边填对方接口里的字段位置。歌词可以是 LRC、逐字时间标签、普通多行文字，或每行带 `text` / `content` 的数组。

搜索和选歌返回的位置不一样时，分别配置，仍然用同一张字段对照表：

```yaml
search:
  response:
    path: data.items
    fields:
      album: albumName
      duration: { path: seconds, unit: s }
select:
  response:
    path: data
    fields:
      album: album.name
      lyrics: [lrc.lyric, lyric, lyrics]
      duration: { path: durationMs, unit: ms }
```

这是添加到已有接口条目里的片段。搜索时读取 `albumName` 和秒数；选歌后读取 `album.name`、歌词和毫秒数。公共 `response.fields` 同时供两步使用，`search.response.fields`、`select.response.fields` 只覆盖各自步骤。

选歌返回了新专辑、新时长或歌词，就更新歌曲信息；选歌没返回这些字段，就保留搜索时已有的信息。只在选歌后取得时长时，搜索列表仍然留空，唱片图才显示时长。图片里有没有这三项，都由接口字段决定，不需要另外开设置开关。

对方用自定义的歌词行数组，例如 `captions: [{ sentence: "第一行" }]`，也能用配置整理成多行文字：

```yaml
select:
  response:
    fields:
      lyrics: { path: captions, itemPath: sentence, join: "\n" }
```

歌词需要另请求一个网址时，在同一个接口条目里加 `lyrics`，和 `search`、`select` 平级。例如，一个接口按歌曲 ID 返回 `data.lyric`：

```yaml
lyrics:
  request:
    url: https://music.example/lyrics
    method: GET
    timeout: 4000
    json: null
    query: { id: "${song.id}" }
  response:
    format: json
    success: { path: code, equals: 0 }
    path: data
    fields:
      lyrics: lyric
```

把示例网址、参数名和返回路径换成实际值。`json: null` 清掉公共 POST 请求体；有公共查询参数要省略时，也在这里设为 `null`。已有歌词时，不再请求这个网址。

对方直接返回 LRC 文本时，改用 `response: { format: text, success: false, path: "$", fields: { lyrics: "$" } }`。独立歌词的字段同样支持候选路径、`from: root`、`itemPath`、`join`、`trim`、`template` 和 `default`。请求参数的合并方式与搜索、选歌相同。

选歌结果直接给了歌词网址时，先在 `select.response.fields` 或公共字段中记录，再请求这个网址：

```yaml
response:
  fields:
    lyricUrl: lrcUrl
lyrics:
  request:
    url: "${song.lyricUrl}"
    method: GET
    json: null
  response:
    format: text
    success: false
    path: "$"
    fields: { lyrics: "$" }
```

咪咕默认配置采用这个方式，直接使用所选歌曲的 `lrcUrl`。2026-11-25 核对的样本中，歌词网址能读取 LRC，选歌时长为 `00:04:30`；该样本没返回专辑名，唱片图就省略专辑。歌词请求失败会展示唱片版，图片生成失败也不影响音频发送。

### 查看帮助、设置与 API 状态

| 命令 | 用途 | 权限 |
| --- | --- | --- |
| `#音乐帮助` | 查看点歌命令帮助图 | 所有人 |
| `#音乐设置` | 查看生效设置和默认接口 | 主人 |
| `#音乐测试` | 测试全部已配置接口 | 主人 |
| `#音乐测试 酷我 稻香` | 指定平台及关键词；也可用接口 ID | 主人 |
| `#音乐测试 全部 稻香` | 使用指定关键词测试全部接口 | 主人 |
| `#音乐状态` | 查看上次检测的状态图，不发新请求 | 主人 |

测试默认关键词为“晴天”。同时最多检测两个接口，每轮至少间隔 60 秒。状态会区分“未检测”“音频可访问”“待确认”“检测失败”，并显示检测时间、耗时和失败阶段。修改接口配置后，旧结果会标为未检测；重启也会清空结果。

“音频可访问”表示这首样本歌通过了搜索、选歌和音频响应检查。测试读取音频响应头后关闭连接，不下载整首歌；HTML 登录页、空列表等标为“待确认”。

### 接入自建 KuGouMusicApi / music-together

插件提供两份**默认不启用**的配置样例：

| 文件 | 对接服务 | 平台 |
| --- | --- | --- |
| `config/examples/kuGouMusicApi.yaml` | MakcRe/KuGouMusicApi | 酷狗 |
| `config/examples/music-together.yaml` | LiuYunLingNai/music-together | 网易云、QQ、酷狗、酷狗概念版、哔哩哔哩 |

先运行自己的服务，再把样例里所有 `127.0.0.1:3000` 或 `127.0.0.1:3001` 换成**机器人能访问**的地址。这些端口只是示例；机器人和接口不在同一台机器时，不能照抄 `127.0.0.1`。

把需要的平台条目合并到本地 `api.yaml` 的 `apis`，再修改对应的 `default_api`。同平台列表会整体覆盖默认列表，想保留旧接口就把它们一起保留。不要把整份样例直接追加到文件底部，造成重复顶层键。

music-together 样例中的 `&togetherResponse` / `*togetherResponse` 是 YAML 的“定义一次、后面复用”。只复制单个平台时，也要带上它引用的定义，或把引用展开为实际内容。

新增平台还需在 `config/config/aliases.yaml` 增加对应键，例如：

```yaml
aliases:
  kugou_concept: [酷狗概念版]
  bilibili: [哔哩哔哩, B站]
```

KuGou 样例把搜索返回的 hash、专辑 ID 交给 `/song/url`，不是把列表序号当歌曲 ID。专辑名 `album` 与专辑 ID `albumId` 分开保存；播放接口只给 URL 时，保留搜索得到的专辑名和秒数。原文歌词可映射 `decodeContent`，但 KuGou 的 `/lyric` 下载还需要歌词 ID 和 `accesskey`，不能直接拿歌曲 hash 当歌词 ID。

music-together 样例保存 `album`、`duration` 和 `lyricId`，使用返回的 `source`、`urlId` 请求播放地址，再用 `source`、`lyricId` 请求 `/api/music/lyric`。网易云、QQ、酷狗、酷狗概念版复用这份歌词配置；哔哩哔哩保留视频元数据，不添加没有歌词来源的请求。QQ 的上游平台名为 `tencent`。

需要登录时，请按自建服务文档配置 Cookie 或认证头，可用 `${env.MUSIC_COOKIE}` 等环境变量。不要将私人 Cookie 写进样例并提交。会员歌曲、视频流代理、登录限制仍由上游服务决定。

这些样例已按上游代码和返回结构验证映射，但**没有用户自建实例的联网验证**；配置后用 `#音乐测试 平台名` 检查实际连接。

帮助、设置、状态和歌曲列表共用 art-template 外壳。需要制作新页面，见 [渲染模板说明](./渲染模板.md)。

`curl` 是请求接口的命令。服务方给了 curl 示例，就按这张表拆开：

| curl 中的内容 | 配置写在哪里 |
| --- | --- |
| `https://...` | `request.url` |
| `-X POST` | `request.method: POST` |
| URL 里的 `?name=晴天` | `request.query` 下写 `name: "${keyword}"` |
| `-H "Authorization: Bearer ..."` | `request.headers` |
| `-H "content-type: application/json"` 加 JSON 数据 | 数据放 `request.json`，这个 Content-Type 会自动加 |
| `--data-urlencode "name=晴天"` | `request.form` 下写 `name: "${keyword}"` |
| `-F "name=晴天"` | `request.multipart`，目前只支持文字字段，不上传文件 |
| `--data-raw` 发送整段文字 | `request.body`，按接口要求填写 Content-Type |

例如下面两个片段意思相同。`music.example.com` 只是结构示例，不能拿它点歌：

```sh
curl -X POST https://music.example.com/search \
  -H "content-type: application/json" \
  -d '{"keyword":"晴天","limit":10}'
```

```yaml
request:
  url: https://music.example.com/search
  method: POST
  json:
    keyword: "${keyword}"
    limit: 10
```

不要手工把关键词拼到 `?keyword=` 后面。放进 `query`，空格、中文和 `&` 会自动处理。

### 变量就是“运行时再填的空”

| 写法 | 会填入什么 |
| --- | --- |
| `${keyword}` | 搜索关键词，保留中间的空格 |
| `${number}` | 选歌序号：第一首是 `1`；搜索请求时是 `0` |
| `${index}` | 从零开始的序号：第一首是 `0`，第二首是 `1`；搜索请求时是 `0` |
| `${song.id}` | 搜索时记录的歌曲 ID，通常用于选歌请求 |
| `${song.hash}` 等 | 你在 `fields` 中另外记录的数据 |
| `${env.MUSIC_API_KEY}` | 机器人进程的环境变量，适合保存密钥 |

完整单变量保留原类型：`n: "${number}"` 即使有引号，发到 JSON 中仍是数字。固定写 `br: "1"` 则始终是文字。

遇到要求特定类型的接口，可明确转换：

```yaml
request:
  url: https://music.example.com/play
  json:
    n: "${number|string}"
    id: "${song.id|number}"
    offset: "${index}"
    enabled: "${song.enabled|boolean}"
```

- `|string`：把文字、数字或布尔值变成文字，例如 `2` 变成 `"2"`。
- `|number`：把数字文字变成数字；空白、对象、数组和非数字会报错。
- `|boolean`：只接受 `true` / `false`、`1` / `0` 及它们的文字形式，不把 `"false"` 当成真。
- `|json`：把对象或数组变成 JSON 文字，适合接口要求把复杂筛选条件放在一个 query 参数里。

一次变量只支持一个转换。它不是 JavaScript，不支持 `${number - 1}`，需要零起始序号就用 `${index}`。

### 请求格式怎么选

四种请求体 **一次只能选一种**，但是都能搭配 `query` 和 `headers`：

| 配置项 | 用途 |
| --- | --- |
| `json` | 最常见，支持对象、嵌套数组、数字、布尔值和 null |
| `form` | 普通表单，编码为 `application/x-www-form-urlencoded` |
| `multipart` | 分块表单 `multipart/form-data`，只发文字，不读取或上传本地文件 |
| `body` | 一整段原始文字，不替你拼接或解析内容；Content-Type 按服务方要求设置 |

分块表单例子：

```yaml
request:
  url: https://music.example.com/search
  multipart:
    keyword: "${keyword}"
    tag: [live, lossless]
```

原始文字例子：

```yaml
request:
  url: https://music.example.com/search
  headers:
    Content-Type: text/plain; charset=utf-8
  body: "${keyword}"
```

有请求体时默认 POST，否则默认 GET。也可明确写 POST、PUT、PATCH 或 DELETE；GET 不允许请求体。

`query`、`form`、`multipart` 的数组会发成重复参数，如 `tag=live&tag=lossless`。它们不接受嵌套对象；需要对象时改用 JSON，或用 `|json` 转成文字。

这些参数中的 `null` 表示不发送；`0`、`false`、`""` 仍会发送。JSON 内部的 `null` 则会原样发送。

JSON 和表单会自动设置 Content-Type。分块表单还需要一个分隔标记 `boundary`，插件会生成完整 Content-Type，并替换你手写的该请求头，不要自己拼 boundary。

### 密钥、请求头和超时

```yaml
request:
  url: https://music.example.com/search
  headers:
    Authorization: "Bearer ${env.MUSIC_API_KEY}"
    Referer: https://music.example.com/
  query:
    keyword: "${keyword}"
  timeout: 20000
```

`timeout` 单位是毫秒，`20000` 就是 20 秒。默认 15 秒，允许 1～600000。

环境变量要在启动机器人前设置，改完后重启。缺少变量会报错，不会偷偷把 `undefined` 发给接口。接口要求密钥在 query 或 JSON 中时，将变量放到相应位置；Cookie 也可写在 `headers`。不要把账户密码写进 URL。

## 4. 看一段返回 JSON，写出字段位置

JSON 是一种数据格式：`{}` 包住一组字段，`[]` 包住一个列表。假设搜索接口返回：

```json
{
  "code": 1,
  "data": {
    "tracks": [
      {
        "trackId": "A12",
        "name": "晴天",
        "artists": [{"name": "歌手甲"}, {"name": "歌手乙"}],
        "album": {"image": "https://img.example.com/cover.jpg"}
      }
    ]
  }
}
```

先找列表，再从每首歌里找字段：

```yaml
response:
  success: { path: code, equals: 1 }
  path: data.tracks
  fields:
    id: trackId
    title: name
    artist: { path: artists, itemPath: name, join: " / " }
    cover: album.image
```

逐行理解：

- `success`：只有完整返回里的 `code` 等于数字 `1`，才继续。
- `path: data.tracks`：把这一层的列表交给插件。
- `title: name`：插件要歌名 `title`，从每首歌的 `name` 里取。**不要再写 `data.tracks.name`。**
- `artists` 是对象列表，`itemPath: name` 取出每个对象的名字，再用 ` / ` 拼起来。

### 插件认识哪些字段

| 字段 | 用来做什么 |
| --- | --- |
| `id` | 歌曲 ID，按 ID 请求播放时需要；保留原始数字或文字类型 |
| `title` | 歌名，搜索时必须有 |
| `artist` | 歌手，缺少时界面显示“未知歌手” |
| `album` | 专辑名，用在选歌后的唱片图；专辑对象写到名称那一层，例如 `album.name` |
| `cover` | 封面，可省略；列表缺图时使用无封面样式 |
| `duration` | 歌曲时长，有有效值就显示；没返回或没映射时留空 |
| `lyrics` | 歌词，搜索和选歌都能映射；独立歌词请求也使用这个字段 |
| `lyricUrl` | 记录歌词网址，供 `lyrics.request.url` 使用；填写它不会自动下载 |
| `url` | 真正的音频地址，播放时必须是 HTTP/HTTPS |
| `link` | 点分享卡片后打开的页面，不是音频；没填时使用音频地址 |

还可以增加 `hash`、`albumId`、`contentId` 等字段，选歌时用 `${song.hash}` 等变量带回接口。

### 列表时长怎么配

在歌曲列表的 `response.fields` 中映射时长。比如每首歌返回 `time: "269"`：

```yaml
search:
  response:
    path: data.tracks
    fields:
      title: name
      artist: singer
      duration: time
```

默认单位是秒，`269` 显示为 `4:29`。接口返回毫秒时，写成：

```yaml
duration:
  path: duration
  unit: ms
```

也支持 `4:29`、`1:02:03`、`4分29秒` 这类时长。每首歌独立判断：有有效值就显示，缺失、空值、零和无法识别的值留空。

时长由 API 字段决定，音乐设置中没有时长开关。只有选歌响应返回时长时，搜索列表保持留空，选歌图显示该时长。搜索返回秒、选歌返回毫秒时，在两步各自的 `fields.duration` 写对应 `unit`，不要把同一数值重复除以 1000。

### 常见路径写法

| 写法 | 含义 |
| --- | --- |
| `data.items` | `data` 里面的 `items` |
| `data[0]` | `data` 数组中的第一项，第二项写 `[1]` |
| `$` | 当前整份数据 |
| `data["audio.url"]` | 字段名本身就叫 `audio.url`，中间的点不是层级 |
| `[album.cover, picture]` | 前一个位置没值，再试后一个 |

缺失、null、空字符串算“没值”；`0`、`false`、空数组算有值。空数组是合法的空搜索结果，不会继续尝试其他路径。这是简单属性路径，不支持 JSONPath 的 `*`、过滤表达式和递归查找。

### 字段不在歌曲里面，怎么办

默认从每首歌读取。字段放在返回的最外层时，加 `from: root`：

```yaml
response:
  path: data.tracks
  fields:
    title: name
    artist:
      from: root
      path: sharedArtist
```

这会读取整份返回的 `sharedArtist`，不是每首歌里的同名字段。`from` 只支持 `item`（默认）和 `root`。

### 去空格、去前缀、补默认值和完整链接

```yaml
fields:
  id:
    path: [id, rid]
    replace: { from: "MUSIC_", to: "" }
  title:
    path: name
    trim: true
    default: 未命名歌曲
  artist:
    path: artists
    itemPath: name
    join: " / "
    default: 未知歌手
  cover:
    path: image
    baseUrl: https://img.example.com/
  url:
    path: audio
    trim: true
    baseUrl: "${root.cdn}"
  link:
    path: jumpUrl
    template: "https://music.example.com/song/${song.id}"
```

- `trim`：去掉文字两端的空格，不删中间的空格。
- `replace`：按原样文字替换，例如 `MUSIC_123` 变成 `123`，不是正则表达式。
- `baseUrl`：把 `/music/a.mp3` 补成完整网址；基地址是 `https://cdn.example.com/`，结果就是 `https://cdn.example.com/music/a.mp3`。已完整的 HTTP/HTTPS 地址不会换域名。
- `template`：字段没值时，尝试按模板生成；缺少模板变量就不生成。
- `default`：字段和模板都没值时，使用固定备用值。

处理顺序是：取路径 → 拼数组 → 去两端空格 → 替换文字 → 补完整网址。模板和默认值也会做同样处理。`baseUrl` 可读取 `${root.cdn}` 这样的完整响应字段。

字段模板可以读取 `${item.trackId}`（当前原始歌曲）、`${root.requestId}`（完整返回）、`${song.id}`（已映射歌曲）以及请求变量。普通路径字段先读取；模板引用其他模板字段时，被引用的字段要写在前面。不支持循环依赖。

选歌结果缺少歌名、歌手或封面时，优先保留搜索时已有的信息，再考虑模板和默认值。**播放地址不沿用旧值**，有选歌请求就必须从这次结果得到新地址。

## 5. 按接口的玩法选择接法

### 搜索和播放使用不同网址，按 ID 播放

下面是一个完整结构。示例域名需换成你的服务地址：

```yaml
default_api:
  kuwo: my-music

apis:
  kuwo:
    - id: my-music
      name: 我的音乐接口
      request:
        headers:
          Authorization: "Bearer ${env.MUSIC_API_KEY}"
      search:
        request:
          url: https://music.example.com/search
          query:
            keyword: "${keyword}"
            limit: 10
        response:
          path: result.tracks
          fields:
            id: trackId
            title: name
            artist: { path: artists, itemPath: name }
            cover: album.image
      select:
        request:
          url: https://music.example.com/play
          form:
            id: "${song.id}"
            quality: lossless
        response:
          path: result
          fields:
            url: audio
```

播放接口只返回地址也没关系，歌名和封面从搜索结果保留。如果它把结果包在数组中，选歌的 `path` 可写成 `result[0]`。

### 搜索就返回音频，不需要再请求

在接口这一层写 `select: false`，或者不写 `select`。搜索的 `fields.url` 必须指向音频地址。

如果搜索只返回一个对象而不是列表，在 `search.response` 加 `single: true`，表示把它当成一首歌。

### 播放接口返回一行网址，不是 JSON

```yaml
select:
  request:
    url: https://music.example.com/play
    query: { id: "${song.id}" }
  response:
    format: text
    success: null
    path: "$"
    fields:
      url: "$"
```

这里的 `$` 表示整个文本内容。注意：公共 `fields` 仍会继承；如果公共字段也用 `$` 取歌名等信息，应在选歌里将那些映射设为 `null`。

### 不止一个成功码

```yaml
response:
  success:
    path: code
    in: [0, 200]
  message: message
```

`in` 表示列表里的任意值都算成功，不能同时写 `equals`。比较时区分数字 `1` 和文字 `"1"`；如果服务方确实混用，两者都写进 `in`。没有业务状态码就不写 `success`。

`success.path` 和 `message` 总是从完整返回读取，不受 `response.path` 影响。HTTP 失败或业务码不成功时，插件会报错，不会继续播放。

## 6. 公共配置怎么复用

接口一级的 `request` / `response` 是公共项。`search` 和 `select` 只写各自不同的部分。

| 配置 | 合并规则 |
| --- | --- |
| URL、method、timeout、响应 path、success 等 | 操作项整体覆盖公共项 |
| query、headers、对象形式的 json、form、multipart | 按参数名合并，同名用操作项；请求头不区分大小写 |
| 参数里的嵌套对象或数组 | 整个值替换，不一层层合并 |
| fields | 按字段名合并，同名字段的整条规则替换 |
| body | 原始文字整体替换 |

例如公共 JSON 中有 `msg`，选歌只加 `n`，最终两者都会发送。

换请求体类型时，记得取消旧的：公共用了 `json`，选歌想用 `form`，就在 `select.request` 同时写 `json: null` 和新的 `form`。`query`、`headers`、`form`、`multipart`、`body` 也能用整组 `null` 取消继承。

`search.response.fields` 里写 `cover: null`，表示搜索不映射封面；选歌仍可继承公共封面配置。`success: null` 可取消公共成功条件。JSON 参数内部的 null 仍是实际发送的 null，不能用它删除单个公共 JSON 参数；只属于某一步的参数，放进那一步即可。

变量可放在 URL、参数和请求头中；嵌套 JSON 也会展开。URL 片段里的变量会自动编码，整条 URL 只有一个变量时按完整网址使用。`link.template` 的插入值也会编码，普通文字模板不编码。query / form 不要提前手工编码。

## 7. 当前可用接口和默认选择

2026-11-24 检查后，默认配置和本地配置保留 **3 个平台、3 个接口**。以下接口均完成搜索、选歌和音频地址 HEAD 检查，音频返回 HTTP 200；没有下载整首音频或测试机器人实际发送。

| 平台键 | 接口 ID | 接法 |
| --- | --- | --- |
| `kuwo` | `oiapi-kuwo` | POST；搜索和选歌读取不同位置 |
| `migu` | `oiapi-migu` | POST；搜索不传 n，选歌传序号 |
| `bodian` | `xingzhige-bodian` | GET；搜索用 pagesize，选歌用 n |

默认点歌源 `config/config/config.yaml` 中的 `source` 已改为 `酷我`，因此直接发送 `#点歌 晴天` 不会再走失效的网易云接口。也可指定 `#点歌咪咕 晴天` 或 `#点歌波点 晴天`。

这次移除的 7 个接口均用“晴天”和“稻香”复测，结果一致：

| 移除的接口 | 当时的失败原因 |
| --- | --- |
| 星之阁 QQ、酷狗 | 返回 `code: -2000`，提示“此接口维护中” |
| 即点击用旧 QQ、旧网易云地址 | HTTP 404，当前配置地址不可用 |
| 龙珠 QQ、咪咕、5sing | HTTPS 证书过期，正常证书校验下请求失败 |

这不是说对应平台永久不可用，只表示这些具体接口目前不能用。平台别名仍保留，之后找到可用服务可以重新配置；没有接口的 QQ、网易云、酷狗、5sing 命令会明确提示未配置可用接口。

接口坏了，换 `default_api` 中对应平台的 ID，不要通过移动列表来切换。目前没有自动轮换失败接口的机制。

本地配置缺少某个平台时，使用默认配置；本地写了该平台，其接口列表就**整体替换**默认列表。因此，清理失效接口时要检查本地文件，不能只修改默认文件。

- `apis: {}` 表示接口列表都使用默认值；`apis: { kuwo: [] }` 表示禁用酷我接口。
- `default_api` 按平台合并。合并后没有指定 ID 才用列表第一项；指定了不存在的 ID 会报错。
- 同一平台的接口 ID 要唯一。`name` 是展示用名称，不参与选择。
- 已有平台新增接口不需要改别名。新增平台则还需要在 `config/config/aliases.yaml` 的 `aliases` 中配置平台和命令别名。

旧的 `requestparam` / `responseparam` 冒号串格式不再使用，也没有自动迁移。

## 8. 出错时，按这张表查

| 现象或提示 | 先检查 |
| --- | --- |
| YAML 解析失败 | 缩进是否一致、是否使用 Tab、同一层是否重复写了 `apis` |
| 没有可用接口 / default_api 未匹配 | 平台名、接口列表和 ID 是否对应 |
| 缺少模板变量 | 环境变量是否设置；搜索是否记录了选歌要用的 ID |
| 无法转换为 number / boolean | 原始值是否真能转成目标类型，不要只凭字段名判断 |
| 请求体不能同时配置 | 是否同时继承了 JSON，又写了 form 或 multipart |
| 接口返回失败 | 看接口的 message；核对成功码、请求参数、密钥和配额 |
| 未找到返回数据 | 对着实际返回，重新找 `response.path` |
| 搜索结果不是数组 | path 是否指向列表；单个对象要不要 `single: true` |
| 缺少歌名 | `fields.title` 是相对每首歌的路径，不是整份 JSON 的路径 |
| 没有返回播放地址 | 是否把歌曲网页当成音频；选歌是否真的返回了 url |
| baseUrl / 地址格式错误 | 相对路径是否补了 HTTP/HTTPS 基地址 |
| 没有找到相关歌曲 | 接口成功返回空列表，换关键词试试 |
| 超时 / HTTP 错误 | 网络、接口地址、请求方法或服务本身是否异常 |

**配置能适配的是接口差异，不能修好远程服务器。** 这套方案覆盖常见 HTTP + JSON / 纯文本接口，不是任意接口执行器：不解析 XML / JSONP，不上传文件，不执行脚本，也不处理多步登录、验证码、动态签名或音频解密。

接入时先确认真实请求能成功，再写路径和字段。这样能分清“配置没填对”和“接口本身不可用”。
