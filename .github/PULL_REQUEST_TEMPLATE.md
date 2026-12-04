## 改动内容

<!-- 一句话说明这次改动解决了什么问题 -->

## 影响面

- [ ] `src/reelkit/cli/`
- [ ] `src/reelkit/api/`
- [ ] `src/reelkit/domain/`
- [ ] `src/reelkit/agent/`
- [ ] 文档 / 示例
- [ ] agent-kit（Elastic-2.0 目录）

## 检查

- [ ] `python -m pytest` 通过
- [ ] `ruff check .` 与 `ruff format --check .` 通过
- [ ] 涉及新命令或参数时，同步更新对应文档与 `CHANGELOG.md`
- [ ] 涉及费用路径时，`--dry-run` 不发请求、不需要 Key
- [ ] 未提交真实 API Key、生成的媒体或 `.agent-state/`

## 说明

<!-- 计费影响、兼容性、迁移方式、未验证的部分 -->
