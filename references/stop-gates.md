# AutoFlow STOP gates

STOP gates belong only to managed mode. Direct mode has no STOP gates.

A STOP protects a consequential decision; it is not a ritual confirmation. Before asking the user to decide, generate the gate review packet:

```bash
python scripts/autoflow.py review --workflow <workflow.json> --gate <plan|source|visual|delivery>
```

Present the packet in the user's language. A message that only says “ready”, “approve?”, “continue?”, or “reply yes” is invalid. Include clickable absolute paths when the client supports them. The user must be able to judge the decision without opening hidden control files, while the paths let them inspect the full evidence.

## PLAN_STOP

Always active after managed initialization. Fill all sections of `.autoflow/config/WORK_PLAN.md`, align `.autoflow/config/workflow.json` to the actual request, and complete `.autoflow/config/requirement_map.json`.

Before asking for approval, show:

- What the task will produce and the success criteria.
- Selected recipe and ordered module/action steps.
- Expected deliverables, paths or types, and requirement mappings.
- Decisions already made, decisions still open, exclusions, risks, and important constraints.
- The absolute path to `WORK_PLAN.md` and supporting workflow/requirement files.

Also show the global budget (`workflow.budget`: `max_revisions`,
`max_total_attempts`, `wall_clock_hours`), the `facts.json` registry summary
(including `forbidden_aliases`), and any default-on hard check being turned
off (`require_caption_pairing` / `require_title` / `require_toc`) with its
written reason. A figure-bearing task with `planned_figures` empty is not
approvable. Then ask the user to approve the plan or identify the exact
scope, step, or output to revise. Approve only after an explicit response,
recording it with `approve --gate plan --user-ref <user message or card
reply id>`.

## SOURCE_STOP

Activated when GitHub discovery finds usable candidates. Before asking for a selection, show:

- Real search queries and evaluation criteria.
- Three to five candidate names with repository links.
- Scores, license, pinned revision, requirement fit, buildability, modification distance, maintenance signal, and risks.
- A recommendation with a concrete reason; recommendations never replace the user's choice.
- The absolute path to `source_candidates.json`.

Ask the user to select a rank, reject all candidates, or request another search. Before approval, update `source_candidates.json` with the confirmed choice and selected revision. If no candidate is suitable, show the search/exclusion summary and fallback reason; record `from_scratch` and mark this gate not applicable without inventing a choice.

## VISUAL_STOP

托管流程中，声明了视觉审批的步骤完成后开启此门。Word 报告类任务此门**强制**，不可标记 `not_applicable`（无配图也要审成稿渲染页）：先交一份样例渲染页图给用户看，样例通过再批量生成/入稿，无样例审批不得进入批量生成步。DAG 表达上，样例/配图步声明 `gate_after: "visual"` 阻挡下游 office 步（如 `lab-report` 的 image 步），word 步再声明 `gate_after: "visual"` 阻挡打包；样例与批量是不同阶段时拆成有依赖的步骤、各用不同输出 ID。`visual_review.evidence` 必须含页码级定位（第几页看到什么），套话格式会被拒绝。常规视觉产物按计划完成自查后送审。若用户要求先审阅样例或阶段成果，再决定是否扩大范围，应在 `PLAN_STOP` 将阶段拆成有依赖的步骤，并用 `gate_after: "visual"` 阻挡下游工作；各阶段使用不同输出 ID，后续阶段完成后按需重新送审。未批准的阶段不得触发其下游步骤。若现有 DAG 无法表达该顺序，先修订计划。空白、失败或未完成的预览不得送审。若卡片取消或收到「继续」，先查状态：仍在制作则复用输入未变且已自查的产物；已待审则重新展示该批次，不代为批准。审批前展示：

- The actual new images, rendered slides, or sampled video frames—not filenames alone.
- Each artifact's purpose and downstream use.
- Absolute paths and useful facts such as dimensions, page count, duration, or format.
- Validation results, visible issues, and what changed since the previous review.
- The exact visual decision required from the user.

Ask the user to approve the displayed artifacts or give concrete revision feedback. Approval applies only to the displayed artifact hashes, settings, and scope stated in the review packet. If the user selects or changes only one property, record only that decision; do not infer acceptance, authorization for unshown work, or permission to expand scope. A sample or stage approval permits downstream work only when that dependency and its conditional authorization were declared in the approved plan. If the response leaves a material decision unresolved, ask a focused follow-up before proceeding. Changes to approved inputs, route, acceptance criteria, or scope require plan revision and renewed approval. Completing or revising another visual artifact activates a new review. Downstream consumers remain blocked until approval.

## DELIVERY_STOP

所有节点完成或跳过、且没有前序审批阻塞后才开启。交付前先做**独立复核**：由未参与生成的子代理/新会话按 `requirement_map` 逐项只读复核，`delivery_review.json` 必须含 `independent_review`（`reviewer_id`、`executor_id`、`record_id`、`items[{requirement_id, status, location}]`），`reviewer_id ≠ executor_id`，每条 required 需求有对应条目；执行者不得自填 correct。把审阅记录写到 `.autoflow/config/delivery_review.json`，不要放 `submit/`。先执行 `review --gate delivery`；只有 `ready_for_decision: true` 才发签收卡，签收卡必须含「签收」与「需要修改」两个选项，否则先按 `validation_errors` 修正，暂停结案。送审时展示：

- Final deliverable inventory with clickable absolute paths.
- Requirement-to-artifact mapping and whether every required item passed.
- Build/test/run results plus Word, PPT, image, video, and package validation relevant to this delivery.
- Archive contents and sensitive-file scan result when a package exists.
- Known limitations, or an explicit statement that none remain.
- The absolute path to `delivery_review.json` and supporting manifest/requirement map.

模块产物复用与当前文件哈希匹配的验收证据；Word 的首验复用见[报告交付](../modules/office/word.md#report-handoff)。

Ask the user to sign off the delivery or identify the exact deliverable/requirement to revise. Approval is rejected unless every required requirement and registered artifact is present and correct. Approving it marks the run completed.

The final package is frozen before this gate. After publication, only read-only validation is allowed. Any write beneath `submit/` invalidates delivery: revise the package step, verify the source in isolation, package once, and activate a new delivery gate for the new hashes.

## Revision after a gate or completed step

Do not edit registered artifacts or state files in place. Run:

```bash
python scripts/autoflow.py revise \
  --workflow <workflow.json> \
  --step <earliest-affected-step> \
  --reason <reason>
```

AutoFlow supersedes current hashes, reopens the target and downstream steps, and resets affected gates. A previous approval never applies to revised artifact hashes. `revise` does not reset the cumulative budget (`workflow.budget`), and the same `failure_fingerprint` cannot reopen the same step a third time. A revision run inherits `requirement_map` plus `defect_regression`, add-only. In multi-document runs, revising one deliverable marks affected siblings `stale` until each is re-validated.

## Approval integrity

`autoflow.py approve` requires `--user-ref` citing the actual user message
or card reply that approved the packet; a non-empty note alone is rejected.
Never invent a reference, and never treat silence, "continue", or a choice of
one parameter as approval of another gate. The delivery sign-off card must
offer both 「签收」 and 「需要修改」. If the user rejects a gate or chooses
「需要修改」, record the rejection, revise the affected plan or artifact,
and do not continue downstream. Budget exhaustion (`workflow.budget`) blocks
the run: present the passed/failed checklist and downgrade options instead
of approving or continuing on your own.
