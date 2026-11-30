# Image Prompt Rules

This document defines how `AutoFlow image.ai` should write its prompt configuration.

## Scope boundary

`prompt_config.json` is only for the `image.ai` action.

Use it for:
- terminal screenshots
- command output screenshots
- application / IDE / desktop UI screenshots
- software / system configuration screenshots

Do not use it for:
- local frontend web page screenshots
- public or third-party web page screenshots
- function diagrams, flowcharts, data flow diagrams, or ER diagrams

## 终端图取材

- VMware、Linux 终端或来宾系统走 [虚拟机生图 SOP](../../modules/image/vmware.md)，默认纯文生图并使用其内置比例。
- 普通终端、应用、IDE 和配置画面如需展示运行结果，以已批准的本地完整运行所产出的文件和日志为依据。静态示意才从需求和素材取材；预期输出不得作为实际结果。
- 网页、图表和结构图仍走各自的 `image.capture`、`image.chart`、`image.diagram` 路线。

## Planning order

Before writing prompts:
1. Read the requirement document.
2. Read the image step and its declared input artifacts.
3. 使用已有输入；不要为非开发类报告新建或执行任务步骤。
4. Decide which assets require `image.ai`, `image.capture`, `image.diagram`, or `image.chart`.
5. Only write prompts for assets assigned to `image.ai`.

## User-supplied material

If the user provides an image and only part of it changes — one field, a date, a
line of output — the task is an `image.ai` edit. Do not re-capture it and do not
redraw it as a diagram.

## Consistency mode

需要统一桌面背景时，按 `consistency_group` 执行以下流程。VMware 首图默认纯文生成；纯文生成不是跳过首图审阅的理由。

1. Generate only the first image `ep1` and show it to the user.
2. Wait for explicit approval of `ep1` before generating the rest.
3. For every later image, set `reference_image` to `ep1` itself — never the
   previous image, so errors never accumulate.
4. In every later prompt, write both instructions explicitly: keep the reference
   image's desktop background unchanged, and change only the terminal content to
   what the current image needs. With `reference_image` set, the prompt describes
   the change, not the whole scene.

## Prompt quality rules

- The goal is believable screenshot realism, not explainer collage style.
- The whole image set should share one coherent environment.
- The whole image set should stay consistent at the environment, lighting, UI rendering, and camera-treatment level.
- Keep the background treatment consistent across the set unless the requirement explicitly needs different scenes.
- Show only necessary information and keep a believable background.
- Avoid high information density, tiny unreadable text blocks, and overloaded dashboards.
- Require pixel-level sharpness, crisp readable text, and clean UI edges.
- Explicitly forbid blur, haze, mosaic blocks, blocky compression, smeared glyphs, and muddy textures.
- If time or date appears on screen, keep it realistic and temporally consistent across the same screenshot session.
- Use the application's real URL. If the app genuinely runs on localhost, localhost is the real URL — do not fabricate a fake production domain. Only avoid exposing obviously temporary dev-server ephemeral ports (e.g., `:3000`, `:5173`) unless they are part of the actual running application.
- 不在画面内叠加解释标签；由 Word 统一说明生成配图的来源。
- Do not use poster / callout / diagram language for screenshot prompts.

## Output contract

`prompt_config.json` should:
- match only the `image.ai` artifacts
- keep names aligned with `copywriting.md` placeholders
- never include browser-capture-only or diagram-only figures
- stay free of comments and helper fields

## Resolution and concurrency

- Read the [image size matrix](../../references/image-routing-taxonomy.md#ai-image-size-matrix) for all 1K/2K/4K and eight
  aspect-ratio combinations. The batch default is `resolution: "4K"` plus
  `aspect_ratio: "auto"`, resolved for each image before requesting the API.
- Select a requested ratio explicitly. When it is unspecified, auto follows a
  reference image, then the asset-type fallback documented in the matrix.
- Use `2560x1440` for 2K 16:9 and `3840x2160` for 4K 16:9. Existing explicit
  pixel sizes remain valid; do not relabel a legacy size as a matrix preset.
- Do not assume maximum concurrency is supported upstream.
- Test 2K/4K 16:9 with `tests/test_image_concurrency.py` when a batch run will be expensive or time-sensitive.
- If high concurrency fails, reduce to the highest passing worker count and record whether the failure came from upstream API rejection, timeout/rate limits, or a local script/config issue.
- If only part of a batch fails or only a subset needs regeneration after visual review, create and use a supplement config instead of rerunning the full batch.
