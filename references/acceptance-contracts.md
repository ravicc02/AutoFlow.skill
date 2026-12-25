# Acceptance contracts

Read this reference when preparing PLAN_STOP or DELIVERY_STOP, or when a run includes Word, video, images, or packaging.

## Requirement map

`requirement_map.json` is required before PLAN_STOP approval. Every required item contains:

- a stable id and source;
- a concrete description and acceptance criteria;
- one or more declared evidence artifact ids;
- a validation status;
- optional scoring weight and notes.

`planned_figures` 只登记图像模块要制作或采集的图，注明 `requirement_ids` 和 `route`（`capture`、`ai`、`diagram`、`chart`）。有图任务 `planned_figures` 不得为 0/空；`minimum_image_count` 由 `planned_figures` 推导，不手工调低放行。修订流继承原 `requirement_map` 与 `defect_regression` 历史缺陷清单，只增不删（删须用户批准）。每张图必须匹配声明该动作的步骤；候选不唯一时填 `step_id`。已由用户提供、只复用的原图直接映射需求与来源，不虚建图像步骤。

### 运行配图的逐图验收

在 `PLAN_STOP` 审阅中逐图展示 **图号、图位或交付文件、路由、取材来源、要核对的可见结果**，并绑定 `requirement_ids`。可将取材写入图项 `source`，将可见结果写到对应需求的 `acceptance`。运行尚未开始时，写检查条件，不预填执行结果。

- **命令行结果 → `ai`**：写出产生画面的实际执行步骤、预期产物文件或日志段，以及要和原始输出核对的内容。例如「F03 → Word 运行结果 → `verify_stats.py` 日志 → 图中总词数、汇总值与日志一致」。不以预期输出替代未产生的产物。
- **真实网页 → `capture`**：图位 `id` 用不重名的文件安全名称，`source` 写触发操作和预期状态，可预先确定时登记 `expect_visible` 选择器。运行时按[网页采集](../modules/image.md#网页采集)执行。完成节点必须提交匹配计划图位、当前运行／节点／修订与 PNG 哈希的官方脚本回执；目录存在或手填通过不能代替。截图不替代并发、持久化等行为测试。

AI 图位注明 `scene`（`terminal`、`app`、`ui`、`static`）；终端图另填 `terminal_os: "linux"` 或 `"windows"`，非实操的演示可标 `static_demo: true`。在 `image.assets` 目录根部登记 `terminal_review.json`，例如：

```json
{
  "figures": {
    "F03": {
      "file": "img_003.png",
      "sha256": "成图的 SHA-256",
      "scene_passed": true,
      "content_passed": true,
      "username": "会话用户名",
      "current_time": "2026-12-03T02:29:00+08:00",
      "prompt": "画面中的完整终端提示符"
    }
  }
}
```

看过全图、核对身份、时间、日志和布局后才写通过；脚本只检查图位、文件、哈希和字段，不识别画面。登记前同步保留来源文件或日志段。旧计划中的 `scene: "vmware"` 仍读取其原来的 `vmware_review.json`，不是新任务分类或新图位的推荐写法。视觉审批以[审批门](stop-gates.md#visual_stop)为准。

在交付审批前，将清单状态改为 `verified`，本次必验项记录为 `passed` 并能在 `.autoflow/config/artifact_manifest.json` 找到已登记证据。

### Word 报告范围与课程验收

在 `PLAN_STOP` 前，按用户委托的范围拆分混合条款；例如「按模板说明 systemd 部署流程，并证明本机服务真实运行」应拆成报告内容和课程实测两项：

- **本次交付必验项**：模板、正文、已计划配图、Word 首次验收等，设 `required: true`，映射到本次实际交付证据。`target_tier` 写明「Word 报告制作，不含课程实测验收」，不承诺课程满分或达标。
- **范围外课程实测项**：仅由指导书要求、未由用户委托取证的实测条件，保留条款来源和验收标准。没有原始证据时设 `required: false`、`evidence_artifacts: []`、`validation.status: pending`，在 `notes` 记录原因和对课程验收的影响。不在 `delivery_review.json.requirement_results` 填通过；在计划和交付限制中说明。`verified` 仅表示本次交付的必验项通过。
- **运行及配图**：本次委托的运行映射到 `task.result` 和 `task.run_artifacts`；图位按[逐图验收](#运行配图的逐图验收)绑定实际产物。静态示意只映射说明项；生成图不证明原始实测。计划与交付按本次范围正面说明做法，例如「按实际命令输出生成终端操作图，逐图核对后填入原图位」。在运行和验收记录中区分平台、原始取证和生成配图；不把未委托的个人取证当作必答问题，不套用既往报告或追加免责话术。用户问及来源或原始证据影响验收时，如实说明。

不得用这项规则降格用户明确委托的原始证据交付，也不得降低 Word 首次验收或放行缺失的本次必验项。

## Office plan and report

在 `.autoflow/intermediate/plans/office.json` 使用 `autoflow/office-plan/1.0`。按[格式路由](../modules/office.md#格式路由)选择对应文档。硬检查**默认开**：`require_caption_pairing`、`require_title`、`require_toc`（有目录域时）默认为 `true`，`minimum_image_count` 由 `planned_figures` 推导；关闭任一硬检查须在计划中写明理由并在 `PLAN_STOP` 展示，计划 diff 可见开关变更。运行顺序见 [Office 校验与渲染](../modules/office.md#校验与渲染)；`info` 是给 Agent 的语义复核线索，不是确定性失败——但 `forbidden_phrases`/`forbidden_aliases` 命中是 hard fail 的 check，不是 info。

托管登记 `office.document` 与 `office.validation`。验收报告失败、不完整、过期，或其文件路径和哈希与成稿不符，均不得完成节点。

### Word 验收的确定性结构项

以下检查由 `validate_office.py` 硬判，任一失败即不得交付。它们曾经只查"存在性"，导致目录失真、正文无页码、表缺框线、附录数量不符都能通过验收；现在按下列口径核对**内容**：

| 检查 | 核对内容 | 常见故障 |
| --- | --- | --- |
| `toc_matches_headings` | 目录缓存条目与目录域所选层级的实际 Heading 标题一致（默认 1–3） | 模板原目录原样保留：仍列已删的「附录 B」、缺新增的「3.2.1」 |
| `footer_references_preserved` | 每节 `footerReference`/`headerReference` 的 r:id 与 `pgNumType@start` 与模板一致 | 删说明段时连带清掉 `footerReference`，正文 1–53 页无页码 |
| `table_borders_complete` | 表内多数行有 `tcBorders` 时，个别整行无框判失败 | 按模板末行（本身无框）克隆扩展行，新增 4 行全无框 |
| `numeric_claims_match_tables` | 同前缀编号表紧邻的前导段落或标题中，单一「全部／共 N 项／条」与实际数据行数一致 | 表前声明「全部 84 项」，表格实际 55 行 |

这些检查只覆盖表中定义的结构。多个数量的归属、自定义目录样式等由 Agent 结合模板和证据复核；自动检查通过不替代语义审阅。发现失败回 Word 步骤修正，不能靠改 `visual_review.evidence` 放行。

### Word 目录组织与逐图归属

完整论文和专题报告在 Office 计划中设置 `require_outline_review: true`，并以 `outline_coverage` 指向 `.autoflow/intermediate/plans/outline_coverage.json`（绝对路径或相对于 Office 计划的路径）。托管 Word 的 `create` 和 `fill` 对含目录域或至少两个一级标题且有正文图的成稿自动要求该复核。其他报告按任务范围启用。机械编辑、独立润色和其他文件格式不自动新增本项。

生成前建立以下计划。沿用既有需求 ID。成稿标题使用 Word 的 Heading 样式，目标标题填写包含编号的完整标题。后端会以标题顺序和层级逐项比对。图位登记全部正文图，排除首个正文标题前的封面校徽等装饰。图注放在图片下方同一小节。裁切或重新编码时，用交给 Word 插入的最终图像字节计算 `image_sha256`，在结构复核后保存。允许明确说明理由的重复用图，每个复用图位都填写 `reuse_reason`。没有正文图时填写 `figure_placements: []`。

| `outline_coverage.json` 字段 | 内容 |
| --- | --- |
| `outline_source`、`outline_fixed_reason` | `authored` 或 `fixed`。后者附明确要求的出处和适用范围。 |
| `headings` | 按正文顺序填写 `[{"level": 1, "text": "1 系统设计"}]`。 |
| `coverage` | 保留已有的 `guide_item`、`target_section` 和顶层 `method_notes`。每条必含项补充 `id` 和一个或多个 `target_headings`。例如为 R1 登记 `"target_headings": ["1 系统设计"]`。`target_section` 中的范围或说明可继续保留。 |
| `figure_placements` | 每项含 `image_id`、`target_heading`、`caption`（如“图1-1 系统架构”）、`purpose`、`image_sha256`。 |

旧项目恢复时在原计划上补齐标题、逐图落点和可定位的覆盖字段，保留原有说明。初稿预检可在 Office 计划副本中仅保留 `outline_coverage`，暂不要求正式语义复核。正式验收在 Office 计划写入 `outline_structure_review`，包含 `status: passed`、最终 `document_sha256`、`outline_coverage_sha256`、`outline_evidence` 和 `figure_evidence`。结合指导书和成稿记录覆盖、目录组织、逐图落点及例外的具体判断。脚本核对标题、章节、相邻题注和嵌入图片哈希。标题关键词、章节匹配率与图分布仍通过 `outline_review` 提示，是否合理由 Agent 判断。错放或缺少正式复核不能凭目录缓存正确放行。计划或 Word 改动后重新验收。托管在登记与签收时重读文档和计划。

在 Office 计划用 `word_action` 记录实际动作（`create`、`fill`、`edit` 或 `improve`），供独立校验识别自动适用范围。对于 `authored` 中提示的可疑一至三级标题，先检查并移走跨模块堆放的图片。确需保留的专题，在 `outline_structure_review.heading_reasons` 中以完整标题为键逐项说明依据。只提供定位信息的附录证据索引可直接保留。

### Word 润色验收

需要润色的 Word 步骤必须启用 `require_word_improvement: true`，登记 `office.document`、`office.validation` 与 `improve.report`。`office.validation.checks` 必须含 `name: "word_improvement_review"` 且 `status: "passed"`，并含可回读的完整 `word_improvement_review` 对象。对象中的 `document_sha256` 必须等于当前 `office.document` 哈希；`improve_report` 必须指向已登记的 `improve.report`，并记录该报告的 `improve_report_sha256`。

`word_improvement_review` 必须至少包含：

- `examples`：至少 3 条不同成稿摘录，`section` 分别覆盖 `opening`、`result`、`revision`，每条含 `location`、`excerpt`、`reason`。
- `number_crosscheck`：覆盖全部结构性数字（脚本枚举、逐个对证据，下限 3 个）；每项含 `name`、`value`、全部 `locations` 和 `evidence_source`，写清「出现位置 → 证据来源」。
- `figure_audit`：抽样随规模缩放——覆盖率 ≥50% 且每章至少 1 张（小报告下限 2 张实际存在且不同的图）；每项含 `figure`、`location`、`actual_content`、`caption`、`assessment` 和 `status: "passed"`，说明「画面实际内容 → 题注/说明是否一致」。审计条数/总数必须可算。
- `source_document`：可回读的 `.docx` 初稿快照。`improve.report` 必须含 `source_document_sha256`、`polished_document_sha256`、`revisions`、`term_table`、`number_crosscheck`、`figure_audit` 和 `unresolved_items`；两项哈希必须分别匹配初稿与成稿，未解决项不得仍标记通过。

缺项、报告文件哈希变化、初稿/成稿哈希不符、摘录不在成稿、数字或图审计不足、图注不在成稿或任一图审计未通过，均拒绝完成节点。校验报告的检查项名称固定为 `word_improvement_review`。纯机械 Word `office.edit` 仅可在工作流以 `word_improvement_exempt` 记录具体理由后豁免。

### 视觉审查不能代替结构检查

`visual_review` 是 Agent 看过渲染结果后的记录，**不是证据**：它只证明"有人声称看过"，不证明目录、页码、框线、数量真的正确。Word 报告 `VISUAL_STOP` 强制、不可 `not_applicable`，样例渲染页先经用户批准再批量生成。因此：

- 必须先让 `validate_office.py` 的确定性检查全部 passed，再填 `visual_review`；顺序反了会让"看过了"掩盖未修的结构缺陷。
- `visual_review.evidence` 要写清**看了什么、在第几页看到什么**，例如「PDF 第 2–3 页目录含 3.2.1、无附录B；第 4–53 页每页页脚有第 N 页；附录A 表 56 行（含表头）」。
- 声称"逐页看过"但拿不出页码级证据的，视为未审阅；无页码定位的套话 evidence 格式校验直接拒绝。

## Video report

Run `video_process.py analyze` after recording, creating, or processing a video. Its output uses `autoflow/video-validation/1.0` and records duration, dimensions, codec, SHA-256, sampled frames, and checks. Do not accept a video with zero duration, unknown dimensions, unknown codec, or failed requested frame sampling.

## Package manifest

Every `include_paths` item in `.autoflow/intermediate/plans/package.json` must include `requirement_ids`. `submit/` holds only final deliverable content; `package_submission.py` refuses secret, VCS, cache, key, Office temporary paths, compiled build output (`dist/`, `build/`, `target/`, `out/`, `bin/`, `obj/`, `.next/`, `*.exe`, `*.dll`, `*.class`, …), editor/tool metadata (`.idea/`, `.vscode/`, `coverage/`), and AutoFlow run metadata (`manifest.json`, `*_manifest.json`, `workflow.json`, `artifact_manifest.json`, `run_state.json`, `requirement_map.json`, `delivery_review.json`). Its manifest uses `autoflow/package-manifest/1.0`, is written to `.autoflow/intermediate/plans/` as run metadata, and records hashes, archive names, requirement mappings, and folder/archive equality. `validate_package_acceptance` requires the bundle, zip, and folder below `submit/`; the manifest itself is exempt and lives outside `submit/`.

Run project/source verification before assembly in `.autoflow/intermediate/verification/`. After assembly, run `package_submission.py --verify-only`; this read-only check must confirm manifest/folder hashes, folder/archive equality, ZIP integrity, and zero forbidden files in both the folder and the archive. Any write inside `submit/` invalidates delivery and requires a package revision.

## Delivery review

Before DELIVERY_STOP approval, fill `delivery_review.json` using schema `autoflow/delivery-review/1.0`:

- exactly one result for every required requirement;
- 每件登记产物恰好一条；Word／PPT 共用 `office.document` 或 `office.validation` 等 ID 时，`artifact_results` 按 `id` 与 `producer`（步骤 ID）分别填写；唯一 ID 可省略 `producer`；
- `present=true` and `correct=true` for each result;
- evidence artifact ids that exist in the manifest;
- no unresolved issues;
- `review_completed=true` and `overall_pass=true`.

The delivery gate validates this file instead of accepting a narrative claim that the work is complete.

### Independent review (mandatory)

Before DELIVERY_STOP, a reviewer who did not produce the artifacts (a
sub-agent or a fresh session) re-checks every required requirement
read-only against `requirement_map`. `delivery_review.json` must contain:

```json
"independent_review": {
  "reviewer_id": "<reviewer identity>",
  "executor_id": "<executor identity>",
  "record_id": "<review record id>",
  "items": [{"requirement_id": "R1", "status": "passed", "location": "<where verified>"}]
}
```

`reviewer_id` must differ from `executor_id`, every required requirement
needs a matching item with a concrete `location`, and the executor may not
fill in `correct` for their own work. A missing or self-authored
`independent_review` fails the delivery gate.

## 事实注册表 facts.json

`PLAN_STOP` 前在 `.autoflow/config/facts.json` 建立事实注册表（示例见
[examples/facts.example.json](../examples/facts.example.json)）：环境、模拟器、
版本、身份、关键数字等已定事实逐项登记，并列 `forbidden_aliases`（与事实
矛盾的别名，如事实为 Lab30 AVD 时禁用其他模拟器名）。验收对全文硬扫——
正文、图注、页眉页脚、附录都在内；`forbidden_aliases` 或
`forbidden_phrases` 命中即 hard fail（check 级，不是 info 线索）。多文档
run 的所有 deliverable 共享同一 `facts.json` 与术语表；事实变更走 `revise`
并使受影响文档 `stale`。

## 内容硬指标与模板残留

以下由脚本硬判，任一失败不得交付（阈值按任务类型在计划中声明，
`PLAN_STOP` 展示）：

- 正文字数下限（按任务类型定；只有标题的章节不计入有效正文）。
- 图注覆盖率：每图必有题注；图题编号唯一、题文去重、图-题注配对
  （`require_caption_pairing` 默认开）。
- 单文档 media 数量上限与重复率拦截（整本指导书图片塞入、重复图刷数
  都会被拦）；章节图分布检查，防止绝大多数图堆在一章。
- 模板/指导书残留：与模板或指导书原文大段重合（n-gram 相似度超阈）
  默认 fail，固定结构段白名单除外；示例姓名/学号/示例结果单独清单核对，
  原样保留指导书示例段会被拦下。

## 多文档与增量修复

- 一个 run 声明多份 `deliverables`，共享 `facts.json`/术语表。任一文档
  `revise` 后生成受影响清单，其余受影响文档标记 `stale` 并逐份重验；
  docx 定稿后同名 PDF 必须由同一哈希版本导出并登记，PDF 过期交付门
  fail。`submit/` 禁 `*.bak`/`*.tmp`/锁文件。
- 增量修复快车道：段落级 patch 只重跑受影响检查 + 受影响页渲染；
  润色只查改动段（31 条对改动段全查，未改段复用既有记录），校验报告
  含复用标记。整份重生成须说明理由，并受预算/熔断约束
  （`failure_fingerprint` 同指纹第三次 revise 被拒、步内 `iteration`
  上限 5）。
