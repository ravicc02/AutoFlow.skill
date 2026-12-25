<div align="center">

<img src="display/logo/autoflow-logo.png" alt="AutoFlow Logo" width="180">

# AutoFlow

面向 Agent 的通用任务引擎。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/ravicc02/AutoFlow.skill/actions/workflows/ci.yml/badge.svg)](https://github.com/ravicc02/AutoFlow.skill/actions)

**简体中文 · [English](README.en.md)**

</div>

## Quick Start

复制下面一段发给你的 Agent：

```text
从 https://github.com/ravicc02/AutoFlow.skill 克隆仓库，把完整的 autoflow Skill 目录安装到本地所有 Agent 的 skills 库中（如 ~/.claude/skills/、~/.codex/skills/ 等）。

安装后阅读 references/init.md 初始化环境，然后运行 env-check 确认可用。
```

按 [AutoFlow 入口](SKILL.md)判断：实操先执行、留记录；开发要交付可运行项目。独立的小任务可直连；有依赖、验收或审批的任务走托管。

## 本地设置

参照 [.env.example](.env.example) 编辑 Skill 根目录的 `.env`，配置生图上游、参考图编辑参数和 `WORD_AUTHORING_SKILL`。用 `python scripts/autoflow.py env-check --json` 检查脱敏配置。`.env` 与 `user_skills/` 不会进入 Git。

## 效果总览

以下全部由同一个演示项目「基于 Spring Boot + MySQL 的校园活动报名管理系统」生成。

| 填写前 | 填写后 |
| --- | --- |
| <img src="display/word/render/template-en-1.png" alt="填写前的实验报告模板" width="360"> | <img src="display/word/render/filled-en-1.png" alt="填写后的实验报告页面" width="360"> |

## Image 模块

Image 模块覆盖四种子类，以下展示全部能力。

### capture 网页截图（仅网页）

`capture` 只负责网页截图：通过 Playwright 对本地运行的 Web 页面做确定性捕获。应用界面与终端界面不走这条路由，默认由 `ai` 生成。

```bash
python scripts/capture_frontend_screenshots.py --config <capture-plan.json> --output-dir <dir>
```

| | | |
|:---:|:---:|:---:|
| <img src="display/images/capture/01-dashboard.png" width="280" alt="dashboard"> | <img src="display/images/capture/02-activity-calendar.png" width="280" alt="calendar"> | <img src="display/images/capture/03-registration.png" width="280" alt="registration"> |
| dashboard | activity-calendar | registration |
| <img src="display/images/capture/04-operations.png" width="280" alt="operations"> | | |
| operations | | |

### AI 生图

应用、终端与 IDE 配图默认走 [`image.ai`](modules/image.md#生图规范)，以实际记录为运行结果的依据。[Windows 与 Linux 终端图](modules/image.md#终端配图)复用固定底图；VMware 只是 Linux 默认画面风格。每次生图携带用户名与带时区的出图时间。

```bash
python scripts/validate_prompt.py --config <prompt-config.json> --mode structure
# Agent 依据“提示词结构规范”逐图自检，通过后再继续
python scripts/autoflow.py env-check --json
python scripts/generate_images.py --config <prompt-config.json>
```

| | | |
|:---:|:---:|:---:|
| <img src="display/images/ai/01-java-maven-terminal.png" width="280" alt="maven-terminal"> | <img src="display/images/ai/02-registration-controller-vscode.png" width="280" alt="vscode"> | <img src="display/images/ai/03-campuspulse-graphical-abstract.png" width="280" alt="graphical-abstract"> |
| Maven 构建 | VS Code 源码 | 图形摘要 |
| <img src="display/images/ai/04-linux-sql-query.png" width="280" alt="sql-query"> | <img src="display/images/ai/05-linux-network-ss.png" width="280" alt="network-ss"> | <img src="display/images/ai/06-git-commit-terminal.png" width="280" alt="git-commit"> |
| SQL 查询 | 网络验证 | Git 提交 |
| <img src="display/images/ai/07-vscode-debug-breakpoint.png" width="280" alt="debug-breakpoint"> | <img src="display/images/ai/08-browser-devtools-network.png" width="280" alt="devtools"> | <img src="display/images/ai/09-terminal-maven-test.png" width="280" alt="maven-test"> |
| VS Code 调试 | DevTools 网络面板 | Maven 测试 |

### 图表

基于 DSL 渲染，输出架构图、ER 图、流程图、类图、时序图、用例图和网络拓扑图。

```bash
python scripts/generate_diagram_assets.py --config <diagram-plan.json> --output-dir <dir>
```

| | | |
|:---:|:---:|:---:|
| <img src="display/images/diagram/campus-activity-architecture.png" width="280" alt="architecture"> | <img src="display/images/diagram/campus-activity-er.png" width="280" alt="er"> | <img src="display/images/diagram/campus-registration-flow.png" width="280" alt="flow"> |
| 系统架构 | ER 关系 | 业务流程 |
| <img src="display/images/diagram/campus-activity-class.png" width="280" alt="class"> | <img src="display/images/diagram/campus-registration-sequence.png" width="280" alt="sequence"> | <img src="display/images/diagram/campus-system-usecase.png" width="280" alt="usecase"> |
| 类图 | 时序图 | 用例图 |
| <img src="display/images/diagram/campus-network-topology.png" width="280" alt="topology"> | | |
| 部署拓扑 | | |

### chart 数据图表

基于 nature-figure 出版级图表模板，支持火山图、ROC 曲线、点图、边缘分布图等。

```bash
python integrations/nature-figure/scripts/plot_templates.py <template> ...
```

| | | |
|:---:|:---:|:---:|
| <img src="display/images/chart/activity-metric-matrix.png" width="280" alt="metric-matrix"> | <img src="display/images/chart/capacity-vs-registration.png" width="280" alt="capacity"> | <img src="display/images/chart/activity-volcano.png" width="280" alt="volcano"> |
| 指标矩阵 | 容量对比 | 火山图 |
| <img src="display/images/chart/checkin-model-roc.png" width="280" alt="roc"> | <img src="display/images/chart/activity-category-dotplot.png" width="280" alt="dotplot"> | <img src="display/images/chart/registration-marginal.png" width="280" alt="marginal"> |
| ROC 曲线 | 类别点图 | 边缘分布 |

## Office 模块

### Word 模板填写

按 [Word 模块](modules/office/word.md)填写模板、核对证据，并做结构校验和逐页审阅。

| Page 1 | Page 2 |
|:---:|:---:|
| <img src="display/word/render/filled-en-1.png" width="280" alt="filled-en-1"> | <img src="display/word/render/filled-en-2.png" width="280" alt="filled-en-2"> |

### Word 从零创建

Creating a graduation thesis from scratch with abstract, chapters, and results, validated page by page via officecli.

| Page 1 | Page 2 |
|:---:|:---:|
| <img src="display/document-from-scratch/render/thesis-en-1.png" width="280" alt="thesis-en-1"> | <img src="display/document-from-scratch/render/thesis-en-2.png" width="280" alt="thesis-en-2"> |
| Page 3 | Page 4 |
| <img src="display/document-from-scratch/render/thesis-en-3.png" width="280" alt="thesis-en-3"> | <img src="display/document-from-scratch/render/thesis-en-4.png" width="280" alt="thesis-en-4"> |

## 链路总览

见 [配方与模块路由表](SKILL.md#逐条路由)。托管必经计划审批与交付签收；选源、视觉审批和打包只在相应链路启用。

## 模块速查

| 模块 | 用途 |
| --- | --- |
| `task` | GitHub-first 检索、项目构建、计算和可运行性证据。 |
| `image` | 真实捕获、AI 生成电脑截图、确定性图和基于真实数据的图表。 |
| `office` | Word、PPT、Excel 的创建、填充、渲染审查和计划级校验。 |
| `improve` | Word 报告生成后的强制润色、证据对齐与成稿复核。 |
| `video` | 既有视频分析、录制、生成和处理。 |
| `package` | 依据需求组装干净的 `submit/` 交付目录与可验证清单。 |

## 插件

AutoFlow 默认内置以下四个插件，用户可自行添加更多：

| 插件 | 用途 |
| --- | --- |
| `officecli` | Office 文档的结构化编辑、OpenXML 校验和 HTML 渲染。 |
| `minimax-docx` | `auto` 下优先选择可用的 Minimax Word 作者后端；公共校验和渲染仍用 `officecli`。 |
| `impeccable` | 前端设计语言与离线质量检测适配。 |
| `nature-figure` | 具有数据来源和质量记录的出版级图表模板。 |

## 赞助商

[sshzyu.com](https://sshzyu.com) 提供 AI 生图功能 API。

## 常见问题

- `capabilities` 显示缺失：先按 [环境初始化](references/init.md) 安装对应依赖，再重新检查。
- AI 路由被阻塞：仅由用户配置 `.env` 的 `BASEURL`、`APIKEY`；不要伪造图片。
- 浏览器截图失败：确认本地应用可访问，安装 `playwright` 后执行 `python -m playwright install chromium`。
- Mermaid 或 D2 不可用：安装对应 CLI，并用 `autoflow.py capabilities --json` 确认渲染器已被识别。
- Office 校验失败：用 `officecli validate` 和 `officecli view <file> issues --json` 定位问题，再运行 `office_engine.py` 与 `validate_office.py`。
- 工作流拒绝完成节点：检查每个声明产物的绝对路径和哈希；修改已登记产物时先运行 `autoflow.py revise`。
- `submit/` 被拒绝：移除构建输出、缓存、编辑器元数据、密钥和 AutoFlow 运行元数据，只保留最终交付物。

## 测试

```bash
python -m unittest discover -s tests
```

## License

[MIT](LICENSE) © qiuy-collab
