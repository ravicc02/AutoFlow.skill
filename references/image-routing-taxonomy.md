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
无需先尝试真实抓取。运行结果图以 [本地完整执行](../modules/task.md#本地完整执行与配图取材)的真实产物为依据；纯静态图使用需求和素材。VMware、Linux 终端和来宾系统的提示词与尺寸由 [虚拟机生图 SOP](../modules/image/vmware.md) 定义，不查找或启动 VMware。生成图的来源记在内部材料；交付物按运行结果陈述，不写来源降级或「非真实截图」标签。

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

### 一致性分组

用户只改一张已有图的局部时，仍走 `image.ai`，不重抓、不重画，也不组批。多图共用桌面时，`consistency_group` 不意味着要额外审批首图，按[图像模块的一致性与恢复规则](../modules/image.md#一致性与恢复)执行。
