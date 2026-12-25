# Changelog

本项目的版本说明遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 的结构。

## [Unreleased]

## [3.4.0] - 2026-12-25

### Added

- 约束硬门：run 级全局预算（revision、累计尝试、墙钟）与失败指纹熔断，revise 不再清零预算；步内迭代计数，office/image 完成须有通过记录。
- 审批绑定用户引用：`approve` 必须带 `--user-ref`，签收卡含「需要修改」选项，杜绝执行者自批。
- 独立复核：交付前由未参与生成的复核者逐项核对需求，复核者与执行者不得相同。
- 事实注册表 `facts.json`：环境、版本、身份等事实先登记，禁用别名与禁用短语全文硬扫（含页眉页脚），命中即失败。
- 白名单打包 `scripts/package_skill.py` 与 checkpoint 落盘：发布包只含白名单文件，运行残留与凭据不入包；每步进展落盘可恢复。
- 多文档交付：共享事实表，任一文档修订后其余标记 stale 待重验，PDF 须与 docx 同版本导出，`submit/` 禁 bak/tmp/锁文件。
- 内置两张已确认的终端底图：Linux（VMware 风格的 Ubuntu 桌面）和 Windows（Windows 11 + PowerShell，任务栏分行显示时间与日期）。素材位于 `assets/terminal/`，保留原始 PNG 尺寸。
- 新增独立 [Word 润色模块](modules/improve.md)，内置编辑约束、三类文体口径和 31 条表达检查规则，供 Agent 直接执行。生成或填充 Word 正文后执行证据复核、主张对齐、术语与数字统一、段落取舍、句子润色、图文核对和成稿回读。生成 `improve.report`，由验收校验初稿与成稿哈希、抽核样例、结构数字和图文审计。新增 `office.improve` 单独处理已有 Word。

### Changed

- 检查默认开启：标题、图题配对、目录检查默认启用，最少图片数由计划图位推导；关闭硬检查须在计划中写明理由。
- 修订继承：新修订流继承原需求条目与历史缺陷回归清单，只增不删；Word 视觉门强制先审样例再批量。
- 凭据移出 skill 目录：`.env` 改从环境变量或 skill 外私有目录读取，skill 包内不再存放凭据。
- Word 正文润色的 31 条规则改为逐段必查。每条明确修改条件、处理动作和保留要求，交付前须补齐漏查与漏改。
- `image.ai` 在本地结构校验后、生图前，由执行任务的 Agent 按[提示词结构规范](modules/image.md#提示词结构规范)逐图完成“质检提示词”，不再调用独立质检 API。
- Word 生成后自动执行润色；直连/托管路由和五个含 Word 的配方登记 `improve.report`。`word_improvement_review` 缺少完整示例、结构数字、图文审计或当前文件哈希绑定时拒绝完成；纯机械 `office.edit` 可凭具体理由豁免。
- Word 模板编辑规范补充目录更新、分节引用、表格边框和数字一致性检查；判断规则增加图文与数字复核，明确结构检查与语义审阅的职责。
- 主入口按实操与开发区分任务；普通 Office、开发交付与组合配方只预置需要的步骤。路由指向动作章节，计划校验图位与图像动作、输入与上游依赖是否匹配。
- 重复提示词和填写规范收回各自模块。Windows、Linux 终端图从首图起编辑固定底图；生图和科研示意图随请求携带用户名、带时区的当前时间。VMware 只是 Linux 底图样式，旧计划仍可读取旧验收记录。模板专属检查归 [Word 模块](modules/office/word.md#报告写作与润色)。
- 计划审批前核对无归档交付的成品与验收报告路径，区分「只交 Word、不打 ZIP」和「交付目录只能有一个 Word」；提前说明现有校验限制，不跳过首验或擅自打包。
- 网页场景失败先定位采集或应用原因；获授权时修复应用源码，回退最早受影响步骤，重建、复验并重采同一场景，不用其他场景顶替。

### Fixed

- 内容硬指标：正文字数下限、图注覆盖与图题去重、单文档图片上限、章节堆图与重复图拦截、模板原文大段重合拦截，短正文/无图注/通用图题重复不再能签收。
- 抽样验收随规模缩放：图审计与数字核对覆盖率不低于 50%，不再以固定小样本冒充全量。
- 完整 Word 报告先核对提纲及逐图落点。验收读取成稿中的标题、题注和嵌图，拦截图位偏差与缺失或过期的目录复核。托管登记及签收重验，保留固定目录和附录索引例外。
- Word 验收增加目录与正文标题一致性、分节页眉页脚引用、表格边框完整性及明确数量声明与编号表行数核对，拦截缓存过期、引用断链和数量不符。
- Linux 终端改图请求直接使用上游原生 `size: "auto"`，内置或自备底图均不套固定档位。删除固定矩形裁切与贴回底图，原样保存模型响应；缺框、空底图及错字由逐图审阅拦截，原路线重跑指定图位。
- 修正 Linux 终端底图文件名中的多余空格，保留新版 3840 × 2160 素材并同步尺寸说明；单图或批次显式清空备用模型时，不再继承环境默认回退模型。
- 实操报告按本次取材和结果说明计划与交付，不默认套用既往报告或添加个人取证免责话术。找不到显式生图配置时直接报错，不再运行示例。
- 加固通用的执行准备、阶段审批、重试预算和批量文档修改流程。计划审批前只做只读探查；分阶段工作用依赖和审批门控制范围；参数选择不视为产物验收；样例按验收风险选取；质量修订遵守计划预算，超限后暂停征求决策；用户叫停后停止启动新操作；批量文档修改先在副本预演并核对受保护内容。
- 修复 GitHub 仓库、发布和产品页的迁移引用；新增逐配方、动作、模板边界和本地链接回归。
- 网页取证只路由到 AutoFlow 自带采集脚本；托管登记逐图校验当前运行与修订的断言、PNG 和回执。
- 兼容 OfficeCLI 的结构化零错误回执；交付签收前校验正式审阅路径及需求、产物记录，拦截缺失或重复项。

### Removed

- 移除本地 Web 设置页及专用服务、旧提示词质检上游配置。其余参数仍由 `.env` 配置。
- 移除已不接入的 AutoLab 兼容矩阵、旧版插图和生图示例，以及写有本机路径的展示生成回执。保留现用生图模板和展示素材；批量生图须提供实际配置。
- 移除 `evals/` 场景题库和 `docs/` 的 GitHub Pages 展示页，保留核心回归测试。

### 此前的迭代记录

以下保留历史变更；如有冲突，以当前模块规范为准。
- 继续迁移历史遗留的判断类硬校验，并修复一个交付阻断缺陷：`validate_office.py` 之前仍用宽泛词表把 R4 模板指令残留（`no_template_instructions_in_body`）、R5 叙述视角与语气（`no_agent_voice`／`no_student_third_person`／`report_uses_first_person`）、R7 空槽占位说明（`no_empty_slot_notes`）判为失败，与 `references/judgment-rules.md`／`docx_fill_rules.md` 已声明的「Agent 判断」矛盾；现降级为 `template_instruction_review`／`agent_voice_review`／`student_third_person_review`／`first_person_review`／`empty_slot_note_review`（status=info 线索，不阻断），word/ppt/excel 三分支一致。字面占位符（`no_unresolved_placeholders`）与批注（`no_review_comments`）等确定性项仍硬判。同时修复 `autoflow_core.validate_office_acceptance`：此前把任何 `status != "passed"` 判失败，会把新增的 `info` 线索误当交付失败拦截；现只拦 `status == "failed"` 或畸形条目。新增回归覆盖「info 不阻断、failed 仍阻断」。
- 把「判断类规则」从脚本硬判定移交给 Agent。新增 `references/judgment-rules.md`（R1–R8 + 按任务路由表），收录依赖指导书内容、上下文和更换文档后即失效的规则：内容清单不等于目录（R1）、运行平台与声明一致（R2）、正文图注不写交付侧辅助标签和来源降级（R3）、模板指令与批注残留（R4）、叙述视角与语气（R5）、运行配图的构图与身份一致性（R6）、空槽处理（R7）、课程实测与交付范围划分（R8）。脚本（`validate_office.py`、`autoflow_core.py`）相应降级：`no_delivery_notes`→`delivery_note_review`（status=info 线索，不阻断）、`outline_not_copied_from_guidebook`／`no_standalone_evidence_chapter`→`outline_review`（status=info 线索，不套用跨文档固定阈值）；VMware 批次不再套用上一份实验的固定比例/留白百分比，只保留结构项（图位对齐、文件、哈希、16:9 画幅、`prompt_username`／`prompt_hostname`／`hostname_output` 字段自洽、拒绝占位账号与兼容层标识），构图好坏由 Agent 依当前参考图判断。`overall_pass` 改为只要无 `failed` 即通过，`info` 提示不阻断交付。文档（SKILL 核心原则、Office/DOCX/Word、虚拟机生图 SOP、Task 模块）同步写明各规则的适用范围、判断依据、必查项与通过标准，并指向对应 R 条款；回归覆盖线索产出与「脚本不再判失败」的行为。
- 把「专题目录」「运行平台自洽」两项从单次实验规则改为通用规范：需求/指导书的内容清单只作覆盖清单，正文按交付物自身逻辑编排（专题、流程阶段、模块、时间线），该原则升到 SKILL 核心原则，对 Word 及其他报表格式一致生效，不再依赖某个模板的章节号。平台规则改为「先声明运行平台，再核对正文、图注与画面」，按声明平台拒绝不相符的外部宿主/兼容层标识，不再写死某一个平台。回归覆盖未声明/声明 Linux/声明 Windows 三种情形，并更新文档路由断言为通用表述。
- 校验与采集脚本增强（支撑上面的流程）：`validate_office.py` 的图注正则排除「图 N 中/所示…」引子句；`figure_caption_pairing` 只要求每个图注配图（封面校徽等无图注装饰图不计）；`delivery_note_review` 仅扫描非代码段、只产出候选线索供 Agent 复核，不阻断交付；`office_engine.py` 的 `officecli_issues` 把空段/连续空格/中英标点混排/首行缩进/目录域 dirty 等模板固有 cosmetic 提示视为非错误。`capture_frontend_screenshots.py` 新增 `ignore_https_errors`、`accept_dialogs` 计划项与逐图清 cookie，支持本地自签名 HTTPS 页面与带确认框的提交动作真实采集。
- 针对实测 Word 的 7 处偏差加固生成流程：`netow` 占位账号不得进入运行图，须用实际运行账号与按指导书命名规则真实配置的主机名（如 `JAVAdxm-班级-学号`）；`vmware_review.json` 的 `hostname_output` 必须与提示符主机名一致（结构性自洽判断，脚本保留）；画面是否混入与声明平台不符的宿主/兼容层标识属语义判断，交由 Agent 依 R2 复核，脚本只保留客观兼容层标识（`WSL`/`microsoft-standard`）作兜底。报告目录按专题组织，内容表只作覆盖清单不作目录（R1，Agent 判断）；建议项无材料直接省略不列缺失、不补造；每段代码放独立单行单列表格并用 `AutoFlowCode` 样式；全量替换清除模板批注与编辑提示。网页开发完成后落实「避免不必要的辅助标签与说明。让布局本身发挥解释作用」，改源码而非临时隐藏，真实运行平台须与正文、图注、画面自洽。
- 报告按专题编排目录与插图，省略无材料的建议项。Word 生成时移除模板批注，首验核对批注残留、代码表及固定表结构；运行身份和平台以原始证据为准，网页实拍前清理无关辅助标签。
- 分离内部记录与对外表述：报告正文、图注、摘要、附录及交付对话统一按已完成运行结果陈述，禁用「参考环境 / 不代表本人实操 / 示意 / 模拟 / 非真实截图 / 仅供参考 / 共同证据来源 / 本人原始截图留空」等降级词或免责段落；产物来源、环境边界与本机/VMware 区分只保留在内部材料（`requirement_map.json`、`vmware_review.json`、运行产物目录），渲染 Word 和对外回复时剔除。缺个人或指定环境原始证据不再阻断 Word，也不在交付物中声明。
- 清理写入交付物的旧泄漏指令：`modules/office/word.md`、`modules/image.md`、`modules/image/vmware.md`、`docs/prompts/image_prompt_rules.md` 中「统一说明来源 / 不是原始截图 / 示意提示符不代表实际运行账号」等对外声明措辞改为内部记录口径。
- VMware 终端图须生成完整桌面并排入真实运行输出；空底板只作内部素材。一致性组默认完成整批再走 `VISUAL_STOP`，首图另审仅限已批准计划明确需要选择风格的情形。
- 托管 VMware 图位登记时核对成图清单、文件哈希与实际画幅；缺图或自查未通过不能激活 `VISUAL_STOP`。中断后恢复图像步骤或重新展示待审整批，不重跑已完成的上游。

- 补充运行配图的逐图验收：终端图明确对应产物或日志及核对值，真实网页截图明确触发操作、采集时机与可见断言，不用截图代替行为测试。
- 修正 `lab-report` 自动推荐说明仍声称不执行实验的问题；在入口注明需求映射使用 `acceptance`。
- `PLAN_STOP` 审阅列出每步声明的动作与输入；两类运行配图在 DAG 中明确区分「本地执行产物 → AI 终端图」与「可运行网站 → 真实浏览器截图」，不保留未使用的图像动作。
- 命令行结果配图默认先在兼容的本地环境跑完整流程，将实际产物和日志登记为图像步骤的上游输入；`lab-report` 增加 `task.execute`，VMware 只作为图像样式，不启动虚拟机。
- Word 实操报告及项目论文区分本地运行、文档验收和个人或指定环境的课程实测；生成图不作为原始实测证据。
- 非开发类 Word 实操报告保留托管计划、配图审批、首次 Word 验收、打包和交付审批；仅在最终交付复用同哈希首次验收，不重复检查 Word 结构或 PDF。
- 图片路由按资源类型收窄：`capture` 只负责网页截图；应用界面与终端界面默认走 `ai`，不再要求"真实截图不可得"或用户明确要求生成的前置条件。
- 删除应用/终端 AI 图与真实运行结果之间的来源区分措辞（原 `deceptive screenshots` 拒绝项与"照实标注"要求一并移除）；本地文件内容驱动 AI 生成，生成图直接作为运行结果填入报告。
- 同步 README、SKILL.md、`modules/image.md`、`references/image-routing-taxonomy.md`、`docs/prompts/*` 与 `docs/index.html` 中的相关表述。
- 浏览器截图脚本支持按截图项配置 `viewport` 与 `device_scale_factor`，并在参数变化时重建浏览器上下文。
- 明确终端截图两种情形：本地可运行则先运行、把真实输出原样交给生图工具按 1:1 还原（有桌面背景图一并作为参考图上传）；需要虚拟机则不搭建不运行，直接按文档要求生成 Linux 终端截图。
- `SKILL.md` 核心原则改为"交付报告，不复现报告描述的每一项任务"，只保留报告交付必需的约束；同时允许 AI 生成的应用/终端截图作为有效报告产物。
- 用户提供的图片素材一律走 `image.ai`，即使只替换图中部分信息；不再当作 capture 或重画图表处理。
- AI 图支持按 `consistency_group` 维护桌面一致性；使用参考图编辑时以同一锚图为参照，不逐张串联。
- 新增文档填写硬规则：无法确定的图片或文本一律留空，不填猜测内容，也不在文档中留下任何解释性文字（"TBD"、"待补充"、"占位符"等均禁止）；留空属于有效交付状态，不属于校验失败。
- 新增文档人称硬规则：报告必须使用学生本人的第一人称（"我"/"本人"），不得对该学生使用第三人称。
- 收窄 `task.build` 触发范围：仅开发类请求（代码、网站、应用、系统、可运行项目）才建 `research` + `build` 步骤；终端命令、shell 会话、配置演示等报告只是描述的任务不建 build 步骤。
- 补齐填写规范的引用链：`ppt`/`excel` 子模块的计划检查新增指向 Office 模块 `report fill rules` 的链接（此前只声明"所有报告格式"，子模块未引用）；`docx_fill_rules.md` 增加上游 Office 模块与 Word 子模块的双向引用；修正 `office.md` 中一处空目标链接。
- 校验器新增三项内容检查并接入 `word`/`ppt`/`excel` 三个分支：`no_empty_slot_notes`（禁止在应留空的槽位写"TBD/待补充/此处信息缺失"等说明性文字，`N/A` 不误判）、`no_student_third_person`（拦截"该学生/作者本人/the student"）、`report_uses_first_person`（文档完全没有第一人称叙述则失败）。后两项由 `require_student_voice` 或显式 `require_first_person` 控制。
- 修复 `inspect_xlsx` 只读取 `<v>`、漏读 `inlineStr` 单元格 `<is><t>` 文本的缺陷（此前以 inlineStr 存储的占位符与说明文字不会被校验）。
- 新增 7 项 Office 校验测试，覆盖第一人称通过、第三人称失败、缺第一人称失败、空位说明失败、真空位通过、`N/A` 不误判、Excel 分支空位说明失败；并修正 3 项既有测试样本，使其正文符合第一人称要求。
- 修复 5 个 recipe（`lab-report`、`report-and-slides`、`project-and-report`、`project-delivery`、`project-report-and-slides`）的 image 步骤把 `action` 硬编码为 `capture` 的问题：改为 `action: ai` 并新增 `actions` 数组声明多路由（报告类 `[ai, diagram]`，含可运行项目的 `[ai, diagram, capture]`），使终端/应用截图走 `ai`、架构图走 `diagram`、仅真实网页截图保留 `capture`，与既有图片路由规则一致。
- 核心路由支持一个 image 步骤声明多个 action：新增 `step_actions()` 与 `image_capabilities_for_step()`；能力探测、`validate_capabilities`、`route_for_workflow` 均按全部声明 action 展开，任一 action 不可用即判定该步骤受阻；`action` 仍为主路由并保留单 action 行为。仅 image 模块允许声明多 action，未知 action 报错。
- 新增 4 项测试覆盖多 action 路由：合法声明、未知 action 拒绝、非 image 模块拒绝、任一 action 不可用则整步受阻。
- 文档一致性优化：`SKILL.md` 删除相隔 13 行的一处重复句（"See `references/anti-patterns.md`…"）；把一处软化措辞 `if needed` 改为 `if the error persists`；四个 STOP 门小节标题统一加 🔴 视觉标记（`🔴 PLAN_STOP` / `🔴 SOURCE_STOP` / `🔴 VISUAL_STOP` / `🔴 DELIVERY_STOP`）。
- `references/workflow-contract.md` 补充 image 步骤 `actions` 多路由声明与其校验/路由语义；`modules/image.md` 补充多 action 步骤按资源类型分流并统一注册到该步 outputs 的执行说明。
- 修复 `recommend_recipe` 与 recipe 体系脱节的实测缺陷：新增 `lab` 信号（仅精确词"实验报告/lab report/实验指导/实验任务"），"实验报告"改用 `lab-report`（真跑 task 取证据 + package），不再落到 `document`（无 package、image 仅 diagram 会丢终端截图）；补充 `代码/code/脚本/script/程序/program/前端/后端` 等 project 词，纯代码请求归为 `project-delivery` 而非 `custom`。刻意不把裸"实验"或"报告+图表"纳入升级条件——否则"不用跑实验"的否定句、或只需要几张贴图的普通报告会被过度升级成真跑+打包流程，违背"目标是完成报告、不逐项执行"的约束。
- `modules/image.md` 明确单张用户图就地编辑不属于 `consistency_group`、无需 `ep1` 审批；`SKILL.md` 的 direct 模式补充典型场景（含用户图片就地编辑）。
- 新增推荐器测试（实验报告→lab-report、普通报告含图表→document、否定"不用跑实验"→document、纯文档→document、代码→project-delivery、终端单图编辑→custom）。

## [3.3.0] - 2026-10-27

### Added

- CI 在图表渲染测试前安装可选的 `numpy`/`matplotlib`；路由与状态机测试使用明确的能力快照，不再要求测试机安装浏览器或 officecli，并允许探测测试报告缺失运行时。

- 增加路由与文档引用回归测试：检查各模块返回的 `module_files`、Office 父/子模块次序和活跃 Markdown 相对链接。

- 新增仅本机监听的 Web 设置页：模型与密钥配置、批量参考图编辑默认模型/尺寸/回退模型/重试次数、GitHub HTTPS 技能包安装/删除/文件探测、Word 编写技能选择。现有密钥只显示配置状态，空白提交不覆盖；用户包存放于被 Git 忽略的 `user_skills/`。
- 新增配置与 Web 安全测试，覆盖密钥遮蔽、请求来源校验、GitHub 克隆地址限制、受管包删除边界、改图回退以及显式 Word 选择不可用时的阻断。

- 在 `references/image-routing-taxonomy.md` 记录配置上游的 1K/2K/4K × 8 种宽高比对应的 24 个像素尺寸，并规定批量生图的 `4K + auto` 选择顺序、用户显式比例优先及上游拒绝尺寸时不得静默替换。
- 新增 `scripts/image_size.py` 与生图测试：按参考图比例或素材类型解析自动宽高比，覆盖完整矩阵、旧像素尺寸兼容、显式比例冲突及批量默认值。
- 固化仓库维护流程：修改 Skill、引用、代码、配置或测试时，在提交前同步更新 `CHANGELOG.md` 的 `Unreleased`，验证并核对暂存内容；普通 AutoFlow 任务的运行产物不触发仓库变更日志。

- 新增 `integrations/` 包契约（manifest 2.0）：每个包声明 `type`（tool/knowledge-only）、`capabilities`（能力名列表）、`check` 入口（仅探测本地运行条件）；核心层 `integration_catalog()` 扫描清单并运行包自身的 check，不再硬编码集成包清单。
- 新增 `integrations/officecli/` 包：officecli 官方 SKILL.md 迁入集成目录，manifest 声明 `role: engine` + 三个 office 能力，check 脚本探测本机二进制版本。
- 新增 `integrations/nature-figure/scripts/check.py` 与 `integrations/impeccable/scripts/check.py`：分别探测 Python 依赖和 Node.js 可用性（manifest 2.0 升级）。
- 在 `integrations/README.md` 维护 manifest 2.0 包契约（旧版从 `integration_manifest.json` 契约更新）。
- 新增集成清单测试：missing/invalid manifest、check 运行、knowledge-only 包语义。
- 新增 `references/init.md`：环境初始化提示词驱动的唯一入口（client-neutral），供 Agent 在任意客户端按需检查/安装所选能力环境。
- 新增浏览器截图 `capture_scope`（viewport/selector/page）与跨平台浏览器检测（PATH 查找 + `AUTOFLOW_BROWSER_PATH`）：一块完整看板可超出单视口高度，不再用长图拼接多个独立看板；视觉审查清单新增规则 8/9，配套 `tests/test_capture_frontend_screenshots.py`。

### Changed

- 整理规范与路由文档：图片矩阵合并到图片路由总参考，集成契约合并到 `integrations/README.md`，孤立的提交打包提示词规则并入 `modules/package.md`；删除三份重复文档并更新模板与模块引用。Office 路由新增有序 `module_files`，同时返回父模块与 Word/PPT/Excel 子模块，保留原 `module_file` 兼容字段；统一说明 `auto` 的实际后端选择顺序。

- 批量 `reference_image` 任务使用独立的改图默认参数；主模型按配置次数尝试失败后才启用回退模型，并在结果中记录实际模型。Word 路由将所选 Skill 的路径和 `authoring_skill` 返回给 Agent，保留 officecli 公共校验，不再为显式指定的 Word 技能静默降级。

- 批量 AI 生图默认使用 `4K` 档与 `aspect_ratio: auto`，发送到上游前解析为矩阵中的具体 `size`；参考图优先保持接近原图的比例，截图/UI 默认为 16:9，其余素材默认为 1:1。任务或单图可显式覆盖，旧 `WIDTHxHEIGHT` 值保留原样。
- `SKILL.md`、`modules/image.md`、提示词规则、配置模板及 `.env.example` 指向统一矩阵；2K 16:9 改按矩阵使用 `2560x1440`，不再把旧 `2048x1152` 标为该档预设。
- 生图结构校验接受 4K/2K/1K 与自动比例组合，覆盖所有矩阵比例并拒绝显式像素与比例冲突；生成报告记录解析后的尺寸和比例，环境报告的批量默认尺寸同步为 4K。

- Office 采用可选第三方后端路由：`minimaxdocx`/`minimax-docx` 处理复杂 Word 报告与论文，`officecli` 继续负责通用检查、校验、渲染以及 PPT/Excel；缺运行时明确 blocked，不静默降级。相关模块、初始化说明、填充规则、故障表与 README 已同步。
- Office 默认路由不依赖 `.env` 锁定或本机 Skill 路径：`integrations/minimax-docx` 成为复杂 Word 默认可选包；本次设置页进一步加入可选的 `WORD_AUTHORING_SKILL` 显式覆盖。`.env` 不保存第三方包路径。
- `integrations/` 架构从"被审查的文件拷贝"升级为"插件化能力包仓库"：AutoFlow 只做三件事（发现、校验 check、分发），用法知识留在包内 SKILL.md，agent 自行阅读；AutoFlow 不再重写第三方用法或提供 adapter 封装。
- `scripts/impeccable_adapter.mjs` 移入 `integrations/impeccable/scripts/`（作为包内离线入口），包内文档的引用自动适配；`AUTOFLOW_ADAPTER.md` 删除。
- `detect_impeccable_backend()` 从硬编码文件列表改为注册表查询（`integration_catalog` 过滤），输出保持 `status/backend/integration_root/skill_file/runtime` 兼容。
- `detect_office_backend()` 的 `integration_root` 指向 `integrations/officecli/`。
- 模块文档改写为纯分发语义：`modules/image.md`（Frontend visual quality → 读包内 SKILL.md；Publication charts → 用法在包内）、`modules/task.md`（impeccable 段指向包内文档）、`modules/office.md`（官方手册在包内，本模块只提炼关键约束）、`modules/office/{word,ppt,excel}.md`（指向包内官方手册）。
- 测试：`test_autoflow_core.py` 的 catalog 断言更新为 3 个包 + 新字段（type/capabilities/check_status/role），移除旧字段（self_contained/mode/external_user_skill_required/source_checkout_required）；`test_autoflow_cli.py` 的 integrations 命令断言同步；`test_backend_cli.py` 的 adapter 路径更新为 `integrations/impeccable/scripts/impeccable_adapter.mjs`。
- 环境初始化从脚本驱动改为提示词驱动：`task.environment` 报告的 `command` 只接受 `agent-init`；direct mode 要求初始化任务工作区（`.autoflow/intermediate`、`.autoflow/runtime`、`submit/`）并在 `submit/` 下交付。SKILL.md、README、modules 与 references 的相关引用全部改指 `references/init.md`。
- 图片提示词质检 API 配置从 `AGNES_*` 通用化为 `VALIDATOR_BASEURL`/`VALIDATOR_APIKEY`/`VALIDATOR_MODEL`：任意 OpenAI 兼容端点均可作为质检上游，供应商与模型由用户自配；三项缺一时 `validate_prompt.py` 明确报错，不再内置默认模型名。
- `docs/prompts/docx_fill_rules.md` 新增排版与填充效果章节：文本质量、间距与填充位置、字号层级、行距留白、标题层级、中文字体与全半角标点、图注格式、整体规整性——全部为原则级约束，跟随模板既有体系，不引入凭空数值。

### Removed

- 删除 `integrations/impeccable/AUTOFLOW_ADAPTER.md`（adapter 模式已废弃）。
- 删除 `integrations/impeccable/integration_manifest.json` 与 `integrations/nature-figure/integration_manifest.json`（1.0 旧契约，以 `manifest.json` 2.0 取代）。
- 删除 `scripts/env_check.ps1`、`scripts/environment_setup.py` 与 `tests/test_environment_setup.py`：脚本驱动环境初始化退役，由 `references/init.md` 提示词驱动流程取代。
- 删除 `docs/prompts/visual_review_rules.md`：视觉审查已定为纯人工决策（VISUAL_STOP human-only），不存在 AI 审查读者；其中 capture_scope 看板边界规则已在 `modules/image.md` 完整覆盖。
- 新增 `autoflow.py direct-route` 与 `autoflow.py review`，分别用于轻量本地能力路由和四类 STOP 审核信息包。

### Changed

- `submit/` 只接受可直接交付的最终内容：`package_submission.py` 新增硬拒绝——编译产物（`dist`/`build`/`target`/`out`/`bin`/`obj`/`.next`/`.gradle`/`.idea`/`.vscode`/`coverage` 等目录与 `*.exe`/`*.dll`/`*.so`/`*.class` 等后缀）与 AutoFlow 运行元数据（`manifest.json`、`*_manifest.json`、`workflow.json`、`artifact_manifest.json`、`run_state.json` 等）；`--verify-only` 的 `no_sensitive_files` 检查扩展到已发布文件夹（原先只查 zip），并在结果中输出 `forbidden` 明细。
- 打包 manifest（`autoflow/package-manifest/1.0`）从 `submit/` 移到 `.autoflow/intermediate/plans/`（运行受管区，不再混入交付内容）；`validate_package_acceptance` 相应豁免 `package.manifest` 的 submit 位置约束，bundle/zip/folder 仍必须在 `submit/` 下。
- 图片验收为纯人工决策：删除 `check_images.py`（AI 视觉预检），任何路由、任何内容生成的图片都不做 AI/自动预检，生成后直接进入人工 `VISUAL_STOP` 审核；`modules/image.md` 同步移除 pre-check 指引。
- `init` 的 `--output-dir` 改为可选：缺省时 run 锚定到 request 文件所在目录（任务项目根），不再落在会话工作区根目录；显式传参仍可覆盖。SKILL.md 与 `references/directory-layout.md` 同步更新。
- 文档操作统一为 `office` 模块：`modules/office.md` 统一入口，按 `format` 分发 word/ppt/excel 子模块；产物统一为 `office.document` + `office.validation`，验证器统一为 `office_acceptance`。
- Word/PPT 处理后端从内嵌 .NET/pptxgenjs 集成重构为 `officecli` 二进制驱动（`scripts/office_engine.py` + `scripts/validate_office.py`），支持 docx/pptx/xlsx 三格式，能力检测为 `detect_office_backend`。
- 移除 `integrations/minimax-docx` 与 `integrations/presentation-skill`，集成目录只保留仍在使用的集成。
- 移除 `integrations/superpowers`、`integrations/webapp-testing`、`integrations/agent-skills`、`integrations/engineering-quality` 四个方法论/浏览器集成：路由不再注入外部方法论 Skill（`skill_names`/`global_skill_names` 清空，仅保留本地的 `impeccable` 绑定），`validate_capabilities` 删除对应硬门禁，`image.capture` 路由内联为本地 Playwright 检测（`capture_frontend_screenshots.py`），删除 `scripts/engineering_quality_adapter.py` 与 `env_setup.py`/`env_check.ps1` 中的对应路径项；集成目录仅剩 `nature-figure` 与 `impeccable`。
- 多 office 步骤（如 word + ppt 双分支 recipe）允许共享 `office.document`/`office.validation` 产物声明，manifest 按 producer 区分登记。
- 显式调用 AutoFlow 不再强制进入 Managed mode；只有依赖、多模块、源码选型、打包、复杂证据或重要决策才使用完整 DAG。
- PLAN、SOURCE、VISUAL、DELIVERY 请求确认前必须展示对应计划、候选、实际视觉产物或交付清单及绝对路径。
- Direct mode 默认最小交付，不再为一张图附带无必要的控制文件、多个导出格式和签收流程。

## [3.1.0] - 2026-07-17

### Added

- 新增 `task`、`image`、`word`、`ppt`、`video`、`package` 六模块组合架构，以及可扩展的 recipe DAG。
- 新增 PLAN、SOURCE、VISUAL、DELIVERY 四类人工确认点，并持久化步骤、审批和产物状态。
- 代码和项目任务增加 GitHub-first 源码发现、候选评分、revision 固定和无候选 fallback。
- 内置 minimax-docx、nature-figure、presentation-skill、webapp-testing、impeccable、superpowers、agent-skills 和 engineering-quality，运行时不再依赖设备上碰巧安装的同名 Skill。
- 新增科研图、任意图示、AI 图片、网页截图、Word/PPT/视频验证与交付包检查能力。
- 增加需求到证据的映射、产物 SHA-256、隔离复测、运行耗时统计和缓存复用。

### Changed

- 项目由固定实验报告流程改为通用多产物工作流，并由 AutoLab 更名为 AutoFlow。
- 运行目录统一为 `autoflow/.autoflow/` 与 `autoflow/submit/`，中间文件不再混入交付目录。
- 环境准备改为模块级强制协议：先自动补齐，失败后尝试安装，并把结果写入可验证报告。
- Word 与 PPT 使用仓库内经过审计的本地内核；AI 图片使用 AutoFlow 自身 `.env` 中配置的上游。
- 最终源码采用“隔离复测 → 最后打包 → 只读校验”的顺序，避免复测污染 `submit/`。

### Fixed

- 修复深层 `.git` 等敏感目录可能进入交付包的问题。
- 修复已完成步骤的产物变化后无法正式重开和追踪 revision 的问题。
- 修复图片能力测试只覆盖单一 diagram 类型的问题，补齐 diagram 与 nature-figure 分类和全路线测试。
- 减少重复渲染、重复哈希和不必要的串行步骤，缩短完整工作流耗时。

### Breaking

- AutoFlow Schema 1.0 不兼容旧版 AutoLab `workflow.json`；旧任务需要重新执行 `autoflow init`。

[3.4.0]: https://github.com/ravicc02/AutoFlow.skill/releases/tag/v3.4.0
[3.3.0]: https://github.com/ravicc02/AutoFlow.skill/releases/tag/v3.3.0
[3.2.0]: https://github.com/ravicc02/AutoFlow.skill/releases/tag/v3.2.0
[3.1.0]: https://github.com/ravicc02/AutoFlow.skill/releases/tag/v3.1.0
