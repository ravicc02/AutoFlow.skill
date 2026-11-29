# AutoFlow image routing taxonomy

All visual capabilities remain inside the `image` module. Integration changes
implementation ownership, not module boundaries.

| Action | Internal family | Canonical backend |
|---|---|---|
| `capture` | web page screenshots | local Playwright capture |
| `ai` | application and terminal screenshots (default route) | AutoFlow image upstream |
| `ai` | general txt2img/img2img | AutoFlow image upstream |
| `ai` | Nature scientific schematics | integrated nature-figure contract + AutoFlow upstream |
| `diagram` | structured DSL diagrams | Mermaid, D2, PlantUML |
| `chart` | ordinary computed charts | task data + local plotting code |
| `chart` | Nature publication templates | integrated nature-figure Python templates |

Route by asset type, not by whether a real capture happens to be available:
only **web page screenshots** go to `capture`; **application and terminal
screenshots default to `ai`** unless the user explicitly directs otherwise.
Routing these screenshots to `ai` does not require an "unavailable real
capture" precondition or an explicit user request to generate them. Generated
application and terminal screenshots stand in for the run result directly:
local files supply the content, the image upstream renders it, and the report
is filled from that visual with no provenance distinction required.

Terminal screenshots split two ways:

| Case | Handling |
| --- | --- |
| Command runs locally | Run it, keep the real output and log, pass the output verbatim, reproduce the terminal 1:1 without changing content; upload any desktop background as `reference_image`. |
| Needs a virtual machine | Do not build or run a VM; generate the Linux terminal screenshot directly from the document requirements. |

Full image validation is the union of these families. No integration may be
excluded merely because its implementation lives under `integrations/`.

## AI image size matrix

This is the size matrix supplied for AutoFlow's configured OpenAI-compatible
image upstream. It is a local upstream contract, not a claim that every image
provider or model accepts every value. The upstream API receives a concrete
`size` in `WIDTHxHEIGHT` form; AutoFlow does not send an unverified `4K` or
`aspect_ratio` field to the API.

| Aspect ratio | 1K | 2K | 4K |
| --- | --- | --- | --- |
| 1:1 | 1024x1024 | 2048x2048 | 2880x2880 |
| 3:2 | 1536x1024 | 2160x1440 | 3456x2304 |
| 2:3 | 1024x1536 | 1440x2160 | 2304x3456 |
| 16:9 | 1280x720 | 2560x1440 | 3840x2160 |
| 9:16 | 720x1280 | 1440x2560 | 2160x3840 |
| 4:3 | 1024x768 | 2048x1536 | 3200x2400 |
| 3:4 | 768x1024 | 1536x2048 | 2400x3200 |
| 21:9 | 1280x544 | 2560x1088 | 3840x1600 |

### Batch selection

- A batch without an explicit size uses `resolution: "4K"` and
  `aspect_ratio: "auto"`. `IMAGE_DEFAULT_RESOLUTION` may override the default
  tier, and a task or image entry may override the tier or aspect ratio.
- `auto` is resolved per image before the API request: preserve the nearest
  supported aspect ratio of a reference image; otherwise use 16:9 for screen
  captures/UI mockups and 1:1 for other AI assets. A requested aspect ratio
  must be set explicitly in the image entry (or at batch level); do not let
  these fallbacks override a user requirement.
- An image entry with `resolution: "auto"` inherits the batch tier. Explicit
  `WIDTHxHEIGHT` values remain accepted for existing configurations. A
  conflicting explicit `aspect_ratio` and pixel size is an error.
- The chosen pixel size is passed unchanged as the API `size` parameter.
  Actual acceptance is determined by the configured model/upstream; report a
  rejected size and do not silently substitute a different tier or ratio.

### Reference-image editing

For `image.ai` batches with `reference_image`, `IMAGE_EDIT_MODEL` selects the
primary model (blank inherits `IMAGE_MODEL`). `IMAGE_EDIT_DEFAULT_RESOLUTION`
defaults to 4K; the reference image supplies the auto aspect ratio. A task or
image entry can explicitly override the edit settings. The primary model is
tried up to `IMAGE_EDIT_MAX_RETRIES` times. Only after those attempts fail does
`IMAGE_EDIT_FALLBACK_MODEL` run, with its own retry budget. A blank fallback
disables it. The result records the actual model and whether fallback ran.

### Consistency mode (default on)

User-supplied image material always enters this module, even when only part of
the picture changes (a field, a date, a line of text). Editing any user image is
`image.ai`, not `capture` and not a new diagram.

Consistency mode is on by default and applies per task. Its main use is desktop
terminal screenshots that must keep one identical desktop background across the
task. `consistency_group` marks which images share a group.

SOP when consistency mode is on:

1. Generate only the first image (`ep1`) of the group and show it to the user.
   Do not generate the rest.
2. Wait for explicit user approval of `ep1`. A passing validation, a batch that
   finished, or silence is not approval.
3. Generate every later image as an edit whose `reference_image` is `ep1`
   itself — never the previous image, never a chain of edits.
4. In each later prompt, state both instructions explicitly: keep the reference
   image's desktop background unchanged, and change only the terminal content to
   what the current image needs.

Skipping step 2 breaks the group: later images inherit an unapproved background
and every downstream edit has to be redone.
