# reelkit

[![CI](https://github.com/difyz9/reelkit/actions/workflows/ci.yml/badge.svg)](https://github.com/difyz9/reelkit/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/reelkit.svg)](https://pypi.org/project/reelkit/)
[![Python](https://img.shields.io/pypi/pyversions/reelkit.svg)](https://pypi.org/project/reelkit/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

秘塔 [MiniMax H3](https://metaso.cn/minimax-h3) 与 [KIE](https://docs.kie.ai) 媒体生成 API
的命令行客户端：视频（H3 / Seedance）、Context IR 提示词优化、2K 再生成、H3-Image、
GPT Image 2 / 2.5、Sounds，以及离线分镜编译。Python 3.10+，**运行时只用标准库**。

[English summary](README.en.md)

## 特性

- `reelkit create` 一次覆盖文生视频、图生视频、首尾帧与多模态参考；
  支持 H3、Seedance 2.0 Mini/Fast/标准版、Seedance 2.5。
- `reelkit image` 管理 H3-Image 文生图与参考图编辑，含幂等键提交。
- `reelkit kie` 接入 GPT Image 2 / 2.5（Flare、Sunburst）与 Sounds，
  提交前查实时目录、schema 与余额，使用独立凭证。
- `reelkit prompt` 把结构化创作简报离线编译成 H3 提示词，并校验时间轴与素材职责。
- 每个命令都有 `--dry-run`：不发请求、不需要 Key、不产生费用。
- stdout 只有 JSON，进度与错误走 stderr；退出码稳定（`0`/`1`/`2`/`130`）。
- 下载原子发布、永不覆盖已有文件、不向 CDN 发送 API Key。
- `reelkit-agent` 提供面向 agent 宿主的单 JSON 子进程协议，
  带不可变请求快照与一次性提交认领，避免重复扣费。

## 安装

```bash
pipx install reelkit
```

或从源码：

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

不安装也可以运行：`PYTHONPATH=src python3 -m reelkit --help`。

## 快速开始

```bash
export METASO_API_KEY='你的秘塔 API Key'
export KIE_API_KEY='你的 KIE API Key'      # 仅 kie 命令使用，两者互不混用

# 1. 先离线看请求体，不花钱
reelkit create --prompt '一只橘猫在雨夜街道行走' --resolution 768P --duration 5 --dry-run

# 2. 确认后提交并等待、下载（会收费）
reelkit create --prompt '一只橘猫在雨夜街道行走' \
  --resolution 768P --duration 5 --ratio 16:9 --output cat.mp4

# 3. 任务超时或中断后恢复，不要重新提交
reelkit wait TASK_ID --interval 5 --wait-timeout 1800
reelkit download TASK_ID --wait --output cat.mp4
```

结构化的多镜分镜：

```bash
reelkit prompt build --spec examples/scene.json   # 离线编译，不花费用
reelkit create --spec examples/scene.json --dry-run
```

## 命令总览

| 命令 | 作用 |
| --- | --- |
| `create` / `optimize` / `regenerate` | 视频生成、Context IR 优化、2K 再生成 |
| `image create/query/wait/download` | H3-Image 文生图与参考图编辑 |
| `kie create/sounds/query/wait/download/balance/models/schema` | KIE 图像与音效任务 |
| `prompt build/lint` | 离线编译与校验结构化分镜 |
| `query` / `wait` / `download` / `balance` | 任务查询、轮询、下载、积分 |

完整参数、输出约定、接口映射见 [docs/cli.md](docs/cli.md)。

## 文档

| 文档 | 内容 |
| --- | --- |
| [docs/cli.md](docs/cli.md) | 命令、参数、输出与退出码、接口映射 |
| [docs/providers/metaso.md](docs/providers/metaso.md) | 秘塔视频、Seedance、H3-Image、再生成 |
| [docs/providers/kie.md](docs/providers/kie.md) | KIE GPT Image 2 / 2.5、Sounds、提交前检查 |
| [docs/storyboard.md](docs/storyboard.md) | `--spec` 结构化分镜格式与编译规则 |
| [docs/architecture.md](docs/architecture.md) | 分层架构、目录结构、生命周期不变量 |
| [docs/agent-bridge.md](docs/agent-bridge.md) | agent 子进程协议与请求账本 |
| [docs/agent-quickstart.md](docs/agent-quickstart.md) | **可直接复制给 agent** 的安装/使用/护栏段落 |
| [docs/for-agents.md](docs/for-agents.md) | 给 agent 的完整参考（契约、失败处置、协议） |
| [docs/RELEASING.md](docs/RELEASING.md) | 版本号、Tag、PyPI 发布与故障排查 |
| [agent-kit/README.md](agent-kit/README.md) | Pi 宿主集成（12 个 `media_*` 工具、审批门） |
| [skills/reelkit/SKILL.md](skills/reelkit/SKILL.md) | 让 agent 通过 bash 驱动 CLI 的 Skill |
| [examples/](examples/) | 可直接 `--dry-run` 的示例请求 |

## Agent 集成

想最快接上：把 [docs/agent-quickstart.md](docs/agent-quickstart.md) 里的那一段
整段复制给 agent，它就具备安装、调用与安全护栏。

其余两种方式，互不依赖：

1. **Skill（推荐）**：把 [skills/reelkit](skills/reelkit) 暴露到 agent 的 skill 目录，
   agent 直接用 bash 调用本 CLI。项目内可建立链接：

   ```bash
   mkdir -p .agents/skills && ln -sfn ../../skills/reelkit .agents/skills/reelkit
   ```

2. **子进程协议**：`reelkit-agent` 接收一个 JSON、返回一个 JSON，
   把「准备 → 预检 → 审批 → 提交 → 查询 → 下载」拆成不可跳过的步骤。
   Pi 宿主封装见 [agent-kit/](agent-kit/README.md)。

给 agent 的完整安装与操作说明见 [docs/for-agents.md](docs/for-agents.md)。

## 费用与安全

- 生成、Context IR、再生成、H3-Image、KIE 提交都会产生费用；
  `--dry-run`、`prompt build/lint`、`models`、`schema`、`balance` 不会。
- 本工具**不做硬预算上限**，也不自动换算积分与价格。
- 从不自动重试 POST：超时后服务端任务仍然存在，用返回的任务 ID 继续查询。
- 错误输出会把已知 Key 替换为 `[REDACTED]`；详情见 [SECURITY.md](SECURITY.md)。

## 开发

```bash
.venv/bin/python -m pytest            # 89 个离线用例，本地 HTTP 模拟，不产生费用
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

贡献前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)（分层规则与提交流程）。

## 许可

Python 包、测试、文档与示例采用 [MIT](LICENSE)；
[agent-kit/](agent-kit/) 改编自 DramaClaw Agent Kit，仍为 Elastic-2.0，
按目录划分的授权说明见 [NOTICE](NOTICE)。
