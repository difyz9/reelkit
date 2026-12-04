# 架构

## 目录结构

```text
reelkit/
├── src/reelkit/              # 可安装的 Python 包（唯一的运行时源码）
│   ├── __init__.py           # 公开 API 与 __version__
│   ├── __main__.py           # python -m reelkit
│   ├── _version.py           # 版本号唯一来源，pyproject 从中读取
│   ├── constants.py          # API 路径、分辨率、画幅、模型表
│   ├── errors.py             # CLIError：唯一的预期异常类型
│   ├── urls.py               # 共用的 HTTP(S) URL 校验
│   ├── cli/                  # 命令行层
│   │   ├── __init__.py       # 入口、退出码、错误脱敏
│   │   ├── parser.py         # argparse 定义
│   │   ├── commands.py       # 秘塔命令编排
│   │   ├── kie.py            # KIE 命令（独立凭证）
│   │   └── output.py         # stdout 的 JSON 输出
│   ├── api/                  # 传输层
│   │   ├── client.py         # 鉴权、请求、轮询、任务查询
│   │   ├── kie.py            # KIE 信封、目录/schema 检查、任务生命周期
│   │   └── downloads.py      # 无鉴权 CDN 下载、临时文件与原子发布
│   ├── domain/               # 规则层，无网络 I/O
│   │   ├── payloads.py       # 命令行参数 → 请求体
│   │   ├── validation.py     # 视频请求体校验
│   │   ├── images.py         # H3-Image 参数、参考图、幂等键
│   │   ├── kie.py            # KIE 参数与结果解析
│   │   ├── storyboard.py     # 结构化分镜编译器
│   │   └── tasks.py          # 任务状态归一化与失败检查
│   └── agent/                # agent 宿主协议
│       ├── __main__.py       # 单 JSON stdin/stdout
│       ├── bridge.py         # 固定操作表与输出路径约束
│       ├── credentials.py    # 只读具名 .env 变量
│       └── store.py          # SQLite 请求快照与一次性认领
├── tests/                    # 离线测试（本地 HTTP 模拟，无真实计费请求）
├── examples/                 # 可直接 --dry-run 的示例请求
├── docs/                     # 用户与维护者文档
├── skills/reelkit/           # 供 agent 通过 bash 驱动 CLI 的 Skill
└── agent-kit/                # Pi 宿主集成（Elastic-2.0，独立许可）
```

## 分层与依赖方向

```mermaid
graph LR
  cli[cli/] --> api[api/]
  cli --> domain[domain/]
  agent[agent/] --> api
  agent --> domain
  api --> domain
  domain --> core[errors · urls · constants]
  api --> core
  cli --> core
```

规则：

- `cli/` 只做参数解析与编排，打印 JSON；不直接构造 HTTP 请求。
- `api/` 只做传输、轮询、下载和响应信封检查；不解析命令行参数。
- `domain/` 是纯函数与数据校验，不做网络 I/O，便于离线测试。
- `agent/` 与 `cli/` 平级，复用 `api/` 与 `domain/`，不调用任意 shell 命令。
- 依赖只向下。出现反向导入即说明分层被破坏。

## 一次生成的生命周期

```mermaid
sequenceDiagram
  participant U as 用户 / agent
  participant C as cli
  participant D as domain
  participant A as api
  participant S as 服务商
  U->>C: 参数或 --spec / --json
  C->>D: build_payload / compile_spec
  D-->>C: 校验通过的请求体
  alt --dry-run
    C-->>U: stdout 打印 method/url/body
  else 真实提交
    C->>A: submit
    A->>S: POST 创建任务
    S-->>A: task_id
    A-->>C: 原始响应（stdout）
    opt --wait 或 --output
      C->>A: wait(task_id)
      A->>S: GET 任务状态（间隔轮询）
      C->>A: download(task)
      A->>S: GET CDN 资源（不带 Key）
      A-->>C: 原子写入，不覆盖已有文件
    end
  end
```

不变量：

- `--dry-run` 绝不发请求，也不需要 Key。
- 提交成功后立即输出创建响应；超时或中断不取消服务端任务，用 `query` / `wait` /
  `download` 恢复，**不复用 POST 重试**（H3-Image 只在参数完全相同时复用幂等键）。
- 下载先写临时文件，再通过硬链接发布；目标已存在则报错。
- 所有预期的输入、网络与任务错误都抛 `CLIError`，由 `cli/__init__.py`
  脱敏后写入 stderr，退出码 `1`。

## 退出码与输出约定

| 退出码 | 含义 |
| --- | --- |
| `0` | 成功 |
| `1` | 输入、API 或任务失败 |
| `2` | 命令行语法错误（argparse） |
| `130` | 被中断 |

stdout 只输出 JSON（可能是多段 JSON，例如创建响应 + 完成响应 + 文件路径）；
进度、警告与错误写 stderr。这样 agent 可以直接把 stdout 当结构化结果解析。

## Agent 桥接

`reelkit-agent` 提供与 CLI 完全独立的稳定契约：一次调用、一个输入 JSON、
一个输出 JSON。它把「准备 → 预检 → 人工审批 → 提交 → 查询 → 下载」拆成
不可跳过的步骤，并用 SQLite 记录请求快照，避免重复扣费。详见
[agent-bridge.md](agent-bridge.md)。
