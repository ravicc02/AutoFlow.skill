"""Build a distributable AutoFlow skill package from an explicit whitelist.

Runtime residue (.env, .autoflow/, output/, display/, .newmax/, bin/obj,
caches, compiled binaries) can never enter the package: only whitelisted
paths are collected, everything else is reported as excluded.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

WHITELIST_FILES = {
    "SKILL.md", "PRODUCT.md", "README.md", "README.en.md", "CHANGELOG.md",
    "CONTRIBUTING.md", "LICENSE", ".gitignore", ".env.example", "requirements.txt",
}
WHITELIST_DIRS = {"references", "modules", "recipes", "scripts", "examples", "tests", "assets", "integrations"}
FORBIDDEN_PARTS = {".git", ".autoflow", "output", "display", ".newmax", "submit", "bin", "obj",
                   "__pycache__", ".pytest_cache", "node_modules"}
FORBIDDEN_SUFFIXES = (".exe", ".dll", ".pyc", ".pyo", ".pem", ".key", ".bak", ".tmp", ".zip")


def collect(root: Path) -> tuple[list[Path], list[str]]:
    included: list[Path] = []
    excluded: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(root)
        parts = {p.lower() for p in rel.parts}
        if (parts & FORBIDDEN_PARTS or rel.name == ".env" or rel.name.startswith("~$")
                or rel.name.lower().endswith(FORBIDDEN_SUFFIXES)):
            excluded.append(rel.as_posix())
            continue
        if rel.as_posix() in WHITELIST_FILES or (rel.parts and rel.parts[0] in WHITELIST_DIRS):
            included.append(path)
        else:
            excluded.append(rel.as_posix())
    return included, excluded


def build(root: Path, output: Path) -> dict:
    included, excluded = collect(root)
    if not any(p.name == "SKILL.md" for p in included):
        raise SystemExit("Whitelist package would not contain SKILL.md; refusing")
    output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in included:
            rel = path.relative_to(root).as_posix()
            archive.write(path, rel)
            records.append({"path": rel, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                            "bytes": path.stat().st_size})
    return {"output": str(output), "files": len(records), "bytes": output.stat().st_size,
            "excluded": excluded, "records": records}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--output", required=True)
    parser.add_argument("--list-only", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    if args.list_only:
        included, excluded = collect(root)
        print(json.dumps({"included": [p.relative_to(root).as_posix() for p in included],
                          "excluded": excluded}, ensure_ascii=False, indent=2))
        return 0
    print(json.dumps(build(root, Path(args.output).resolve()), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
