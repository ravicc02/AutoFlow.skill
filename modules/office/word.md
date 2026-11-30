# Office submodule: word (.docx)

Dispatched from [the Office module](../office.md) when `format=word`. Select the authoring
backend from the resolved capabilities before editing:

- `minimaxdocx` or `minimax-docx`: preferred for complex report/thesis create,
  template fill, heading hierarchy, TOC, captions, and page layout.
- `officecli`: suitable for simple Word edits and remains the common inspect,
  validate, and render backend.

Word 首次验收使用 `scripts/office_engine.py` 和 `scripts/validate_office.py`。按选定后端查阅 [officecli SKILL.md](../../integrations/officecli/SKILL.md) 或对应作者工具说明。

## Report handoff

非开发类实操报告走托管流程，不直交。有模板用 `office.fill`，没有模板用 `office.create`；配图通过 `VISUAL_STOP` 后插入，保留模板和对应图位。正文中的运行结论依据 `task.result`，运行配图统一说明为基于本地真实产物制作，不写成个人实测或指定环境原始截图。按[需求映射](../../references/acceptance-contracts.md#word-报告范围与课程验收)分别验收本地运行、文档和课程原始证据；缺后者不阻断 Word，缺本次必验的本地运行结果则不放行。

Word 步骤照常跑首次结构校验和版面审阅，登记 `office.document` 和通过的 `office.validation`，再进入打包和交付审批。交付环节复用与文档哈希匹配的首次校验及版面审阅，不额外重跑 Word 结构检查、PDF 检查或逐页复检。首次未通过或文件已变更，回到受管 Word 步骤验收，不放行旧结果。按反馈修订时从最早受影响步骤执行 `revise`，保留交付文件名，不原地改写已冻结的产物。

Backend contract:

- `WORD_AUTHORING_SKILL` in the local `.env` can explicitly pin `minimaxdocx`,
  `officecli`, or one installed `github:<owner--repo>` Skill. `auto` selects
  available `minimaxdocx` first, then `officecli`; it does not classify the
  task. An explicitly selected but unavailable Skill is blocked,
  never replaced by officecli for authoring. Read the `skill_files` and
  `authoring_skill` returned by `direct-route` or `route` before authoring.
- In `auto`, `minimaxdocx` is selected whenever available, regardless of task
  shape. For complex reports and theses, read the checked-in package at
  [minimax-docx SKILL.md](../../integrations/minimax-docx/SKILL.md); verify it with
  `python scripts/autoflow.py capabilities --json`, and never silently
  substitute `officecli`.
- `officecli` remains suitable for simple Word edits; it is always the common
  inspect, validate, and render backend.
- Before a managed PLAN_STOP, `workflow.json.capabilities.office.word_backend`
  must report the selected backend as `available`.
- Existing managed runs retain their selected backend snapshot. Re-plan an
  existing run after changing the Word selection in the settings UI.

For `action=fill`, also read the [DOCX fill rules](../../docs/prompts/docx_fill_rules.md)
before editing the supplied template. Other Word actions do not need that file.

## Workflow (per action)

1. Inspect the document with `officecli view <file> outline|stats|text --json` and
   `officecli get <file> <path> --depth N` for structure. For template fills, inspect
   paragraphs, tables, headers, footers, section settings, placeholders, and embedded
   media; identify exact fill locations — do not guess from nearby labels.
2. If the selected backend is `minimaxdocx`/`minimax-docx`, use its local
   package instructions for authoring, then flush the document before handing
   it to officecli. If the selected backend is `officecli`, edit with L2 DOM
   operations:
   - `officecli add <file> <parent> --type paragraph --prop text=... --prop style=<id>`
     — supply an existing paragraph style ID/name; character styles and unknown IDs
     are hard errors (officecli does not silently fall back to Normal).
   - `officecli set <file> <path> --prop ...` for formatting; `--find X --prop ...`
     formats or replaces matched text; `/` scopes the whole document.
   - `officecli batch` for multi-step edits (atomic by default).
   - L3 `raw-set` only when L2 cannot express the change.
3. Preserve fixed text, styles, numbering, page setup, and template structure on fill.
4. Insert approved evidence with captions and explanatory text.
5. Verify with `officecli validate` + `officecli view <file> issues --json`; then run
   the plan-aware validation below and fix every failure.

## Word-specific plan checks (coursework/report templates)

- output path differs from the template;
- section settings, table shapes, headers, and footers are preserved;
- TOC is retained when the template contains one;
- a report or thesis has a real title, heading styles, and a generated or
  updateable TOC rather than plain-text labels;
- no placeholder tokens, template instructions, or Agent/AI voice remain;
  undeterminable slots are intentionally empty with no explanatory text;
- the report is written in the student's first person throughout, never third
  person for that student;

Both fill rules above are defined in the
[Office module report fill rules](../office.md#report-fill-rules-all-report-formats)
and detailed for `word` in the [DOCX fill rules](../../docs/prompts/docx_fill_rules.md).
- every body figure has one nearby caption, an introductory sentence, and an analysis
  paragraph; caption numbers are unique;
- minimum image count matches `requirement_map.json.planned_figures`;
- student voice and rendered-document review have recorded evidence.

For a filled reference document that must become a blank reusable template, build the
blank from the template directly with `officecli` edits (remove/clear body content,
keep the shell), then verify no placeholders or template instructions remain.

For new documents, choose a coherent format appropriate to the audience rather than
copying a lab-report layout by default.

## Render review

Render the final document (`officecli view <file> html --browser`, or open the static
HTML) and inspect every page for overflow, overlap, unreadable text, broken media,
and visual inconsistency. Record the review in `.autoflow/intermediate/plans/office.json`
(`visual_review.status=passed` with evidence) — the `rendered_document_review` check
fails without it.
