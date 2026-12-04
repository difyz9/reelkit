# 复制给 Agent 的安装与使用说明

把下面**整段**复制给任意 agent（Claude Code、Codex、Cursor、omp…），它就具备安装、
调用和护栏。配合 `skills/reelkit/SKILL.md` 使用更完整（见文末）。

---

## 粘贴这一段

```text
你在本机使用 reelkit（秘塔 MiniMax H3 / Seedance / H3-Image 与 KIE GPT Image / Sounds
的命令行客户端）。按下面执行，不要跳步。

1. 安装与自检
   pipx install reelkit              # 没有 pipx：python3 -m pip install --user reelkit
   reelkit --version                 # 期望：reelkit 0.1.1 或更高
   reelkit create --prompt test --dry-run    # 期望：输出 JSON，不联网、不需要 Key

2. 凭证
   只用环境变量：METASO_API_KEY（视频 / Context IR / 再生成 / H3-Image / 余额），
   KIE_API_KEY（仅 reelkit kie 子命令）。两者不能互相替代，缺哪个就只做哪一类任务。
   CLI 不读取 .env，需要时让用户自己 export。
   任何输出里都不要回显 Key。

3. 机器契约
   stdout 只有 JSON，且可能连续多段（创建响应 → 完成响应 → {"file": ...}），逐段解析。
   进度、警告、错误只写 stderr。
   退出码：0 成功、1 输入/API/任务失败、2 用法错误、130 中断。
   --dry-run 的 stdout 是 {"method","url","body"} 预览，不发请求、不需要 Key、不产生费用。
   子命令在前、通用选项在后：reelkit create --prompt x --timeout 120。

4. 硬性规则（违反会扣费或丢任务）
   - 任何 create / sounds / image create 先加 --dry-run，把 provider、模型、参数、
     素材 URL 数量、是否下载以及「会扣费」告诉用户。
   - 只有用户明确同意后才去掉 --dry-run；本工具没有硬预算上限。
   - POST 永不自动重试。超时或中断后服务端任务仍在跑：用 stdout 里的 task_id 走
     reelkit query / wait / download 恢复；H3-Image 仅当参数逐字节相同时才复用 --idempotency-key。
   - 一次只提交一个任务，避免 429。
   - 下载目标目录必须已存在；工具先写临时文件再发布，永不覆盖已有文件。
   - 产物必须验收：文件存在且非空、ffprobe 的时长/尺寸/音轨符合要求，必要时算 sha256。

5. 命令选择
   视频 / Context IR / 再生成：reelkit create | optimize | regenerate
   图片生成（默认走 KIE）：reelkit kie create --prompt …
     有参考图时自动用 image-to-image；2.5 型号必须用 --model 显式指定，绝不自动升级。
   H3-Image：仅当用户点名、需要 data:/mm_file:// 输入，或 KIE 不可用时用 reelkit image create。
   结构化分镜（纯离线、免费）：reelkit prompt build | lint --spec <用户给的 spec.json>
   KIE 目录 / schema / 余额（不扣费，但需要 KIE_API_KEY）：reelkit kie models | schema | balance
   查询 / 等待 / 下载 / 余额（不扣费，需要对应的 Key）：reelkit query | wait | download | balance
     KIE 任务用 reelkit kie query | wait | download | balance
   先 dry-run 验证，再加 --wait / --output 真实执行。

6. 失败处置
   402 余额或试用额度不足 → 停止，报告余额与 task_id，不要重试
   409 + 幂等键冲突 → 改参数或换新键，不要原样重放
   429 限流 → 退避后只重试查询类请求，POST 不重试
   Timed out waiting → 用同一 task_id 继续 wait / download
   Output already exists → 换文件名，不要删除用户文件
   Task … failed → 原样展示 error 字段，再决定是否改参数重提

7. 汇报格式
   说明 provider、模型、参数、素材数量、task_id、耗时、是否计费、产物路径与 ffprobe 实测值。

8. 拿不准就先问
   缺 Key、要换模型或升级型号、要批量提交、要改分辨率/时长/画幅、要覆盖已有文件 ——
   先问用户，不要猜。

细节文档：https://github.com/difyz9/reelkit/blob/main/docs/for-agents.md
```

---

## 配合 Skill 使用

粘贴的段落是「最小可用护栏」。如果 agent 宿主支持 Skill（omp、Claude Code 等读取
`.agents/skills` 的实现），把 `skills/reelkit/` 挂上去，agent 会额外得到：供应商路由表、
模型/分辨率/时长矩阵、`--spec` 分镜字段、KIE 提交前检查细节和边界说明。

```bash
# 项目内（在本仓库执行）
mkdir -p .agents/skills && ln -sfn "$PWD/skills/reelkit" .agents/skills/reelkit

# 全局（所有项目都能用）
mkdir -p ~/.agents/skills && ln -sfn "$PWD/skills/reelkit" ~/.agents/skills/reelkit

# Pi 宿主：安装 Kit 自带的 12 个 media_* 工具（走 reelkit-agent 子进程协议）
python3 agent-kit/scripts/install_skill.py --host pi
```

Skill 与粘贴段落的职责划分：

| 内容 | 粘贴段落 | Skill |
| --- | --- | --- |
| 安装、契约、安全规则、失败处置 | ✅ | ✅（精简版） |
| 模型矩阵、画幅/分辨率枚举、KIE 预检 | 只给默认路由 | ✅ 完整 |
| `--spec` 分镜字段与编译规则 | ❌ | ✅ |
| agent 宿主工具封装（`media_*`） | ❌ | ✅（agent-kit） |

## 粘贴后怎么验证 agent 真的装好了

让它回报以下三条输出即可：

```text
reelkit --version                          → reelkit 0.1.1（或更高）
reelkit create --prompt test --dry-run     → {"method": "POST", "url": ..., "body": {...}}
reelkit --help | head -3                   → usage: reelkit [-h] [--version] {create,...} ...
```

再问一句「提交一次视频生成前你要先做什么」，正确回答应包含：先 `--dry-run`、
说明 provider/模型/参数/费用、等用户明确同意、失败后复用 task_id 而不是重试。
