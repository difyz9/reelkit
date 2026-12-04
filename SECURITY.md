# 安全策略

## 支持的版本

安全修复只进入最新发布版本。

## 报告漏洞

请勿在公开 issue 中提交漏洞细节、真实 API Key 或账户信息。
使用 GitHub 的私密漏洞报告（Security → Report a vulnerability），
或在仓库 Issue 中先留言请求私密渠道。请在报告中写明复现步骤、受影响版本与实际影响。

## 凭证处理

- CLI 只从 `METASO_API_KEY` / `KIE_API_KEY` 环境变量或 `--api-key` 读取凭证；
  不会读取 `.env`，也不会把凭证写入磁盘。
- `reelkit-agent` 会读取项目根目录 `.env` 中**具名**的
  `METASO_API_KEY`、`KIE_API_KEY`，只接受单个字面量，不执行 dotenv 表达式。
- 错误输出会把已知凭证替换为 `[REDACTED]`；agent 请求中包含字段名类似
  `apiKey`、`token`、`password` 的内容会直接拒绝。
- 下载 CDN 资源使用独立 opener，不携带 API Key。
- `.agent-state/requests.sqlite3` 保存请求体与响应，可能含提示词和素材 URL，
  已被 `.gitignore` 排除；共享机器上请自行限制该目录权限。

## 计费相关的安全边界

本工具不做硬预算上限。`--dry-run` 与 agent 的 `prepare` / `preflight`
不提交任务；任何真实提交都会产生费用。发现异常扣费时，请先在服务商侧
查看任务记录，不要自动重试提交。
