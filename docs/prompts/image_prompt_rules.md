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

## Terminal screenshot sourcing

Handle terminal screenshots by one of two cases.

1. The command runs locally: run it, keep the real output and log, and pass that
   output verbatim into the prompt. The image must reproduce the terminal 1:1 —
   same command, same lines, same order, same values. Do not rewrite, summarize,
   reorder, or invent output. If a desktop background image is available, pass it
   as `reference_image` so the frame matches.
2. The task requires a virtual machine: do not build or run one. Write the prompt
   directly from the document's requirements for a Linux terminal.

Application, IDE, and configuration screenshots use the same principle: local
files and their content supply the scene, and real execution is not a
precondition.

Those belong to `image.capture` (web pages only), `image.diagram`, or `image.chart` plans.

## Planning order

Before writing prompts:
1. Read the requirement document.
2. Read the image step and its declared input artifacts.
3. Complete required task steps and absorb their real outputs.
4. Decide which assets require `image.ai`, `image.capture`, `image.diagram`, or `image.chart`.
5. Only write prompts for assets assigned to `image.ai`.

## User-supplied material

If the user provides an image and only part of it changes — one field, a date, a
line of output — the task is an `image.ai` edit. Do not re-capture it and do not
redraw it as a diagram.

## Consistency mode

On by default, per task. Its main case is desktop terminal screenshots that must
share one identical background. Images sharing a `consistency_group` follow this
SOP:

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
- Do not expose AI origin through visible text such as `AI生成`, `示意图`, or similar.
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
