# 百度贴吧 · 只看楼主提取器

把一个百度贴吧帖子里的**楼主楼层**按顺序提取出来：文字、图片、图片编号、时间、楼层信息一起导出为 Markdown、HTML、TXT 和 JSON。

> 适合保存教程、连载、攻略、记录贴等“楼主持续更新”的内容。默认只读取公开帖子，不抓取评论区的楼中楼。

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D4)
![Dependencies](https://img.shields.io/badge/核心依赖-无-2ea44f)

---

## 功能

- **只看楼主**：请求时带 `lz=1`，落地后再按 `author_id` 过滤一次，双重保证不会混入其他吧友的回复。
- **图文严格按原顺序**：接口返回的 `content` 是有序内容块，文字、图片、链接按出现顺序写入文档；图片全局编号为 `001`、`002`……
- **保留真实图片格式**：按文件头识别 JPG / PNG / GIF / WebP / BMP / AVIF，不依赖 URL 后缀。
- **自动翻页**：读取 `total_page`，逐页抓取，默认页间间隔 0.8 秒，避免高频请求。
- **图片容错**：原图下载失败时自动尝试 `big_cdn_src` / `cdn_src`；全部失败也不会中断，文档里保留原图链接并在 `metadata.json` 记录原因。
- **多种导出**：
  - `article.md`：适合 Obsidian、Typora、VS Code 预览；
  - `article.html`：自带样式、响应式、可离线打开；
  - `article.txt`：纯文字备份；
  - `metadata.json`：结构化楼层、图片清单、统计信息。
- **图形界面 + 命令行**：双击 `启动.bat` 使用 GUI，也可以用 `run.py` 批量/脚本调用。
- **安全验证兜底**：可选浏览器模式，打开本机 Chrome/Edge，手动完成一次百度验证后继续提取。
- **零第三方依赖**：核心功能只用 Python 标准库和 Windows 自带的 `curl`。

---

## 环境

- Windows 10 / 11
- Python 3.10 或更高版本
- `curl`（Windows 10 1803 之后系统自带；程序在缺少 curl 时会退回 `urllib`）

检查环境：

```bat
py --version
curl --version
```

核心功能不需要 `pip install`。只有浏览器模式需要额外安装 Playwright：

```bat
py -m pip install -r requirements-browser.txt
```

> 程序会优先调用本机已安装的 Chrome / Edge，通常不需要再执行 `playwright install`。

---

## 快速开始

### 方式一：图形界面

双击 `启动.bat`，或：

```bat
py app.py
```

1. 粘贴帖子链接（也可以直接粘贴包含链接的整段分享文本）；
2. 选择保存位置；
3. 按需勾选“下载图片”“打包 ZIP”；
4. 点击“开始提取”。

### 方式二：命令行

```bat
py run.py "https://tieba.baidu.com/p/8535062401"
```

指定输出目录并打包：

```bat
py run.py "https://tieba.baidu.com/p/8535062401" -o D:\exports --zip
```

不下载图片，只在文档里保留原图链接：

```bat
py run.py "https://tieba.baidu.com/p/8535062401" --no-images
```

遇到百度安全验证时，使用浏览器模式：

```bat
py run.py "https://tieba.baidu.com/p/8535062401" --browser
```

浏览器窗口打开后，如果出现滑块/拼图验证，请手动完成；程序会等待验证通过后继续。

---

## 命令行参数

| 参数 | 说明 |
| --- | --- |
| `url` | 帖子链接、含链接的分享文本，或纯数字 tid |
| `-o, --output` | 输出根目录，默认当前目录 |
| `--cookie` | 可选 Cookie 字符串，例如 `"BDUSS=..."`；公开帖通常不需要 |
| `--no-images` | 不下载图片，只保留原图链接 |
| `--zip` | 导出完成后打包 zip |
| `--force` | 同名输出目录已存在时先删除再写入 |
| `--max-pages` | 最多读取页数，默认 200 |
| `--delay` | 翻页间隔秒数，默认 0.8 |
| `--timeout` | 单次请求超时秒数，默认 30 |
| `--retries` | 网络失败重试次数，默认 3 |
| `--browser` | 使用本机 Chrome/Edge，绕过安全验证 |
| `--headless` | 浏览器无头模式；遇到验证时无法手动完成，一般不要用 |
| `--wait` | 浏览器模式等待手动验证的秒数，默认 180 |
| `--open` | 完成后打开输出文件夹 |

示例：

```bat
py run.py "https://tieba.baidu.com/p/8535062401?see_lz=1" --zip --open
```

---

## 输出结构

每次提取会创建一个独立目录，目录名来自“帖子标题_tid”：

```text
exports/
└─ 考研的友友看过来了_8535062401/
   ├─ article.md          # Markdown 正文
   ├─ article.html        # 带样式的离线网页
   ├─ article.txt         # 纯文本
   ├─ metadata.json       # 结构化数据、图片清单、统计
   └─ images/
      ├─ 001.jpg
      ├─ 002.png
      └─ 003.webp
```

`article.md` 大致长这样：

```markdown
# 帖子标题

> **贴吧**：某某吧　**楼主**：某某
> **来源**：<https://tieba.baidu.com/p/1234567890>
> **发布时间**：2026-01-01 12:00　**回复数**：42　**楼主楼层**：8　**图片**：3
> **提取时间**：2026-01-02 12:00　**范围**：只看楼主

---

## 第 1 楼 · 首楼 · 2026-01-01 12:00

正文第一段……

![图片 001](images/001.jpg)

正文第二段……

---
```

`metadata.json` 中每一张图片都有：

```json
{
  "index": 1,
  "floor": 1,
  "source_url": "https://tiebapic.baidu.com/...",
  "alternate_urls": ["https://tiebapic.baidu.com/..."],
  "filename": "images/001.jpg",
  "downloaded": true,
  "skipped": false,
  "error": ""
}
```

---

## 实现说明

贴吧 PC 端现在是一个单页应用，传统的 `div.l_post` 页面源码不一定还能直接拿到。本项目直接调用它当前使用的接口：

```text
POST https://tieba.baidu.com/c/f/pb/page_pc
```

关键参数：

```text
kz=<tid>
pn=<页码>
lz=1          # 只看楼主
r=2
subapp_type=pc
_client_type=20
sign=<MD5 签名>
```

签名规则来自贴吧 PC 前端：

```text
raw = 按 key 升序拼接的 "k=v" 字符串
sign = md5(raw + "36770b1f34c9bbf2e7d1a99d2b82fa9e")
```

拿到 JSON 后：

1. 首楼的 `first_floor` + 每页的 `post_list` 合并；
2. 以首楼 `author_id` 作为楼主 id，过滤掉其他作者；
3. 按 `content` 数组顺序解析 `type=0` 文字、`type=3` 图片、链接/视频等；
4. 按楼层顺序导出，图片在导出阶段全局编号并下载。

> 这是非官方接口，百度可能随时调整参数或签名。如果某天突然报 `110001`，通常意味着接口规则变了；可以先用浏览器模式，或更新项目。

---

## 常见问题

### 1. 提示“百度安全验证”/接口返回网页而不是 JSON

当前网络 IP 被百度要求验证。推荐：

```bat
py run.py "帖子链接" --browser
```

在打开的浏览器窗口里完成验证，程序会自动继续。不要加 `--headless`，否则看不到验证窗口。

### 2. 提示 `110001` / 签名错误

先确认项目是最新版本；如果仍然失败，使用 `--browser` 模式作为兜底。该模式让贴吧自己的前端环境发请求，不依赖 Python 计算出的签名被服务端接受。

### 3. 图片 403 / 下载失败

贴吧图片链接带时效签名（`tbpicau`），过期后会 403。请尽量在提取后立即保存；本项目也会自动尝试 `big_cdn_src` 和 `cdn_src` 备用地址。

### 4. 为什么有些楼层没有被提取？

- 该楼层不是楼主发的；
- 楼层被系统折叠/吞掉，接口没有返回内容；
- 帖子需要登录或已被删除；
- 楼主在“楼中楼”里的回复不属于独立楼层，本项目不抓取评论。

### 5. 能不能提取其他吧友的回复？

本项目定位就是“只看楼主”，默认 `lz=1`。如需全帖，可以修改 `tieba_extractor/api.py` 中的 `lz` 参数，并自行调整过滤逻辑；请遵守贴吧规则。

### 6. 图片很多时很慢？

图片是逐张下载的，默认每张间隔 0.15 秒。可以用 `--no-images` 先快速导出文字，或根据网络情况调整代码中的 `image_delay`。

---

## 项目结构

```text
Tieba-LZ-Extractor/
├─ tieba_extractor/
│  ├─ api.py             # page_pc 接口、翻页
│  ├─ browser_client.py  # 可选浏览器模式
│  ├─ cli.py             # 命令行
│  ├─ exporter.py        # 图片下载与四种格式导出
│  ├─ gui.py             # Tkinter 图形界面
│  ├─ http_client.py     # curl / urllib 双后端
│  ├─ models.py          # Thread / Post / ContentBlock
│  ├─ parser.py          # JSON -> 数据模型，只看楼主过滤
│  ├─ service.py         # 提取流程编排
│  ├─ signer.py          # PC 接口签名
│  ├─ urls.py            # tid 解析
│  └─ utils.py           # 文件名、时间、图片格式工具
├─ tests/                # 标准库 unittest，离线可跑
├─ app.py                # GUI 入口
├─ run.py                # CLI 入口
├─ requirements.txt
├─ requirements-browser.txt
├─ 启动.bat
└─ 命令行提取.bat
```

---

## 测试

```bat
py -m unittest discover -s tests -v
```

测试覆盖：

- 贴吧签名（含真实抓包向量）；
- 多种链接/tid 解析；
- 多页 JSON 合并、只看楼主过滤、图文顺序；
- 图片格式识别、编号、下载成功/失败/跳过；
- Markdown / HTML / JSON / ZIP 输出；
- curl 响应解析。

---

## 免责声明

- 本项目仅用于备份**公开帖子**中楼主自己的内容，方便离线阅读。
- 请遵守百度贴吧用户协议、robots 规则及内容版权；不要高频抓取、不要用于商业转载。
- 图片和文字版权归原作者所有，转载请先获得授权。
- 接口为非官方接口，可能随百度改版失效；请勿将本项目用于绕过访问控制或批量采集。
