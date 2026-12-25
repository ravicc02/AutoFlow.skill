"""Local structure checks for AutoFlow. The executing Agent reviews prompt semantics.

    python validate_prompt.py --config prompt_config.json --mode structure
    python validate_prompt.py --config prompt_config.json --mode full --requirements WORK_PLAN.md --output report.json
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, List, Dict

from image_request_context import resolve_request_context, terminal_reference
from image_size import SIZE_MATRIX, resolve_batch_size

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


# ── Layer 0: Structure validation (local, no API) ──────────────────────────

REQUIRED_TOP_KEYS = [
    "task_name", "total_count", "resolution", "output_dir",
    "max_workers", "max_retries", "retry_delay", "timeout",
    "global_constraints", "scene_anchor",
    "image_policy", "global_prompt", "images"
]

REQUIRED_IMAGE_KEYS = ["name", "asset_type", "mode", "resolution", "consistency_group", "prompt"]

REQUIRED_IMAGE_POLICY_KEYS = [
    "schema_version", "default_asset_type", "default_mode",
    "fail_on_prompt_risk", "allow_negative_forbidden_terms",
    "probe_retries", "probe_timeout", "batch_timeout", "skip_existing_files",
    "screenshot_forbidden_terms", "diagram_forbidden_terms",
    "ui_density", "crop_browser_chrome",
    "quality_constraints",
    "required_image_fields", "required_global_fields"
]

REQUIRED_QUALITY_KEYS = ["consistency", "pixel_sharpness", "no_blur_or_mosaic", "time_consistency"]
ALLOWED_ASSET_TYPES = {"screenshot", "diagram", "ui_mockup", "photo", "illustration"}
ASSET_MODE_MAP = {
    "screenshot": {"screenshot_strict"},
    "diagram": {"diagram_strict", "generic"},
    "ui_mockup": {"generic"},
    "photo": {"generic"},
    "illustration": {"generic"},
}
SCREENSHOT_RESOLUTIONS = {"2560x1440", "2048x1152", "1920x1080", "1280x720", "3840x2160"}
DIAGRAM_RESOLUTIONS = {"1600x1000", "1920x1080", "2048x1152"}
SQUARE_RESOLUTIONS = {"1024x1024"}


def parse_resolution(value: str) -> tuple[int, int] | None:
    parts = str(value).lower().split("x", 1)
    if len(parts) != 2:
        return None
    try:
        width = int(parts[0].strip())
        height = int(parts[1].strip())
    except ValueError:
        return None
    if width <= 0 or height <= 0:
        return None
    return width, height


def is_16_9_pair(width: int, height: int) -> bool:
    return abs((width / height) - (16 / 9)) < 0.03


def validate_structure(config: dict, config_dir: Path) -> dict:
    """Layer 0: check all required fields exist, values are plausible, reference_image paths valid."""
    checks: List[Dict] = []
    all_pass = True

    # ── top-level keys ──
    for key in REQUIRED_TOP_KEYS:
        if key not in config:
            checks.append({
                "rule": f"Layer 0 — missing top-level key: {key}",
                "result": "fail",
                "issue": f"Required key '{key}' is missing from prompt_config.json",
                "fix_suggestion": f"Add '{key}' field (see TEMPLATE.json for expected format)",
                "affected_field": key
            })
            all_pass = False
        elif key == "total_count" and not isinstance(config[key], int):
            checks.append({
                "rule": f"Layer 0 — invalid type: {key}",
                "result": "fail",
                "issue": f"total_count must be an integer, got {type(config[key]).__name__}",
                "fix_suggestion": "Set total_count to the number of images[] entries",
                "affected_field": "total_count"
            })
            all_pass = False

    for key in REQUIRED_TOP_KEYS:
        if key in config and key not in [c["affected_field"] for c in checks]:
            checks.append({
                "rule": f"Layer 0 — top-level key present: {key}",
                "result": "pass",
                "issue": "",
                "fix_suggestion": "",
                "affected_field": ""
            })

    # ── total_count vs images array length ──
    if "total_count" in config and "images" in config and isinstance(config["total_count"], int):
        actual = len(config["images"])
        expected = config["total_count"]
        if actual != expected:
            checks.append({
                "rule": "Layer 0 — total_count mismatch",
                "result": "fail",
                "issue": f"total_count={expected} but images[] has {actual} entries",
                "fix_suggestion": f"Set total_count to {actual} or add/remove images[] entries to match",
                "affected_field": "total_count"
            })
            all_pass = False
        else:
            checks.append({
                "rule": "Layer 0 — total_count matches images[]",
                "result": "pass",
                "issue": "",
                "fix_suggestion": "",
                "affected_field": ""
            })

    # ── image_policy keys ──
    if "image_policy" in config and isinstance(config["image_policy"], dict):
        policy = config["image_policy"]
        for key in REQUIRED_IMAGE_POLICY_KEYS:
            if key not in policy:
                checks.append({
                    "rule": f"Layer 0 — missing image_policy key: {key}",
                    "result": "fail",
                    "issue": f"Required image_policy key '{key}' is missing",
                    "fix_suggestion": f"Add '{key}' to image_policy (see TEMPLATE.json)",
                    "affected_field": f"image_policy.{key}"
                })
                all_pass = False

        # quality_constraints sub-keys
        if "quality_constraints" in policy and isinstance(policy["quality_constraints"], dict):
            for qk in REQUIRED_QUALITY_KEYS:
                if qk not in policy["quality_constraints"]:
                    checks.append({
                        "rule": f"Layer 0 — missing quality_constraints key: {qk}",
                        "result": "fail",
                        "issue": f"Required quality_constraints key '{qk}' is missing",
                        "fix_suggestion": f"Add '{qk}': true to image_policy.quality_constraints",
                        "affected_field": f"image_policy.quality_constraints.{qk}"
                    })
                    all_pass = False

    # ── per-image keys ──
    if "images" in config and isinstance(config["images"], list):
        for idx, img in enumerate(config["images"]):
            prefix = f"images[{idx}]"
            for key in REQUIRED_IMAGE_KEYS:
                if key not in img:
                    checks.append({
                        "rule": f"Layer 0 — missing image key: {prefix}.{key}",
                        "result": "fail",
                        "issue": f"Required image key '{key}' is missing in {prefix}",
                        "fix_suggestion": f"Add '{key}' to {prefix}",
                        "affected_field": f"{prefix}.{key}"
                    })
                    all_pass = False

            platform = ref_path = None
            try:
                platform, ref_path = terminal_reference(img, config_dir)
                resolve_request_context(config, img, terminal=bool(platform))
            except ValueError as exc:
                field = next((key for key in ("reference_image", "terminal_os", "username", "clock_time", "current_time", "scene_anchor")
                              if key in str(exc)), "prompt")
                checks.append({
                    "rule": f"Layer 0 — invalid image input: {prefix}",
                    "result": "fail", "issue": str(exc), "fix_suggestion": "核对图片素材和跟随参数。",
                    "affected_field": field if field in {"current_time", "scene_anchor"} else f"{prefix}.{field}",
                })
                all_pass = False

            # mode values
            if "mode" in img and img["mode"] not in ("screenshot_strict", "diagram_strict", "generic"):
                checks.append({
                    "rule": f"Layer 0 — invalid mode: {prefix}",
                    "result": "fail",
                    "issue": f"mode must be 'screenshot_strict', 'diagram_strict', or 'generic', got '{img['mode']}'",
                    "fix_suggestion": "Set mode to 'screenshot_strict' (screenshots), 'diagram_strict' (diagrams), or 'generic' (other)",
                    "affected_field": f"{prefix}.mode"
                })
                all_pass = False

            if "asset_type" in img and img["asset_type"] not in ALLOWED_ASSET_TYPES:
                checks.append({
                    "rule": f"Layer 0 �� invalid asset_type: {prefix}",
                    "result": "fail",
                    "issue": f"asset_type must be one of {sorted(ALLOWED_ASSET_TYPES)}, got '{img['asset_type']}'",
                    "fix_suggestion": "Set asset_type to screenshot, diagram, ui_mockup, photo, or illustration",
                    "affected_field": f"{prefix}.asset_type"
                })
                all_pass = False

            if "asset_type" in img and "mode" in img and img["asset_type"] in ASSET_MODE_MAP:
                allowed_modes = ASSET_MODE_MAP[img["asset_type"]]
                if img["mode"] not in allowed_modes:
                    checks.append({
                        "rule": f"Layer 0 �� asset_type/mode mismatch: {prefix}",
                        "result": "fail",
                        "issue": f"asset_type '{img['asset_type']}' is not compatible with mode '{img['mode']}'",
                        "fix_suggestion": f"Use one of {sorted(allowed_modes)} for asset_type '{img['asset_type']}'",
                        "affected_field": f"{prefix}.mode"
                    })
                    all_pass = False

            if "resolution" in img and platform == "linux":
                if str(img["resolution"]).strip().lower() != "auto":
                    checks.append({
                        "rule": f"Layer 0 — Linux terminal requires native auto size: {prefix}",
                        "result": "fail",
                        "issue": "Linux terminal edits must use the upstream native size 'auto'.",
                        "fix_suggestion": "Set resolution to 'auto'; Linux terminal edits do not use batch or per-image pixel presets.",
                        "affected_field": f"{prefix}.resolution"
                    })
                    all_pass = False
            elif "resolution" in img:
                requested = img["resolution"]
                if str(requested).strip().lower() == "auto":
                    batch_size = config.get("resolution", "4K")
                    requested = config.get("edit_resolution", batch_size) if ref_path else batch_size
                try:
                    resolved, _ = resolve_batch_size(
                        requested,
                        img.get("aspect_ratio", config.get("aspect_ratio", "auto")),
                        asset_type=img.get("asset_type", "screenshot"),
                        reference_image=str(ref_path) if ref_path and ref_path.is_file() else None,
                    )
                except (OSError, ValueError) as exc:
                    checks.append({
                        "rule": f"Layer 0 �� invalid image resolution format: {prefix}",
                        "result": "fail",
                        "issue": str(exc),
                        "fix_suggestion": "Use 1K, 2K, 4K with aspect_ratio auto or one of the eight matrix ratios; legacy WIDTHxHEIGHT is also accepted",
                        "affected_field": f"{prefix}.resolution"
                    })
                    all_pass = False
                else:
                    asset_type = img.get("asset_type")
                    matrix_sizes = {size for tier in SIZE_MATRIX.values() for size in tier.values()}
                    if asset_type == "diagram":
                        if resolved not in DIAGRAM_RESOLUTIONS | matrix_sizes:
                            checks.append({
                                "rule": f"Layer 0 �� diagram resolution warning: {prefix}",
                                "result": "warn",
                                "issue": f"Diagram resolution '{resolved}' is outside the matrix and legacy diagram presets",
                                "fix_suggestion": "Prefer a matrix preset or an existing diagram size",
                                "affected_field": f"{prefix}.resolution"
                            })
                    elif resolved not in matrix_sizes | SCREENSHOT_RESOLUTIONS | DIAGRAM_RESOLUTIONS | SQUARE_RESOLUTIONS:
                        checks.append({
                            "rule": f"Layer 0 �� uncommon resolution warning: {prefix}",
                            "result": "warn",
                            "issue": f"Resolution '{resolved}' is outside the matrix and legacy presets for asset_type '{asset_type}'",
                            "fix_suggestion": "Prefer a matrix preset unless the task needs a legacy pixel size",
                            "affected_field": f"{prefix}.resolution"
                        })

            # name format
            if "name" in img:
                import re
                if not re.match(r'^img_\d{2,}$', img["name"]):
                    checks.append({
                        "rule": f"Layer 0 — invalid name format: {prefix}",
                        "result": "fail",
                        "issue": f"name must follow 'img_NNN' format (e.g. img_001), got '{img['name']}'",
                        "fix_suggestion": "Rename to img_001, img_002, ... with continuous numbers",
                        "affected_field": f"{prefix}.name"
                    })
                    all_pass = False

    # ── mark all remaining keys as pass ──
    unmarked = _find_unmarked_structural_checks(config)
    if any(item["result"] == "fail" for item in unmarked):
        all_pass = False
    for um in unmarked:
        checks.append(um)

    return {
        "layer": 0,
        "layer_name": "structural",
        "overall_result": "pass" if all_pass else "fail",
        "summary": f"Structure validation: {'all fields present' if all_pass else 'missing or invalid fields found'}",
        "checks": checks,
        "required_changes": [],
        "auto_fix_applied": False,
        "auto_fix_count": 0
    }


def _find_unmarked_structural_checks(config: dict) -> List[Dict]:
    """Generate pass entries for structural items not yet covered by explicit checks."""
    results = []
    if "images" in config and isinstance(config["images"], list):
        names = [img.get("name", "") for img in config["images"]]
        expected = [f"img_{i+1:03d}" for i in range(len(names))]
        if names != expected:
            results.append({
                "rule": "Layer 0 - naming continuity",
                "result": "fail",
                "issue": f"Image names are not continuous: got {names}, expected {expected}",
                "fix_suggestion": "Rename images to img_001, img_002, ... in order",
                "affected_field": "images[].name"
            })
        else:
            results.append({
                "rule": "Layer 0 - naming continuity",
                "result": "pass",
                "issue": "",
                "fix_suggestion": "",
                "affected_field": ""
            })

    res = config.get("resolution", "")
    parsed_top = parse_resolution(res)
    if str(res).upper() in SIZE_MATRIX or str(res).lower() == "auto":
        try:
            resolve_batch_size(res, config.get("aspect_ratio", "auto"))
        except ValueError as exc:
            results.append({"rule": "Layer 0 - resolution validity", "result": "fail", "issue": str(exc), "fix_suggestion": "Use auto or one of the eight matrix ratios", "affected_field": "aspect_ratio"})
        else:
            results.append({"rule": "Layer 0 - resolution validity", "result": "pass", "issue": "", "fix_suggestion": "", "affected_field": ""})
    elif not parsed_top:
        results.append({
            "rule": "Layer 0 - resolution validity",
            "result": "fail",
            "issue": f"Invalid resolution format: '{res}'. Expected 1K, 2K, 4K, auto, or WIDTHxHEIGHT",
            "fix_suggestion": "Use 4K with aspect_ratio auto, or a legacy pixel size",
            "affected_field": "resolution"
        })
    else:
        try:
            resolve_batch_size(res, config.get("aspect_ratio", "auto"))
        except ValueError as exc:
            results.append({"rule": "Layer 0 - resolution validity", "result": "fail", "issue": str(exc), "fix_suggestion": "Make the pixel size and aspect_ratio consistent", "affected_field": "aspect_ratio"})
            return results
        results.append({
            "rule": "Layer 0 - resolution validity",
            "result": "pass" if res in SCREENSHOT_RESOLUTIONS | DIAGRAM_RESOLUTIONS | SQUARE_RESOLUTIONS else "warn",
            "issue": "" if res in SCREENSHOT_RESOLUTIONS | DIAGRAM_RESOLUTIONS | SQUARE_RESOLUTIONS else f"Legacy pixel size '{res}' is outside the matrix presets.",
            "fix_suggestion": "" if res in SCREENSHOT_RESOLUTIONS | DIAGRAM_RESOLUTIONS | SQUARE_RESOLUTIONS else "Prefer a 1K/2K/4K matrix tier for new batches",
            "affected_field": ""
        })

    return results


def validate_config(
    config_path: Path,
    output_path: Optional[Path] = None,
    auto_fix: bool = False,
    mode: str = "full",
    requirements_path: Optional[Path] = None
) -> dict:
    """Run local checks and hand off requirement and consistency review to the Agent."""
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    config_dir = config_path.parent

    print("=== Prompt JSON Validation ===")
    print(f"Config: {config_path}")
    print(f"Mode: {mode}")
    print(f"Images: {config.get('total_count', 0)} entries")
    if requirements_path:
        print(f"[Agent] 逐图对照需求文件：{requirements_path}")
    print("-" * 50)

    # ── Layer 0: always run structure validation first ──
    print("\n[Layer 0] Structure validation (local)...")
    struct_result = validate_structure(config, config_dir)
    struct_checks = struct_result["checks"]
    struct_fails = [c for c in struct_checks if c["result"] == "fail"]
    struct_warns = [c for c in struct_checks if c["result"] == "warn"]

    print(f"  Results: {len([c for c in struct_checks if c['result']=='pass'])} pass, "
          f"{len(struct_fails)} fail, {len(struct_warns)} warn")

    for check in struct_checks:
        status = check["result"]
        if status == "pass":
            continue
        icon = {"fail": "[FAIL]", "warn": "[WARN]"}.get(status, "[????]")
        print(f"  {icon} {check['rule']}: {check.get('issue', '')}")

    if mode == "structure":
        result = {**struct_result, "mode": mode}
    else:
        # Keep the full report contract without claiming an Agent decision.
        result = {
            "stage": "pre_generation_static_check",
            "mode": mode,
            "overall_result": "fail" if struct_fails else "warn",
            "risk_level": "high" if struct_fails else "medium" if struct_warns else "low",
            "summary": struct_result["summary"] if struct_fails else "结构检查通过，待 Agent 依据提示词结构规范逐图自检。",
            "layers": [
                {"name": "structural", "checks": struct_checks},
                {"name": "requirement", "enabled": True, "checks": []},
                {"name": "consistency", "enabled": True, "checks": []},
            ],
            "failed_rules": [check["rule"] for check in struct_fails],
            "risk_rules": [check["rule"] for check in struct_warns],
            "can_generate_images": False,
            "required_changes": [],
        }
        if auto_fix:
            print("[Agent] --fix 请根据质检结果修正配置后复检，脚本不自动改写。")

    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nReport saved: {output_path}")
    return result


def parse_args():
    parser = argparse.ArgumentParser(
        description="Check prompt_config.json locally. Agent review is required before image generation.",
    )
    parser.add_argument("--config", "-c", required=True, help="Path to prompt_config.json")
    parser.add_argument("--mode", "-m", choices=["structure", "full"], default="full",
                        help="Local structure checks or full report with requirement and consistency layers for the Agent")
    parser.add_argument("--requirements", "-r", help="WORK_PLAN.md or requirements file for the Agent to review")
    parser.add_argument("--output", "-o", help="Path to save validation report JSON")
    parser.add_argument("--fix", action="store_true", help="Ask the Agent to correct and recheck issues (full mode)")
    parser.add_argument("--timeout", "-t", type=int, default=120, help="Accepted for compatibility; checks are local")
    return parser.parse_args()


def main():
    args = parse_args()
    config_path = Path(args.config).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve() if args.output else None
    requirements_path = Path(args.requirements).expanduser().resolve() if args.requirements else None

    try:
        result = validate_config(
            config_path=config_path,
            output_path=output_path,
            auto_fix=args.fix,
            mode=args.mode,
            requirements_path=requirements_path
        )

        if result["overall_result"] == "fail":
            print("\n[FAIL] Structure validation failed. Fix the config and recheck before generating images.")
            sys.exit(1)
        print("\n[PASS] Structure validation passed.")
        print("[Agent] 质检提示词请按 modules/image.md#提示词结构规范 逐图自检并记录结论。未通过不得生图。")
        sys.exit(0)

    except SystemExit:
        raise
    except Exception as exc:
        print(f"\n[ERROR] Validation failed: {exc}")
        sys.exit(2)


if __name__ == "__main__":
    main()
