# Acceptance contracts

Read this reference when preparing PLAN_STOP or DELIVERY_STOP, or when a run includes Word, video, images, or packaging.

## Requirement map

`requirement_map.json` is required before PLAN_STOP approval. Every required item contains:

- a stable id and source;
- a concrete description and acceptance criteria;
- one or more declared evidence artifact ids;
- a validation status;
- optional scoring weight and notes.

`planned_figures` maps each planned visual to known requirement ids and one image route: `capture`, `ai`, `diagram`, or `chart`.

### 运行配图的逐图验收

在 `PLAN_STOP` 审阅中逐图展示 **图号、图位或交付文件、路由、取材来源、要核对的可见结果**，并绑定 `requirement_ids`。可将取材写入图项 `source`，将可见结果写到对应需求的 `acceptance`，不新增审批或必填 JSON 字段。运行尚未开始时，写计划中的检查条件，不预填执行结果。

- **命令行结果 → `ai`**：写出产生画面的实际执行步骤、预期产物文件或日志段，以及要和原始输出核对的内容。例如「F03 → Word 运行结果 → `verify_stats.py` 日志 → 图中总词数、汇总值与日志一致」。不以预期输出替代未产生的产物。
- **开发项目网页 → `capture`**：写出真实浏览器中的触发操作、采集时机和可见状态。例如「还书：在借阅记录点击归还，等该记录显示‘已归还’后采集；核对记录标识与状态」。只写「还书成功截图」不够。若页面路径待 `SOURCE_STOP` 或实现后确定，先写可由用户界面到达的入口和操作，不编造 URL。截图只能证明画面可见的状态；重启持久化、并发等行为另用实际测试结果证明。

Before DELIVERY_STOP approval, set the map status to `verified` and every required validation status to `passed`. The core verifies that mapped evidence exists in `.autoflow/config/artifact_manifest.json`.

### Word 报告范围与课程验收

在 `PLAN_STOP` 前，按用户委托的范围拆分混合条款；例如「按模板说明 systemd 部署流程，并证明本机服务真实运行」应拆成报告内容和课程实测两项：

- **本次交付必验项**：模板、正文、已计划配图、Word 首次验收等，设 `required: true`，映射到本次实际交付证据。`target_tier` 写明「Word 报告制作，不含课程实测验收」，不承诺课程满分或达标。
- **范围外课程实测项**：仅由指导书要求、未由用户委托取证的实测条件，保留条款来源和验收标准。没有原始证据时设 `required: false`、`evidence_artifacts: []`、`validation.status: pending`，在 `notes` 记录原因和对课程验收的影响。不在 `delivery_review.json.requirement_results` 填通过；在计划和交付限制中说明。`verified` 仅表示本次交付的必验项通过。
- **本地运行与图位**：需要命令行结果时，在 `WORK_PLAN.md` 写清本地环境、完整步骤、产物验收及逐图来源。将本次本地运行及其产物映射到本次交付必验项（`task.result`、`task.run_artifacts`），计划中每张运行结果图对应具体的预期输出，制图后绑定实际产物。复用原图记录来源；静态示意只映射文档说明项；生图不映射个人或指定环境的原始实测证明。这些区分只在内部需求映射中保留，不写入报告正文、图注或对外对话。`planned_figures` 只登记已计划制作或插入的图，`route` 填对应场景路由。

不得用这项规则降格用户明确委托的原始证据交付，也不得降低 Word 首次验收或放行缺失的本次必验项。

## Office plan and report

Write `.autoflow/intermediate/plans/office.json` using schema `autoflow/office-plan/1.0`. For template-based coursework, enable preservation, caption pairing, student voice, and rendered review. Run the officecli engine checks first:

Report fills also carry content rules the Agent judges against the current
template/guidebook (see [judgment-rules](../references/judgment-rules.md)): a slot the
material cannot determine stays blank with no explanatory note (R7), and the report
speaks in the student's first person (R5). The validator emits advisory clues
(`empty_slot_note_review`, `agent_voice_review`, `student_third_person_review`,
`first_person_review`, status=`info`) but does not fail delivery on a word match.
Leaving a slot blank is valid; writing "TBD"/"待补充" into it is not. See the
[DOCX fill rules](../docs/prompts/docx_fill_rules.md#judged-checks-script-gives-clues-agent-decides).

```bash
python scripts/office_engine.py validate \
  --document <output.docx> --format word \
  --template <template.docx> --source <source.docx> \
  --report <run>/.autoflow/intermediate/artifacts/office_engine_validation.json
```

Then run:

```bash
python scripts/validate_office.py \
  --document <output.docx> --format word \
  --template <template.docx> \
  --plan <run>/.autoflow/intermediate/plans/office.json \
  --engine-report <run>/.autoflow/intermediate/artifacts/office_engine_validation.json \
  --report <run>/.autoflow/intermediate/artifacts/office_validation.json
```

The same two commands cover `.pptx` (`--format ppt`) and `.xlsx` (`--format excel`).
Register both `office.document` and `office.validation`. The core rejects an
office step if the report is failed, incomplete, stale, or refers to a different
file hash.

For complex Word reports and theses, the plan should also set
`require_title=true`, `minimum_heading_count` to the expected heading count,
and `require_toc=true`. `minimaxdocx`/`minimax-docx` may author the document;
`officecli` remains the common validator and renderer. A plain-text line named
目录 or a stale `Update field to see table of contents` message is not a valid
TOC.

## Video report

Run `video_process.py analyze` after recording, creating, or processing a video. Its output uses `autoflow/video-validation/1.0` and records duration, dimensions, codec, SHA-256, sampled frames, and checks. Do not accept a video with zero duration, unknown dimensions, unknown codec, or failed requested frame sampling.

## Package manifest

Every `include_paths` item in `.autoflow/intermediate/plans/package.json` must include `requirement_ids`. `submit/` holds only final deliverable content; `package_submission.py` refuses secret, VCS, cache, key, Office temporary paths, compiled build output (`dist/`, `build/`, `target/`, `out/`, `bin/`, `obj/`, `.next/`, `*.exe`, `*.dll`, `*.class`, …), editor/tool metadata (`.idea/`, `.vscode/`, `coverage/`), and AutoFlow run metadata (`manifest.json`, `*_manifest.json`, `workflow.json`, `artifact_manifest.json`, `run_state.json`, `requirement_map.json`, `delivery_review.json`). Its manifest uses `autoflow/package-manifest/1.0`, is written to `.autoflow/intermediate/plans/` as run metadata, and records hashes, archive names, requirement mappings, and folder/archive equality. `validate_package_acceptance` requires the bundle, zip, and folder below `submit/`; the manifest itself is exempt and lives outside `submit/`.

Run project/source verification before assembly in `.autoflow/intermediate/verification/`. After assembly, run `package_submission.py --verify-only`; this read-only check must confirm manifest/folder hashes, folder/archive equality, ZIP integrity, and zero forbidden files in both the folder and the archive. Any write inside `submit/` invalidates delivery and requires a package revision.

## Delivery review

Before DELIVERY_STOP approval, fill `delivery_review.json` using schema `autoflow/delivery-review/1.0`:

- exactly one result for every required requirement;
- exactly one result for every registered artifact;
- `present=true` and `correct=true` for each result;
- evidence artifact ids that exist in the manifest;
- no unresolved issues;
- `review_completed=true` and `overall_pass=true`.

The delivery gate validates this file instead of accepting a narrative claim that the work is complete.
