# Office 模块

只负责创建、修改、填写与验收 Office 文件。`create` 新建；`edit` 局部修改并保留无关内容；`fill` 填入已有模板并保留固定结构。根据格式读唯一的专属规范，不将某一格式的模板要求套给另一格式。

## 格式路由

| `format` | 目标文档 | 作者工具 |
| --- | --- | --- |
| `word` | [Word](office/word.md) | 路由选定的 Word 后端。 |
| `ppt` | [PPT](office/ppt.md) | `officecli`。 |
| `excel` | [Excel](office/excel.md) | `officecli`。 |

直连和托管都先返回本页，再返回对应格式文档。Word 涉及正文时另读路由返回的 [improve.md](office/improve.md)。用返回的后端说明；显式配置的工具不可用时不静默替换。所有格式均用 [officecli](../integrations/officecli/SKILL.md) 做公共校验和渲染。托管按已声明输入及适用审批取材；没有对应输入就不假定能消费其他节点的产物。

## officecli 操作约束

- 先读取（L1），优先用 DOM 修改（L2），仅在上层无法表达时使用原始 XML（L3）。先 `officecli help <format> <element>` 确认属性；多步编辑优先稳定 ID 和原子 `batch`，不要依赖会移动的索引。
- 用非 officecli 工具读取前先 `save` 或 `close`，避免读取尚未落盘的版本。用 `officecli validate` 和 `officecli view <文件> issues --json` 排查问题。

## 校验与渲染

先运行引擎校验，再用计划感知校验；`--template` / `--source` 只在适用时传。各格式的内容、结构与版面验收见上面的专属文档。

```bash
python scripts/office_engine.py validate --document <成稿> --format <word|ppt|excel> --report <引擎报告>
python scripts/validate_office.py --document <成稿> --format <word|ppt|excel> --plan <计划> --engine-report <引擎报告> --report <验收报告>
```

在计划的 `visual_review` 记录成稿的版面审阅及证据。托管登记 `office.document` 和 `office.validation`，验收报告必须完整、通过且对应相同文件哈希。计划格式见 [Office 验收契约](../references/acceptance-contracts.md#office-plan-and-report)。直连按真实需求保留必要验收记录，不另交多余文件。
