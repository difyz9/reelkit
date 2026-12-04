# 命令行参考

完整的命令、参数与运行约定。供应商参数细节见
[providers/metaso.md](providers/metaso.md) 与 [providers/kie.md](providers/kie.md)；
`--spec` 结构化输入见 [storyboard.md](storyboard.md)。

## 安装与运行

```bash
pipx install reelkit        # 推荐：隔离环境 + 命令进 PATH
# 或
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"   # 开发
```

未安装时也可以从仓库根目录直接运行：

```bash
PYTHONPATH=src python3 -m reelkit --help
```

安装后命令为 `reelkit`（等价于 `python3 -m reelkit`）。
`reelkit --version` 打印当前版本。

## 命令总览

| 命令 | 作用 | 是否可能计费 |
| --- | --- | --- |
| `create` | 创建视频生成任务（H3 / Seedance） | 是 |
| `optimize` | 创建 Context IR 提示词优化任务 | 是 |
| `regenerate` | 用 768P 源再生成 2K | 是 |
| `image create/query/wait/download` | H3-Image 文生图与参考图编辑 | 是 |
| `kie create/sounds/query/wait/download/balance/models/schema` | KIE GPT Image 与 Sounds | 是（`models`/`schema`/`balance`/`--dry-run` 否） |
| `prompt build/lint` | 离线编译与校验结构化分镜 | 否，纯离线 |
| `query` / `wait` / `download` | 任务查询、轮询、下载 | 否 |
| `balance` | 查询秘塔可用积分 | 否 |

通用选项 `--api-key`、`--base-url`、`--timeout` 放在子命令**之后**；
`image` 与 `kie` 的命令放在**末级子命令之后**。例如：

```bash
reelkit create --prompt '雨夜橘猫' --timeout 120
reelkit image create --prompt '水彩纸船' --timeout 120
reelkit kie models --timeout 120
```

优先使用环境变量（`METASO_API_KEY` / `KIE_API_KEY`），避免 Key 出现在命令历史里。
CLI 不会自动读取 `.env`，需要时自行导出：`set -a; . ./.env; set +a`。

## 输出、退出码、错误

- stdout 只输出 JSON。创建并等待时会依次输出创建响应、完成响应、`{"file": ...}`。
- 进度、警告、错误写 stderr。
- 退出码：`0` 成功，`1` 输入/API/任务失败，`2` 命令行语法错误，`130` 中断。
- 错误信息中的已知 Key 会被替换为 `[REDACTED]`。

## 从文件读取输入

```bash
reelkit create --prompt-file prompt.txt --dry-run
reelkit create --json request.json --dry-run
```

- `--prompt-file` 使用 UTF-8 文本。
- `--json` 使用完整 JSON 对象（含 `model` 与必填字段），不能与提示词、素材或
  生成参数混用；可以携带服务端支持的额外字段。
- `--dry-run` 打印 `method`、`url`、`body`（以及适用时的 `headers`），不发请求。

一个合法的视频请求体：

```json
{
  "model": "MiniMax-H3",
  "content": [{"type": "text", "text": "一只橘猫在雨夜街道行走"}],
  "resolution": "768P",
  "duration": 5,
  "ratio": "16:9",
  "fast_mode": false,
  "context_ir_enabled": false
}
```

## 查询、等待、下载、余额

```bash
reelkit query TASK_ID
reelkit wait TASK_ID --interval 5 --wait-timeout 1800
reelkit download TASK_ID --wait --output result.mp4
reelkit balance
```

- 轮询默认间隔 5 秒、总等待上限 1800 秒，单次 HTTP 超时 60 秒。
- 等待超时或中断不会取消服务端任务；创建响应已先输出，可用其中的任务 ID 继续查询。
- 只查询最近 7 天的任务，视频 URL 有时效，建议及时下载。
- 余额单位是积分；同一账户请串行查询，避免 429。
- 下载不向 CDN 携带 API Key，先写临时文件再发布，不覆盖已有文件；输出目录需已存在。
- 图片任务必须走 `image query/wait/download`，不能用视频的 `query` 查询。

## 接口映射

| 命令 | HTTP 路径（相对 API 根地址） |
| --- | --- |
| `create` | POST `/video_generation` |
| `optimize` | POST `/h3_context_ir` |
| `regenerate` | POST `/video_regeneration` |
| `query` / `wait` / `download` | GET `/query/video_generation/{task_id}` |
| `balance` | GET `/credits/balance` |
| `image create` | POST `/image_generation` |
| `image query/wait/download` | GET `/query/image_generation/{task_id}` |

秘塔 H3 面板的下拉场景并不是独立 HTTP 接口，而是同一接口的不同请求体：

| 面板场景 | CLI 对应 |
| --- | --- |
| 文生、图生、多模态、首尾帧 + 参考图混合 | `create` 配合 `--prompt` / `--first-frame` / `--last-frame` / `--image` / `--video` / `--audio` |
| 三种 Context IR 场景 | `optimize` 配合相同的文本与媒体参数 |
| 任务 ID 再生成 | `regenerate --source-task-id` |
| 源视频文生/图生/多模态再生成 | `regenerate --base-video` 配合原提示词与媒体参数 |
| 创建、查询状态、读取结果、余额 | `create`、`query` / `wait`、`download`、`balance` |

创建响应必须含 `task_id`；不要在 JSON 里设置会改变响应形状的 `response_format`。
任务查询同时兼容 `{"task": {...}}` 与平铺任务对象。
状态字段只接受 `queued`、`running`、`succeeded`、`failed`、`cancelled`。

## Python 调用

```python
import os
from reelkit import Client

client = Client(os.environ["METASO_API_KEY"])
created = client.create(
    {
        "model": "MiniMax-H3",
        "content": [{"type": "text", "text": "一只橘猫在雨夜街道行走"}],
        "resolution": "768P",
        "duration": 5,
        "ratio": "16:9",
    }
)
finished = client.wait(created["task_id"])
client.download(finished["task"], "cat.mp4")
```

`Client` 提供 `create(payload)`、`optimize(payload)`、`regenerate(payload)`、
`create_image(payload, idempotency=UUID)`、`balance()`、`query(task_id)`、
`wait(task_id)`、`download(task, output)`。图片任务使用
`query(task_id, task_type="image")`、`wait(task_id, task_type="image")`，
不指定 `task_type` 时仍查询视频，保持旧代码兼容。

## 已知边界

- 不上传本地文件；素材必须是服务端可访问的公开 URL（H3-Image 另支持 Data URI 与 `mm_file://`）。
- 不重试 POST；不做硬预算上限；不自动换算积分与价格。
- 不做时间线剪辑、配音、成片合成，也不提供回调服务器。
