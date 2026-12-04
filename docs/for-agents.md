# 给 Agent 的安装与使用说明

想直接交给 agent：把 [agent-quickstart.md](agent-quickstart.md) 里的整段复制过去即可。
本文件是同一套内容的完整版，适合需要细节时阅读。

这份文档面向**不读源码、只通过 shell 或 JSON 子进程驱动本工具**的 agent。
可执行部分全部基于已发布到 PyPI 的 `reelkit`（当前 `0.1.0`）。
仓库内的 `skills/reelkit/SKILL.md` 是本文件的精简版 Skill 定义，
`docs/agent-bridge.md` 是子进程协议的完整契约。

## 1. 安装（选一种）

```bash
# A. 隔离安装，命令进 PATH（推荐）
pipx install reelkit

# B. 装进当前虚拟环境
python3 -m venv .venv && .venv/bin/pip install reelkit

# C. 用 uv
uv tool install reelkit
```

自检（必须全部满足才继续）：

```bash
reelkit --version                 # 输出形如：reelkit 0.1.0
reelkit --help | head -3          # usage: reelkit [-h] [--version] {...}
reelkit create --prompt test --dry-run   # 打印 JSON，不联网、不需要 Key
```

在源码仓库里、不想安装时：

```bash
PYTHONPATH=src python3 -m reelkit create --prompt test --dry-run
```

> 子命令在前、通用选项在后：`reelkit create --prompt x --timeout 120`，
> `reelkit image create …`，`reelkit kie create …`。

## 2. 凭证

| 变量 | 覆盖范围 |
| --- | --- |
| `METASO_API_KEY` | 视频、Context IR、再生成、H3-Image、余额 |
| `KIE_API_KEY` | 仅 `reelkit kie …`（GPT Image、Sounds、余额） |

- CLI **不会**读取 `.env`；需要时显式加载：`set -a; . ./.env; set +a`。
- 只用环境变量，不要用 `--api-key`（会进命令历史），不要在输出里回显 Key。
- 两个 Key 互不替代；缺哪个就只做哪一类任务。

## 3. 机器契约

- stdout **只有 JSON**。可能连续多段：创建响应 → 完成响应 → `{"file": "…"}`。
  逐段解析，不要按行猜格式。
- 进度、警告、错误**只写 stderr**。
- 退出码：`0` 成功、`1` 输入/API/任务失败、`2` 命令行语法错误、`130` 中断。
- `--dry-run` 的 stdout 是请求预览：`{"method","url","body"[,"headers"]}`；
  它不发请求、不需要 Key、不产生费用。
- 失败信息中的已知 Key 会被替换为 `[REDACTED]`。

## 4. Agent 必须遵守的安全协议

1. **先 dry-run**：任何创建类命令都先加 `--dry-run`，把 `method`/`url`/`body`
   给用户看。
2. **提交前确认**：向用户列清 provider、模型、提示词、分辨率/时长/画幅、
   素材 URL 数量、是否等待下载，以及"会扣费、价格以服务商为准"。
   得到明确同意后才去掉 `--dry-run`。工具本身没有硬预算上限。
3. **绝不自重试 POST**：超时或中断后任务仍在服务端运行。用 stdout 里的
   `task_id` 走 `query` / `wait` / `download` 恢复。
   H3-Image 只有在参数逐字节相同时才复用 `--idempotency-key`。
4. **一次只提交一个任务**，避免并发触发 429。
5. **下载目录必须已存在**；工具先写临时文件再原子发布，永不覆盖已有文件。
6. **产物要验收**：文件存在且非空、`ffprobe` 的时长/尺寸/音轨符合预期、
   需要时算 SHA-256；不要把"任务成功"当成"素材符合创意要求"。

## 5. 命令速查

| 目标 | 命令 | 计费 |
| --- | --- | --- |
| 视频生成（H3 / Seedance） | `reelkit create --prompt … [--first-frame/--image/--video/--audio]` | 是 |
| 提示词优化（Context IR） | `reelkit optimize --prompt …` | 是 |
| 768P → 2K 再生成 | `reelkit regenerate --source-task-id …` 或 `--base-video …` | 是 |
| 结构化分镜编译 / 校验 | `reelkit prompt build\|lint --spec spec.json` | 否 |
| H3-Image 文生图 / 改图 | `reelkit image create …`（`query/wait/download` 同族） | 是 |
| KIE GPT Image / Sounds | `reelkit kie create\|sounds …` | 是 |
| KIE 目录 / schema / 余额 | `reelkit kie models\|schema\|balance` | 否 |
| 任务查询 / 轮询 / 下载 | `reelkit query\|wait\|download TASK_ID` | 否 |
| 秘塔积分余额 | `reelkit balance` | 否 |

默认选择：**图片一律先走 KIE**（`gpt-image-2-text-to-image`；有参考图时自动用
image-to-image）。只有用户点名 H3-Image、需要 `data:`/`mm_file://` 输入、
或 KIE 不可用时才用 `reelkit image`，并说明回退原因。2.5 型号从不自动升级。

## 6. 输入优先级

`--prompt` / `--prompt-file` / `--json` / `--spec` 四者互斥：

```bash
reelkit create --prompt '雨夜橘猫' --dry-run
reelkit create --prompt-file prompt.txt --dry-run
reelkit create --json request.json --dry-run      # 完整请求体，不与生成参数合并
reelkit create --spec examples/scene.json --dry-run  # 结构化分镜，本地编译
```

`--spec` 只支持 `create` 与 `prompt` 子命令；`--wait`、`--output`、`--timeout`
这类运行参数仍可与它们组合。分镜字段见 `docs/storyboard.md`。

## 7. 常见失败与处置

| 现象 | 含义 | 处置 |
| --- | --- | --- |
| 退出码 1，stderr 含 `Set METASO_API_KEY` | 缺凭证 | 让用户提供环境变量，不要猜 |
| `HTTP 402` | 试用额度/余额不足 | 停止重试，报告余额与任务 ID |
| `HTTP 409` + 幂等键 | 幂等键冲突 | 换新键或换参数重做，不要盲目重放 |
| `HTTP 429` | 并发或限流 | 退避后串行重试查询类请求；POST 不重试 |
| `Timed out waiting for task` | 只是本地等待超时 | 用同一 `task_id` 继续 `wait`/`download` |
| `Output already exists` | 目标文件已存在 | 换文件名，不要删除用户文件 |
| `Task … failed:` | 服务端任务失败 | 展示原始 `error` 字段，换参数再决定是否重提 |
| KIE `code != 200` | 供应商业务码错误 | 原样报告 `code`/`msg` |

## 8. 子进程协议（宿主没有 shell 时用）

`reelkit-agent` 一次调用 = 一个 stdin JSON = 一个 stdout JSON，不执行任意命令：

```bash
echo '{"operation":"doctor"}' | reelkit-agent --root /path/to/project
echo '{"operation":"prepare","provider":"kie","command":"create","payload":{
  "model":"gpt-image-2-text-to-image",
  "input":{"prompt":"a cat","resolution":"1K","aspect_ratio":"1:1"}}}' | reelkit-agent --root .
```

标准流程：`prepare`（保存不可变请求）→ `preflight`（读实时价格/余额）→
宿主向用户确认 → `submit`（必须带 `"approved": true`，同一 request_id 只提交一次）
→ `query` / `download`（只能落到 `outputs/` 下的新文件）。
状态为 `submitting` / `unknown` 时**禁止重提**，必须人工对账。
完整字段表见 `docs/agent-bridge.md`。

## 9. 作为 Skill 安装

```bash
# 项目内（agent 自动发现 .agents/skills）
mkdir -p .agents/skills && ln -sfn ../../skills/reelkit .agents/skills/reelkit

# 全局（omp / 兼容 ~/.agents/skills 的宿主）
ln -sfn "$PWD/skills/reelkit" ~/.agents/skills/reelkit

# Pi 宿主：安装 Kit 自带的 12 个 media_* 工具
python3 agent-kit/scripts/install_skill.py --host pi
```

Skill 只描述"怎么做"，真正的执行仍然是调用 `reelkit`，两者不冲突。

## 10. 收尾自检清单

- [ ] 命令用 `--dry-run` 验证过，用户看到过真实请求体
- [ ] 用户明确同意扣费后才提交
- [ ] stdout 的每段 JSON 都被解析，`task_id` 已记录
- [ ] 文件落在预期目录，非空，`ffprobe` 数值符合要求
- [ ] 报告里写明 provider、模型、任务 ID、耗时、是否产生费用
- [ ] 没有把 Key、`.env`、`outputs/` 内容或任务链接泄露到不该出现的地方
