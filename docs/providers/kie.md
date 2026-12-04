# KIE 供应商

KIE 通过 `reelkit kie …` 接入，使用独立服务 `https://api.kie.ai` 与
`KIE_API_KEY`，永远不会读取 `METASO_API_KEY`。公共选项（`--api-key`、
`--base-url`、`--timeout`）放在**末级命令之后**。

## GPT Image 2 / 2.5

```bash
# 离线检查：不需要 Key，不发网络请求
reelkit kie create --prompt '一只戴墨镜的橘猫' --dry-run
reelkit kie create --json examples/kie-image-edit.json --dry-run

export KIE_API_KEY='你的 KIE API Key'
reelkit kie models
reelkit kie schema gpt-image-2-text-to-image
reelkit kie balance

# 确认费用后提交、等待并下载（会收费）
reelkit kie create --prompt '电影感城市夜景' \
  --resolution 2K --ratio 16:9 --output city.png

# --image 可重复，自动选用 image-to-image 模型；素材必须是公开 URL
reelkit kie create --prompt '保留人物，把背景改成雪山' \
  --image https://example.com/person.png --resolution 1K \
  --background transparent --output edited.png

reelkit kie query TASK_ID
reelkit kie wait TASK_ID --interval 3 --wait-timeout 300
reelkit kie download TASK_ID --wait --output image.png
```

模型标识为 `gpt-image-2-text-to-image`、`gpt-image-2-image-to-image`，
可用 `--model` 显式指定。请求形状与秘塔不同：
`{"model": "...", "input": {...}, "callBackUrl": "..."}`。
支持 `--prompt-file`、完整请求 `--json` 与 `--callback-url`；原始 JSON
不与生成参数合并。回调选项只提交 URL，不提供回调服务器。

| 参数 | 规则 |
| --- | --- |
| `prompt` | 非空，最多 20,000 字符；所有型号必填 |
| `input_urls` / `--image` | 最多 16 个公开 HTTP(S) 图片 URL，仅图生图模型支持 |
| `resolution` / `--resolution` | `1K` / `2K` / `4K`；参数模式默认发送 `1K` |
| `aspect_ratio` / `--ratio` | GPT Image 2 支持 `auto`、`1:1`、`3:2`、`2:3`、`4:3`、`3:4`、`5:4`、`4:5`、`16:9`、`9:16`、`2:1`、`1:2`、`3:1`、`1:3`、`21:9`、`9:21` |
| `background` / `--background` | `transparent` / `opaque` / `auto`，仅 `1K` 支持；`2K`/`4K` 必须省略 |

GPT Image 2 的 `2K` 不支持 `5:4`、`4:5`、`3:1`、`1:3`、`9:21`；
`4K` 不支持 `3:1`、`1:3`、`9:21`。没有素材上传、输出数量、质量、图片格式
或压缩参数，格式以服务端结果为准。

公开 schema 未把 `input_urls`、`resolution` 列为必填，所以原始 JSON 不会被
强制补写；官方说明建议显式设置分辨率，编辑应提供参考图。未设置分辨率时，
本地组合校验按文档默认 `1K` 检查，最终由服务端解释。

### GPT Image 2.5：Flare / Sunburst

| 系列 | 文生图 | 图生图 |
| --- | --- | --- |
| Flare | `gpt-image-2-5-flare-text-to-image` | `gpt-image-2-5-flare-image-to-image` |
| Sunburst | `gpt-image-2-5-sunburst-text-to-image` | `gpt-image-2-5-sunburst-image-to-image` |

```bash
reelkit kie create --model gpt-image-2-5-flare-text-to-image \
  --prompt '电影风格城市海报' --resolution 4K --ratio 21:9 --dry-run

reelkit kie create --model gpt-image-2-5-sunburst-image-to-image \
  --prompt '保留商品主体，设计高级电商海报' \
  --image https://example.com/product.png --resolution 1K --ratio 9:8 --dry-run

reelkit kie create --json examples/kie-image-25-edit.json --dry-run
reelkit kie schema gpt-image-2-5-flare-image-to-image
reelkit kie models --query gpt-image-2-5
```

2.5 **不会自动升级默认型号**：必须用 `--model` 或完整 JSON 显式选择。
不指定时仍用 GPT Image 2，并根据是否提供 `--image` 选择文生图或图生图；
显式选 2.5 时由调用方自己选择对应的完整型号。

2.5 的画幅为 `auto`、`1:1`、`3:2`、`2:3`、`4:3`、`3:4`、`16:9`、`9:16`、
`21:9`、`27:16`、`16:27`、`9:8`、`8:9`；最后四种仅支持 `1K`，其余三种分辨率
都可用。`background` 同样仅 `1K` 支持；提示词上限 20,000 字符、参考图最多 16 张。
校验按型号隔离，不会把 GPT Image 2 的额外画幅沿用到 2.5。
图生图文档的 `x-apidog-enum` 是展示元数据，含旧画幅；实际范围以 OpenAPI
的 `enum` 为准。

## Sounds：音效与循环音频

依据 [Generate Sounds 接口](https://docs.kie.ai/suno-api/generate-sounds)，
适合音效、氛围与循环背景音频，不是完整歌曲生成。

```bash
reelkit kie sounds --prompt 'Warm ambient synth loop' \
  --sound-model V6 --loop --tempo 100 --key Am --dry-run

reelkit kie models --query ai-music-api/sounds
reelkit kie schema ai-music-api/sounds
reelkit kie balance
reelkit kie sounds --prompt 'Warm ambient synth loop' \
  --loop --output sound.mp3 --wait-timeout 900
reelkit kie download TASK_ID --wait --output second.mp3 --result-index 1
```

- `--prompt-file` 可替代 `--prompt`，提示词最多 500 字符。
- `--sound-model` 默认 `V6`，可选 `V5`、`V5_5`、`V6`、`V6_MINI`、`V6_WILD`
  （以实时 schema 与账户可用性为准）。
- 可选 `--loop`、`--tempo`（1–300 BPM）、`--key`（如 `Am` 或 `Any`）、
  `--grab-lyrics`、`--callback-url`。
- 声音任务默认最多等待 900 秒；结果在 `response.data[].audio_url`，
  用零基 `--result-index` 选择。

## 提交前后的安全检查

真实创建会按以下顺序执行，任何一步失败都不会提交：

1. 本地校验请求体（型号、字段、枚举、长度）。
2. `GET /api/v1/models?q=…` 确认型号在实时目录中唯一存在。
3. `GET /api/v1/models/{model}/schema` 获取实时 OpenAPI，检查支持的 POST 路径、
   必填字段、已提供字段的枚举与字符串/数组长度限制。这不是通用 OpenAPI 校验器；
   遇到不支持的备选输入结构会阻止提交。
4. `GET /api/v1/chat/credit` 查询余额；余额为零则阻止提交。
5. stderr 打印目录价格文案；价格不自动换算，余额检查不保证够付，实际扣费以服务端为准。

目录与 schema 请求共享至少 1.1 秒的进程内间隔；创建请求**不自动重试**。
多进程共用同一账户时仍需自行协调发现接口的限流。

## 响应与任务

HTTP 200 也要检查响应体 `code == 200`，之后才读 `data`。
轮询使用 `data.taskId`（不是 `recordId`），状态为
`waiting` / `queuing` / `generating` / `success` / `fail`。
默认每 3 秒查询、最多 300 秒；超时或中断不取消已提交任务。
结果优先读 `data.response.resultUrls`，没有 `response` 时解析 `resultJson`。
stdout 保留原始响应与计费元数据；多个结果时下载默认取第一个，
用 `--result-index` 选择其他结果，越界报错。
CDN 下载不携带 Key、不覆盖文件。媒体保存 14 天，任务记录保存 2 个月。

## Python 调用

```python
import os
from reelkit import KieClient

client = KieClient(os.environ["KIE_API_KEY"])
created = client.create(
    {
        "model": "gpt-image-2-text-to-image",
        "input": {"prompt": "An orange cat", "resolution": "1K", "aspect_ratio": "1:1"},
    }
)
finished = client.wait(created["data"]["taskId"])
client.download(finished["data"], "cat.png")
```

## 实现依据与验证状态

- [文生图 OpenAPI](https://docs.kie.ai/market/gpt/gpt-image-2-text-to-image)、
  [图生图 OpenAPI](https://docs.kie.ai/market/gpt/gpt-image-2-image-to-image)、
  [2.5 Flare 文生图](https://docs.kie.ai/market/gpt/gpt-image-2-5-flare-text-to-image)、
  [2.5 Flare 图生图](https://docs.kie.ai/market/gpt/gpt-image-2-5-flare-image-to-image)、
  [2.5 Sunburst 文生图](https://docs.kie.ai/market/gpt/gpt-image-2-5-sunburst-text-to-image)、
  [2.5 Sunburst 图生图](https://docs.kie.ai/market/gpt/gpt-image-2-5-sunburst-image-to-image)、
  [任务查询](https://docs.kie.ai/market/common/get-task-detail)。
- 2026-11-26：用更新后的凭证经 CLI 完成 GPT Image 2.5 Flare 文生图单张 1K 的
  真实生成、轮询与 PNG 下载，任务成功并消耗 3 积分。其他型号尚未逐一真实生成验证。
- 2026-11-29：`V6` Sounds 完成一次真实生成，轮询并下载两条 MP3，消耗 2.5 积分；
  音频内容是否符合提示词仍需试听确认。
- 产品页面仍可能返回区域限制提示；接口可用性以当前账户与服务政策为准。
  使用前须在服务允许的地区自行配置有效凭证，本工具不绕过访问限制。
