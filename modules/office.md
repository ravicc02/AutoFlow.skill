# Office 模块

只负责创建、修改、填写与验收 Office 文件。`create` 新建；`edit` 局部修改并保留无关内容；`fill` 填入已有模板并保留固定结构。根据格式读唯一的专属规范，不将某一格式的模板要求套给另一格式。

## 格式路由

| `format` | 目标文档 | 作者工具 |
| --- | --- | --- |
| `word` | [Word](office/word.md) | 路由选定的 Word 后端。 |
| `ppt` | [PPT](office/ppt.md) | `officecli`。 |
| `excel` | [Excel](office/excel.md) | `officecli`。 |

直连和托管都先返回本页，再返回对应格式文档。所有 `office.create`、`office.fill` 和改写正文的 Word `office.edit` 都在生成初稿后自动执行 [独立 Word 润色模块](improve.md)；单独润色使用 `office.improve`，PPT 与 Excel 不调用此模块。纯机械 Word 修改仅在记录具体 `word_improvement_exempt` 理由后豁免。用返回的后端说明；显式配置的工具不可用时不静默替换。所有格式均用 [officecli](../integrations/officecli/SKILL.md) 做公共校验和渲染；`officecli` 是外部依赖，须用户预装并在 `PATH` 中（skill 不自带二进制，`self_contained: false`）。托管按已声明输入及适用审批取材；没有对应输入就不假定能消费其他节点的产物。Word 实操报告即使只交一个 `.docx` 也走托管；单文件交付时 delivery 以该 `.docx` 为唯一产物登记，验收/清单文件放 `.autoflow/` 不进 `submit/`，不改走直连。

## officecli 操作约束

- 先读取（L1），优先用 DOM 修改（L2），仅在上层无法表达时使用原始 XML（L3）。先 `officecli help <format> <element>` 确认属性；多步编辑优先稳定 ID 和原子 `batch`，不要依赖会移动的索引。
- 用非 officecli 工具读取前先 `save` 或 `close`，避免读取尚未落盘的版本。用 `officecli validate` 和 `officecli view <文件> issues --json` 排查问题。

## 校验与渲染

先运行引擎校验，再用计划感知校验；`--template` / `--source` 只在适用时传。各格式的内容、结构与版面验收见上面的专属文档。

```bash
python scripts/office_engine.py validate --document <成稿> --format <word|ppt|excel> --report <引擎报告>
python scripts/validate_office.py --document <成稿> --format <word|ppt|excel> --plan <计划> --engine-report <引擎报告> --report <验收报告>
```

**校验顺序不能颠倒：** 先跑 `validate_office.py` 修完所有 failed 项，再打开渲染结果逐页审阅并填 `visual_review`。`visual_review` 是审阅记录，不是结构证据——它不能替代 `toc_matches_headings`、`footer_references_preserved`、`table_borders_complete`、`numeric_claims_match_tables` 这类确定性检查。详见 [Office 验收契约](../references/acceptance-contracts.md#word-验收的确定性结构项)。

**验收报告"通过"要理解为"下列内容都核过"，不是"文件能打开"。** 至少包含：目录条目与正文标题一致、每节页脚引用与模板一致、数据表每行都有框线、正文声明的数量与表格行数一致。只看 `overall_pass: true` 而不看这些检查项的具体 evidence，等于放弃验收。

托管登记 `office.document` 和 `office.validation`，验收报告必须完整、通过且对应相同文件哈希。计划格式见 [Office 验收契约](../references/acceptance-contracts.md#office-plan-and-report)。硬检查默认开（`require_caption_pairing`/`require_title`/`require_toc`），`minimum_image_count` 由 `planned_figures` 推导；关闭须写理由并在 `PLAN_STOP` 展示。全文（含图注/页眉页脚/附录）硬扫 `facts.json` 的 `forbidden_aliases`，命中 hard fail。步内每次「生成→校验」用 `iteration` 子命令登记（上限 5）；段落级增量修复只重跑受影响检查与受影响页渲染，报告含复用标记。直连按真实需求保留必要验收记录，不另交多余文件。
