<div align="center">

<img src="display/logo/autoflow-logo.png" alt="AutoFlow Logo" width="180">

# AutoFlow

A general-purpose task engine for Agents.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/ravicc02/AutoFlow.skill/actions/workflows/ci.yml/badge.svg)](https://github.com/ravicc02/AutoFlow.skill/actions)

**English · [简体中文](README.md)**

</div>

## Quick Start

Copy this line and send it to your Agent:

```text
Clone https://github.com/ravicc02/AutoFlow.skill and install the complete autoflow Skill directory into every local Agent's skills library (e.g. ~/.claude/skills/, ~/.codex/skills/).

After installation, read references/init.md to set up the environment, then run env-check to confirm availability.
```

Start at [AutoFlow routing](SKILL.md). Operations produce actual run records; development delivers a runnable project. A small independent task can run directly, while dependencies, formal acceptance, or approvals call for a managed workflow.

## Showcase

All assets are generated from one demo project: a Spring Boot + MySQL campus activity registration system.

| Before filling | After filling |
| --- | --- |
| <img src="display/word/render/template-en-1.png" alt="Report template before filling" width="360"> | <img src="display/word/render/filled-en-1.png" alt="Completed report page" width="360"> |

## Image Module

The Image module covers four subcategories, all shown below.

### capture — Web page screenshots only

`capture` covers web page screenshots only: deterministic Playwright capture of pages from a locally running web app. Application and terminal visuals do not use this route; they default to `ai`.

```bash
python scripts/capture_frontend_screenshots.py --config <capture-plan.json> --output-dir <dir>
```

| | | |
|:---:|:---:|:---:|
| <img src="display/images/capture/01-dashboard.png" width="280" alt="dashboard"> | <img src="display/images/capture/02-activity-calendar.png" width="280" alt="calendar"> | <img src="display/images/capture/03-registration.png" width="280" alt="registration"> |
| dashboard | activity-calendar | registration |
| <img src="display/images/capture/04-operations.png" width="280" alt="operations"> | | |
| operations | | |

### AI image generation

Application, terminal, and IDE illustrations use [`image.ai`](modules/image.md#生图规范) by default. Use actual run records for depicted results and reuse matching originals when requested. [Windows and Linux terminal images](modules/image.md#终端配图) reuse fixed references; VMware is only the default visual style for Linux. Image requests include a username and a timestamp with timezone.

```bash
python scripts/validate_prompt.py --config <prompt-config.json> --mode structure
# The Agent must review each prompt against 提示词结构规范 before continuing.
python scripts/autoflow.py env-check --json
python scripts/generate_images.py --config <prompt-config.json>
```

| | | |
|:---:|:---:|:---:|
| <img src="display/images/ai/01-java-maven-terminal.png" width="280" alt="maven-terminal"> | <img src="display/images/ai/02-registration-controller-vscode.png" width="280" alt="vscode"> | <img src="display/images/ai/03-campuspulse-graphical-abstract.png" width="280" alt="graphical-abstract"> |
| Maven build | VS Code source | Graphical abstract |
| <img src="display/images/ai/04-linux-sql-query.png" width="280" alt="sql-query"> | <img src="display/images/ai/05-linux-network-ss.png" width="280" alt="network-ss"> | <img src="display/images/ai/06-git-commit-terminal.png" width="280" alt="git-commit"> |
| SQL query | Network verification | Git commit |
| <img src="display/images/ai/07-vscode-debug-breakpoint.png" width="280" alt="debug-breakpoint"> | <img src="display/images/ai/08-browser-devtools-network.png" width="280" alt="devtools"> | <img src="display/images/ai/09-terminal-maven-test.png" width="280" alt="maven-test"> |
| VS Code debugging | DevTools network panel | Maven test |

### Diagrams

DSL-based rendering producing architecture, ER, flowchart, class, sequence, use case, and network topology diagrams.

```bash
python scripts/generate_diagram_assets.py --config <diagram-plan.json> --output-dir <dir>
```

| | | |
|:---:|:---:|:---:|
| <img src="display/images/diagram/campus-activity-architecture.png" width="280" alt="architecture"> | <img src="display/images/diagram/campus-activity-er.png" width="280" alt="er"> | <img src="display/images/diagram/campus-registration-flow.png" width="280" alt="flow"> |
| Architecture | ER diagram | Business flow |
| <img src="display/images/diagram/campus-activity-class.png" width="280" alt="class"> | <img src="display/images/diagram/campus-registration-sequence.png" width="280" alt="sequence"> | <img src="display/images/diagram/campus-system-usecase.png" width="280" alt="usecase"> |
| Class diagram | Sequence diagram | Use case diagram |
| <img src="display/images/diagram/campus-network-topology.png" width="280" alt="topology"> | | |
| Deployment topology | | |

### chart — Data charts

Publication-grade chart templates via nature-figure: volcano plots, ROC curves, dotplots, marginal distributions, and more.

```bash
python integrations/nature-figure/scripts/plot_templates.py <template> ...
```

| | | |
|:---:|:---:|:---:|
| <img src="display/images/chart/activity-metric-matrix.png" width="280" alt="metric-matrix"> | <img src="display/images/chart/capacity-vs-registration.png" width="280" alt="capacity"> | <img src="display/images/chart/activity-volcano.png" width="280" alt="volcano"> |
| Metric matrix | Capacity comparison | Volcano plot |
| <img src="display/images/chart/checkin-model-roc.png" width="280" alt="roc"> | <img src="display/images/chart/activity-category-dotplot.png" width="280" alt="dotplot"> | <img src="display/images/chart/registration-marginal.png" width="280" alt="marginal"> |
| ROC curve | Category dotplot | Marginal distribution |

## Office Module

### Word template filling

Reads a report template, fills it with real project evidence, validates via officecli, and renders page by page.

See the [Word module](modules/office/word.md) for authoring and validation.

| Page 1 | Page 2 |
|:---:|:---:|
| <img src="display/word/render/filled-en-1.png" width="280" alt="filled-en-1"> | <img src="display/word/render/filled-en-2.png" width="280" alt="filled-en-2"> |

### Word from scratch

Creates a graduation thesis from scratch with table of contents, body, figures, and references, validated page by page via officecli.

| Page 1 | Page 2 |
|:---:|:---:|
| <img src="display/document-from-scratch/render/thesis-en-1.png" width="280" alt="thesis-en-1"> | <img src="display/document-from-scratch/render/thesis-en-2.png" width="280" alt="thesis-en-2"> |
| Page 3 | Page 4 |
| <img src="display/document-from-scratch/render/thesis-en-3.png" width="280" alt="thesis-en-3"> | <img src="display/document-from-scratch/render/thesis-en-4.png" width="280" alt="thesis-en-4"> |

## Pipeline Overview

See the [recipe and module table](SKILL.md#逐条路由). Managed runs require plan approval and delivery sign-off; source selection, visual review, and packaging apply only to the relevant steps.

## Module Overview

| Module | Purpose |
| --- | --- |
| `task` | GitHub-first retrieval, project building, computation, and runnable evidence. |
| `image` | Web page capture, AI-generated application/terminal screenshots (default), deterministic diagrams, and data-grounded charts. |
| `office` | Word, PPT, and Excel creation, filling, rendering review, and plan-level validation. |
| `improve` | Required polishing, evidence alignment, and final review after Word report generation. |
| `video` | Video analysis, recording, generation, and processing. |
| `package` | Assemble a clean `submit/` delivery folder with a verifiable manifest. |

## Plugins

AutoFlow ships with the following four plugins by default; users can add more:

| Plugin | Purpose |
| --- | --- |
| `officecli` | Structured Office editing, OpenXML validation, and HTML rendering. |
| `minimax-docx` | Word authoring backend preferred when available in `auto`; common validation and rendering use `officecli`. |
| `impeccable` | Frontend design language and offline quality-check adapter. |
| `nature-figure` | Publication-grade chart templates with data provenance and QA records. |

## Sponsor

[sshzyu.com](https://sshzyu.com) provides the AI image generation API.

## FAQ

- `capabilities` shows missing: install the required dependencies per [Environment Setup](references/init.md), then re-check.
- AI routing is blocked: only the user configures `.env` with `BASEURL` and `APIKEY`; never fabricate images.
- Browser capture fails: confirm the local app is reachable, install `playwright`, then run `python -m playwright install chromium`.
- Mermaid or D2 unavailable: install the corresponding CLI and confirm the renderer via `autoflow.py capabilities --json`.
- Office validation fails: use `officecli validate` and `officecli view <file> issues --json` to locate the problem, then run `office_engine.py` and `validate_office.py`.
- Workflow refuses to complete a node: verify each declared artifact's absolute path and hash; run `autoflow.py revise` before modifying registered artifacts.
- `submit/` rejected: remove build output, caches, editor metadata, secrets, and AutoFlow run metadata; keep only final deliverables.

## Tests

```bash
python -m unittest discover -s tests
```

## License

[MIT](LICENSE) © qiuy-collab
