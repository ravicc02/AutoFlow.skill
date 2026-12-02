---
name: autoflow
description: "处理报告填报、文档配图及多模块产物。实验报告按托管流程执行，VMware/Linux 终端配图走场景 SOP；其他请求按依赖和审批需求选择直连或托管 DAG。"
---

# AutoFlow

AutoFlow has two execution modes. Small, low-risk, single-module requests run directly from the relevant module contract. Connected or consequential work becomes an explicit artifact DAG whose dependencies, state transitions, approvals, and outputs are validated by deterministic scripts.

The repository layout and integration policy are documented in
`references/directory-layout.md`. Read it when adding or routing a capability.

Explicit invocation always wins: if the user asks for `autoflow`, use this Skill. It selects AutoFlow routing, not automatically the managed workflow mode.

## Core principles

- Compose only the modules the request needs: `task`, `image`, `office`, `video`, `package`.
- Use direct mode for small work; do not create workflow files or STOP gates merely because AutoFlow was named.
- Preserve decisions and evidence in files when the task actually needs a resumable managed workflow.
- In managed mode, treat `workflow.json` as a contract, not a narrative checklist.
- 最终只交 Word 不等于不执行：需要命令行运行结果的任务，先在合适的本地环境完整运行并留存真实产物，再据此制图；纯填报、静态示意或只编辑已有图片不触发执行。仅要求 VMware 风格时不启动虚拟机；明确指定真实 VMware 运行或原始截图时，须验证获授权的 VMware 来宾，不得用其他平台的运行环境冒充。报告的运行环境取自本次执行证据。
- 托管模式不得从沉默推断批准；每个 STOP 先展示完整审阅材料。内部材料区分产物来源与本机运行事实；对外交付物按本次已完成的运行结果陈述。
- 托管配图默认制作并自查整批成图，再统一过 `VISUAL_STOP`。一致性组不自动增加首图审批；确需选择风格时，须在 `PLAN_STOP` 中明示，且只能展示可入稿首图，不能送审空底板。
- 无法确定的内容或图片留空，不写占位说明；报告可用第一人称表达分析。有本地完整运行成果的按运行结果陈述，只写本次实际完成的操作，不写来源降级或免责声明。
- **对外交付物表述规范**：用「运行结果 / 执行输出 / 验证结果」陈述实际完成的工作；不要重复写「仅供参考」「共同证据来源」等交付说明。运行平台和身份是技术事实，不得隐去足以误导读者的区别，也不把生成图标为原始取证。表述边界由 Agent 依当前任务判断，见[判断类规则](references/judgment-rules.md#r3-正文与图注不写交付侧辅助标签和来源降级)。
- **缺材料不停工**：可独立完成的专题继续生成；可选材料缺失直接省略。缺明确必需的运行环境或原始截图时，登记该项阻塞，不用其他平台或生成图冒充。
- **运行环境自洽**：主机名按任务或指导书的命名规则在运行环境中真实配置，不用 `netow` 等占位账号；画面里的 `hostname` 输出要与提示符主机名逐字一致。先确定本次交付声明的运行平台，报告正文、图注与终端／桌面画面统一按该平台呈现，不混入其他平台的宿主特征（例如声明 Linux 来宾时不出现 `WSL`、`Windows`、`microsoft-standard` 这类宿主标识）。`uname` 等可能暴露宿主的内核信息改为与声明平台一致的通用标识或省略该系统行。运行命令、路径、数值等数据仍取自本次真实本地运行产物。平台与身份的合规判断由 Agent 依当前任务执行，见[判断类规则](references/judgment-rules.md#r2-运行平台呈现与声明一致)（R2、R6）。
- **需求清单不等于交付物目录**：指导书、评分点、模板说明里的内容表只作覆盖清单，不得原样搬成一级标题。先按交付物自身逻辑拟写目录（专题、流程阶段、模块、时间线均可），证据放进它所证明的章节，不单设「运行证据/截图」章；再用 `outline_coverage.json` 逐条核对必含内容的落点。只有需求明确要求固定目录、或模板已定死章节时才照用，并写明依据。建议项没有真实材料就省略，不列缺失、不补造。该判断由 Agent 依当前指导书执行，详见 [设计目录的方法](modules/office.md#设计目录的方法) 与[判断类规则](references/judgment-rules.md#r1-内容清单不等于交付物目录)（R1）。
- 只有用户实际要求交付可运行代码、网站、应用或系统时才创建 `task.build`；文档里的命令、脚本、操作系统不是开发交付物。
- This is AutoFlow Schema 1.0. Do not run legacy AutoLab workflow files.

When maintaining AutoFlow itself (rather than producing a task artifact),
update `CHANGELOG.md` under `Unreleased` before committing any Skill,
reference, code, configuration, example, or test change. Verify tests and
check that the staged commit contains both the intended change and its
changelog entry. Follow `CONTRIBUTING.md`; do not include unrelated edits.

## Read before acting

Always read:

1. [Environment initialization](references/init.md)
2. `references/execution-modes.md`
3. The selected module file.

For direct mode, use [environment initialization](references/init.md) only to prepare the selected environment. Then
initialize the direct workspace described below and read only the route-specific
guidance required by that module. Do not enter the managed DAG.

For managed mode, also read:

1. `references/workflow-contract.md`
2. `references/stop-gates.md`
3. `references/acceptance-contracts.md`
4. `references/anti-patterns.md`
5. `references/judgment-rules.md`（依赖指导书/模板/上下文判断的规则，脚本不作判定，由 Agent 执行）

Read `references/environment-contract.md` for project build or execution steps.

Then read only the modules selected for this run:

| Module | Read | Purpose |
|---|---|---|
| task | [task](modules/task.md) | Research, GitHub-first builds, computation, execution |
| image | [image](modules/image.md) | Web page capture, AI assets (default for app/terminal shots and user-supplied images), diagrams, charts |
| office | [office](modules/office.md) | Unified DOCX/PPTX/XLSX work; `format` selects its submodule |
| video | [video](modules/video.md) | Analysis, recording, creation, processing |
| package | [package](modules/package.md) | Requirement-driven delivery assembly |

Before planning or executing a step, resolve the exact local instructions with
the CLI instead of invoking an external plugin:

```bash
python scripts/autoflow.py route --workflow <workflow.json> --step <step-id> --json --compact
```

To audit all checked-in external capabilities before planning, use:

```bash
python scripts/autoflow.py integrations --json
```

To inspect the resolved backend status of every module (office/image/video
plus the impeccable capability, each with local file paths), use:

```bash
python scripts/autoflow.py capabilities --json
```

Before an AI-image batch, inspect the redacted environment report once:

```bash
python scripts/autoflow.py env-check --json
```

It reports the selected image model, resolution, retry limits, and validator
configuration without exposing secrets. Office backend availability is reported
separately by `capabilities --json`.
For AI-image batch size selection, follow
[the image parameter matrix](references/image-routing-taxonomy.md#ai-image-size-matrix): default
4K with an auto-selected aspect ratio, unless the request specifies otherwise.

The command validates each integration manifest against
`autoflow/integration-manifest/2.0` (name, type, capabilities, check entry,
provenance fields) and runs the package's own check script to verify local run
conditions, reporting `available`/`missing`/`incomplete` plus declared
capabilities. Usage knowledge stays inside each package's SKILL.md — AutoFlow
never re-writes it. A workflow must use the local paths reported by `route`; a
manifest or runtime marked unavailable is a hard capability signal, not
permission to invent a tool call.

To manage model settings, batch image edits, GitHub Skill installation, and
explicit Word authoring selection locally, run `python scripts/settings_web.py`
and open the printed loopback URL. The UI writes `.env` (ignored by Git), masks
existing secrets, and stores cloned Skills under ignored `user_skills/`.
Installed GitHub Skills are knowledge files, not audited integration runtimes;
their presence does not authorize executing repository scripts.

Compact routing includes `module_files` (the Office parent and format submodule
when applicable), the managed run's capability snapshot or a fresh direct-mode
detection, and required capability adapters. Re-run `capabilities --json` and
re-plan a managed run when local backends or settings change. There is no
methodology overlay loader — `route --full`
is a compat alias of compact routing and no longer loads additional files.
Read the returned module files in order, then their action-specific references
and the selected capability's local Skill file. Do not read unrelated modules.

Frontend project steps may additionally resolve the integrated `impeccable`
design language and offline detector when the step declares
`design_backend: integrated-impeccable`. Use the returned local adapter; never
fall back to `npx impeccable`, a remote URL scan, or an uninstalled plugin.

## Choose the execution mode

在创建请求文件、计划、运行目录或状态前作出路由决定。

### 非开发类 Word 实操报告

**按用户委托划定范围。** 需要呈现命令行运行结果时，即使最终只交 Word，也默认在 `PLAN_STOP` 批准后走 `task.execute`：选择兼容的本地环境，按需求跑完整流程，不用最小样例代替；保存日志、真实输出和生成文件，再交给图像模块。普通终端和 VMware 风格终端同样适用，[执行 SOP](modules/task.md#本地完整执行与配图取材)定义取材。不要为报告走 GitHub 选源或创建 `task.build`；显式要求不执行、只据既有材料制作或只有静态图位时，在批准前从 DAG 移除执行及输入依赖并 `sync`、`validate`。

Word 实操报告走托管 `lab-report`；其他交付若需先执行再制图，也在选用配方或自定义 DAG 中声明这一依赖。保留 `PLAN_STOP`、`VISUAL_STOP`、Word 首次验收、打包及 `DELIVERY_STOP`，仍只省最终重复复检。计划列清实际运行的范围、预期产物和图位，逐图记录取材来源。缺个人或指定环境的原始取证材料不阻断 Word，也不在交付物里声明这一缺口；按[需求映射规则](references/acceptance-contracts.md#word-报告范围与课程验收)在内部材料中分开处理。本地运行失败先修复；仍不能完成时记录并按托管修订处理，不用生成图替代未跑通的产物，但这类判断只记内部，不在正文、图注或对话写免责。用户反馈按托管修订流程处理。对外表述遵循 [Core principles](#core-principles) 的交付物表述规范。

Use **direct mode** only when all of these are true:

- One module is sufficient.
- The request has one semantic artifact family. Editable source plus exports of the same diagram, such as `.mmd + .svg + .png`, still count as one family.
- There is no upstream/downstream dependency, GitHub source-selection decision, packaging contract, rubric-wide evidence map, or need to resume across steps.
- The work is low-risk and does not require a consequential, destructive, public, financial, or security-sensitive decision.
- The scope is already clear enough to execute without comparing materially different approaches.

Typical direct-mode requests: one diagram/screenshot to produce, a single user-supplied image whose content is edited in place (an `image.ai` edit, not `capture`), or one document/spreadsheet/deck edit.

In direct mode:

1. Follow [environment initialization](references/init.md) to check/install only the selected capability's environment.
2. Initialize the task workspace, including the normal scratch/runtime directories and required `submit/` directory:

```powershell
$taskRoot = "<task-project>"
New-Item -ItemType Directory -Force -Path (Join-Path $taskRoot ".autoflow\intermediate") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $taskRoot ".autoflow\runtime") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $taskRoot "submit") | Out-Null
```

3. Do not select a recipe, transition workflow steps, or create `.autoflow/config/workflow.json`, `WORK_PLAN.md`, requirement maps, manifests, or approval gates.
4. Resolve the checked-in local capability without a workflow:

```bash
python scripts/autoflow.py direct-route --module <module> --action <action> --json
```

5. Read the returned module and capability files, perform the real work, run the module's relevant quality check, and deliver the minimum requested output set below `submit/`. Do not expose extra source/export/report files unless requested or genuinely required.
6. Do not trigger PLAN, SOURCE, VISUAL, or DELIVERY STOP. Show the finished artifact and concise validation result once. Ask a targeted question only if a missing decision truly blocks execution.

Use **managed mode** when any direct-mode condition is false. Common triggers are multiple modules, dependent artifacts, GitHub-first project builds, packages/submission contracts, complex rubric or template evidence, multiple revision checkpoints, significant external side effects, or a user request for a resumable/auditable workflow.

When unsure, do not inflate a clearly small request. Choose managed mode only when the unresolved complexity changes scope, safety, dependencies, or acceptance.

## 🔴 PLAN_STOP — start a managed run

1. Inspect the request and all supplied files before asking discoverable questions.
2. Choose the closest recipe:
   - `lab-report`: task.execute → image → office(word) → package；命令行任务先本地完整运行，纯静态或明确不运行时按上述规则调整。
   - `report-and-slides`: image → office(word) + office(ppt) → package
   - `project-delivery`: GitHub discovery → build → image → package
   - `project-and-report`: GitHub discovery → build → image → office(word) → package
   - `project-report-and-slides`: GitHub discovery → build → image → office(word) + office(ppt) → package
   - `video-delivery`: video → package
   - `document`: optional task/image → office(word)
   - `presentation`: optional task/image → office(ppt)
   - `custom`: Agent-authored DAG
3. Follow [environment initialization](references/init.md) to prepare the required environment, then put the durable user request in a UTF-8 file **inside the task project directory** (the directory that owns this task, which may be a subdirectory of the session workspace). Do not rely on conversation memory alone.
4. Materialize the managed state. The run is anchored to the **request file's directory**, not the session workspace root — this keeps `.autoflow/` and `submit/` inside the task project:

```bash
python scripts/autoflow.py init \
  --request-file <task-project>/request.md \
  --recipe <recipe-or-auto>
```

Pass `--output-dir <path>` only to place the run somewhere else explicitly:

```bash
python scripts/autoflow.py init \
  --request-file <task-project>/request.md \
  --output-dir <task-project>/autoflow \
  --recipe <recipe-or-auto>
```

5. Read the generated files from `<request-file-dir>/.autoflow/config/`: `workflow.json`, `run_state.json`, `artifact_manifest.json`, `requirement_map.json`, `delivery_review.json`, and `WORK_PLAN.md`.
6. If `auto` was used, inspect `workflow.json.recipe_selection`, including its matched signals and reason. Keep the recommended recipe when it fits; if it selected `custom`, replace its steps with the actual DAG before asking for approval.
7. Fill every `.autoflow/config/WORK_PLAN.md` section. Map in-scope deliverable requirements to declared evidence in `.autoflow/config/requirement_map.json`; use the requirement-map field `acceptance` (not `acceptance_criteria`); for Word-only coursework, [separate external course criteria](references/acceptance-contracts.md#word-报告范围与课程验收) and record the decision for each figure slot before requesting approval.
8. **在 `PLAN_STOP` 前把取材方式写进 DAG，不只写在聊天计划里。** 命令行实操报告的终端图走 `image.ai`，消费 `task.execute` 的真实日志和产物；没有其他图种时，仅声明 `ai`。开发交付要求实际网页截图时，先 `task.build` 并启动、验证应用，再由依赖 `build` 的 `image.capture` 用真实浏览器采集；计划写清访问地址或启动方式、页面和功能状态，以及截图对应的验收项。仅需要网页截图时把主 `action` 设为 `capture`，移除未使用的 `actions`、图像专用后端；若同时有示意图或架构图，才为实际所需图种声明附加动作。浏览器截图失败时修复运行或采集问题，不用 AI 图替代。

   After editing workflow steps, synchronize the still-unstarted state and validate the configuration:

```bash
python scripts/autoflow.py sync --workflow <request-file-dir>/.autoflow/config/workflow.json
python scripts/autoflow.py validate --workflow <request-file-dir>/.autoflow/config/workflow.json
```

9. Build the PLAN review packet, present its substantive contents and paths, then stop:

```bash
python scripts/autoflow.py review \
  --workflow <request-file-dir>/.autoflow/config/workflow.json \
  --gate plan
```

Do not ask only “approve?” or “continue?”. Tell the user the goal, scope, recipe, ordered steps, expected outputs, important decisions/risks, and the absolute `WORK_PLAN.md` path. 有运行配图时，同步展示[逐图取材与可见验收条件](references/acceptance-contracts.md#运行配图的逐图验收)。After explicit approval, record it:

```bash
python scripts/autoflow.py approve \
  --workflow <request-file-dir>/.autoflow/config/workflow.json \
  --gate plan \
  --note "<summary of the user's explicit approval>"
```

Do not start managed module work before PLAN_STOP approval.

## Execute the DAG

Ask AutoFlow which steps are ready:

```bash
python scripts/autoflow.py next --workflow <request-file-dir>/.autoflow/config/workflow.json
```

Resolve the local module and capability route before acting on a ready step:

```bash
python scripts/autoflow.py route --workflow <request-file-dir>/.autoflow/config/workflow.json --step <step-id> --json --compact
```

For each ready step:

1. Read its module instructions.
2. Mark it running.
3. Perform the actual work.
4. Validate every declared output.
5. Complete it with exactly one artifact mapping for each declared output.

When multiple ready steps have no write conflict, prepare them together and run
their deterministic backends concurrently. In particular, run officecli
build/render commands for separate office steps in parallel after shared image
evidence is approved.
Do not introduce extra Agents to gain concurrency.

For project builds, follow [environment initialization](references/init.md), inspect the project's manifest, and run
the required setup commands as the Agent before baseline/build commands. Keep
the managed environment below `.autoflow/runtime/<step-id>/` and register the
ready `task.environment` report with `command: "agent-init"`. Do not ask the
user to install an ordinary missing runtime or dependency.

Office steps must register both `office.document` and the matching `office.validation` report produced by `scripts/office_engine.py` + `scripts/validate_office.py`. Follow the same report-first principle for video and package outputs described in `references/acceptance-contracts.md`.

```bash
python scripts/autoflow.py transition \
  --workflow <request-file-dir>/.autoflow/config/workflow.json \
  --step <step-id> \
  --to running

python scripts/autoflow.py transition \
  --workflow <request-file-dir>/.autoflow/config/workflow.json \
  --step <step-id> \
  --to completed \
  --artifact artifact.id=<absolute-path>
```

Use `--to blocked` when external input is genuinely required and `--to failed --note ...` when execution fails. Only optional steps may be skipped.

AutoFlow has no generic `run` command. The Agent invokes each module's real backend and uses the core CLI for state and validation.

## 🔴 SOURCE_STOP — GitHub-first source selection

Code and runnable project tasks use separate `task.research` and `task.build` steps. Follow `modules/task.md` exactly.

- Search and inspect GitHub before implementation.
- Write `.autoflow/intermediate/plans/source_candidates.json` with real queries, scores, licenses, revisions, and judgments.
- Completing discovery activates SOURCE_STOP when usable candidates exist.
- Run `autoflow.py review --workflow ... --gate source`, show the 3–5 candidate comparison and source plan path, then wait for the user's selection.
- Record the selected candidate and revision before approving the gate.
- Clone and modify only after approval.
- If none are suitable, record rejected candidates and the reason for `from_scratch`; do not create a fake choice.

```bash
python scripts/autoflow.py approve \
  --workflow <request-file-dir>/.autoflow/config/workflow.json \
  --gate source \
  --note "User selected candidate <rank/name>"
```

## 🔴 VISUAL_STOP — visual review

In managed mode, any step with `gate_after: visual` activates VISUAL_STOP after completion. Run `autoflow.py review --workflow ... --gate visual`. Show the actual new artifacts, their purpose, paths, dimensions/page count/duration where applicable, validation results, visible concerns, and the exact decision needed. A filename-only or “please approve” message is invalid. Downstream office and packaging steps remain blocked until explicit approval.

```bash
python scripts/autoflow.py approve \
  --workflow <request-file-dir>/.autoflow/config/workflow.json \
  --gate visual \
  --note "User approved the displayed visual batch"
```

A later office (deck/slides) or image batch reopens the same gate because it has not been reviewed yet.

## 🔴 DELIVERY_STOP — delivery review

When all steps complete, AutoFlow activates DELIVERY_STOP. Before asking for approval:

- Run `autoflow.py review --workflow ... --gate delivery` and present the returned review packet.
- Run `validate` and resolve every error.
- Set `requirement_map.json.status` to `verified`, with every required item marked passed and backed by registered artifacts.
- Complete `delivery_review.json` with one result per required requirement and one result per registered artifact.
- Show final artifact paths and what requirement each satisfies.
- Word 实操报告复用同一文件哈希对应的首次 `office.validation` 和已有版面审阅证据，不为最终交付重复跑 Word 结构检查、PDF 渲染或逐页复检。缺少首次验收、首次验收失败或文件已变更时，回到 Word 步骤处理；不得用本例外跳过验收。其他演示文稿和媒体照常审阅。
- List archive contents rather than assuming packaging succeeded.
- Confirm source code or applications actually run.
- State known limitations, or explicitly state that none remain.
- Provide the absolute `delivery_review.json` path. Never ask for sign-off with only a generic completion sentence.

After the user signs off:

```bash
python scripts/autoflow.py approve \
  --workflow <request-file-dir>/.autoflow/config/workflow.json \
  --gate delivery \
  --note "User approved the final delivery"
```

The run is complete only when `run_state.json.status` is `completed`.

## Status and recovery

```bash
python scripts/autoflow.py status --workflow <request-file-dir>/.autoflow/config/workflow.json
python scripts/autoflow.py status --workflow <request-file-dir>/.autoflow/config/workflow.json --timings
python scripts/autoflow.py eval-status --workflow <request-file-dir>/.autoflow/config/workflow.json
python scripts/autoflow.py validate --workflow <request-file-dir>/.autoflow/config/workflow.json --fast
python scripts/autoflow.py validate --workflow <request-file-dir>/.autoflow/config/workflow.json --deep
```

For evaluation runs, use `eval-status --expected-gate <gate>` when the test is
supposed to prove a STOP checkpoint. A `checkpoint_pass` is not a completed
end-to-end run; only `full_test_pass` may be reported as such.

Reuse hash-matched office validation and render caches. Use `--force` only
after inputs or validation requirements change, or when diagnosing a suspected
cache defect.

- Never hand-edit `.autoflow/config/run_state.json` or `.autoflow/config/artifact_manifest.json` to bypass a gate.
- If the user rejects a STOP, record it with `autoflow.py gate --to rejected`, then use `autoflow.py revise --step <id> --reason <reason>` before regenerating terminal steps.
- If an artifact changes after registration, never refresh its hash by hand. Use `revise`; it supersedes target/downstream artifacts, resets requirement evidence, and reopens affected gates.
- A DELIVERY_STOP-approved run is immutable. Initialize a new revision run for later changes.
- If an integrated capability (for example `officecli` or the selected Minimax Word runtime) is missing, stop with a capability report rather than silently substituting a user-level or lower-quality backend.

### Failure and recovery

When any command or validation fails, use this table before inventing a workaround. Each row names the trigger, the first-line fix, and the fallback when that fix is not enough.

| Trigger | First-line fix | Fallback if still failing |
|---|---|---|
| `init` fails or the recipe cannot be matched | Correct the request file or recipe name and rerun `init` | If `.autoflow/config/` is corrupt or partial, remove the run directory and re-init; never hand-edit generated config |
| `route` reports a capability `blocked`/`missing` | Re-read [environment initialization](references/init.md) and install the selected missing dependency | Stop with a capability report; never substitute a user-level skill or an uninspected external tool |
| `transition --to completed` rejects an artifact | Recheck the artifact id against `artifact_manifest.json` and pass the exact absolute path | Regenerate the artifact from the module and retry; if the step cannot complete, `--to failed --note ...` and revise the plan |
| `validate` reports workflow errors | Fix the offending step definition per `workflow-contract.md` and rerun `validate` | Use `validate --deep` to localize the error; restart the step with `revise --step ... --reason ...` if the error persists |
| `officecli` or the selected Word backend runtime is missing | Install it, then rerun `capabilities --json` and the selected backend's check | Stop with a capability report; never silently fall back to a different document backend |
| Artifact hash mismatch after completion | Regenerate the artifact by rerunning its module | Use `revise` to supersede the stale artifact; never refresh the manifest hash by hand |
| A STOP gate is rejected by the user | Record it with `gate --to rejected`, then `revise --step ... --reason ...` before regenerating | If DELIVERY_STOP was already approved, start a new revision run; the approved run is immutable |
| `sync` fails after editing workflow steps | Fix the step edits and rerun `sync` | Validate with `--deep`; if unrecoverable, re-init with the same request file and re-apply the plan |

## Prohibited actions and dangerous states

- Do not run tests, migrations, installers, or applications inside `submit/`.
- `submit/` 只放用户要检查或交接的交付文件，不放构建输出、工具元数据或 AutoFlow 运行元数据。
- Do not place virtual environments, `node_modules`, caches, or runtime databases inside source artifacts.
- Do not package the workspace or `.autoflow/` by habit. The `package_submission.py` manifest is run metadata: it stays in `.autoflow/intermediate/plans/`, never in `submit/`.
- Do not repeat full rendering, hashing, or packaging when inputs are unchanged.
- Do not invent approvals, source candidates, tool calls, or evidence.
- Do not turn a qualifying direct request into a managed run with control files and four STOP gates.
- Do not request STOP approval before showing the gate-specific review packet and its file paths.

Read `references/anti-patterns.md` for the complete replacement action for each prohibited state.

## Definition of done

For direct mode:

- The task workspace contains `.autoflow/intermediate`, `.autoflow/runtime`, and `submit/`; it has no managed workflow state.
- The requested artifact family exists below `submit/` at the clearly reported path.
- The relevant module-level quality check passed.
- No workflow control directory, plan, package, or STOP interaction was added without need.
- The user receives the artifact, path, and concise validation result in one completion message.

For managed mode:

- The selected recipe or custom DAG matches the request.
- Every STOP request first presented its required information and review paths; required approvals are recorded from explicit user responses.
- Every completed step has all declared artifacts.
- Artifact paths exist and hashes validate.
- Module-specific quality checks pass.
- Project environments are ready, verified, and outside source artifacts.
- Source/application tests ran before packaging in the isolated verification area.
- Final delivery passes `package_submission.py --verify-only` without modifying `submit/`.
- Every required requirement maps to present, correct evidence in `requirement_map.json` and `delivery_review.json`.
- `autoflow.py validate` returns `valid`.
- DELIVERY_STOP is explicitly approved.
