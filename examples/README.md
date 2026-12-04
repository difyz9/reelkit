# 示例

所有示例中的素材 URL 都是占位符（`example.com`），提交前请换成服务端可访问的公开地址。
每个文件都可以先用 `--dry-run` 离线检查，不发送请求、不需要 Key、不产生费用。

| 文件 | 用途 | 命令 |
| --- | --- | --- |
| `scene.json` | 纯文本结构化分镜（八秒、两镜） | `reelkit prompt build --spec examples/scene.json` |
| `reference-scene.json` | 多模态参考：角色参考图 + 环境 | `reelkit prompt build --spec examples/reference-scene.json` |
| `image-edit.json` | H3-Image 多图编辑完整请求 | `reelkit image create --json examples/image-edit.json --dry-run` |
| `kie-image-edit.json` | KIE GPT Image 2 图生图请求 | `reelkit kie create --json examples/kie-image-edit.json --dry-run` |
| `kie-image-25-edit.json` | KIE GPT Image 2.5 Sunburst 图生图请求 | `reelkit kie create --json examples/kie-image-25-edit.json --dry-run` |

`--json` 使用完整请求体，不能与提示词、素材或生成参数混用。
分镜示例直接作为 `--spec` 使用，可以再配合 `--output` / `--wait` 提交：
`reelkit create --spec examples/scene.json --dry-run`。
