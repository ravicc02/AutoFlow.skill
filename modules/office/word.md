# Word：创建、修改、填模板

## 后端与流程

1. 阅读 [Office 公共规则](../office.md)。`WORD_AUTHORING_SKILL=auto` 选可用的 `minimaxdocx`，其次 `officecli`，不按复杂度切换。也可显式指定这两个后端或已安装的 `github:<owner--repo>`；指定项不可用则阻塞，不静默替换。按路由返回的 `authoring_skill`、`skill_files` 操作；`officecli` 始终用于公共校验和渲染。
2. 用 `officecli view <文件> outline|stats|text --json` 和 `officecli get <文件> <路径> --depth N` 检查已有文档。新建按受众和任务定结构；局部修改保留无关内容；填模板按下文处理。已有文件默认另存，不覆盖源模板。
3. 使用已提供或已验收的输入；托管图像节点声明了视觉审批时，批准后才入稿。用真实产物核对报告中的运行结果和环境。首验按 [Office 校验](../office.md#校验与渲染)执行并逐页看渲染效果，修正溢出、遮挡、断图和样式失序。

## 报告写作与润色

- 指导书的内容清单是覆盖要求，不是目录。按任务自身逻辑组织专题、阶段或对象；图放到它所支持的段落。用 `.autoflow/intermediate/plans/outline_coverage.json` 核对「必含项 → 落点」；`outline_source: fixed` 只用于明示固定目录或章节的模板，并记录 `outline_fixed_reason`，否则用 `authored`。
- 区分实际结果、计划和解读。正文与图注的环境、身份和结论均以证据为准，不把代理运行归为学生亲历，不把生成图标为原始取证。学生报告可用第一人称表达分析；其他文档按受众和模板定人称。不为截图加无关 URL、测试水印或反复说明来源；保留必要的技术地址、适用条件和影响结论的限制。
- **正文先润色再填入 Word**：新建、填模板或改写正文时，须按路由返回的 [improve.md](improve.md) 润色并回读成稿；词表提示不替代文本复核。托管 Word 的首次验收须有与成稿同哈希的润色复核记录，纯机械编辑例外见该文档。

## Word 模板填写

- 先定位正文、表格、图位、封面、目录域、分节及页眉页脚。保持模板的标题层级、字体、段落间距、编号、固定控件和表格结构；没有固定图位时按语义插入。图与题注配对、编号唯一，图前引入、图后分析。若要把示例还原成空白模板，只清除示例内容，保留外壳。
- 全量替换时区分固定内容与样例，删除占位指令、草稿、审阅批注及其关系；可用 [clean_docx_comments.py](../../scripts/clean_docx_comments.py)。需移除样例表时，计划设置 `preserve_table_structure: false`，用 `protected_template_tables` 记录固定表的 0 基映射 `[模板序号, 成稿序号]`。该设置不能免除固定表核对。更新目录域再做首验。
- 实操报告的独立代码块以 1 行 × 1 列表格放置，使用 `AutoFlowCode` 等宽段落样式，保留缩进，不把行内标识符转成表。`expected_code_blocks` 从稿件源码清点，不从成稿倒填；新增代码表不计模板表。
- 不确定且非必验的槽位留空，不填 `TBD`、解释性占位或猜测；无材料的建议项省略。`minimum_image_count` 只包含确认要交的图；缺本次必验的图或证据则阻塞该项，不减计数放行。
- 验收确定性结构（未解决占位符、批注、分节、固定表、题注、目录域等）。复杂报告与论文按需设置 `require_title`、`minimum_heading_count`、`require_toc`；需要目录时检查真实目录域与更新结果，不能用静态「目录」或未更新提示代替。叙述人称、误用样例及空槽说明由 Agent 根据本模板判断，脚本的 `info` 提示不代替该判断。详细检查分工见[判断类规则](../../references/judgment-rules.md)。

## Report handoff

实操类 Word 即使只交一个 `.docx` 也走托管；有模板选 `fill`，否则选 `create`。按[验收范围](../../references/acceptance-contracts.md#word-报告范围与课程验收)区分本次必验与范围外的课程原始证据。Word 登记 `office.document` 和与其匹配的 `office.validation` 后可进入交付；同一哈希复用首验和逐页审阅，文件变更、首验缺失或失败则回 Word 重验。验收不替代打包或签收。
