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

Before DELIVERY_STOP approval, set the map status to `verified` and every required validation status to `passed`. The core verifies that mapped evidence exists in `.autoflow/config/artifact_manifest.json`.

### Word 报告范围与课程验收

在 `PLAN_STOP` 前，按用户委托的范围拆分混合条款；例如「按模板说明 systemd 部署流程，并证明本机服务真实运行」应拆成报告内容和课程实测两项：

- **本次交付必验项**：模板、正文、已计划配图、Word 首次验收等，设 `required: true`，映射到本次实际交付证据。`target_tier` 写明「Word 报告制作，不含课程实测验收」，不承诺课程满分或达标。
- **范围外课程实测项**：仅由指导书要求、未由用户委托取证的实测条件，保留条款来源和验收标准。没有原始证据时设 `required: false`、`evidence_artifacts: []`、`validation.status: pending`，在 `notes` 记录原因和对课程验收的影响。不在 `delivery_review.json.requirement_results` 填通过；在计划和交付限制中说明。`verified` 仅表示本次交付的必验项通过。
- **逐个决定图位**：在 `WORK_PLAN.md` 写清复用匹配原图、按场景生成示意、单列示意图（当模板图位仅接受原图时），或确实缺乏可用材料而留空；只有计划制作或插入的图计入 `planned_figures`，示意图映射到文档说明项，不映射到真实运行证明。复用原图不是重新截图，用计划备注记录来源；`planned_figures.route` 填对应场景路由。

不得用这项规则降格用户明确委托的原始证据交付，也不得降低 Word 首次验收或放行缺失的本次必验项。

## Office plan and report

Write `.autoflow/intermediate/plans/office.json` using schema `autoflow/office-plan/1.0`. For template-based coursework, enable preservation, caption pairing, student voice, and rendered review. Run the officecli engine checks first:

Report fills also carry two content rules that the validator enforces: a slot the
material cannot determine stays blank with no explanatory note (`no_empty_slot_notes`),
and the report speaks in the student's first person (`require_student_voice`, which
gates `no_student_third_person` and `report_uses_first_person`). Leaving a slot blank is
valid; writing "TBD"/"待补充" into it is not. See the
[DOCX fill rules](../docs/prompts/docx_fill_rules.md#enforced-checks).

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
