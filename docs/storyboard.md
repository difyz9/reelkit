# 结构化提示词与分镜（`--spec`）

依据 [H3 教程](https://metaso.cn/minimax-h3/guide) 的「六块积木」与素材职责建议，
先把创作意图写成一个结构化 JSON，再离线编译/校验，最后提交。
**编译是确定性的本地文本处理**，不调用模型改写、翻译或识别素材内容。

```bash
# 纯离线，不需要 Key，不触发 Context IR 或生成费用
reelkit prompt build --spec examples/scene.json
reelkit prompt lint --spec examples/scene.json
reelkit prompt build --spec examples/reference-scene.json

# 检查真正发给 API 的请求
reelkit create --spec examples/scene.json --dry-run

# 确认后提交，等待并下载（会收费）
reelkit create --spec examples/scene.json --output result.mp4
```

- `prompt build` 输出 `mode`、`prompt`、`warnings`。
- `prompt lint` 输出 `valid`、`errors`、`warnings`；校验失败退出码 `1`，
  通过 stderr 报错，当前只报告首个阻断性错误。警告不阻止提交。
- `create --spec` 在提交前执行同一套校验，并把警告写进 stderr。
- `--spec` 只支持 `create` 与离线 `prompt` 工具，不能与 `--prompt`、
  `--prompt-file`、`--json`、媒体或生成参数混用；这些参数要写进 JSON。
  HTTP、等待、下载等运行参数仍可合用。

## 顶层字段

| 字段 | 类型与规则 |
| --- | --- |
| `subject` | 必填，非空字符串：主体 |
| `action` | 没有 `shots` 时必填；有分镜时可作为总体事件描述 |
| `scene` / `visual` / `camera` / `sound` | 可选非空字符串：场景、视觉、镜头、环境/动作声音 |
| `music` | 可选非空字符串：非画内背景音乐；明确不要时填 `N/A` |
| `duration` / `resolution` / `ratio` | 同生成接口；默认 5 秒、768P；无素材默认 `16:9`，有素材默认 `adaptive` |
| `fast_mode` / `context_ir_enabled` | 可选布尔值；普通通道默认 false，IR 省略时用服务端设置 |
| `shots` | 可选非空数组，按播放顺序；每项必须有 `start`、`end`、`action` |
| `references` | 可选素材数组，见下 |

## 分镜

分镜可以覆盖 `subject`、`scene`、`visual`、`camera`、`sound`，未填的部分继承顶层。

- `start` / `end` 是数值秒，最多三位小数。
- 第一镜从 0 开始，最后一镜结束于 `duration`，中间不能重叠或留空。
- 不写 `shots` 时编译为贯穿全时长的单镜头。
- 时长仍受当前接口限制（H3 支持到 30 秒），不因教程里旧的 4–15 秒描述而禁止。

## 素材

```json
{
  "id": "hero",
  "role": "reference_image",
  "url": "https://example.com/hero.jpg",
  "keep": "the character's face and clothing",
  "ignore": "the original background and pose"
}
```

- `id` 必须唯一，以英文字母开头，后续可用字母、数字、`_`、`-`。
- `role` 支持 `first_frame`、`last_frame`、`reference_image`、`reference_video`、
  `reference_audio`；URL 与数量沿用 API 校验。
- 参考图/视频/音频必须填 `keep`；`ignore` 可选，参考图未填时给出警告。
  首尾帧的 `keep` 可选，默认分别绑定开头与结尾。
- 分镜用 `"references": ["hero"]` 指定素材生效的镜头。省略时，普通参考素材
  应用到每镜，首帧只绑定第一镜，尾帧只绑定最后一镜；显式列表不能排除该镜
  必需的首尾帧锚点。
- 素材编号由编译器按首帧、尾帧、参考图、参考视频、参考音频稳定排序分配。
  引用不存在的 `id`、重复 `id` 或未定义的 `<Subject N>` 等标签会报错；
  上传但未分配到任何镜头的参考素材会给出警告。

## 编译结果

编译器按素材推导模式：

| 模式 | 条件 | 输出格式 |
| --- | --- | --- |
| `T2VA` | 无素材 | 三段基础格式 |
| `I2VA` | 仅首帧 | 三段基础格式 + 首帧对齐说明 |
| `L2VA` | 仅尾帧 | 三段基础格式 + 尾帧对齐说明 |
| `FL2VA` | 首帧 + 尾帧 | 三段基础格式 + 首尾帧对齐说明 |
| `Ref2VA` | 含任意 `reference_*` | 六段全参考格式（角色定义、摘要、保留分析等） |

提示词包含 `[Shot N]` 标记与切镜时间。素材职责、排除项、分镜字段只编译为
`content` 中的文本与媒体项，**不会作为额外字段传给 API**。

不保证角色一致性、运镜或生成质量。建议视觉描述用英文；用户提供的文本原样保留，
包括对白与画内文字。需要模型增强时用 `optimize`，或显式开启服务端 Context IR。
示例里的素材 URL 是占位符，提交前请替换成可访问的真实地址。
