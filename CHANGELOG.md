# Changelog

遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 与
[语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

## [0.1.1] - 2026-12-04

文档与发布链路的维护版本；命令行行为与 0.1.0 完全一致。

### Added

- `docs/for-agents.md`：给 agent 的安装、机器契约、安全协议、失败处置与子进程协议说明。
- `.github/scripts/check_publisher.py`：用本次运行的真实 claims 换取 PyPI OIDC token，
  可在不发版的前提下验证发布凭据。
- `publish.yml` 新增 `workflow_dispatch` 输入 `mode`：`publish` 正常发布，
  `check` 只验证发布者、不构建不上传。

### Changed

- 发布工作流支持 `PYPI_API_TOKEN` secret 作为 Trusted Publishing 的回退，
  有 secret 走 Token，没有则走 OIDC，无需改代码。
- 上传步骤启用 `skip-existing`，重复推送同一 tag 变为幂等操作。
- TestPyPI 作业改为 opt-in（`ENABLE_TESTPYPI` 仓库变量），
  不再让每次发版都出现一个失败的可选作业。
- 上传失败诊断区分 `invalid-publisher` 与 HTTP 429，并打印期望的 claims。
- README 增加 CI / PyPI / Python / License 徽章；文档拆分为 CLI、供应商、
  分镜、架构、agent 协议与发布指南。

### Fixed

- `mode=check` 在已配置 API token 时，不再因 OIDC 未匹配而误报失败。

## [0.1.0] - 2026-12-04

首个公开版本，将原先的本地脚本整理为可发布的 CLI 与库。

### Added

- `reelkit` 命令：`create`、`optimize`、`regenerate`、`query`、`wait`、
  `download`、`balance`、`image`、`prompt`、`kie`。
- 秘塔 `/api/minimax/v2` 客户端：MiniMax-H3、Seedance 2.0 Mini/Fast/标准版、
  Seedance 2.5、H3-Image、Context IR 与 2K 再生成。
- KIE 客户端：GPT Image 2 / 2.5（Flare、Sunburst）与 Sounds，含实时目录、
  schema、余额检查、限速的发现请求与结果索引下载。
- 离线结构化分镜编译器 `prompt build` / `prompt lint` / `create --spec`。
- `reelkit-agent`：面向 agent 宿主的单 JSON stdin/stdout 桥接协议，
  含不可变请求快照、一次性提交认领、ffprobe 媒体检查。
- `agent-kit/`：Pi 宿主集成（12 个 `media_*` 工具、审批门、独立许可证）。
- `skills/reelkit/`：让 agent 通过 bash 直接驱动 CLI 的 Skill 定义。
- 离线测试：89 个用例，使用本地 HTTP 模拟服务，不产生费用。
