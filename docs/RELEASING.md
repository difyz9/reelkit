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

## PyPI Trusted Publishing 配置

无需 API Token 或 Secrets，认证由 GitHub OIDC 完成：

1. PyPI → 你的项目 → **Publishing** → 添加 **Trusted Publisher**：

   | 字段 | 值 |
   | --- | --- |
   | Publisher | GitHub Actions |
   | Repository owner | 你的 GitHub 用户名 |
   | Repository name | `reelkit` |
   | Workflow filename | `publish.yml` |
   | Environment name | `pypi` |

2. GitHub → **Settings → Environments** → 创建 `pypi`（建议加 Required reviewers，
   防止误发布），可选创建 `testpypi`。
3. TestPyPI 单独再配一次，环境名用 `testpypi`。

## 首次发布前的仓库清理清单

这些占位符必须在公开前替换：

```bash
grep -rn "OWNER" pyproject.toml .github README.md README.en.md
```

1. `pyproject.toml` 的 `[project.urls]`：`OWNER` → 你的 GitHub 用户名。
2. `.github/ISSUE_TEMPLATE/config.yml` 与 `publish.yml` 顶部注释里的 `OWNER`。
3. `README.md` / `README.en.md` 可以加徽章（替换 `<owner>`）：

   ```markdown
   [![CI](https://github.com/<owner>/reelkit/actions/workflows/ci.yml/badge.svg)](https://github.com/<owner>/reelkit/actions/workflows/ci.yml)
   [![PyPI version](https://img.shields.io/pypi/v/reelkit.svg)](https://pypi.org/project/reelkit/)
   [![Python versions](https://img.shields.io/pypi/pyversions/reelkit.svg)](https://pypi.org/project/reelkit/)
   [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
   ```

4. 仓库名设为 `reelkit`，描述与主题（`cli`、`video-generation`、`metaso`）可在
   GitHub 仓库设置里补。

## 发布后自检

```bash
pipx install reelkit
reelkit --version
reelkit create --prompt 'test' --dry-run
```

同时确认 PyPI 页面渲染了 README、`LICENSE` 与项目链接。
