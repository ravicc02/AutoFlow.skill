# Office module (unified)

Use this module whenever a `.docx`, `.pptx`, or `.xlsx` file is created, edited, or filled.
It is the single entry point for all Office document work and dispatches to a format
submodule below.

## Actions

- `create`: create a new document/workbook/deck without an existing template.
- `edit`: revise an existing file while preserving unrelated content and structure.
- `fill`: fill a supplied template without rebuilding its shell.

Every office step must declare `format` in `{word, ppt, excel}`. Read the dispatched
submodule before acting:

| format | Read | Purpose |
|--------|------|---------|
| word  | [Word](office/word.md) | DOCX creation, editing, template filling |
| ppt   | [PPT](office/ppt.md) | PPTX creation/editing with visual review |
| excel | [Excel](office/excel.md) | XLSX workbooks, formulas, tables, styling |

**非开发类 Word 实操报告保留托管流程、首次校验和版面审阅。** 最终交付复用首次验收证据，详见 [Word 报告验收与交付](office/word.md#report-handoff)。

## Backend

An explicit `WORD_AUTHORING_SKILL` selection from the local settings page
overrides automatic Word authoring. In `auto`, the router selects checked-in
`minimaxdocx` when available, otherwise `officecli`; it does not infer document
complexity. Pin `officecli` for a simple edit when that is the intended
authoring tool. `excel` and `ppt` remain on
`officecli`. AutoFlow always uses
`officecli` through `scripts/office_engine.py` and `scripts/validate_office.py`
for common validation and rendering, regardless of the Word authoring backend.
If the selected backend is missing, report a blocked capability and stop; never
silently substitute another backend. Read `workflow.json.capabilities.office`
for the selected backend and runtime status. The route returns both
`modules/office.md` and the format submodule in `module_files`; read both,
then the selected Skill file before authoring. Existing managed runs keep
their selection snapshot until re-planned.

The official operating manual is [officecli SKILL.md](../integrations/officecli/SKILL.md) (checked-in
package copy) — read it before working; the sections below only distill the
constraints that prevent costly mistakes and do not replace the official
documentation.

在托管模式，Office 接收原始需求和已批准的任务及图像素材；不得使用尚未通过 `VISUAL_STOP` 的受管图像。按 [验收契约](../references/acceptance-contracts.md) 写 `.autoflow/intermediate/plans/office.json`。

## Report fill rules (all report formats)

Three rules apply to every report-shaped document, not only `word`:

- **Undeterminable content stays blank.** Any figure or text value the available
  material does not establish is left unfilled, with no explanatory note in the
  document — no "TBD", no "待补充", no comment about the missing item, no
  placeholder token. The user decides what goes there. An empty slot is a valid
  deliverable state, not a validation failure.
- **First person only.** Report prose is written in the submitting student's own
  first person ("我"/"本人", or "I"/"my"). Never refer to that student in third
  person ("该学生", "the student").
- **Required-content lists are coverage, not an outline.** A guidebook's "内容要求 /
  必须包含的内容 / 建议内容 / 评分点" is a checklist of what the document must
  prove, not a ready-made chapter list. Author the outline from the material
  itself (see [设计目录的方法](#设计目录的方法)), then check the outline against the
  list as coverage. Only an explicit "目录必须为…" or a template with fixed
  chapter headings overrides this.

### 设计目录的方法

1. **把清单当验收项，不当标题。** 清单通常混合了“对象/模块”“成果物”“证据”“测试”
   “总结”等不同性质的内容。先给每条标注它属于哪种性质，再决定它是并入某个章节的
   一小节、写进对应章节的段落，还是根本不需要独占结构。
2. **证据跟随被证明的对象，不单独成章。** 截图、命令输出、日志、页面动态数据属于
   “证明某件事”的证据。它们应放在被证明内容所在的章节里：环境信息图放进环境与需求
   章，服务与端口输出放进发布运维章，测试记录放进测试章。不要设“运行证据”“截图”
   “附录证据”之类把证据集中到一处的章节；只有原始记录（接口表、命令速查、Git 记录）
   这类**查阅类**材料才进附录。
3. **按交付物自身的逻辑建一级章节。** 常见可用骨架：项目背景 → 需求与约束 → 设计
   → 分模块实现 → 部署与运维 → 测试与结果 → 安全与总结。也可以是流程阶段、对象、
   时间线，取决于任务性质。一级章节数量由材料决定，不追求与清单条数相等。
4. **清单里无法落地的项不要硬撑成章节。** 没有真实材料（如没有 Git 历史）的建议项
   直接省略；不要为凑齐条数新开章节、不要把缺项写成“缺失项”。
5. **回头做覆盖核对。** 目录定稿后，逐条对照清单，确认每一条必含内容都能在正文某个
   章节或段落找到落点；找不到就补内容或补小节，而不是把它升级成新的一级章节。
   用 `.autoflow/intermediate/plans/outline_coverage.json` 记录“清单项 → 落点章节”
   的映射，供计划审阅，不写进交付物。

计划里用 `outline_source` 说明目录来源：`authored`（自行拟写，默认）或
`fixed`（模板或需求明确固定了章节，需在 `outline_fixed_reason` 写明依据）。

**目录是否照搬清单，由 Agent 依当前指导书判断，不以脚本阈值为通过标准。** 指导书
的清单条目、命名和性质随每一份文档而变，同行比阈值既不能跨文档复用，也会误伤合理
自拟目录；因此 `validate_office.py` 不再判定目录合格与否。Agent 必须在计划审阅材料
里给出 `outline_source`、`outline_coverage.json`（清单项 → 落点章节）和照搬与否的
判断依据，按[判断类规则](../references/judgment-rules.md#r1-内容清单不等于交付物目录)
（R1）执行。脚本仍保留「有无目录域、标题样式是否存在」等确定性结构检查。

For `word`, the authoritative detail is in the [DOCX fill rules](../docs/prompts/docx_fill_rules.md).
The [ppt](office/ppt.md) and [excel](office/excel.md) submodules apply the same
two rules to their own content and restate them in their plan checks.

## officecli key constraints

- **Layers**: L1 read/inspect → L2 DOM edit → L3 raw XML. Prefer higher layers; add
  `--json` for structured output.
- **Help is the schema**: before guessing property names or value formats, run
  `officecli help <format> <element>` (or `--json` for machine-readable schema).
  One help query beats guess-fail-retry loops.
- **Addressing**: paths are 1-based XPath-style (`/body/p[3]`, `/slide[1]`,
  `/Sheet1/A1`); prefer stable-ID paths (`/body/p[@paraId=...]`,
  `/slide[N]/shape[@id=...]`) in multi-step edits — positional indices shift on insert.
- **Resident mode**: officecli keeps files in memory and auto-flushes. Only run
  `officecli save` / `officecli close` before a non-officecli program reads the file
  (Word, Excel, renderers, delivery).
- **Atomic batches**: use `officecli batch --json` for multi-step edits; any failed
  item rolls back the whole batch unless `--best-effort` is deliberate.
- **Verify after every file change**: run `officecli validate <file>` and
  `officecli view <file> issues --json`; fix findings before proceeding.

## Validation contract

Run the engine checks first, then the full plan-aware validation:

```bash
python scripts/office_engine.py validate \
  --document <output> --format <word|ppt|excel> \
  --template <template> --source <source> \
  --report <run>/.autoflow/intermediate/artifacts/office_engine_validation.json

python scripts/validate_office.py \
  --document <output> --format <word|ppt|excel> \
  --template <template> --plan <run>/.autoflow/intermediate/plans/office.json \
  --engine-report <run>/.autoflow/intermediate/artifacts/office_engine_validation.json \
  --report <run>/.autoflow/intermediate/artifacts/office_validation.json
```

Register both `office.document` and `office.validation`. The core rejects an office
step if the report is failed, incomplete, stale, or refers to a different file hash
(`office_acceptance` validator). The engine report is reused only when document,
template, source, and validator fingerprints all match; use `--force` only for
cache diagnosis.

After the file is final, render it (e.g. `officecli view <file> html` or the
submodule's render step) and record a passed rendered visual review in the plan
before completing the step.
