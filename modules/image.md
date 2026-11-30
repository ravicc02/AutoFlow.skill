# Image module

Use this module for visual artifacts. Computation belongs to `task.compute`; this module renders or captures its results.

## Direct mode

A small request for one visual artifact family—such as one ER diagram with `.mmd`, `.svg`, and `.png` representations—runs directly. Use [environment initialization](../references/init.md) for environment setup, then initialize the direct workspace required by `SKILL.md`, including `.autoflow/intermediate`, `.autoflow/runtime`, and `submit/`. Resolve it with `autoflow.py direct-route --module image --action <action>`, read only the returned files, render, validate, and deliver it below `submit/`. Do not select a recipe or create workflow config, plans, manifests, or PLAN/VISUAL/DELIVERY STOP for this case.

The quality rules below still apply in direct mode. Generate only the requested formats. If no format is specified, prefer one broadly viewable final such as PNG; retain editable DSL or additional SVG/PDF exports only when requested or materially needed. Validation can remain internal rather than becoming another delivery file. Show the finished visual and report its path and validation once; do not ask for a second approval unless the user explicitly requested an iterative review.

For diagrams, pass `--direct` to `generate_diagram_assets.py`; it defaults to one PNG and omits source, SVG, and the managed generation report. Use `--format svg|source|all` or `--keep-report` only when the request needs them.

## Actions

- `capture`: real web page screenshots only. Prefer deterministic Playwright capture from the actual local page.
- `ai`: application and terminal screenshots (the default route for these unless the user explicitly directs otherwise), general txt2img/img2img, explanatory assets, and scientific schematics. Route by asset type; these screenshots need no "unavailable real capture" precondition and no explicit generation request. User-supplied image material also belongs here: if the user provides a picture and only part of its content changes, that is an `image.ai` edit, not `capture` and not a redrawn diagram. The scientific-figure adapter uses AutoFlow's configured `.env` image upstream and model; it does not call OpenRouter.
- `diagram`: architecture, ER, UML, process, data-flow, and any other structured diagram. Prefer deterministic DSL renderers, but accept arbitrary Mermaid/D2/PlantUML source through the custom DSL route; the built-in semantic kinds are convenience templates, not a closed whitelist.
- `chart`: plots derived from real task data and calculations. Publication-grade
  volcano, ROC, dot plot, marginal, and paired templates are provided by the
  integrated Nature Figure backend.

The action boundary is stable while internal families remain explicit. Read
[image routing and size reference](../references/image-routing-taxonomy.md) and treat its union as the image module's
full regression surface; an integrated family is never omitted from testing.

In managed mode before PLAN_STOP, read the `image` capability report in
`workflow.json.capabilities.image`. It contains action-level status and local
file paths for `ai`, `capture`, `diagram`, and `chart`; a missing upstream,
browser runtime, or DSL renderer is a `blocked` capability, not a reason to
call an unverified external Skill.

A single image step may declare several actions through its `actions` array
(for example `["ai", "diagram"]`): route each planned figure by its asset type —
terminal/application screenshots through `ai`, architecture diagrams through
`diagram`, real local web pages through `capture` — and register them all under
the step's declared outputs. The capability report lists every declared action;
any one unavailable blocks the step.

## 场景 SOP 路由

| 从需求识别的场景 | 执行路线 |
| --- | --- |
| 只要求插入已有原图或相符的本地素材 | 原样或等比缩放后交给 Office；不生成替代图，不冒充其他身份或来源。 |
| VMware、Linux 终端或来宾系统截图 | `image.ai` → [虚拟机生图 SOP](image/vmware.md)，不根据「截图」字样查找虚拟机。 |
| 普通应用/IDE/主机终端图 | `image.ai` → [提示词规则](../docs/prompts/image_prompt_rules.md)；运行结果图先消费 `task.execute` 的真实产物，纯静态示意使用需求和素材。 |
| 已有或开发交付的网页，用户明确需要其真实页面 | `image.capture` → Playwright；不把报告里对界面的描述当成启动项目的授权。 |
| 流程图、ER 图、统计图 | `image.diagram` 或 `image.chart`，分别走 DSL 或已有数据绘图。 |

终端运行图按 [本地完整执行 SOP](task.md#本地完整执行与配图取材)先取得结果；有明确指定的匹配原图则复用，不重复生图。托管图像步骤照常展示成果，等待 `VISUAL_STOP` 批准后再用于 Word。

按路由读取必要的操作说明：

- AI assets: read the [size matrix and edit defaults](../references/image-routing-taxonomy.md#ai-image-size-matrix) and
  [prompt rules](../docs/prompts/image_prompt_rules.md), then use `generate_images.py` and
  `validate_prompt.py`.
  Run the redacted `autoflow.py env-check --json` preflight once per batch.
  The default policy uses one upstream probe and at most two generation
  attempts per image; increase limits only for a known flaky upstream.
  运行结果图按图位读取 `task.result` 及 `task.run_artifacts`，使用真实命令、路径、数值、输出或产物，不把预期结果画成成功。不在图片步骤重跑命令；优先让模型生成画面，再用确定性等宽排版叠加脱敏后的真实终端文字，或逐字核对成图。
- `consistency_group` 使用以下一致性流程；VMware 的首张图默认纯文生成，属于一致性组时仍要等待首图确认：
  Generate only `ep1` and show it to the
  user; wait for explicit approval before generating anything else; then edit
  every later image with `ep1` as its `reference_image` (never the previous
  image); and in each later prompt state both directions — keep the reference
  desktop background unchanged, change only the terminal content. Read
  [consistency mode](../references/image-routing-taxonomy.md#consistency-mode-default-on).
  A single user-supplied image edited in place is not a `consistency_group` and
  needs no `ep1` approval: edit that one image directly with it as its own
  `reference_image`.
- Web page capture (this route only): use `scripts/capture_frontend_screenshots.py` with a local
  Playwright runtime for the declared capture plan. Verify the page is real and
  locally reachable first; a missing or unreachable browser runtime is a
  `blocked` capability for web pages. This constraint does not extend to
  application or terminal visuals, which use `ai`.
  Set each screenshot's `capture_scope` deliberately: `viewport` for a
  self-contained viewport, `selector` plus `capture_selector` for one complete
  board/section that extends below the fold, or `page` only when the page itself
  is one board. "Do not use long screenshots" means one image must not combine
  multiple independent boards; it does not limit the height of one complete
  board. Never crop a required board merely to fit one viewport.
- Frontend visual quality: when the step declares
  `design_backend: integrated-impeccable`, read
  [impeccable SKILL.md](../integrations/impeccable/SKILL.md) and follow its command reference and
  local tools — usage knowledge lives in the package, AutoFlow does not
  re-document it. Its offline entry point is
  `integrations/impeccable/scripts/impeccable_adapter.mjs`; any visual
  findings become evidence or remediation inputs, not an automatic approval.
- Diagrams: [diagram rules](../docs/prompts/diagram_asset_rules.md), then use `generate_diagram_assets.py`.
- Scientific schematics: use `generate_scientific_schematic.py` and validate with `validate_scientific_figure.py`.
- Publication charts: read [nature-figure SKILL.md](../integrations/nature-figure/SKILL.md) and follow
  it, running the package's own `scripts/plot_templates.py` — usage knowledge
  lives in the package, AutoFlow does not re-document it. Do not invoke a
  user-level nature-figure Skill or depend on the separate source checkout.
- Human visual review: `VISUAL_STOP` is human-only; the agent must present the
  images and wait for explicit approval, and must never approve the gate or
  continue downstream on its own. There is no AI or automatic pre-check:
  every image goes straight from generation to human review, regardless of
  route or content.

In managed mode, group a coherent review batch into one image step. Complete it with the generated directory or manifest as its artifact. A step with `gate_after: visual` activates `VISUAL_STOP`; downstream modules cannot consume the visuals until the user approves them. No automatic quality result may substitute for that approval.

In managed mode before PLAN_STOP, record every planned visual in `requirement_map.json.planned_figures` with a stable id, requirement ids, route, purpose, and expected caption. The number of generated visuals must satisfy this plan. Do not add decorative figures that prove no requirement.

After generation, preserve the route-specific report, source files for diagrams/charts, the capture URL or command for `capture`-route web screenshots, and any img2img fixup history. A fix creates a new artifact hash and reopens `VISUAL_STOP`.

Reject blurry text, mosaics, malformed UI, inconsistent scene identity, unreadable diagrams, and charts without labels or data provenance.

生成的运行图是基于本地实跑结果制作的配图，不是原始截图；纯静态图是操作示意。相关来源在 Word 中统一说明一次，不在每张图片上添加标签。
