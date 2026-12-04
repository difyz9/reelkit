# Changelog

遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 与
[语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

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
