# 发布指南

版本号的唯一来源是 [`src/reelkit/_version.py`](../src/reelkit/_version.py)。
`pyproject.toml` 用 `[tool.hatch.version]` 从该文件读取，不要在两处分别改。

## 方式 A — 推 Tag 自动发布（推荐）

仓库已内置 [`.github/workflows/publish.yml`](../.github/workflows/publish.yml)：
推送 `v*` 标签即构建、检查、发布到 PyPI，并创建 GitHub Release。

```bash
# 1. 改版本号并补 CHANGELOG
$EDITOR src/reelkit/_version.py      # __version__ = "0.2.0"
$EDITOR CHANGELOG.md               # ## [0.2.0] - YYYY-MM-DD

# 2. 本地跑一遍检查
python -m pytest && ruff check . && ruff format --check .

# 3. 提交并打标签（标签必须与 _version.py 一致，工作流会校验）
git commit -am "chore: release v0.2.0"
git push
git tag v0.2.0
git push origin v0.2.0
```

发布后的顺序是：`release-build`（构建 + `twine check` + 校验 tag 与版本）
→ `testpypi-publish`（可选，失败不阻塞）→ `pypi-publish`
→ `github-release`。

### 发布凭据（一次性配置，二选一）

`pypi-publish` 支持两种凭据；仓库里有哪个就用哪个，都不需要改代码：

| 方式 | 配置 | 之后每次发版 |
| --- | --- | --- |
| **Trusted Publisher**（推荐） | PyPI 项目页 → Settings → Publishing → 添加 GitHub Actions publisher（见下方字段表） | 只推 tag，OIDC 免密 |
| **API Token secret** | `gh secret set PYPI_API_TOKEN --body 'pypi-...'`（建议为 `reelkit` 单项目 token） | 只推 tag，工作流用 secret 上传 |

工作流判断规则：`secrets.PYPI_API_TOKEN` 存在时走 Token，否则走 OIDC。
两个都不通时会明确报 `invalid-publisher`，并在日志里打印期望的 claims。

**当前状态**：`PYPI_API_TOKEN` 已配置（2026-12-04），发布走 Token 路径。
之后若要切回免密的 Trusted Publishing，先在 PyPI 项目页加好 publisher，再删除
secret，工作流会自动改走 OIDC：

```bash
gh secret delete PYPI_API_TOKEN
```

TestPyPI 作业默认关闭，需要时用 `gh variable set ENABLE_TESTPYPI --body true`
打开（同时要配 `TESTPYPI_API_TOKEN` 或 TestPyPI 的 Trusted Publisher）。

**验证配置是否生效**（不需要发版本、不会上传任何东西）：

```bash
gh workflow run publish.yml -f mode=check
gh run list --workflow publish.yml --limit 1
gh run view --workflow publish.yml --log
```

检查作业跑在 `publish.yml` **内部**（`mode=check` 只跑检查、不构建不上传）。
这是刻意的：PyPI 按工作流**文件名**匹配发布者，单独的检查工作流永远匹配不上。

- 没配 `PYPI_API_TOKEN` 时：OIDC 失败会**让检查失败**，输出本次 claims 与期望字段的差异。
- 已配 `PYPI_API_TOKEN` 时：检查只做提示（OIDC 结果不阻塞），因为发布走 Token。

真正验证 Token 路径的办法是跑一次 `mode=publish`：已发布的版本会被 `skip-existing`
跳过，不会产生新版本，但会完整走一遍构建、鉴权与上传。

发布已上传过的版本不会报错：两个发布步骤都带 `skip-existing: true`，
重复推送同一个 tag 是幂等的（不会覆盖、也不会失败）。

## 方式 B — 用 PR 标签自动打 Tag

给合并到 `main` 的 PR 加 `release: patch` / `release: minor` / `release: major`
标签，[`auto-tag.yml`](../.github/workflows/auto-tag.yml) 会提升
`src/reelkit/_version.py`、提交、打 Tag 并推送，随后自动触发发布。

## 方式 C — 本地手动发布

适合首次发布前验证包内容，或网络/CI 不便时。

```bash
python -m venv /tmp/release-venv
/tmp/release-venv/bin/pip install --upgrade build twine

rm -rf dist/ build/
/tmp/release-venv/bin/python -m build
/tmp/release-venv/bin/twine check dist/*

# 先发 TestPyPI 验证安装
/tmp/release-venv/bin/twine upload --repository testpypi dist/*

# 确认无误后发正式 PyPI（用户名固定 __token__，密码为 API Token）
/tmp/release-venv/bin/twine upload dist/*
```

已发布的版本号不可覆盖，构建有误只能递增版本号重发。

> 若上传报 `403 Forbidden`，先确认 PyPI 上 `reelkit` 是否已被占用；
> 若 `429 Too Many Requests`，说明触发了新项目速率限制（每 24 小时最多 4 个新包名），
> 等 24 小时后重跑工作流即可，**不需要重新打 Tag**。
> 若工作流报 `invalid-publisher`，说明 Trusted Publisher 与本次运行的 claims 不匹配，
> 见下一节的自检表。

## 用 API Token 临时发布（Trusted Publisher 未就绪时）

`0.1.0` 就是用这种方式发布的：工作流的 `invalid-publisher` 失败不影响包本身，
本地构建产物与工作流完全一致。

```bash
python -m venv /tmp/release-venv
/tmp/release-venv/bin/pip install --upgrade build twine

rm -rf dist/ build/
/tmp/release-venv/bin/python -m build
/tmp/release-venv/bin/twine check dist/*

# 把 token 放进环境变量，不要写进仓库、命令历史或 issue
read -rs PYPI_TOKEN && export PYPI_TOKEN
TWINE_USERNAME=__token__ TWINE_PASSWORD="$PYPI_TOKEN" \
  /tmp/release-venv/bin/twine upload --non-interactive dist/*
unset PYPI_TOKEN
```

- Token 建议限定到 `reelkit` 这一个项目（PyPI → Account settings → API tokens）。
- 用完立即在 PyPI 撤销；任何贴进聊天记录、日志或 CI 的 token 都应视为泄露。
- 发布后补建 GitHub Release：
  `gh release create v0.1.0 --title "reelkit 0.1.0" --notes-file <(sed -n '/## \[0.1.0\]/,/^## \[0\./p' CHANGELOG.md) dist/*`

发布成功后，仍建议把 Trusted Publisher 配好，让后续版本走免密流程。

## Trusted Publisher 自检表

`invalid-publisher` 只会出现在「填错一个字段」的情况下，逐项核对：

| 字段 | 必须是 |
| --- | --- |
| PyPI Project Name | `reelkit` |
| Owner | `difyz9` |
| Repository name | `reelkit` |
| Workflow name | `publish.yml`（只写文件名，不带路径） |
| Environment name | `pypi`（GitHub Environment 同名，工作流里写的是 `environment: pypi`） |

失败的运行日志会打印本次 OIDC claims，可与上表逐项比对：

```text
sub: repo:difyz9/reelkit:environment:pypi
repository: difyz9/reelkit
workflow_ref: difyz9/reelkit/.github/workflows/publish.yml@refs/tags/v0.1.0
environment: pypi
```

修好后在 Actions 页面 **Re-run failed jobs** 即可，不需要改 tag 或版本号。

## PyPI Trusted Publishing 配置

`reelkit` 0.1.0 已经由 Token 上传发布，所以现在要在**项目级**添加发布者
（账户级的 “pending publisher” 只在项目不存在时使用）：

1. 打开 https://pypi.org/manage/project/reelkit/settings/publishing/ →
   **Add a new publisher** → GitHub Actions：

   | 字段 | 值 |
   | --- | --- |
   | Owner | `difyz9` |
   | Repository name | `reelkit` |
   | Workflow filename | `publish.yml`（只写文件名，不带路径） |
   | Environment name | `pypi` |

2. GitHub → **Settings → Environments** → 创建 `pypi`（建议加 Required reviewers，
   防止误发布），可选创建 `testpypi`。工作流的 job 声明了同名 environment，
   名称必须完全一致。
3. TestPyPI 在 https://test.pypi.org/manage/project/reelkit/settings/publishing/
   重复一次，Environment name 填 `testpypi`。
4. 配好后跑一次 `gh workflow run publish.yml -f mode=check` 确认（见「发布凭据」一节）。

## 仓库信息

| 项 | 值 |
| --- | --- |
| GitHub | <https://github.com/difyz9/reelkit> |
| 默认分支 | `main` |
| PyPI 包名 | `reelkit` |
| Trusted Publisher owner | `difyz9` |
| 徽章 | 已写入 `README.md` / `README.en.md` |

`pyproject.toml` 的 `[project.urls]`、`.github/ISSUE_TEMPLATE/config.yml` 与
`publish.yml` 顶部注释都已指向上述仓库，无需再改占位符。
PyPI 徽章在首次发布前会显示 “package not found”，发布后自动生效。

首次发布前建议在 GitHub 仓库设置里补齐：

- 描述：`CLI for Metaso MiniMax H3 / Seedance video, H3-Image and KIE image & sound APIs`
- Topics：`cli`、`video-generation`、`image-generation`、`metaso`、`kie`、`python`

## 发布后自检

```bash
pipx install reelkit
reelkit --version
reelkit create --prompt 'test' --dry-run
```

同时确认 PyPI 页面渲染了 README、`LICENSE` 与项目链接。
