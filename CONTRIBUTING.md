# 贡献指南

## 环境

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

运行时只依赖标准库；开发额外依赖 `pytest`、`pytest-cov`、`ruff`。

## 开发流程

```bash
.venv/bin/python -m pytest                  # 全部离线测试
.venv/bin/ruff check .                      # 静态检查
.venv/bin/ruff format --check .             # 格式检查（提交前先去掉 --check 自动格式化）
```

测试使用本地 HTTP 模拟服务，不会调用真实生成接口、不产生费用，
也不需要任何 API Key。**不要**在测试里访问真实服务或提交真实任务。

## 代码组织

分层依赖方向固定为 `cli → api → domain`，`agent` 与 `cli` 平级，
统一依赖 `api` / `domain`：

| 目录 | 职责 | 禁止 |
| --- | --- | --- |
| `src/reelkit/cli/` | 参数解析、命令编排、JSON 输出、退出码 | 直接发 HTTP、写业务校验规则 |
| `src/reelkit/api/` | HTTP 传输、轮询、下载、响应信封检查 | 读取 argparse、打印命令帮助 |
| `src/reelkit/domain/` | 请求体构建、参数与任务状态校验、分镜编译 | 网络 I/O、CLI 输出 |
| `src/reelkit/agent/` | agent 宿主 JSON 协议、请求账本、审批门 | 任意命令执行、读取未声明字段 |

- 新增供应商或模型时，先改 `domain/` 的校验规则，再改 `api/` 客户端，
  最后才加 `cli/` 命令；三层各自有测试。
- 任何会产生的费用路径都必须支持 `--dry-run`，且 `--dry-run` 不发请求、不需要 Key。
- 错误统一抛 `CLIError`；错误文本会被 CLI 层脱敏后写入 stderr，不得包含密钥。
- 文件读写遵循现有约定：下载先写临时文件再原子发布，永不覆盖已有文件。

## 提交

- 一次提交只做一件事；提交信息用祈使句，例如
  `add seedance-2.5 duration bounds`、`fix kie result index bounds`。
- 变更面向用户的命令、参数、输出字段或错误码时，同步更新
  `docs/cli.md`、`docs/providers/*.md` 与 `CHANGELOG.md`。
- 删除或重命名公开导出（`reelkit.__all__`）需要单独说明理由。

## 文档

- `README.md` 是中文主入口，`README.en.md` 是英文摘要，两者都需要更新。
- 完整命令参考在 `docs/cli.md`，架构说明在 `docs/architecture.md`。
- 示例文件放在 `examples/`，其中的素材 URL 一律使用占位符。

## 发布前检查

1. `python -m pytest`、`ruff check .`、`ruff format --check .` 全部通过。
2. `CHANGELOG.md` 补齐版本与日期，`src/reelkit/_version.py` 同步版本号
   （唯一来源，`pyproject.toml` 从中读取）。
3. `python -m build` 产物包含 `LICENSE`、`NOTICE`；`agent-kit/` 不被打进 wheel。
4. 完整流程（Tag 触发发布、Trusted Publishing、占位符清理）见
   [docs/RELEASING.md](docs/RELEASING.md)。
