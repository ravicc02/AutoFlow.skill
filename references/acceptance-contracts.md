# Acceptance contracts

Read this reference when preparing PLAN_STOP or DELIVERY_STOP, or when a run includes Word, video, images, or packaging.

## Requirement map

`requirement_map.json` is required before PLAN_STOP approval. Every required item contains:

- a stable id and source;
- a concrete description and acceptance criteria;
- one or more declared evidence artifact ids;
- a validation status;
- optional scoring weight and notes.

`planned_figures` 只登记图像模块要制作或采集的图，注明 `requirement_ids` 和 `route`（`capture`、`ai`、`diagram`、`chart`）。每张图必须匹配声明该动作的步骤；候选不唯一时填 `step_id`。已由用户提供、只复用的原图直接映射需求与来源，不虚建图像步骤。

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
- **运行及配图**：本次委托的运行映射到 `task.result` 和 `task.run_artifacts`；图位按[逐图验收](#运行配图的逐图验收)绑定实际产物。静态示意只映射说明项；生成图不证明原始实测。按事实区分实际平台、原始取证和生成配图，不隐去会影响结论的限制。

不得用这项规则降格用户明确委托的原始证据交付，也不得降低 Word 首次验收或放行缺失的本次必验项。

## Office plan and report

在 `.autoflow/intermediate/plans/office.json` 使用 `autoflow/office-plan/1.0`。按[格式路由](../modules/office.md#格式路由)选择对应文档，只启用该格式与本次模板需要的检查。运行顺序见 [Office 校验与渲染](../modules/office.md#校验与渲染)；`info` 是给 Agent 的语义复核线索，不是确定性失败。

托管登记 `office.document` 与 `office.validation`。验收报告失败、不完整、过期，或其文件路径和哈希与成稿不符，均不得完成节点。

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
