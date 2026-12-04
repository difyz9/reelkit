# Agent 桥接协议（`reelkit-agent`）

面向 agent 宿主的稳定契约：**一次调用 = 一个输入 JSON = 一个输出 JSON**，
不提供任意 shell 执行，也不解析自然语言。实现见 `src/reelkit/agent/`。

```bash
echo '{"operation":"doctor"}' | reelkit-agent --root /path/to/project
# 未安装时：PYTHONPATH=src python3 -m reelkit.agent --root .
```

- `--root` 默认为当前目录；请求体上限 256 KiB。
- 成功：`{"ok": true, "data": {...}}`，退出码 `0`。
- 失败：`{"ok": false, "error": "..."}`，退出码 `1`，同时把错误写入 stderr。
- 请求里的密钥（`apiKey`、`token`、`password` 等字段）会被直接拒绝，
  不会转发给任何 provider。

## 操作

| `operation` | 允许字段 | 作用 |
| --- | --- | --- |
| `prepare` | `provider`、`command`、`payload` | 校验并写入不可变请求快照，不联网 |
| `preflight` | `request_id` | 读取实时价格/余额，不提交 |
| `submit` | `request_id`、`approved` | 提交一次；`approved` 必须为 `true` |
| `query` | `request_id`、`wait`、`interval`、`wait_timeout` | 查询任务；`wait` 时轮询 |
| `download` | `request_id`、`path`、`wait`、`interval`、`wait_timeout`、`result_index` | 下载到 `outputs/` 下的新文件 |
| `balance` | `provider` | 查询积分 |
| `models` | — | KIE 实时目录 |
| `schema` | `model` | KIE 模型实时 schema |
| `prompt` | `spec` | 离线编译分镜，返回 `mode`、`payload`、`warnings` |
| `inspect` | `path` | `ffprobe` 元数据 + 文件大小 + SHA-256 |
| `jobs` | — | 最近 100 条请求记录 |
| `doctor` | — | 本地环境自检（不联网、不读凭证） |

未声明的字段会被拒绝（`Unknown field for this agent operation`）。
`provider` 只接受 `metaso` 或 `kie`；`command` 只接受
`create`、`image-create`、`optimize`、`regenerate`。

## 生命周期与状态机

```mermaid
stateDiagram-v2
  [*] --> prepared: prepare
  prepared --> prepared: preflight（只读）
  prepared --> submitting: submit（approved=true）并原子认领
  submitting --> submitted: 拿到 task_id
  submitting --> unknown: 抛错/超时，结果不明
  submitted --> submitted: query / download
  unknown --> unknown: 只能人工对账，禁止重提
```

- `prepare` 保存请求体快照；之后修改本地 payload 不影响已保存的记录。
- `submit` 先执行一次性认领（`UPDATE … WHERE status='prepared'`），
  只有认领成功的那一次会真正提交，因此并发或重放都不会重复扣费。
- 拿不到 `task_id` 时状态变为 `unknown`，必须人工到服务商侧对账，
  **不允许**再次 `submit` 同一个 `request_id`。
- `query` / `download` 对 `submitted` 记录执行真实查询；`download` 要求文件不存在。

## 本地请求账本

`<root>/.agent-state/requests.sqlite3`（该目录被 `.gitignore` 排除）：

| 字段 | 含义 |
| --- | --- |
| `request_id` | 32 位十六进制 UUID |
| `provider` / `command` | 供应商与操作 |
| `payload` | 不可变请求体 JSON |
| `status` | `prepared` / `submitting` / `submitted` / `unknown` |
| `task_id` / `response` | 提交后的任务 ID 与原始响应 |
| `output` | 下载得到的文件路径 |
| `created_at` | 创建时间 |

`.agent-state` 与数据库文件都不能是符号链接；数据库使用短超时，
写入在事务内完成。

## 输入约束

- `payload` 必须是对象，序列化后不超过 128 KiB；大素材请用公开 URL 而不是内嵌文件。
- `interval` 必须为正且 ≤ 60，`wait_timeout` 必须为正且 ≤ 1800。
- `download.path` 与 `inspect.path` 只能是项目 `outputs/` 下的文件，
  路径经 `resolve()` 后必须仍位于该目录内；`outputs/` 不能是符号链接。

## 凭证

桥接器会读取 `<root>/.env`，但**只**识别 `METASO_API_KEY`、`KIE_API_KEY`
两个具名变量，值必须是单个字面量（可用引号），不执行任何 dotenv 表达式。
已存在的环境变量优先，不会被 `.env` 覆盖。

## 与 CLI 的关系

CLI 是给人用的，桥接器是给宿主用的，两者共享同一套 `api/` 与 `domain/` 实现。
宿主侧必须自己实现「人工确认费用」这一步（Pi 扩展用交互式确认框），
桥接器只强制 `approved` 字段与一次性认领，不判断金额。
