# 秘塔 Metaso 供应商

调用秘塔的 `/api/minimax/v2` 接口（[H3 页面](https://metaso.cn/minimax-h3)右上角 API 面板），
不是 MiniMax 官方域名。凭证为 `METASO_API_KEY`。

已按 2026-11-26 页面核对：支持 H3、Seedance 2.0 Mini/Fast/标准版、Seedance 2.5
与 H3-Image。生成、优化、再生成都会消耗费用或账号试用额度。

## 视频生成

```bash
reelkit create --prompt '一只橘猫在雨夜街道行走' --dry-run

reelkit create --prompt '一只橘猫在雨夜街道行走' \
  --resolution 768P --duration 5 --ratio 16:9 --context-ir off

reelkit create --prompt '镜头缓慢推进，人物微笑' \
  --first-frame https://example.com/first.jpg \
  --last-frame https://example.com/last.jpg \
  --image https://example.com/character.jpg \
  --resolution 2K --duration 8 --output result.mp4

reelkit create --prompt '角色的音色参考音频1，动作参考视频1' \
  --image https://example.com/character.jpg \
  --video https://example.com/reference.mp4 \
  --audio https://example.com/voice.mp3 --ratio 9:16
```

- 默认模型 `MiniMax-H3`，默认 `768P`、5 秒、普通通道。
  纯文本默认画幅 `16:9`，有素材时默认 `adaptive`。
- `480p`、`768P`、`1080p` 支持 4–30 整数秒；`2K` 为 4–15 秒。
- `--fast-mode` 开启优先通道；`--context-ir on|off` 显式控制提示词优化，
  省略时沿用服务端设置（页面说明默认开启）。
- 最多首帧 1 张、尾帧 1 张、参考图 9 张、参考视频 3 段、参考音频 3 段。
- 生成、Context IR、再生成会产生费用；超过 15 秒与优先通道有额外倍率，
  素材也可能计费，以页面实时价格为准。CLI 不自动重试 POST，以免重复扣费。
- 素材只接受服务端可访问的 HTTP(S) URL；不上传本地文件。
  媒体大小、格式、尺寸、总时长等约束由服务端校验。
- 面板允许首尾帧与参考图混合，本工具不套用官方接口的互斥规则。

## Context IR 提示词优化

```bash
reelkit optimize --prompt '太空舰队跃迁，女舰长独自留在舰桥' --wait
```

支持与 `create` 相同的提示词和素材选项。结果位于 `task.content.prompt`。
只优化提示词，不会自动创建后续视频任务。

## Seedance 视频模型

```bash
reelkit create --model seedance-2.0-mini \
  --prompt '纸船在湖面上漂浮' --resolution 720p --duration 8 --dry-run

reelkit create --model seedance-2.0 \
  --prompt '纸船在湖面上漂浮' --resolution 4k --duration 8 --output boat.mp4

reelkit create --model seedance-2.5 \
  --prompt '参考图片1中的纸船和视频1的水面运动' \
  --image https://example.com/boat.png --video https://example.com/water.mp4 \
  --resolution 1080p --duration 20 --dry-run
```

| `--model` | 分辨率（区分大小写） | 时长 |
| --- | --- | --- |
| `MiniMax-H3`（默认） | 480p / 768P / 1080p / 2K | 4–30 秒，2K 最长 15 秒 |
| `seedance-2.0-mini` | 480p / 720p | 4–15 秒 |
| `seedance-2.0-fast` | 480p / 720p | 4–15 秒 |
| `seedance-2.0` | 480p / 720p / 1080p / 4k | 4–15 秒 |
| `seedance-2.5` | 480p / 720p / 1080p | 4–30 秒 |

Seedance 默认 480p、4 秒、16:9。它不支持 Context IR、再生成或 H3 优先通道，
因此不能使用 `--context-ir`、`--fast-mode`，原始 JSON 也不能携带对应字段；
`aigc_watermark` 只能省略或传 `false`。`--json` 可指定上述模型，但不能混用
`--model` 等生成参数。`--spec` 仍是 H3 专用创作格式。Seedance 复用
`query`、`wait`、`download`；4K 结果建议用支持 HEVC 的本地播放器。
素材大小、总时长与素材组合是否被接受仍以服务端校验为准。

## H3-Image 文生图与参考图编辑

依据[生图 API 文档](https://metaso.cn/minimax-h3/image-api-guide)：

```bash
reelkit image create --prompt '日落湖面上的纸船，水彩插画' \
  --size 2560x1440 --output-format webp --output-compression 95 --dry-run

reelkit image create \
  --prompt '保留 <Picture 1> 的纸船形状，将背景改成日落湖面' \
  --image https://example.com/boat.png --no-enhance-prompt \
  --output-format png --output boat.png

reelkit image create --json examples/image-edit.json --dry-run

reelkit image create --prompt '湖面上的纸船' \
  --idempotency-key 54dd2d8e-81df-40cb-beb4-e7472fe00d95

reelkit image query TASK_ID
reelkit image wait TASK_ID --interval 5 --wait-timeout 1800
reelkit image download TASK_ID --wait --output boat.jpeg
```

- 提示词 1–2000 字符，支持 `--prompt-file`（UTF-8）与 `--json`。
  `--json` 是完整请求，不与生成参数合并；可与幂等键、HTTP 与等待参数合用。
- `size` 服务端默认 2560x1440；宽高为正整数，总像素 655360–20000000，
  宽高比 1:3–3:1（含边界）。不强制宽高为 32 的倍数。
- `output_format` 默认 jpeg，支持 png/jpeg/jpg/webp，jpg 在响应中统一为 jpeg。
  `output_compression` 为 0–100 整数，默认 95，PNG 忽略压缩参数。
- `enhance_prompt` 服务端默认 true，用 `--enhance-prompt` / `--no-enhance-prompt`
  显式控制；它与 H3 Context IR 是两个不同参数。
- `images[].image_url` 支持 HTTP(S)、PNG/JPEG/WebP Base64 Data URI 与
  `mm_file://文件ID`；每任务最多三张，顺序对应 `<Picture 1>` 等标签。
  本工具不提供页面文档未公开的上传接口，本地文件需自行转 Data URI。
  单张最大 30 MiB，请求总大小最大 64 MiB；Data URI 会在本地校验 Base64
  与解码大小，但不做图像解码。远端图片格式/尺寸由服务端校验。
- 图片任务用独立查询路径；失败任务输出 `task.error_message`。
  402 可能表示试用额度耗尽，429 表示并发受限；409 幂等键冲突会显式报错。
- 图片链接可能带时效签名，过期后重新查询即可。下载同样原子写入、不覆盖
  已有文件、不向 CDN 发送 Key。`--output` 明确指定文件名，不自动转换格式。
  `enhanced_prompt`、`seed`、文件 ID 等保留在原始查询 JSON 中。

## 视频再生成

```bash
reelkit regenerate --source-task-id 424010985738629 --output upscale.mp4

reelkit regenerate --prompt '原始生成提示词' \
  --base-video https://example.com/original-h3-768p.mp4 \
  --first-frame https://example.com/original-first.jpg --wait
```

再生成固定输出 `2K`：使用原 768P 任务 ID，或通过 `base_video` 传原 H3 768P
视频及原提示词/素材，两者不能混用。它不是任意视频的通用超分工具；
源任务资格、时长与其他限制由服务端校验。
