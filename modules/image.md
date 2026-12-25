# 图像模块

| 输入与目标 | 动作与操作文档 |
| --- | --- |
| 已有符合要求的原图，只需插入 | 直接交给[对应 Office 格式](office.md#格式路由)，不制图。 |
| 需要记录真实网页状态 | `image.capture` → [网页采集](#网页采集)。 |
| 需要终端、应用、IDE 配图，或修改现有图片、生成插图 | `image.ai` → [生图规范](#生图规范)；终端另看[终端配图](#终端配图)。 |
| 要架构、ER、流程、UML 等结构图 | `image.diagram` → [DSL 结构图](#dsl-结构图)。 |
| 有数据，要统计图或出版级图表 | `image.chart` → [数据图表](#数据图表)。 |

原始非网页截图的来源与采集由[实操与取证](task.md#实操与取证)负责，不用生图替代。图像验证要覆盖实际声明的各动作：`actions` 是同时需要的能力，不是备选项。直连只输出请求的格式（默认 PNG），不触发审批；托管登记及审阅见[验收契约](../references/acceptance-contracts.md#运行配图的逐图验收)。

## 生图规范

1. **取材**：做运行结果图用对应图位的脱敏日志、提示符和实际产物；静态插图用需求及参考素材。`reference_image` 有值就走 `edit`，只描述要改的区域和允许的变化；无参考的原创插图才走文生图。只改一张用户原图，不重抓、不重新画成其他图种。
2. **跟随参数**：每次请求带 `username` 与 `current_time`，通过 `prompt` 传给上游，不使用未经支持的 API 自定义字段。`images[].username` 优先于同批的 `scene_anchor.username`；运行结果图填允许传给上游的会话用户名；静态终端图须给明确的示例身份。无需呈现身份的图可用 `anonymous`，不读取本机登录名。`current_time` 是带时区的 ISO 8601 出图时间，由脚本在批次开始取值、同批及重试共用；明确提供带时区值时按指定值。`images[].clock_time` 可指定有记录的画面时间，与出图时间分开；不得把生成时钟写回实操日志或用作运行证据。
3. **提示词**：写清主体、构图、保留区域、逐图内容和禁止改动。界面文字只出现在该界面本来的位置，不加解释框、箭头、虚构域名或输出；避免糊字、马赛克、拥挤。只做清晰度修复时选 `fixup_type: "clarity"`，单点改内容选 `"content"`。用户名和时钟仅在画面确实有相应位置时渲染，不加额外标签。
4. **调用**：
   - 由 [prompt_config 模板](../examples/prompt_config.TEMPLATE.json)填写本批 `image.ai` 条目，运行 [validate_prompt.py](../scripts/validate_prompt.py) 的 `--mode structure`。结构检查失败先修正并重检。
   - **质检提示词**：结构检查通过后，执行任务的 Agent 必须依据[提示词结构规范](#提示词结构规范)逐图自检。结构通过不代表语义通过。未检查或未通过不得生图；修正后重新检查。直连、托管、样例、补图和改稿都适用，同一请求的传输重试不重复质检。
   - 自检通过后，批次开始用 `autoflow.py env-check --json` 看脱敏配置，再用 [generate_images.py](../scripts/generate_images.py) 的 `--config`。遵循计划和路由声明的入口、处理步骤与输出路径；不得以临时变更输入或绕开校验的方式规避既定流程。用户询问工具或脚本用法时先直接回答，只有获得相应授权后才切换入口或启动调用。样例、批次和修订的范围、审批依赖、去重策略及重试预算在计划中说明。等待接口返回并按配置完成有限传输重试；主模型次数用完后才启用已配置的参考图回退模型，若用户明确不回退则在该任务配置中清空回退模型。失败只处理失败项，不静默切换路线；输入变化后用 `--force-existing`，或为新版本使用独立输出目录。新成图的跟随参数记入 `image_generation_report.json`，跳过旧图不产生新时间记录。
5. **成图检查**：核对模型原始返回图与保存文件的尺寸、画面、文字和素材一致性。发现内容或格式异常时，比较上游返回与本地保存结果，先定位发生环节再选择修复路径。共用场景用同一个 `consistency_group` 和参考图，不逐张链式引用；非终端新场景可先制作一张可用锚图。对文字精确度、复杂布局或密集信息有要求时，评估素材长度、画面空间和主要失败模式；不得假设提示词能保证模型逐字复现。若先做样例验证，应按验收风险选择有代表性的样例，并说明样例未覆盖的要求；用户指定样例时遵从指定范围。`size: "auto"` 由上游决定，不能保证每张像素尺寸一致；在样例审阅时说明尺寸不确定性。不能精确控制输出尺寸时，不承诺固定尺寸，也不做未批准的缩放。

### 提示词结构规范

- **需求与取材**：对照用户需求、已有的 `WORK_PLAN.md` 和对应图位的材料，核对 `images[].prompt` 要表现的内容。文生图写明主体、构图、具体内容和限制；有 `reference_image` 或终端底图时，明确改哪里、改成什么、保留什么。只修清晰度时核对固定修复提示词。运行结果与原始记录逐字对应，不用预期值填空。
- **一致性**：将逐图内容与 `global_prompt`、`global_constraints`、`image_policy` 合看，核对禁用项、`asset_type`、`mode`、`resolution` 和 `aspect_ratio` 是否适合该图。按 `consistency_group` 对照 `scene_anchor` 和参考图，核对环境、身份、时钟及文字可读性。发现冲突时不能只以字段齐全放行。
- **核对记录**：调用前在 `.autoflow/intermediate/` 的本批检查记录中，按 `name` 简记取材依据、需求与一致性结论、发现的问题和修正复检结果。不抄录密钥或敏感原文，记录不作为交付物。单图测试和科研示意图在发起请求前对实际提示词做同样自检，只核对适用项。此处不增加审批。

兼容旧命令时，`--mode full`（默认）配合 `--output` 生成待复核报告。Agent 将逐图结论填入 `layers` 的 `requirement` 和 `consistency`，同步更新 `summary`、`risk_level`、`failed_rules`、`risk_rules`、`required_changes` 和 `overall_result`。仅当结构和自检都通过时才将 `can_generate_images` 设为 `true`。指定 `--requirements` 时读该文件，指定 `--fix` 时由 Agent 修正并重检。

### 终端配图

| `terminal_os` | 内置参考底图 | 成图要求 |
| --- | --- | --- |
| `linux` | [Linux](../assets/terminal/linux-terminal-base.png) | 默认 VMware 风格，保留 VMware Workstation 标题栏、菜单栏、工具栏、Ubuntu 顶栏、Dock 和壁纸；只改终端正文。外框不证明运行平台。 |
| `windows` | [Windows](../assets/terminal/windows-terminal-base.png) | 保留 Windows 桌面、PowerShell 和任务栏；右下角上行 `HH:mm`、下行 `YYYY/M/D`，两行右对齐。默认用 `current_time`，指定 `clock_time` 时用记录时间。 |

两张内置底图均为 PNG、正文留空；当前 Linux 素材为 `3840 × 2160`，Windows 素材为 `1672 × 941`。配置 `terminal_os` 后脚本自动选底图；用户指定合适参考图时用其 `reference_image`，路径相对配置所在目录。使用自带或自备 Linux 底图都按 `terminal_os: "linux"` 路由，直接向上游传原生 `size: "auto"`，不读取底图像素来计算请求尺寸，也不套用批次或单图的尺寸档位和比例。找不到要求的底图就修路径，不切回文生图。

**整张上传，模型原图原样保存。** 不在本地裁切、缩放、拼接、贴回底图或补字。保存成功不等于画面验收通过：逐张检查参考构图、外框、桌面和终端文字；只返回来宾桌面、终端特写或空底图的结果不能入稿。

> 以整张参考图为基准，只改终端正文（Windows 另核对右下角指定时间与日期）。保持外框、桌面、窗口和留白。用小号清晰等宽字按顺序填入给定提示符、命令和输出，保留换行、缩进与权限符号；输出行不加提示符，不补写或改写任何结果。正文：〈图位对应的已脱敏记录〉。

正文与记录逐字核对，身份使用获授权记录中的实际值；静态内容使用计划指定的示例值。超出画面容量时先调整信息分组或画幅方案，不缩字、截断或拉伸。内容或布局有误时，定位原因后按已批准的路线修订对应图位。若用户要求先审阅样例再继续，在托管计划中将样例与后续批次设为有依赖的步骤，并以 `VISUAL_STOP` 阻挡下游步骤。审批只覆盖实际展示的产物哈希、设置和明确授权的范围；对参数的选择只更新该参数，不代表验收样例或启动后续工作。路线、输入或验收标准变化时先修订计划。质量修订遵循计划中声明的尝试预算，并与接口传输重试区分；步内每轮「生成→校验」用 `iteration` 子命令登记（上限 5），全局 `workflow.budget` 累计不因 revise 清零，同 `failure_fingerprint` 第三次 revise 被拒。预算耗尽或重复出现同类缺陷时暂停并汇报证据和可选处理方式，等待用户决定。图内文字同样受 `facts.json` 约束：`forbidden_aliases` 不得出现在画面、图注或说明中。若用户明确要求不使用备用路线，应在配置中关闭回退模型。

### AI image size matrix

除 Linux 终端改图使用原生 `size: "auto"` 外，向已配置的上游传具体 `size`，不把档位或比例当 API 参数。常规批量默认是 `4K + auto`：先看参考图比例，再按界面类 `16:9`、其他 `1:1`。批次可用 `resolution` / `edit_resolution` 和 `aspect_ratio`，单图 `resolution`、`aspect_ratio` 优先；显式像素与比例冲突报错，上游拒绝时不静默换档。

| 比例 | 1K | 2K | 4K |
| --- | --- | --- | --- |
| 1:1 | 1024x1024 | 2048x2048 | 2880x2880 |
| 3:2 | 1536x1024 | 2160x1440 | 3456x2304 |
| 2:3 | 1024x1536 | 1440x2160 | 2304x3456 |
| 16:9 | 1280x720 | 2560x1440 | 3840x2160 |
| 9:16 | 720x1280 | 1440x2560 | 2160x3840 |
| 4:3 | 1024x768 | 2048x1536 | 3200x2400 |
| 3:4 | 768x1024 | 1536x2048 | 2400x3200 |
| 21:9 | 1280x544 | 2560x1088 | 3840x1600 |

科研示意图用 [generate_scientific_schematic.py](../scripts/generate_scientific_schematic.py) 和 [validate_scientific_figure.py](../scripts/validate_scientific_figure.py)。同样携带跟随参数，可用 `--username`、`--current-time` 显式指定；`--dry-run` 只预览请求。只表现材料支持的实体与关系，不补造观测或数值。

## 网页采集

正式网页原图只用路由 `capture.entrypoint` 指定的 [AutoFlow Playwright 脚本](../scripts/capture_frontend_screenshots.py)，不换成内置浏览器、浏览器 MCP、自写截图脚本、历史图或 AI 图。参考[采集计划示例](../examples/browser_capture_plan.example.json)，按实际页面编写操作及 `expect_visible`（最后一个动作后仍可见的目标状态选择器）。完整视口用 `viewport`；跨屏单个板块用 `selector` 和 `capture_selector`；整个页面只有一个板块才用 `page`。不裁断或拼接板块。

- **托管**：节点进入 `running` 后执行 `python <capture.entrypoint> --workflow <workflow.json> --step <图像步骤ID> --config <采集计划.json> --output-dir <image.assets目录>`。每个 `screenshots[].name` 对应已批准的 `planned_figures[].id`。官方脚本在断言通过后保存 `<图位ID>.png`，同目录自动写 `<图位ID>.capture.json`（运行、节点、修订、哈希、尺寸、实际网址和时间）；不手写、重命名或补签回执。可拆批，只重采仍缺结果的图；遇到项目代码变更，按[修复后重采](task.md#网页功能修复与重采)回退，旧图不能用于新版本。
- **直连**：同一脚本，不传 `--workflow`、`--step`，只交所需 PNG。环境缺失先按[环境初始化](../references/init.md)补齐；若目标状态没出现，区分页面缺陷与选择器／等待失败，修正后重试**原场景**。必验场景不能用弱断言或另一成功场景顶替。截图只证明可见状态，不替代行为测试。

## DSL 结构图

用 [generate_diagram_assets.py](../scripts/generate_diagram_assets.py) 读取 [diagram_plan 示例](../examples/diagram_plan.example.json)。流程、ER 默认 Mermaid；架构、功能和数据流默认 D2；UML 默认 PlantUML。现成 `kind` 不适合时显式指定 `renderer` 和原生 DSL `source`，不是闭合图种清单。核对语义、方向、渲染和可读性。直连使用 `--direct`，默认仅 PNG；需要时用 `--format svg|source|all` 或 `--keep-report`。

## 数据图表

只消费用户数据或 [`task.compute`](task.md#动作) 的结果；计算不在绘图步骤重复执行。普通图本地绘制，火山图、ROC、点图、边缘分布及配对图等使用 [Nature Figure](../integrations/nature-figure/SKILL.md) 的本地模板。核对数据出处、统计口径、坐标轴和图例。
