import base64
import json
import re
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional, Tuple

warnings.filterwarnings("ignore")

import requests
from requests.exceptions import RequestsDependencyWarning

from env_config import load_skill_env
from image_request_context import (
    LINUX_TERMINAL_RESOLUTION,
    context_prompt,
    request_time,
    request_username,
    resolve_request_context,
    terminal_reference,
)
from image_size import normalize_resolution as normalize_image_resolution, resolve_batch_size
from linux_terminal_frame import (
    LINUX_FRAME_PROMPT,
    cached_linux_terminal_has_full_frame,
    composite_linux_terminal_edit,
    is_linux_canvas_size,
    is_linux_terminal_base,
)

warnings.filterwarnings("ignore", category=RequestsDependencyWarning)


print_lock = threading.Lock()
DEFAULT_IMAGE_MODEL = "gpt-image-2.5"
DEFAULT_IMAGE_RESOLUTION = "1024x1024"


class ImageGenerationError(RuntimeError):
    """A request failure that batch callers should preserve in their report."""


def safe_print(*args, **kwargs):
    with print_lock:
        print(*args, **kwargs)


def skill_root() -> Path:
    return Path(__file__).resolve().parent.parent


def load_env_file() -> dict:
    return load_skill_env(skill_root())


env_vars = load_env_file()


def parse_upstream() -> Tuple[Optional[str], Optional[str]]:
    env_vars = load_env_file()
    single_url = env_vars.get("BASEURL", "").strip()
    single_key = env_vars.get("APIKEY", "").strip()
    if single_url and single_key:
        return single_url, single_key
    return None, None


def image_model() -> str:
    return load_env_file().get("IMAGE_MODEL", "").strip() or DEFAULT_IMAGE_MODEL


DEFAULT_POLICY = {
    "schema_version": "2.0",
    "default_asset_type": "screenshot",
    "default_mode": "generic",
    "auto_append_negative": True,
    "fail_on_prompt_risk": True,
    "probe_retries": 1,
    "probe_timeout": 180,
    "batch_timeout": 180,
    "skip_existing_files": True,
    "screenshot_forbidden_terms": [
        "流程图",
        "架构图",
        "箭头标注",
        "讲解板",
        "说明面板",
        "悬浮标注",
        "poster",
        "callout",
        "annotation",
        "flowchart",
        "diagram",
    ],
    "diagram_forbidden_terms": [
        "海报",
        "讲解板",
        "说明面板",
        "悬浮标注",
        "箭头标注",
        "AI生成",
        "poster",
        "callout",
        "annotation",
    ],
    "ui_density": "low_information_density",
    "crop_browser_chrome": True,
    "forbid_localhost_or_dev_url": False,
    "quality_constraints": {
        "consistency": True,
        "pixel_sharpness": True,
        "no_blur_or_mosaic": True,
        "time_consistency": True,
    },
}

SCREENSHOT_NEGATIVE_PROMPT = (
    "Only show content that could naturally appear in a real screen capture. "
    "Do not add explanatory text panels, poster layouts, arrows, flowcharts, split-screen teaching boards, "
    "captions outside the program window, or decorative annotations. "
    "Text may appear only where a real operating system, terminal, IDE, or application would naturally render it. "
    "Show only the necessary information, keep a believable background, avoid high information density, avoid tiny unreadable text. "
    "Use the application's real URL — localhost is acceptable as real URL, but avoid ephemeral dev-server ports."
)

SCREENSHOT_QUALITY_PROMPT = (
    "Ensure pixel-level sharpness and crisp text rendering. "
    "No blur, no smeared text, no mosaic, no blocky compression artifacts, and no warped UI edges. "
    "Keep the same visual environment, lighting, UI style, and rendering fidelity across the full image set. "
    "If clocks, timestamps, or time indicators appear, keep them realistic and temporally consistent with the same session."
)

FIXED_CLARITY_PROMPT_FALLBACK = (
    "Repair this screenshot's clarity only. Keep the original content, layout, size, colors, window positions, "
    "text, numbers, symbols, paths, commands, and code fully unchanged. Remove blur, compression noise, smeared "
    "glyphs, jagged edges, and unreadable UI text. Do not add, delete, infer, rewrite, or auto-correct any content. "
    "Preserve the original image structure exactly and output one clearer version of the same screenshot."
)


def normalize_policy(config: dict) -> dict:
    policy = dict(DEFAULT_POLICY)
    policy.update(config.get("image_policy", {}))
    quality = dict(DEFAULT_POLICY.get("quality_constraints", {}))
    quality.update(config.get("image_policy", {}).get("quality_constraints", {}))
    policy["quality_constraints"] = quality
    return policy


def normalize_resolution(value: str) -> str:
    return normalize_image_resolution(value)


def load_fixed_clarity_prompt() -> str:
    return FIXED_CLARITY_PROMPT_FALLBACK


def prepare_image_task(
    config_path_obj: Path,
    config: dict,
    image_config: dict,
    index: int,
    total_count: int,
    output_dir: Path,
    base_resolution: str,
    max_retries: int,
    retry_delay: int,
    base_url: str,
    api_key: str,
    timeout: int,
    force_existing: bool,
) -> tuple[dict, list[str], bool]:
    policy = normalize_policy(config)
    name = image_config.get("name", f"image_{index}")
    prompt = str(image_config.get("prompt", "") or "").strip()
    mode = image_config.get("mode", policy.get("default_mode", "generic"))
    fixup_type = str(image_config.get("fixup_type", "") or "").strip().lower()
    if fixup_type and fixup_type not in {"clarity", "content"}:
        raise SystemExit(f"{name}: unsupported fixup_type '{fixup_type}'. Use 'clarity' or 'content'.")

    try:
        terminal_os, reference = terminal_reference(image_config, config_path_obj.parent)
        context = resolve_request_context(config, image_config, terminal=bool(terminal_os))
    except ValueError as exc:
        raise SystemExit(f"{name}: {exc}") from exc
    ref_image = str(reference) if reference else None
    if terminal_os:
        policy["crop_browser_chrome"] = False
    lint_errors = lint_prompt(policy, name, prompt, mode)
    full_prompt = build_full_prompt(config.get("global_prompt", ""), prompt, policy, mode)

    if fixup_type:
        if not ref_image:
            raise SystemExit(f"{name}: fixup_type '{fixup_type}' requires reference_image.")
        if fixup_type == "clarity":
            full_prompt = load_fixed_clarity_prompt()
        elif not prompt:
            raise SystemExit(f"{name}: content fixup requires a non-empty prompt describing the single targeted correction.")

    env = load_env_file()
    requested_resolution = image_config.get("resolution", "auto")
    if str(requested_resolution).strip().lower() == "auto":
        edit_default = LINUX_TERMINAL_RESOLUTION if is_linux_terminal_base(ref_image) else env.get("IMAGE_EDIT_DEFAULT_RESOLUTION", base_resolution)
        requested_resolution = config.get("edit_resolution", edit_default) if ref_image else base_resolution
    try:
        per_image_resolution, chosen_ratio = resolve_batch_size(
            requested_resolution,
            image_config.get("aspect_ratio", config.get("aspect_ratio", "auto")),
            asset_type=image_config.get("asset_type", policy.get("default_asset_type", "screenshot")),
            reference_image=ref_image,
        )
    except (OSError, ValueError) as exc:
        raise SystemExit(f"{name}: {exc}") from exc

    task = {
        "index": index,
        "total": total_count,
        "name": name,
        "prompt": full_prompt,
        "output_dir": str(output_dir),
        "resolution": per_image_resolution,
        "aspect_ratio": chosen_ratio,
        "max_retries": int(image_config.get("max_retries", config.get("edit_max_retries", env.get("IMAGE_EDIT_MAX_RETRIES", max_retries)))) if ref_image else max_retries,
        "retry_delay": retry_delay,
        "base_url": base_url,
        "api_key": api_key,
        "skip_existing": bool(policy.get("skip_existing_files", True)) and not force_existing,
        "timeout": timeout,
        "ref_image": ref_image,
        "terminal_os": terminal_os,
        **context,
        "model": (image_config.get("model") or config.get("edit_model") or env.get("IMAGE_EDIT_MODEL") or image_model()) if ref_image else (image_config.get("model") or image_model()),
        "fallback_model": (image_config.get("fallback_model") or config.get("edit_fallback_model") or env.get("IMAGE_EDIT_FALLBACK_MODEL") or "") if ref_image else "",
        "method": "img2img" if ref_image else "txt2img",
        "fixup_type": fixup_type or None,
    }
    return task, lint_errors, bool(ref_image)


def lint_prompt(policy: dict, image_name: str, prompt: str, mode: str) -> List[str]:
    if mode != "screenshot_strict":
        return []
    lower_prompt = prompt.lower()
    hits = []
    for term in policy.get("screenshot_forbidden_terms", []):
        lower_term = term.lower()
        if lower_term not in lower_prompt:
            continue
        idx = lower_prompt.find(lower_term)
        package_prefix = "org.springframework.web.bind."
        if lower_term == "annotation" and lower_prompt[max(0, idx - len(package_prefix)):idx] == package_prefix:
            continue
        window_start = max(0, idx - 60)
        context_en = lower_prompt[window_start:idx]
        context_zh = prompt[max(0, idx - 12):idx]
        if any(marker in context_en for marker in [" no ", " not ", " without ", "do not add", "don't add", "avoid ", "avoid any "]):
            continue
        if any(marker in context_zh for marker in ["涓嶈", "涓嶈鏈?", "涓嶈兘鏈?", "鏃?"]):
            continue
        hits.append(term)
    return [f"{image_name}: screenshot_strict prompt contains forbidden term '{term}'" for term in hits]


def build_full_prompt(global_prompt: str, image_prompt: str, policy: dict, mode: str) -> str:
    parts: List[str] = []
    if global_prompt:
        parts.append(global_prompt.strip())
    if image_prompt:
        parts.append(image_prompt.strip())
    if mode == "screenshot_strict" and policy.get("auto_append_negative", True):
        if policy.get("ui_density") == "low_information_density":
            parts.append("Keep the interface information density low. Show only necessary panels and a believable surrounding background.")
        if policy.get("crop_browser_chrome", False):
            parts.append("Do not show browser tabs, browser address bar, or system chrome unless absolutely necessary.")
        if policy.get("forbid_localhost_or_dev_url", False):  # softened: localhost is acceptable as real app URL
            parts.append("Use the application's real URL. localhost is acceptable if that is the actual app URL.")
        quality = policy.get("quality_constraints", {})
        quality_fragments = []
        if quality.get("consistency", True):
            quality_fragments.append("Keep the full image set visually consistent across environment, camera angle style, and UI treatment.")
        if quality.get("pixel_sharpness", True):
            quality_fragments.append("Maintain pixel-level sharpness with crisp readable text and clean edges.")
        if quality.get("no_blur_or_mosaic", True):
            quality_fragments.append("Do not introduce blur, soft-focus haze, mosaic blocks, compression squares, or smeared glyphs.")
        if quality.get("time_consistency", True):
            quality_fragments.append("If any time or date is visible, keep it realistic and consistent with the same operation session.")
        if quality_fragments:
            parts.append(" ".join(quality_fragments))
            parts.append(SCREENSHOT_QUALITY_PROMPT)
        parts.append(SCREENSHOT_NEGATIVE_PROMPT)
    return ", ".join(part for part in parts if part)


def resolve_output_dir(config_path: Path, configured_output_dir: Optional[str]) -> Path:
    if configured_output_dir:
        output_path = Path(configured_output_dir).expanduser()
        if not output_path.is_absolute():
            # Resolve relative paths against CWD (project root), NOT config_path.parent.
            # This prevents path doubling when config is inside a project subdirectory.
            output_path = (Path.cwd() / output_path).resolve()
        else:
            output_path = output_path.resolve()
        return output_path

    if config_path.parent.name == "config" and config_path.parent.parent.name == ".autoflow":
        return (config_path.parent.parent / "intermediate" / "generated_images").resolve()

    raise SystemExit(
        f"prompt_config.json must have an explicit 'output_dir' field.\n"
        f"Current config: {config_path}\n"
        f"Expected: inside an AutoFlow run at .autoflow/config with an explicit output directory.\n"
        f"Fix: set 'output_dir' in the image plan to the correct artifact directory."
    )


def build_supplement_config(config: dict, image_names: List[str], output_path: Path, reason: str) -> Optional[Path]:
    if not image_names:
        return None
    target_names = set(image_names)
    selected = [item for item in config.get("images", []) if item.get("name") in target_names]
    if not selected:
        return None

    supplement = dict(config)
    supplement["images"] = selected
    supplement["total_count"] = len(selected)
    supplement["source_config"] = str(output_path.parent / "prompt_config.json")
    supplement["supplement_reason"] = reason
    supplement["supplement_image_names"] = image_names
    output_path.write_text(json.dumps(supplement, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def write_generation_report(config_path: Path, output_dir: Path, results: List[Dict], config: dict) -> None:
    report_path = config_path.parent / "image_generation_report.json"
    failed_names = [item["name"] for item in results if not item.get("success")]
    skipped_names = [item["name"] for item in results if item.get("skipped")]
    report = {
        "config_path": str(config_path),
        "output_dir": str(output_dir),
        "total_results": len(results),
        "success_count": sum(1 for item in results if item.get("success")),
        "failed_count": len(failed_names),
        "skipped_count": len(skipped_names),
        "failed_image_names": failed_names,
        "skipped_image_names": skipped_names,
        "results": results,
    }

    supplement_path = config_path.parent / "prompt_config.supplement.json"
    built = build_supplement_config(config, failed_names, supplement_path, "failed_images_only")
    if built:
        report["supplement_config_path"] = str(built)

    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    safe_print(f"generation report: {report_path}")
    if built:
        safe_print(f"supplement config for failed images: {built}")


def encode_ref_image(ref_image_path: str) -> Optional[str]:
    """Encode a local image file to base64 data URI for img2img API.

    Returns None if the file doesn't exist or can't be read.
    """
    path = Path(ref_image_path).expanduser().resolve()
    if not path.exists():
        safe_print(f"[WARN] Reference image not found: {path}")
        return None
    try:
        raw = path.read_bytes()
        ext = path.suffix.lower().lstrip(".")
        mime_map = {
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "webp": "image/webp",
            "gif": "image/gif",
        }
        mime = mime_map.get(ext, "image/png")
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:{mime};base64,{b64}"
    except Exception as exc:
        safe_print(f"[WARN] Failed to encode reference image {path}: {exc}")
        return None


def _pad_to_square(image_path: Path, target_size: int | None = None) -> tuple[Path, int]:
    """Pad a non-square image to square with edge-mirror padding (no resize by default).

    Uses ImageFilter.BoxBlur on the mirrored edge to create a seamless transition,
    preventing the AI model from hallucinating artifacts in the padding area.

    Args:
        image_path: Path to the input image.
        target_size: If provided, also resize the padded square to this size (e.g. 1024).
                     If None, keeps the native max(W,H) as the square side.

    Returns:
        (padded_path, square_side) — path to temp PNG and the actual pixel dimension.
    """
    from PIL import Image, ImageFilter

    img = Image.open(image_path).convert("RGB")
    w, h = img.size
    side = max(w, h)

    # Create canvas filled with edge-mirror pattern (not pure black)
    # to prevent AI hallucination artifacts
    canvas = Image.new("RGB", (side, side))

    if w == h:
        # Already square — center it directly
        canvas.paste(img, (0, 0))
    else:
        # Paste original centered on canvas
        paste_x = (side - w) // 2
        paste_y = (side - h) // 2
        canvas.paste(img, (paste_x, paste_y))

        # Fill padding areas with a blurred extension of the nearest edge
        # to create a natural-looking border instead of harsh black bars
        if h > w:
            # Vertical bars on left/right — extend leftmost/rightmost columns
            left_strip = img.crop((0, 0, 1, h)).resize((paste_x, h), Image.NEAREST)
            right_strip = img.crop((w - 1, 0, w, h)).resize((side - paste_x - w, h), Image.NEAREST)
            left_blurred = left_strip.filter(ImageFilter.BoxBlur(max(paste_x // 4, 2)))
            right_blurred = right_strip.filter(ImageFilter.BoxBlur(max((side - paste_x - w) // 4, 2)))
            canvas.paste(left_blurred, (0, paste_y))
            canvas.paste(right_blurred, (paste_x + w, paste_y))
        else:
            # Horizontal bars on top/bottom — extend topmost/bottommost rows
            top_strip = img.crop((0, 0, w, 1)).resize((w, paste_y), Image.NEAREST)
            bottom_strip = img.crop((0, h - 1, w, h)).resize((w, side - paste_y - h), Image.NEAREST)
            top_blurred = top_strip.filter(ImageFilter.BoxBlur(max(paste_y // 4, 2)))
            bottom_blurred = bottom_strip.filter(ImageFilter.BoxBlur(max((side - paste_y - h) // 4, 2)))
            canvas.paste(top_blurred, (paste_x, 0))
            canvas.paste(bottom_blurred, (paste_x, paste_y + h))

    if target_size and target_size != side:
        canvas = canvas.resize((target_size, target_size), Image.LANCZOS)
        side = target_size

    # Save to temp PNG
    tmp_path = image_path.parent / f".{image_path.stem}_square_padded.png"
    canvas.save(tmp_path, "PNG")
    return tmp_path, side


def _call_img2img_edits(
    prompt: str,
    ref_image_path: str,
    output_dir: str,
    filename: str,
    resolution: str,
    base_url: str,
    api_key: str,
    model: str,
    timeout: int,
    silent: bool,
    raise_on_error: bool = False,
) -> Optional[str]:
    """Call /v1/images/edits endpoint for img2img (multipart form upload).

    Sends the original reference image as-is — no padding, no preprocessing.
    The API's ``size`` parameter controls output resolution; it handles
    non-square input aspect ratios internally.  Padding was avoided because
    it inflated file size and caused ConnectionReset on some proxy APIs.
    """
    url = f"{base_url.rstrip('/')}/v1/images/edits"
    path = Path(ref_image_path).expanduser().resolve()
    if not path.exists():
        if not silent:
            safe_print(f"[WARN] Reference image not found: {path}")
        return None

    preserve_linux_frame = is_linux_terminal_base(path)
    try:
        if preserve_linux_frame:
            try:
                resolution, _ = resolve_batch_size(resolution, "16:9")
                width, height = map(int, resolution.split("x"))
                if not is_linux_canvas_size((width, height)):
                    raise ValueError(f"{resolution} 不是可用的 16:9 尺寸")
            except ValueError as exc:
                raise ImageGenerationError(f"内置 Linux 底图改图须使用完整 16:9 画布：{exc}") from exc
            prompt = f"{prompt}\n\n{LINUX_FRAME_PROMPT}"
        if not silent:
            safe_print(f"[img2img] {path.name} ({path.stat().st_size:,} bytes) → API")

        with path.open("rb") as fh:
            files = {"image": (path.name, fh, "image/png")}
            data = {
                "prompt": prompt,
                "model": model,
                "n": "1",
                "size": resolution,
            }
            headers = {"Authorization": f"Bearer {api_key}"}
            response = requests.post(url, files=files, data=data, headers=headers, timeout=timeout)
            response.raise_for_status()

        result = response.json()
        if "data" not in result or not result["data"]:
            if not silent:
                safe_print(f"[img2img] Unexpected response (no data): {result}")
            return None

        return _save_img2img_result(result, output_dir, filename, silent, preserve_linux_frame=preserve_linux_frame)

    except requests.exceptions.Timeout:
        if not silent:
            safe_print(f"[TIMEOUT] img2img edits timed out after {timeout}s")
        return None
    except requests.exceptions.ConnectionError as exc:
        if not silent:
            safe_print(f"[CONNECT ERROR] img2img edits: {exc}")
        return None
    except Exception as exc:
        if raise_on_error and isinstance(exc, ImageGenerationError):
            raise
        if not silent:
            safe_print(f"[img2img] Error: {exc}")
        return None


def _save_img2img_result(
    result: dict, output_dir: str, filename: str, silent: bool, *, preserve_linux_frame: bool = False,
) -> Optional[str]:
    """保存改图结果；内置 Linux 底图只采纳与原画布对齐的终端正文。"""
    image_data = result["data"][0]
    output_path = Path(output_dir).expanduser().resolve()
    output_path.mkdir(parents=True, exist_ok=True)
    file_path = output_path / f"{filename}.png"

    if "url" in image_data:
        image_response = requests.get(image_data["url"], timeout=30)
        image_response.raise_for_status()
        raw = image_response.content
    elif "b64_json" in image_data:
        raw = base64.b64decode(image_data["b64_json"])
    else:
        if not silent:
            safe_print("img2img edits response did not contain image data")
        return None

    if preserve_linux_frame:
        try:
            canvas = composite_linux_terminal_edit(raw)
        except (OSError, ValueError) as exc:
            raise ImageGenerationError(str(exc)) from exc
        canvas.save(file_path, format="PNG")
    else:
        file_path.write_bytes(raw)
    return str(file_path)


def generate_image_single(
    prompt: str,
    output_dir: Optional[str] = None,
    resolution: Optional[str] = None,
    filename: Optional[str] = None,
    silent: bool = False,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    timeout: int = 120,
    ref_image: Optional[str] = None,
    model: Optional[str] = None,
    raise_on_error: bool = False,
    *,
    username: str | None = None,
    current_time: str | None = None,
    terminal_os: str | None = None,
    clock_time: str | None = None,
):
    """生成单图；有 reference_image 时走参考图编辑。"""
    try:
        terminal_os, reference = terminal_reference({"terminal_os": terminal_os, "reference_image": ref_image}, Path.cwd())
        ref_image = str(reference) if reference else None
        username = request_username(username, terminal=bool(terminal_os))
        current_time = request_time(current_time)
        clock_time = request_time(clock_time, field="clock_time") if clock_time is not None else None
    except ValueError as exc:
        if raise_on_error:
            raise ImageGenerationError(str(exc)) from exc
        if not silent:
            safe_print(str(exc))
        return None
    default_size = LINUX_TERMINAL_RESOLUTION if is_linux_terminal_base(ref_image) else DEFAULT_IMAGE_RESOLUTION
    resolution = normalize_resolution(resolution or default_size)
    model = model or image_model()

    if not base_url or not api_key:
        base_url, api_key = parse_upstream()

    if not base_url or not api_key:
        if not silent:
            safe_print("Missing BASEURL or APIKEY in .env")
        return None

    if not output_dir:
        raise SystemExit("output_dir is required for image generation - refusing to use CWD as fallback.")
    output_path = Path(output_dir).expanduser().resolve()
    output_path.mkdir(parents=True, exist_ok=True)

    prompt = context_prompt(prompt, username, current_time, windows=terminal_os == "windows", clock_time=clock_time)

    # --- img2img: route to /v1/images/edits (multipart form) ---
    if ref_image:
        return _call_img2img_edits(
            prompt=prompt,
            ref_image_path=ref_image,
            output_dir=str(output_path),
            filename=filename or generate_filename_from_prompt(prompt).replace(".png", ""),
            resolution=resolution,
            base_url=base_url,
            api_key=api_key,
            model=model,
            timeout=timeout,
            silent=silent,
            raise_on_error=raise_on_error,
        )

    # --- txt2img: /v1/images/generations (JSON body) ---
    url = f"{base_url.rstrip('/')}/v1/images/generations"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    data: dict = {
        "model": model,
        "prompt": prompt,
        "n": 1,
        "size": resolution,
        "quality": "high",
    }

    if not silent:
        safe_print(f"Generating image: {filename or '(single image)'}")
        safe_print(f"API endpoint: {url}")

    try:
        response = requests.post(url, headers=headers, json=data, timeout=timeout)
        response.raise_for_status()
        result = response.json()
    except requests.exceptions.Timeout:
        detail = f"timeout after {timeout}s at {url}"
        if not silent:
            safe_print(f"[TIMEOUT] API request {detail}")
        if raise_on_error:
            raise ImageGenerationError(detail)
        return None
    except requests.exceptions.ConnectionError as exc:
        detail = f"connection error at {url}: {exc}"
        if not silent:
            safe_print(f"[CONNECT ERROR] Cannot reach API: {exc}")
        if raise_on_error:
            raise ImageGenerationError(detail)
        return None
    except requests.exceptions.HTTPError as exc:
        response = exc.response
        status = response.status_code if response is not None else "unknown"
        reason = response.reason if response is not None else str(exc)
        detail = f"HTTP {status} {reason} at {url}"
        if not silent:
            safe_print(f"[HTTP ERROR] {detail}")
        if raise_on_error:
            raise ImageGenerationError(detail)
        return None

    if "data" not in result or not result["data"]:
        if not silent:
            safe_print(f"Unexpected response: {result}")
        return None

    image_data = result["data"][0]
    file_path = output_path / f"{filename}.png" if filename else output_path / generate_filename_from_prompt(prompt)

    if "url" in image_data:
        image_response = requests.get(image_data["url"], timeout=30)
        image_response.raise_for_status()
        file_path.write_bytes(image_response.content)
        return str(file_path)

    if "b64_json" in image_data:
        import base64 as _b64

        file_path.write_bytes(_b64.b64decode(image_data["b64_json"]))
        return str(file_path)

    if not silent:
        safe_print("Response did not contain image data")
    return None


def probe_upstream_once(base_url: str, api_key: str, timeout: int, model: str) -> Tuple[bool, str]:
    url = f"{base_url.rstrip('/')}/v1/images/generations"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    data = {
        "model": model,
        "prompt": context_prompt("generate a small dog image", request_username(), request_time()),
        "n": 1,
        "size": "1024x1024",
        "quality": "high",
    }
    try:
        response = requests.post(url, headers=headers, json=data, timeout=timeout)
        response.raise_for_status()
        result = response.json()
    except requests.exceptions.Timeout:
        return False, f"timeout after {timeout}s"
    except requests.exceptions.ConnectionError as exc:
        return False, f"connection error: {exc}"
    except requests.exceptions.HTTPError as exc:
        return False, f"http error: {exc}"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"

    data_items = result.get("data") or []
    if not data_items:
        return False, "response has no data items"
    first = data_items[0]
    if first.get("url") or first.get("b64_json"):
        return True, "valid image payload received"
    return False, "response data missing url/b64_json"


def generate_image_task(task_info: dict) -> Dict:
    index = task_info["index"]
    total = task_info["total"]
    name = task_info["name"]
    prompt = task_info["prompt"]
    output_dir = task_info["output_dir"]
    resolution = task_info["resolution"]
    aspect_ratio = task_info.get("aspect_ratio")
    max_retries = task_info.get("max_retries", 3)
    retry_delay = task_info.get("retry_delay", 2)
    base_url = task_info.get("base_url")
    api_key = task_info.get("api_key")
    skip_existing = task_info.get("skip_existing", False)
    timeout = task_info.get("timeout", 120)
    ref_image = task_info.get("ref_image")  # img2img: local path to reference image
    primary_model = task_info.get("model") or image_model()
    fallback_model = task_info.get("fallback_model") if ref_image else ""
    method = task_info.get("method", "img2img" if ref_image else "txt2img")
    fixup_type = task_info.get("fixup_type")
    last_error = None
    file_path = Path(output_dir) / f"{name}.png"

    if skip_existing and file_path.exists():
        if not is_linux_terminal_base(ref_image) or cached_linux_terminal_has_full_frame(file_path):
            safe_print(f"[{index}/{total}] [SKIP] {name} already exists")
            return {
                "success": True,
                "name": name,
                "file": str(file_path),
                "error": None,
                "skipped": True,
                "method": method,
                "fixup_type": fixup_type,
                "resolution": resolution,
                "aspect_ratio": aspect_ratio,
            }
        safe_print(f"[{index}/{total}] {name} 的缓存不符合 Linux 全画布要求，重新改图。")

    if not isinstance(max_retries, int) or not 1 <= max_retries <= 10:
        raise ValueError("max_retries must be between 1 and 10")
    models = [primary_model] + ([fallback_model] if fallback_model and fallback_model != primary_model else [])
    for model in models:
        for attempt in range(max_retries):
            try:
                mode_label = "[img2img]" if ref_image else "[txt2img]"
                safe_print(f"[{index}/{total}] {mode_label} start: {name} ({model}, attempt {attempt + 1}/{max_retries})")
                result = generate_image_single(
                    prompt=prompt, output_dir=output_dir, resolution=resolution,
                    filename=name, silent=False, base_url=base_url, api_key=api_key,
                    timeout=timeout, ref_image=ref_image, model=model, raise_on_error=True,
                    username=task_info.get("username"), current_time=task_info.get("current_time"),
                    terminal_os=task_info.get("terminal_os"), clock_time=task_info.get("clock_time"),
                )
                if result:
                    safe_print(f"[{index}/{total}] [OK] {name}")
                    return {
                        "success": True, "name": name, "file": result, "error": None,
                        "skipped": False, "method": method, "fixup_type": fixup_type,
                        "resolution": resolution, "aspect_ratio": aspect_ratio,
                        "model": model, "fallback_used": model != primary_model,
                        **{key: task_info[key] for key in ("username", "current_time", "clock_time")
                           if task_info.get(key) is not None},
                    }
                safe_print(f"[{index}/{total}] [FAIL] {name}, retrying...")
                last_error = "empty image generation result"
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                safe_print(f"[{index}/{total}] [ERROR] {name}: {last_error}")
            if attempt < max_retries - 1:
                time.sleep(retry_delay)

    safe_print(f"[{index}/{total}] [FAILED] {name} exhausted retries")
    return {
        "success": False,
        "name": name,
        "file": None,
        "error": last_error,
        "skipped": False,
        "method": method,
        "fixup_type": fixup_type,
        "resolution": resolution,
        "aspect_ratio": aspect_ratio,
        "model": models[-1],
        "fallback_used": len(models) > 1,
    }


def generate_from_config(
    config_path: str = "examples/prompt_config.example.json",
    timeout: Optional[int] = None,
    force_existing: bool = False,
):
    config_path_obj = Path(config_path).expanduser().resolve()
    with config_path_obj.open("r", encoding="utf-8") as handle:
        config = json.load(handle)

    total_count = config.get("total_count", 1)
    env = load_env_file()
    resolution = normalize_resolution(config.get("resolution", env.get("IMAGE_DEFAULT_RESOLUTION", "4K")))
    aspect_ratio = config.get("aspect_ratio", "auto")
    global_prompt = config.get("global_prompt", "")
    output_dir = resolve_output_dir(config_path_obj, config.get("output_dir"))
    images = config.get("images", [])
    max_workers = min(int(config.get("max_workers", 4)), 8, max(total_count, 1))
    max_retries = int(config.get("max_retries", env.get("IMAGE_MAX_RETRIES", 2)))
    retry_delay = config.get("retry_delay", 2)
    policy = normalize_policy(config)
    config_timeout = int(config.get("timeout", policy.get("batch_timeout", 180)))

    if timeout is None:
        timeout = config_timeout

    base_url, api_key = parse_upstream()

    safe_print("=== batch image generation (single upstream) ===")
    safe_print(f"config: {config_path_obj}")
    safe_print(f"count: {total_count}")
    safe_print(f"resolution: {resolution}")
    safe_print(f"aspect_ratio: {aspect_ratio}")
    safe_print(f"workers: {max_workers}")
    safe_print(f"retries: {max_retries}")
    safe_print(f"output_dir: {output_dir}")
    safe_print(f"timeout: {timeout}s")
    safe_print("-" * 50)

    try:
        config["current_time"] = request_time(config.get("current_time"))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    if not base_url or not api_key:
        raise SystemExit("No upstream configured in .env. Set BASEURL and APIKEY.")

    tasks = []
    lint_errors = []
    img2img_count = 0
    for i, image_config in enumerate(images[:total_count]):
        task, task_lint_errors, is_img2img = prepare_image_task(
            config_path_obj=config_path_obj,
            config=config,
            image_config=image_config,
            index=i + 1,
            total_count=total_count,
            output_dir=output_dir,
            base_resolution=resolution,
            max_retries=max_retries,
            retry_delay=retry_delay,
            base_url=base_url,
            api_key=api_key,
            timeout=timeout,
            force_existing=force_existing,
        )
        lint_errors.extend(task_lint_errors)
        if is_img2img:
            img2img_count += 1
        tasks.append(task)

    if img2img_count > 0:
        safe_print(f"img2img tasks: {img2img_count}/{len(tasks)}")

    if lint_errors and policy.get("fail_on_prompt_risk", True):
        raise SystemExit("Prompt lint failed:\n" + "\n".join(lint_errors))

    if not tasks:
        safe_print("No tasks to process. Exiting cleanly.")
        return []

    output_dir.mkdir(parents=True, exist_ok=True)
    safe_print(f"starting {len(tasks)} task(s)...")
    start_time = time.time()
    results: List[Dict] = []
    completed = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {executor.submit(generate_image_task, task): task for task in tasks}
        for future in as_completed(future_to_task):
            completed += 1
            try:
                results.append(future.result())
            except Exception as exc:
                task = future_to_task[future]
                safe_print(f"[ERROR] task {task['name']} failed: {exc}")
                results.append({"success": False, "name": task["name"], "file": None, "error": f"{type(exc).__name__}: {exc}", "skipped": False, "resolution": task["resolution"], "aspect_ratio": task["aspect_ratio"]})

            elapsed = time.time() - start_time
            success_count = sum(1 for item in results if item["success"])
            failed_count = sum(1 for item in results if not item["success"])
            safe_print(f"progress {completed}/{len(tasks)} | success {success_count} | failed {failed_count} | elapsed {elapsed:.1f}s")

    total_time = time.time() - start_time
    success_count = sum(1 for item in results if item["success"])
    failed_count = sum(1 for item in results if not item["success"])
    safe_print("=" * 50)
    safe_print("=== done ===")
    safe_print(f"time: {total_time:.2f}s")
    safe_print(f"success: {success_count}/{len(tasks)}")
    safe_print(f"failed: {failed_count}/{len(tasks)}")
    safe_print(f"output_dir: {output_dir}")

    write_generation_report(config_path_obj, output_dir, results, config)

    attempted = [item for item in results if not item.get("skipped")]
    attempted_failed = [item for item in attempted if not item.get("success")]
    if attempted and len(attempted_failed) == len(attempted):
        safe_print("[FATAL] All image generation tasks failed - upstream is likely down.")
        safe_print("Do NOT silently fall back. Fix the upstream API configuration first.")
        raise SystemExit(f"All {len(attempted_failed)} attempted image generation tasks failed. Upstream API may be down.")

    return results


def generate_filename_from_prompt(prompt: str) -> str:
    stop_words = {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "show",
        "system",
        "screen",
        "image",
        "interface",
        "page",
        "view",
        "realistic",
        "screenshot",
    }
    chinese_chars = re.findall(r"[\u4e00-\u9fff]+", prompt)
    english_words = re.findall(r"[a-zA-Z]+", prompt)

    keywords = []
    for word in chinese_chars:
        if word not in stop_words and len(word) >= 2:
            keywords.append(word)
    for word in english_words:
        if word.lower() not in stop_words and len(word) >= 2:
            keywords.append(word.lower())

    if not keywords:
        clean_prompt = re.sub(r"[^\w\s]", "", prompt)
        clean_prompt = re.sub(r"\s+", "_", clean_prompt.strip())
        keywords = [clean_prompt[:50]]

    filename = "_".join(keywords[:5])
    filename = re.sub(r"[^\w\-_]", "_", filename)
    filename = re.sub(r"_+", "_", filename).strip("_")
    if len(filename) > 100:
        filename = filename[:100]
    return f"{filename}.png"


def probe_upstream_img2img(
    base_url: str, api_key: str, ref_image_path: str, timeout: int, model: str
) -> Tuple[bool, str]:
    """Probe whether an upstream supports img2img via /v1/images/edits (multipart form)."""
    path = Path(ref_image_path).expanduser().resolve()
    if not path.exists():
        return False, f"reference image not found: {ref_image_path}"

    url = f"{base_url.rstrip('/')}/v1/images/edits"
    try:
        with path.open("rb") as fh:
            files = {"image": (path.name, fh, "image/png")}
            data = {
                "prompt": context_prompt("Enhance sharpness only; preserve all source content.", request_username(), request_time()),
                "model": model,
                "n": "1",
                "size": "1024x1024",
            }
            headers = {"Authorization": f"Bearer {api_key}"}
            response = requests.post(url, files=files, data=data, headers=headers, timeout=timeout)
            response.raise_for_status()
            result = response.json()
    except requests.exceptions.Timeout:
        return False, f"timeout after {timeout}s"
    except requests.exceptions.ConnectionError as exc:
        return False, f"connection error: {exc}"
    except requests.exceptions.HTTPError as exc:
        return False, f"http error: {exc}"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"

    data_items = result.get("data") or []
    if not data_items:
        return False, "response has no data items"
    first = data_items[0]
    if first.get("url") or first.get("b64_json"):
        return True, "valid img2img image payload received (edits endpoint)"
    return False, "response data missing url/b64_json"


def check_upstream(timeout: int = 150, retries: int = 3, probe_img2img: bool = False, ref_image_path: Optional[str] = None):
    base_url, api_key = parse_upstream()
    model = image_model()
    if not base_url or not api_key:
        safe_print("[FAIL] No upstream configured in .env")
        return False

    probe_label = "img2img" if probe_img2img else "txt2img"
    safe_print(f"Probing upstream ({probe_label}, model={model}): {base_url}")
    last_error = "empty image generation result"
    for attempt in range(retries):
        if probe_img2img and ref_image_path:
            ok, detail = probe_upstream_img2img(base_url, api_key, ref_image_path, timeout, model)
        else:
            ok, detail = probe_upstream_once(base_url, api_key, timeout, model)
        if ok:
            safe_print(f"  [OK] Upstream ({probe_label}) is available (attempt {attempt + 1}/{retries})")
            return True
        last_error = detail
        safe_print(f"  [WARN] Probe miss (attempt {attempt + 1}/{retries}): {detail}")

    timeout_only = str(last_error).startswith("timeout after")
    if timeout_only:
        safe_print("[DEGRADED-PASS] All probe misses were timeouts. Allowing workflow to continue.")
        return True
    safe_print("[FAIL] Upstream did not pass probe.")
    return False


def parse_args():
    import argparse

    parser = argparse.ArgumentParser(
        description="GPT Image 2 batch generator for AutoFlow (txt2img + img2img). Single upstream only.",
        epilog=(
            "Examples:\n"
            "  python generate_images.py --config prompt_config.json\n"
            "  python generate_images.py --check\n"
            "\n"
            "img2img (single-image test):\n"
            "  python generate_images.py --prompt 'enhance this UI' --ref-image screenshot.png\n"
            "\n"
            "img2img (batch with config):\n"
            '  Add "reference_image": "path/to/ref.png" to any image entry in prompt_config.json\n'
        ),
    )
    parser.add_argument("--config", "-c", help="Path to prompt_config.json (default: examples/prompt_config.example.json)")
    parser.add_argument("--check", action="store_true", help="Test upstream API connectivity without generating images")
    parser.add_argument("--prompt", "-p", help="Single test prompt (used with --check or standalone test)")
    parser.add_argument("--ref-image", "-r", help="单图编辑使用的参考图路径")
    parser.add_argument("--terminal-os", choices=("linux", "windows"), help="按终端系统选默认底图，仅用于 --prompt")
    parser.add_argument("--username", help="可传给图像上游的用户名，仅用于 --prompt")
    parser.add_argument("--current-time", help="本次出图时间（带时区 ISO 8601），仅用于 --prompt")
    parser.add_argument("--clock-time", help="界面需呈现的已记录时间（带时区 ISO 8601），仅用于 --prompt")
    parser.add_argument("--timeout", "-t", type=int, default=None, help="Request timeout in seconds (default: 120).")
    parser.add_argument("--force-existing", action="store_true", help="Regenerate even when the target image file already exists.")
    return parser.parse_args()


def main():
    safe_print("=== GPT Image 2 batch generator ===")
    args = parse_args()

    if args.check:
        config_timeout = args.timeout
        config_retries = None
        if args.config and Path(args.config).exists():
            config_data = json.loads(Path(args.config).read_text(encoding="utf-8"))
            policy = normalize_policy(config_data)
            config_timeout = config_timeout or int(config_data.get("timeout", policy.get("probe_timeout", 150)))
            config_retries = int(policy.get("probe_retries", load_env_file().get("IMAGE_PROBE_RETRIES", 1)))
        ok = check_upstream(
            timeout=config_timeout or 150,
            retries=config_retries or 1,
            probe_img2img=bool(args.ref_image),
            ref_image_path=args.ref_image,
        )
        raise SystemExit(0 if ok else 1)

    if args.prompt:
        try:
            result = generate_image_single(
                args.prompt, output_dir=str(Path.cwd() / ".probe_cache"), ref_image=args.ref_image,
                username=args.username, current_time=args.current_time, terminal_os=args.terminal_os,
                clock_time=args.clock_time, timeout=args.timeout or 120, raise_on_error=True,
            )
        except ImageGenerationError as exc:
            raise SystemExit(str(exc)) from exc
        if not result:
            raise SystemExit("生图失败，未输出文件。")
        safe_print(f"[SUCCESS] image saved: {result}")
        return

    if not args.config:
        raise SystemExit("批量生图需要 --config <prompt_config.json>。")
    config_path = Path(args.config).expanduser()
    if not config_path.is_file():
        raise SystemExit(f"找不到生图配置：{config_path}；未发起生图。")
    generate_from_config(str(config_path), timeout=args.timeout, force_existing=args.force_existing)


if __name__ == "__main__":
    main()
