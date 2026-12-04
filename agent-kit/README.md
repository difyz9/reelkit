# Metaso H3 Agent Kit + Pi

从 DramaClaw Agent Kit 借鉴目录结构、Skill 与宿主适配模式，改用本项目的
Python API。不需要启动 DramaClaw、canvas、MCP 或额外数据库服务。

## 结构与安装

```text
agent-kit/
├── manifest.json
├── package.json
├── hosts/pi/extension.ts
├── skills/reelkit-agent/SKILL.md
├── scripts/install_skill.py
├── scripts/doctor.py
├── scripts/run_pi.py
├── NOTICE
└── LICENSES/Elastic-2.0.txt
```

要求 Python 3.10+、Pi Coding Agent；已在 Pi 1.5.2 验证。
扩展使用 Pi 自带的 `@earendil-works/pi-coding-agent` 和 `typebox`，
不需要本项目安装 npm 运行时依赖。旧版 Pi 的包名/API 可能不同，未验证兼容。
媒体检查需要 PATH 上有 ffprobe，ffmpeg 不是生成接口的依赖。

在项目根目录运行：

```bash
python3 agent-kit/scripts/install_skill.py --host pi
python3 agent-kit/scripts/doctor.py
python3 agent-kit/scripts/run_pi.py
```

安装只创建项目内 `.pi/extensions/reelkit-agent.ts` 和
`.pi/skills/reelkit-agent/SKILL.md`，不修改用户全局 Pi 配置或 settings。
重复安装相同内容可成功；遇到不同内容或符号链接会停止，需人工核对。
升级 Skill 后若安装副本不同，也需人工核对，不自动覆盖。

推荐启动脚本禁用其他扩展、MCP、内置 bash/read/write/edit 和其他 Skill/
上下文文件，仅加载本 Kit 工具并追加制作指导。它不是操作系统沙箱；
扩展自身仍有本机权限。脚本不自动授予项目信任，Pi 若提示信任请人工决定。
Pi 的模型登录与模型推理费用仍由 Pi 自身配置，不包含在媒体费用中。

如果需要完整编码能力，可在项目根目录直接运行 `pi`。已安装的扩展和 Skill
由 Pi 自动发现，仍受 Pi 项目信任机制约束；普通模式的 bash 等工具不能作为
强制审批的安全隔离。不要通过它们绕过生成审批。

## 工具与协议

| 工具 | 功能 |
|---|---|
| `media_prepare` | 离线校验原始 API 请求，保存不可变快照，返回 request_id |
| `media_preflight` | 只读检查当前模型、schema、余额和价格描述 |
| `media_submit` | 弹出人工确认，按已保存快照提交一次 |
| `media_query` | 查询或限时等待已记录任务，不重提生成 |
| `media_download` | 下载到 outputs/，KIE 支持结果索引，不覆盖文件 |
| `media_prompt` | 离线编译本项目的 H3 结构化创作配置 |
| `media_balance` | 分别查询 KIE/Metaso 余额 |
| `media_models` / `media_schema` | 读取 KIE 实时目录/schema；只支持已集成模型的提交 |
| `media_inspect` | ffprobe 检查时长、尺寸、流信息，计算大小和 SHA-256 |
| `media_jobs` / `media_doctor` | 请求恢复清单 / 本地检查 |

Pi 内可用 `/media-status` 查看本地任务，不触发模型推理。

宿主用 `shell:false` 子进程向 `python3 -m reelkit.agent --root <项目目录>`
发送一份 stdin JSON；stdout 仅返回一份 `{ok,data}` 或 `{ok:false,error}`。
诊断走 stderr，失败退出码为 1。可用 `REELKIT_AGENT_PYTHON` 指定 Python 可执行文件。
协议输入上限 256 KiB，生成 payload 上限 128 KiB；优先使用公开素材 URL。
尚未集成本地素材上传。

最小离线协议示例：

```bash
printf '%s' '{"operation":"prepare","provider":"kie","command":"create","payload":{"model":"gpt-image-2-5-flare-text-to-image","input":{"prompt":"A river at dawn","resolution":"1K","aspect_ratio":"1:1"}}}' |
  PYTHONPATH=src python3 -m reelkit.agent
```

安装后也可以用 `reelkit-agent`（等价于上面的模块入口）。协议细节见
[`docs/agent-bridge.md`](../docs/agent-bridge.md)。

H3、Seedance、H3-Image 的请求字段见 [`docs/providers/metaso.md`](../docs/providers/metaso.md)，KIE 见 [`docs/providers/kie.md`](../docs/providers/kie.md)。
Metaso command 支持 `create`、`image-create`、`optimize`、`regenerate`；
KIE command 仅 `create`。协议不自动补 CLI 默认参数。

## 费用、凭证与恢复

- 仅提交工具会生成媒体；`prepare/prompt/doctor/jobs/inspect` 均无供应商请求。
- `submit` 的 LLM 参数只有 request_id，没有 `approved`。有交互 UI 才能读预检、
  弹出完整请求/当前价格确认，再由宿主附加 `approved:true`。无 UI 立即拒绝。
- 该批准字段是可信宿主约定，不是防任意本地代码的密码学凭证。
- KIE 提交时仍重新检查目录/schema/余额；价格可能变化。Metaso 没有本项目可用的
  报价 API，确认中会说明需要核对官方价。两者均不提供硬预算上限。
- 桥接器按需读取环境中的 `METASO_API_KEY` / `KIE_API_KEY`，环境优先；缺失时
  只从项目 `.env` 读取这两个键，按字面量解析，不执行 shell。原 CLI 仍沿用
  原来的环境变量方式。不要把凭证放进工具参数、Skill、提示词或 Git。
- SQLite 状态在 `.agent-state/requests.sqlite3`。原子领取防止同一 request_id
  重复提交；有 task_id 的重复调用返回原记录。重启后可继续查询/下载。
- `submitting/unknown` 且无 task_id：提交可能成功也可能未发出，**不得自动重试**。
  需在供应商后台人工对账；确认重做时创建新请求并再次批准。不要删数据库来重试。
- 当前 ledger 记录提交状态和下载路径，不是供应商任务状态镜像。最终状态以
  `media_query` 为准，失败明确报错。只有本桥接器提交的任务才能用这些恢复工具。

本次迁移不包含完整工作流 DAG、画布、分布式调度、自动配音/剪辑、连续性评分，
也不承诺图片身份一致或严格时长。Skill 提供制作顺序与人工审查规则，
`media_inspect` 提供实测证据；缺少视觉审查时不能声称质量验收通过。

## 验证与许可

```bash
python3 -m pytest tests/test_agent.py       # 桥接协议、审批、单次提交与恢复
# 传入本机 Pi SDK 的实际入口；不发模型 prompt 或付费请求
node tests/pi_smoke.mjs /path/to/pi-coding-agent/dist/index.js
```

保留完整上游 `NOTICE` 和 Elastic License 2.0，并追加适配说明。
原 NOTICE 的依赖清单描述原 DramaClaw 产品，不代表本 Kit 捆绑这些依赖。
Elastic-2.0 不是 MIT；有托管服务等使用限制，发布或商业托管前请核对许可条款。
