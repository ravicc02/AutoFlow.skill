# Task module

Use this module for work that creates the factual or executable foundation consumed by later modules.

## Actions

- `research`: gather and verify source material. For runnable project requests, this becomes GitHub source discovery.
- `build`: clone and adapt a selected project, or implement from scratch after a documented no-candidate result.
- `compute`: calculate, clean, transform, simulate, or analyze data. Charts still belong to `image.chart`.
- `execute`: run an experiment, application, script, database operation, or other concrete task.

Every completed step must produce the artifact IDs declared in `workflow.json`. Register them through `autoflow.py transition --to completed --artifact ID=PATH`.

Before acting on a task step, run `autoflow.py route --workflow ... --step ...
--json --compact` and read the returned required files. Managed routing uses
the run's capability snapshot and only guidance required by the current step;
re-plan after backend changes. Read the
exact paths returned by the CLI; independent or cross-model review is not part
of the default route.

## Requirement-driven task selection

需要命令行运行结果的任务走 `task.execute`，包括最终只交 Word 的实操报告。纯静态示意、只编辑已有图或用户明确要求不运行时不触发。只有用户另行要求可运行项目交付才走 `task.build`；不要为了取材触发 GitHub 选源。

### 本地完整执行与配图取材

1. `PLAN_STOP` 前列出工作目录、兼容本地环境、完整运行步骤、验收命令、预期产物及其图位。只做只读环境探查；批准后才运行。按[环境契约](../references/environment-contract.md)准备运行环境。仅要求 VMware 风格可用兼容的本地环境；明确要求真实 VMware 则验证获授权的来宾，缺失时标记阻塞，不以其他平台的运行环境替代。运行前按任务确定账号和主机名，执行时记录 `hostname`、`id`、环境类型与实际提示符，供图文共用。
2. 使用授权且可安全执行的输入，在隔离的运行目录按计划从准备、配置、执行到结果验证跑完整套，不以最小样例或预期输出代替。先审阅命令及依赖，不执行未经审查的外部代码，不触碰生产、真实账号或未经授权的系统。
3. 将实际文件、退出码和 stdout/stderr 日志保存在 `.autoflow/intermediate/artifacts/<step-id>/` 的非空目录，登记为 `task.run_artifacts`；另写 `task.result` JSON，记录实际环境、按顺序执行的命令与退出码、产物和日志的相对路径、验证结果及图位到对应产物的映射。命令没有文件输出时保留真实输出日志作为产物。发布到图像模型前遮盖凭据、敏感信息和不必要的个人数据，原始记录保留本地。
4. 全部必需结果验证后才完成执行步骤。失败先修复，并保留日志；无法完成则标记失败或阻塞。若用户接受缩小交付范围，按托管修订重定图位及验收项，不伪造成功结果。只交 Word 时运行产物留作内部证据，不自动加入 `submit/`。

## GitHub-first project flow

Create the separate `task.research` and `task.build` pair only for
**development-shaped** requests: code, websites, applications, systems,
databases, or other runnable projects the deliverable must actually build. Do
not merge them because `SOURCE_STOP` sits between discovery and modification.

Terminal commands, shell sessions, script runs, and configuration walkthroughs
that the report merely describes are not development requests — do not create a
`task.build` step for them. A report that only shows terminal output or command
results needs those results, not a built project. Everything outside the
development-shaped list gets no build step.

1. Read the request and extract required features, technology constraints, deliverables, and forbidden substitutions.
2. Search GitHub with several requirement-derived queries. Inspect repository files, license, maintenance activity, build instructions, dependencies, and screenshots where available.
3. Score candidates from 0–5 for requirement fit, modification distance, stack compatibility, buildability, maintenance, and license compatibility.
4. Keep only genuinely usable candidates. Write three to five to `.autoflow/intermediate/plans/source_candidates.json`.
5. Complete the research step. AutoFlow activates `SOURCE_STOP` when candidates exist.
6. Show a compact candidate table to the user and wait. Do not clone or modify a candidate before the user chooses.
7. After the user selects, record the choice, selected revision, and rationale, then approve `SOURCE_STOP` with the user's explicit confirmation note.
8. Clone the selected revision, run its baseline, adapt it to the requirement, and record changed files and verification results.

An unmodified clone is not a completed build.

### 网页截图前的页面收敛

无论网页由 `task.build` 交付，还是 `task.execute` 为报告实际搭建，在网页功能验证通过后、正式截图前，执行并落实这条审阅提示词：**“避免不必要的辅助标签与说明。让布局本身发挥解释作用”**。在源码中移除为截图临时添加的 URL（例如 `localhost`）、测试水印及重复说明；不要在捕获脚本中用 CSS 临时隐藏来替代源码修改。保留真实功能状态、可访问性标签和明确要求的业务标识。若任务要求记录访问地址，保存在采集记录中；若明确要求地址在画面可见，从浏览器原生地址栏采集，不向应用页面添加地址。修改后重新启动或刷新，重验相关功能，再以真实浏览器采集。

For frontend project builds, use the integrated `impeccable` route when the
step declares `design_backend: integrated-impeccable`. Read
[impeccable SKILL.md](../integrations/impeccable/SKILL.md) and follow its command reference and
local tools — usage knowledge lives in the package, AutoFlow does not
re-document it. Its offline entry point is
`integrations/impeccable/scripts/impeccable_adapter.mjs`; do not run
`npx impeccable`, URL scans, update checks, or plugin hooks.

## Source plan contract

Candidate selection state:

```json
{
  "status": "awaiting_user_choice",
  "queries": ["requirement-derived query"],
  "criteria": ["requirement_fit", "modification_distance", "stack", "buildability", "maintenance", "license"],
  "candidates": [
    {
      "rank": 1,
      "name": "owner/repository",
      "repository_url": "https://github.com/owner/repository",
      "revision": "commit sha inspected during research",
      "license": "MIT",
      "scores": {
        "requirement_fit": 5,
        "modification_distance": 4,
        "stack": 5,
        "buildability": 4,
        "maintenance": 4,
        "license": 5
      },
      "judgment": "Why it is a strong adaptation base"
    }
  ],
  "selected_candidate": {},
  "user_choice": {"status": "awaiting_user_choice"},
  "fallback": {"used": false, "reason": ""}
}
```

After user selection, set `status` to `selected`, set `user_choice.status` to `confirmed`, and provide `selected_candidate.name`, `repository_url`, `selected_revision`, and `selection_rationale`.

When no suitable project exists, do not invent a candidate. Use:

```json
{
  "status": "no_suitable_project",
  "queries": ["queries actually used"],
  "candidates": [],
  "rejected_candidates": [{"repository_url": "...", "reason": "..."}],
  "fallback": {"used": true, "reason": "Why implementation must start from scratch"}
}
```

Completing the research step marks `SOURCE_STOP` not applicable in this case and allows from-scratch implementation.

## Build completion

Before baseline or dependency commands, read the [environment contract](../references/environment-contract.md) and follow [environment initialization](../references/init.md). Inspect the project manifest, run only the selected setup commands as the Agent, place the managed runtime below `.autoflow/runtime/<step-id>/`, and register its ready `agent-init` report as `task.environment` when declared. Ordinary missing runtimes and dependencies are automatic remediation work, not a user blocker.

Record the selected upstream URL and revision, baseline commands/results, change plan, changed files, startup documentation, and verification commands. Produce the project directory, a machine-readable result summary, and the environment report when the workflow declares those outputs.

The project directory must be non-empty and contain a README with startup/handoff instructions. For GitHub adaptation it must retain `.git`. The `task.result` JSON must contain:

```json
{
  "source_mode": "github_adaptation",
  "baseline": {"status": "passed", "commands": ["..."], "result": "..."},
  "changed_files": ["src/...", "README.md"],
  "verification_results": [{"command": "...", "status": "passed", "notes": "..."}],
  "upstream": {
    "repository_url": "https://github.com/owner/repository",
    "selected_revision": "commit sha"
  }
}
```

For a documented no-candidate fallback, use `source_mode: from_scratch`; upstream fields are not required, but implemented files and passed verification still are.
