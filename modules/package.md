# Package module

本模块只组装已通过对应模块验收的交付物，不替代上游验收。

## Action

- `assemble`：生成可检查的交付目录、ZIP 与机器可读清单；不要求 ZIP 时，不在计划中加入该步骤。

Derive package contents and naming from the user request and the artifact manifest. Do not zip the entire workspace by habit. Include only declared artifacts plus required runtime files, documentation, or source dependencies. Use the exact archive name in the request; when an archive is required but unnamed, use `submit.zip`. Do not add invented suffixes such as "final", "v2", or "AI version".

`submit/` contains **only final deliverable content** the user can hand over directly: documents, slides, images, source folders, and requested runtime files. Never place compiled programs, build output (`dist/`, `build/`, `target/`, `out/`, `bin/`, `obj/`, `.next/`, `*.exe`, `*.dll`, `*.class`, …), editor/tool metadata (`.idea/`, `.vscode/`, `coverage/`), or AutoFlow run metadata (`manifest.json`, `*_manifest.json`, `workflow.json`, `artifact_manifest.json`, `run_state.json`, `requirement_map.json`, `delivery_review.json`) inside `submit/`. These are rejected by the packager as hard errors and by `--verify-only` as pollution.

Write `.autoflow/intermediate/plans/package.json` with `source_root`, `include_paths`, `exclude_globs`, output names, and `requirement_ids` for every included path. Final deliverables must be written below `submit/`. Run all source/application verification first in `.autoflow/intermediate/verification/`; never execute tests, migrations, installers, or applications in `submit/`.

按 `include_paths` 只收入委托的最终文件；未要求交付的图、日志、数据、源码、草稿及编辑器临时文件不入包。冻结前逐项核对数量、相关性、质量和命名，文件存在不等于验收。

Run `package_submission.py --config .autoflow/intermediate/plans/package.json` exactly once after inputs are frozen. It assembles in an isolated staging directory, recursively excludes VCS/runtime/cache/secret/build/metadata paths, validates the folder and archive, then atomically publishes the result. The `autoflow/package-manifest/1.0` manifest is run metadata and is written to `.autoflow/intermediate/plans/`, never inside `submit/`. After publication run only:

```bash
python scripts/package_submission.py --config <package.json> --verify-only
```

Retain the manifest. It must show matching folder/archive listings, per-file hashes, requirement mappings, exclusion counts, ZIP integrity, and no forbidden files in either the folder or the archive.

At PLAN_STOP, run `package_submission.py --config .autoflow/intermediate/plans/package.json --validate-plan`. This checks path containment and requirement mappings without requiring source artifacts that downstream steps have not produced yet.

Reject missing files, duplicate archive paths, symbolic links, secrets, caches, temporary outputs (`*.bak`, `*.tmp`, lock files such as `~$*`/`*.lock` anywhere in `submit/`), nested copies of the package itself, and names that violate the request. In multi-document runs every deliverable must be current (none `stale` after a sibling revise), and a PDF beside its docx must be registered from the same hash version as the final docx — a stale PDF fails packaging/delivery. Only the `current_candidate` pointer's version is packaged; superseded candidates stay archived outside `submit/`. If an input changes after packaging, revise the package step instead of testing or patching the published folder.

The handoff must be reproducible, reversible where applicable, and explicit
about what was verified.
