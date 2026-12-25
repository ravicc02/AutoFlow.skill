"""Shared, client-neutral configuration parsing for AutoFlow integrations."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any


ENV_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
IMAGE_REQUIRED_KEYS = ("BASEURL", "APIKEY")
OPTIONAL_KEYS = (
    "IMAGE_MODEL",
    "IMAGE_DEFAULT_RESOLUTION",
    "IMAGE_MAX_RETRIES",
    "IMAGE_PROBE_RETRIES",
    "IMAGE_EDIT_MODEL",
    "IMAGE_EDIT_DEFAULT_RESOLUTION",
    "IMAGE_EDIT_FALLBACK_MODEL",
    "IMAGE_EDIT_MAX_RETRIES",
    "WORD_AUTHORING_SKILL",
)


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse canonical KEY=value lines and legacy KEY:value lines."""
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        delimiter = "=" if "=" in line else ":" if ":" in line else None
        if delimiter is None:
            continue
        key, value = line.split(delimiter, 1)
        key = key.strip()
        if not ENV_KEY_RE.fullmatch(key):
            continue
        values[key] = value.strip().strip('"').strip("'")
    return values


ENV_FILE_VARIABLE = "AUTOFLOW_ENV_FILE"
PRIVATE_ENV_DIRNAME = "_autoflow_private"


def resolve_env_file(root: Path, environ: dict[str, str] | None = None) -> tuple[Path, str]:
    """Return the env file to read and where that choice came from.

    Lookup order (first match wins, no merging between files):
    1. ``$AUTOFLOW_ENV_FILE`` when set — used even if it does not exist yet,
       so an explicit path never silently falls back to another file.
    2. ``<skill parent>/_autoflow_private/.env`` — outside the skill tree, so
       credentials are never packaged with the skill.
    3. ``<skill root>/.env`` — legacy location, read only for compatibility
       with existing installations.

    When neither file exists, the private location (2) is reported as the
    path to create; callers check existence separately.
    """
    env = os.environ if environ is None else environ
    explicit = (env.get(ENV_FILE_VARIABLE) or "").strip()
    if explicit:
        return Path(explicit).expanduser().resolve(), ENV_FILE_VARIABLE
    private = (root.resolve().parent / PRIVATE_ENV_DIRNAME / ".env").resolve()
    if private.is_file():
        return private, "private"
    grandparent_private = (root.resolve().parent.parent / PRIVATE_ENV_DIRNAME / ".env").resolve()
    if grandparent_private.is_file():
        return grandparent_private, "private"
    legacy = (root / ".env").resolve()
    if legacy.is_file():
        return legacy, "legacy"
    return private, "none"


def load_skill_env(root: Path, environ: dict[str, str] | None = None) -> dict[str, str]:
    # Keep unrelated fields visible while ignoring retired settings in existing installations.
    env_file, _source = resolve_env_file(root, environ)
    return {key: value for key, value in parse_env_file(env_file).items() if not key.startswith("VALIDATOR_")}


def env_report(root: Path, environ: dict[str, str] | None = None) -> dict[str, Any]:
    env_file, env_source = resolve_env_file(root, environ)
    values = load_skill_env(root, environ)
    image_missing = [key for key in IMAGE_REQUIRED_KEYS if not values.get(key)]
    return {
        "env_file": str(env_file),
        "env_source": env_source,
        "env_file_exists": env_file.is_file(),
        "configured_fields": sorted(key for key, value in values.items() if value),
        "image": {
            "missing": image_missing,
            "configured": not image_missing,
            "model": values.get("IMAGE_MODEL") or "gpt-image-2.5",
            "default_resolution": values.get("IMAGE_DEFAULT_RESOLUTION") or "4K",
            "max_retries": _int_value(values.get("IMAGE_MAX_RETRIES"), 2),
            "probe_retries": _int_value(values.get("IMAGE_PROBE_RETRIES"), 1),
            "edit_model": values.get("IMAGE_EDIT_MODEL") or values.get("IMAGE_MODEL") or "gpt-image-2.5",
            "edit_default_resolution": values.get("IMAGE_EDIT_DEFAULT_RESOLUTION") or "4K",
            "edit_fallback_model": values.get("IMAGE_EDIT_FALLBACK_MODEL") or "",
            "edit_max_retries": _int_value(values.get("IMAGE_EDIT_MAX_RETRIES"), 2),
        },
        "word_authoring_skill": values.get("WORD_AUTHORING_SKILL") or "auto",
        "secrets_exposed": False,
    }


def _int_value(value: str | None, default: int) -> int:
    try:
        parsed = int(value or "")
    except ValueError:
        return default
    return parsed if parsed >= 1 else default
