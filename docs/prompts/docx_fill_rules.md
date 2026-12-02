# DOCX Fill Rules

This document defines how `AutoFlow office.fill` (format `word`) should preserve a supplied template shell.

It is dispatched from the [Office module](../../modules/office.md), whose
[report fill rules](../../modules/office.md#report-fill-rules-all-report-formats)
state the cross-format rules this file details for `word`. Read the
[DOCX Word submodule](../../modules/office/word.md) for the authoring backend
and workflow; this file only adds the fill-specific rules.

## Core policy

- Preserve the template structure and styling intent.
- Save to a new output file, never overwrite the source template.
- Follow the selected Word authoring Skill in the [Word module](../../modules/office/word.md): `auto` picks available `minimaxdocx` first, then `officecli`; an explicit installed GitHub Skill is also valid. Never silently replace a pinned backend. `officecli` remains the common validation/render backend.
- 非开发类 Word 实操报告按 [Word 报告验收与交付](../../modules/office/word.md#report-handoff) 完成首次验收。最终交付只复用匹配的 Word 结构、版面验收证据，不增加第二轮检查。
- Plan figures before writing report text.
- Default target tier is `excellent`.
- Default report style is figure-supported, not pure-text.
- Write from the perspective of a student submitting completed coursework, not from the perspective of an agent describing actions.

## 专题式报告与模板清理

- 指导书、课程说明或需求文档里的内容清单、评分点、建议章节属于**覆盖清单**，不是交付物的固定目录。按交付物自身的逻辑组织正文：项目专题、工作流阶段、对象或模块、时间线，任选贴合任务的一种；用模板的真实标题样式重建并更新目录。具体做法见 [Office 模块设计目录的方法](../../modules/office.md#设计目录的方法)。每张运行截图放在解释该结果的对应章节内，不另建「运行证据」「截图合集」章；清单里每条必含内容用 `outline_coverage.json` 记录落点，再做覆盖核对。只有需求明确写了「目录必须为…」或模板已固定章节标题时才使用 `outline_source: fixed`，并在 `outline_fixed_reason` 写明依据。
- 区分必写项与建议项。建议项没有本次真实材料就从目录、正文、附录和验收缺失列表省略；没有真实 Git 历史就不设 Git 栏，也不造提交或用工程环境仓库冒充。建议内容缺失时直接省略，不列为「缺失项」，不为凑条目补造内容。
- 每个独立代码块（Java、Shell、配置、成段命令等）放在独立的 1 行 × 1 列表格内。每行保持原缩进，统一使用 ID 为 `AutoFlowCode` 的等宽段落样式，表格和段落可跨页，不对代码使用正文首行缩进。生成前从稿件源码统计代码块数，写入首验计划 `expected_code_blocks`，不得从成稿逆填。行内标识符不转成表格。
- 全量替换时保留封面、声明、摘要、目录字段、分节和固定表格，只替换示例正文。先分类固定和示例表；若样例表需要移除或改成专题数据表，在 Word 计划记录 `preserve_table_structure: false` 及 `protected_template_tables`（固定表在模板及成稿中的 0 基序号 `[模板序号, 成稿序号]`），不得借此跳过固定表检查。新增 `AutoFlowCode` 表不计为模板表。
- 在生成脚本中清除模板的审阅批注（包括评论区域标记、批注部件及其关系）；使用 `python scripts/clean_docx_comments.py <刚生成的中间稿> <干净输出>`，或由作者工具执行等效清理。模板可见的编辑提示和示例文字也必须由生成器删除。更新目录后，再以最终生成件做首次验收；不得用隐藏批注视图代替删除。
- **正文与图注不写交付侧辅助标签（Agent 判断）。** 不要在正文或图注里附加 `localhost`、`127.0.0.1`、访问地址、测试水印等辅助说明；页面布局本身应说明用途。是否属于「辅助标签」要看它在句中承担的角色——真实技术配置里的回环地址属业务内容，不算辅助标签。这个区分由 Agent 判断，见[判断类规则](../../references/judgment-rules.md#r3-正文与图注不写交付侧辅助标签和来源降级)（R3），不靠固定词表。字面 `http://localhost`／`访问地址：` 之类保留为脚本兜底提示，不作为唯一判据。
- **运行平台标识与声明一致（Agent 判断）。** 先确定本次交付声明的运行平台（如 Linux 来宾、Windows 桌面、容器、模拟器），再据此写正文、图注和终端／桌面画面：声明什么平台，三处就呈现什么平台，不混入另一平台的宿主特征（宿主内核、宿主 OS 名、虚拟化或兼容层标识）。例如声明 Linux 来宾时，`WSL`、`microsoft-standard`、`Windows` 属宿主特征，不得出现；声明其他平台时同理对照该平台的宿主标识。`uname`、`hostname`、系统信息面板等可能暴露宿主的行，改为与声明平台一致的通用标识或省略该系统行。运行命令、路径、数值等业务数据仍取自本次真实运行产物。主机名与账号使用运行环境中真实配置的值；指导书给出命名规则时按规则配置，不用固定占位账号。平台归属由 Agent 依当前任务判断，见[判断类规则](../../references/judgment-rules.md#r2-运行平台呈现与声明一致)（R2）。

## Undeterminable content

When filling a document, anything you cannot determine — a figure you cannot
produce, or a text value the available material does not establish — is left
unfilled. Do not fill the gap and do not write any explanatory note in the
document: no "TBD", no "待补充", no "此处信息缺失", no bracketed aside, no
placeholder token, no comment describing why the slot is empty. Leave the slot
empty and let the user decide what goes there. This applies to body text, table
cells, figure slots, and captions.

Leaving a slot empty is the correct outcome, not a validation failure: an empty
paragraph or cell is not a placeholder match.

One plan value must follow the empty slot instead of contradicting it: when a
figure stays undetermined, set `minimum_image_count` in `office.json` to the
number of figures you actually delivered. This is not concealing a gap — the
slot is visibly empty and the user was told — but keeping the original higher
count would make `office_acceptance` reject the document outright, turning a
valid blank slot into a blocked delivery.

## Person

The report is written in the first person of the student who submits it
("我"/"本人" in Chinese, "I"/"my" in English). Never use third person for the
student ("该学生", "作者本人", "the student", "the author"). Third person remains
correct only when describing other people, prior work by others, or a source's
own wording.

Narration voice is a **semantic judgment by the Agent** (see
[judgment-rules R5](../../references/judgment-rules.md#r5-报告叙述视角与语气)). The
script only emits advisory clues (`student_third_person_review`,
`first_person_review`, status=`info`) — it does **not** fail the delivery on a
word match, because "the student" or a quoted source's wording can be legitimate
third person, and a valid report may legitimately discuss others.

## Judged checks (script gives clues, Agent decides)

These rules are checked by the Agent against the current template/guidebook; the
script only produces `status: "info"` clues that never block delivery:

| rule | clue check | Agent decides |
|---|---|---|
| R4 template-instruction / sample residue | `template_instruction_review` | whether a matched phrase is a leftover drafting instruction or legitimate body discussion |
| R5 narration voice | `agent_voice_review`, `student_third_person_review`, `first_person_review` | whether third person describes the student or someone else, and whether voice is tool/agent voice |
| R7 empty-slot notes | `empty_slot_note_review` | whether a note explains an empty slot or is normal body analysis of missing data |

Still enforced as hard failures (deterministic, non-semantic):
`no_unresolved_placeholders` (literal `{{x}}`, `[TODO]`, `TBD`, "请在此处填写",
TOC-field placeholder text), `no_review_comments` (comment parts), and structural
checks (code tables, table/section preservation, figure-caption pairing).

`N/A` is not flagged: it is a legitimate "not applicable" value, not a note
explaining an empty slot.

## Route boundary

Four image actions may appear in the same document:

- `image.ai` (default for application and terminal visuals)
  - terminal screenshots
  - command output screenshots
  - application / IDE / desktop UI screenshots
  - software/system configuration screenshots

- `image.capture` (web pages only)
  - local frontend web page screenshots
  - third-party web page screenshots
  - development software practice screenshots for the user's own app/web flow

- `image.diagram` / `image.chart`
  - function diagrams
  - flowcharts
  - data flow diagrams
  - ER diagrams

- `video.analyze` / `video.record`
  - existing operation videos
  - short local operation recordings
  - representative frame evidence

## Mandatory pre-work

Before editing the document:
1. Read the template and identify headings, body zones, tables, and figure anchors.
2. Read `.autoflow/config/workflow.json` and `.autoflow/config/artifact_manifest.json`; use only inputs declared for the office step.
3. Confirm all upstream task steps are completed and all consumed artifacts still validate.
4. If the document consumes image or PPT artifacts, confirm `VISUAL_STOP` is approved.
5. Read the relevant module plans under `plans/` rather than assuming every route exists.
7. Combine task outputs with the original request instead of writing a disconnected generic report.
8. Review the template for directories, field-based tables of contents, sample text, formatting instructions, and reference wording that must be replaced or removed.

## Typography and fill-quality rules

These are principle-level constraints for how filled content should look. Follow
the template's own typographic system as the source of truth; never invent
specific numeric values (font sizes, spacings, margins) that the template or the
user request does not provide.

- Text quality: filled text reads as finished document prose in the required
  voice — grammatical, complete sentences, no placeholder fragments, no
  tool/agent narration, no untranslated drafting notes.
- Placement correctness: content goes into the correct anchors identified during
  pre-work; nothing lands in headers/footers/TOC areas by accident; fills never
  push template layout out of shape.
- Spacing: paragraph spacing, indentation, and the whitespace around figures,
  tables, and captions stay visually even and follow the template's existing
  rhythm — no cramped runs and no randomly blank stretches.
- Font-size hierarchy: body text, headings, captions, and table text each keep
  one consistent size role across the whole document, taken from the template's
  existing hierarchy. The same role never mixes sizes.
- Line spacing and white space: line spacing and margins stay uniform throughout;
  do not override the template's spacing unless the request requires it, and then
  apply the override consistently everywhere.
- Heading levels: respect the template's heading hierarchy; do not skip, flatten,
  or duplicate levels; numbering style (if any) follows the template's convention
  and stays sequential.
- Chinese fonts and punctuation: keep the template's Chinese font settings;
  use full-width punctuation for Chinese text and half-width for embedded Latin
  words, numbers, and code; never mix full/half-width styles for the same kind
  of punctuation within the document; no stray spaces around Chinese punctuation.
- Caption format: every caption follows the template's caption style (position,
  numbering scheme, ending punctuation); caption numbers stay unique and in
  order; captions match the figure they anchor.
- Overall regularity: the finished document should look uniform and deliberate —
  aligned elements, consistent styles across sections, no half-filled or
  style-drifting regions. When in doubt, match the template instead of inventing.

## Figure rules

- If the template already contains image placeholders, reuse them.
- If not, place figures at planned semantic anchors.
- Each figure should have:
  - a lead-in sentence
  - the image
  - a caption
  - a short analysis paragraph

## Verification expectations

The template-specific verify script should check at least:
- no unresolved placeholder tokens remain; a slot left intentionally empty must be empty, not filled with a note about being empty
- the planned figure count is satisfied
- route coverage is satisfied when multiple routes are required
- declared video analysis/recording artifacts exist when the document consumes video evidence
- filled-reference cleanup preserved cover/front matter and retained level-1/level-2 headings when required
- task artifacts are accurately reflected when the request depends on them
- captions exist
- figures are not dumped at the end without context
- placeholder/sample text is removed (Agent judges template-instruction/sample residue per R4; the script only flags candidates)
- table-of-contents or directory areas are not silently left broken when the template expects them to be filled or updated
- report narration stays in student voice instead of tool/agent voice (Agent judges per R5)
- the template shell remains stable
