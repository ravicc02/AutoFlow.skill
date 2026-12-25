# Environment Initialization

Use these Agent instructions to check and prepare the environment required to
run AutoFlow and the selected module. This document is client-neutral: run the
commands from the installed Skill root, regardless of the host Agent client.
Workspace layout and execution-mode setup belong in `SKILL.md`.

```bash
python --version
python -m pip --version
git --version
node --version
```

Install only the missing dependencies required by the selected module, then
repeat its check. From the Skill root, install AutoFlow's Python dependencies
with:

```bash
python -m pip install -r requirements.txt
```

| Need | Check | Install when missing |
|---|---|---|
| Git for task research/build | `git --version` | Use the host package manager, for example `winget install --id Git.Git -e`, `brew install git`, or `sudo apt-get install git`. |
| Node tooling | `node --version` | Use the host package manager, for example `winget install --id OpenJS.NodeJS.LTS -e`, `brew install node`, or `sudo apt-get install nodejs npm`. |
| .NET SDK for Minimax Word | `dotnet --version` | Use the official .NET installer or the host package manager, for example `winget install --id Microsoft.DotNet.SDK.8 -e`, `brew install dotnet-sdk`, or `sudo apt-get install dotnet-sdk-8.0`. |
| 网页采集 | 用 [内置采集脚本](../modules/image.md#网页采集)试采实际页面 | 缺 Python 包时运行 `python -m pip install playwright`；缺浏览器时安装 `python -m playwright install chromium`，或将 `AUTOFLOW_BROWSER_PATH` 指向已安装的 Chrome／Edge 可执行文件。包可导入不等于浏览器可启动。 |
| Mermaid diagrams | `mmdc --version` | `npm install -g @mermaid-js/mermaid-cli` |
| D2 diagrams | `d2 --version` | Use the host package manager or the [official D2 installer](https://d2lang.com/tour/install/). |
| PlantUML diagrams | `plantuml -version` | Install PlantUML and its required Java runtime. |
| Office documents | `officecli --version` | External dependency: `officecli` must be pre-installed by the user and on `PATH` (not bundled with the skill). Follow the platform-specific installer in `integrations/officecli/SKILL.md` only with user approval. |
| Video processing | `ffmpeg -version` | Use the host package manager, for example `winget install --id Gyan.FFmpeg -e`, `brew install ffmpeg`, or `sudo apt-get install ffmpeg`. |

Do not create image API credentials or invent values for `BASEURL` or `APIKEY`.
An unavailable AI-image route remains blocked until the user supplies valid
credentials.

AutoFlow reads a client-neutral `.env` **outside the skill tree** so
credentials are never packaged with the skill. Lookup order (first match
wins, files are not merged): `$AUTOFLOW_ENV_FILE` if set, then
`<skill parent>/_autoflow_private/.env`, then the legacy `<skill root>/.env`
for compatibility with existing installations. New setups create the private
file outside the skill; do not create a new `.env` inside the skill root.
Prefer `KEY=value` lines; legacy `KEY:value` lines remain readable. The
capability/env report returns the actual `env_file` path and `env_source`
without exposing secret values. Run the capability check once before a batch
and do not print secret values:

```bash
python scripts/autoflow.py capabilities --json
```

The AI report includes the configured image model, default resolution, and retry
limits without exposing `APIKEY` values. The
default image settings are `IMAGE_MODEL=gpt-image-2.5`,
`IMAGE_DEFAULT_RESOLUTION=4K` (batch tier, auto aspect ratio),
`IMAGE_MAX_RETRIES=2`, and
`IMAGE_PROBE_RETRIES=1`.
For reference-image batch edits, `IMAGE_EDIT_MODEL` defaults to the main image
model, `IMAGE_EDIT_DEFAULT_RESOLUTION=4K`, `IMAGE_EDIT_MAX_RETRIES=2`, and a
blank `IMAGE_EDIT_FALLBACK_MODEL` disables fallback. Each model gets its own
retry budget; a configured fallback runs only after the primary model fails.
Edit these fields in the resolved env file (see lookup order above) using [the example](../.env.example) as the field template; the example itself holds no real credentials. Prompt review
uses the executing Agent and the [提示词结构规范](../modules/image.md#提示词结构规范),
not a separate service.

Office runtime locations are not configured in `.env`. With
`WORD_AUTHORING_SKILL=auto`, the current router selects the checked-in
`integrations/minimax-docx` package when it is available; otherwise it selects
`officecli`. `WORD_AUTHORING_SKILL` can pin either backend or an installed GitHub
Skill explicitly. A missing pinned Skill blocks Word authoring rather than
falling back. `officecli` remains required for common validation/rendering
and for PPT/Excel. Check the selected backend with `capabilities --json` and
read the `route` / `direct-route` result before authoring.
