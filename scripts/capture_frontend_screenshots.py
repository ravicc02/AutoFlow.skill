import argparse
import json
import os
import shutil
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from autoflow_core import (
    AutoFlowError, CAPTURE_ENTRYPOINT, CAPTURE_RECEIPT_SCHEMA, hash_path, load_run,
    planned_capture_figures, save_json, step_actions, valid_capture_assertions,
    valid_capture_id, validate_unpacked_final_locations,
)

BROWSER_COMMANDS = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "msedge",
    "microsoft-edge",
    "chrome",
)


def parse_args():
    parser = argparse.ArgumentParser(description="Capture local frontend screenshots for AutoFlow.")
    parser.add_argument("--config", required=True, help="Path to the browser capture plan JSON")
    parser.add_argument("--output-dir", required=True, help="Directory for captured screenshots")
    parser.add_argument("--workflow", type=Path, help="Managed workflow.json for verified capture receipts")
    parser.add_argument("--step", help="Running image.capture step id; required with --workflow")
    parser.add_argument("--timeout-seconds", type=int, default=45, help="Server startup timeout")
    args = parser.parse_args()
    if (args.workflow is None) != (args.step is None):
        parser.error("--workflow and --step must be supplied together")
    return args


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_log_tail(log_path: Path, max_chars: int = 1200):
    if not log_path.exists():
        return ""
    text = log_path.read_text(encoding="utf-8", errors="ignore")
    return text[-max_chars:]


def choose_browser_executable():
    configured = os.environ.get("AUTOFLOW_BROWSER_PATH", "").strip()
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_file():
            return str(candidate)
        raise SystemExit(f"AUTOFLOW_BROWSER_PATH does not point to a browser executable: {candidate}")
    for command in BROWSER_COMMANDS:
        if candidate := shutil.which(command):
            return candidate
    # 未指定系统浏览器时，由 Playwright 使用自身安装的 Chromium。
    return None


def normalize_target_url(base_url: str, target: str):
    value = (target or "").strip()
    if not value:
        return base_url
    if value.startswith("http://") or value.startswith("https://"):
        return value
    if value.startswith("/"):
        return base_url.rstrip("/") + value
    return base_url.rstrip("/") + "/" + value.lstrip("/")


def resolve_input_file(plan, value: str) -> str:
    candidate = Path((value or "").strip()).expanduser()
    if not candidate.is_absolute():
        startup_cwd = plan.get("startup_cwd", "").strip()
        base = Path(startup_cwd) if startup_cwd else Path.cwd()
        candidate = (base / candidate).resolve()
    else:
        candidate = candidate.resolve()
    if not candidate.exists():
        raise SystemExit(f"Browser capture upload file does not exist: {candidate}")
    return str(candidate)


def wait_for_url(url: str, timeout_seconds: int, process=None, log_path: Path | None = None):
    deadline = time.time() + timeout_seconds
    last_error = None
    while time.time() < deadline:
        if process is not None and process.poll() is not None:
            tail = read_log_tail(log_path) if log_path else ""
            raise SystemExit(
                f"Local frontend process exited before the page became available: {url}\n"
                f"Exit code: {process.returncode}\n"
                f"Startup log tail:\n{tail}"
            )
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status < 500:
                    return
        except Exception as exc:
            last_error = exc
            time.sleep(1)
    tail = read_log_tail(log_path) if log_path else ""
    raise SystemExit(
        f"Timed out waiting for local frontend to become available: {url}\n"
        f"Last error: {last_error}\n"
        f"Startup log tail:\n{tail}"
    )


def start_local_app(plan, timeout_seconds: int):
    command = plan.get("startup_command", "").strip()
    if not command:
        return None, None
    cwd = plan.get("startup_cwd", "").strip() or None
    log_path = Path(plan.get("startup_log_path") or Path(cwd or Path.cwd()) / "autoflow_browser_startup.log")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as log_handle:
        process = subprocess.Popen(command, cwd=cwd, shell=True, stdout=log_handle, stderr=subprocess.STDOUT)
        try:
            wait_for_url(plan["base_url"], timeout_seconds, process=process, log_path=log_path)
        except (Exception, SystemExit, KeyboardInterrupt):
            stop_local_app(process)
            raise
    return process, log_path


def stop_local_app(process):
    if process is None:
        return
    process.terminate()
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        process.kill()


def normalize_url(plan, shot):
    if shot.get("full_url"):
        return shot["full_url"]
    base_url = plan["base_url"].rstrip("/")
    path = shot.get("url_path", "").strip()
    if not path:
        return base_url
    if path.startswith("http://") or path.startswith("https://"):
        return path
    if not path.startswith("/"):
        path = "/" + path
    return base_url + path


def run_action(page, action, plan):
    action_type = action.get("type")
    selector = action.get("selector")
    value = action.get("value")
    if action_type == "goto":
        page.goto(normalize_target_url(plan["base_url"], value), wait_until="networkidle")
    elif action_type == "click":
        page.locator(selector).click()
    elif action_type == "fill":
        page.locator(selector).fill(value)
    elif action_type in {"set_input_files", "upload_file"}:
        page.locator(selector).set_input_files(resolve_input_file(plan, value))
    elif action_type == "press":
        page.locator(selector).press(value)
    elif action_type == "hover":
        page.locator(selector).hover()
    elif action_type == "check":
        page.locator(selector).check()
    elif action_type == "select_option":
        page.locator(selector).select_option(value)
    elif action_type == "wait_for_selector":
        page.locator(selector).first.wait_for()
    elif action_type == "wait_for_timeout":
        page.wait_for_timeout(int(value))
    else:
        raise SystemExit(f"Unsupported browser capture action type: {action_type}")


def capture_scope(shot):
    scope = shot.get("capture_scope")
    if scope is None:
        return "page" if shot.get("full_page", True) else "viewport"
    if scope not in {"viewport", "selector", "page"}:
        raise SystemExit(f"Unsupported capture_scope: {scope}")
    return scope


def capture_shot(page, shot, target: Path):
    scope = capture_scope(shot)
    if scope == "selector":
        selector = shot.get("capture_selector")
        if not selector:
            raise SystemExit("capture_scope 'selector' requires capture_selector")
        page.locator(selector).screenshot(path=str(target))
        return
    page.screenshot(path=str(target), full_page=scope == "page")


def managed_receipt_context(workflow_path: Path, step_id: str, images_dir: Path, shots: list) -> dict:
    workflow, state, _, paths = load_run(workflow_path)
    step = next((s for s in workflow["steps"] if s["id"] == step_id), None)
    if not step or step.get("module") != "image" or "capture" not in step_actions(step):
        raise AutoFlowError(f"Step {step_id} is not an image.capture step")
    step_state = state.get("steps", {}).get(step_id, {})
    if step_state.get("status") != "running":
        raise AutoFlowError(f"Browser capture step {step_id} must be running")
    validate_unpacked_final_locations(workflow, step, {"image.assets": images_dir}, paths["submit"])
    planned = planned_capture_figures(workflow, step, paths["requirement_map"])
    for shot in shots:
        name = shot["name"]
        if name not in planned:
            raise AutoFlowError(f"Browser capture figure {name} is not planned for step {step_id}")
        if not set(planned[name].get("expect_visible", [])).issubset(shot["expect_visible"]):
            raise AutoFlowError(f"Browser capture figure {name} is missing planned final-state assertions")
    return {"$schema": CAPTURE_RECEIPT_SCHEMA, "backend": CAPTURE_ENTRYPOINT,
            "workflow_id": workflow["workflow_id"], "step_id": step_id, "revision": step_state["revision"]}


def validate_shots(shots, *, managed: bool) -> None:
    if not isinstance(shots, list) or not shots:
        raise AutoFlowError("Browser capture plan has no screenshots")
    seen = set()
    for shot in shots:
        name = shot.get("name") if isinstance(shot, dict) else None
        if not valid_capture_id(name) or name.casefold() in seen:
            raise AutoFlowError(f"Browser capture requires distinct file-safe figure IDs: {name!r}")
        seen.add(name.casefold())
        if (managed or "expect_visible" in shot) and not valid_capture_assertions(shot.get("expect_visible")):
            raise AutoFlowError(f"Browser capture figure {name} requires expect_visible final-state selectors")


def write_capture_receipt(page, shot: dict, target: Path, context: dict) -> None:
    from PIL import Image

    url = urlsplit(page.url)
    with Image.open(target) as image:
        pixels = list(image.size)
    save_json(target.with_suffix(".capture.json"), {
        **context,
        "figure_id": shot["name"], "file": target.name, "sha256": hash_path(target), "pixels": pixels,
        "url": urlunsplit((url.scheme, url.netloc.rsplit("@", 1)[-1], url.path, "", "")),
        "scope": capture_scope(shot), "selector": shot.get("capture_selector"),
        "capture_time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "expect_visible": shot["expect_visible"],
    })


def capture_screenshots(images_dir: Path, plan, *, receipt_context: dict | None = None, timeout_seconds: int = 45):
    shots = plan.get("screenshots", [])
    validate_shots(shots, managed=receipt_context is not None)
    images_dir.mkdir(parents=True, exist_ok=True)
    targets = [images_dir / f"{shot['name']}.png" for shot in shots]
    for target in targets:
        if target.is_symlink():
            raise AutoFlowError(f"Browser capture cannot overwrite a linked PNG: {target}")
    if receipt_context is not None:
        # 就绪检查或采集失败时，本批被请求重采的旧回执也不得继续使用。
        for target in targets:
            target.with_suffix(".capture.json").unlink(missing_ok=True)
    process, _ = start_local_app(plan, timeout_seconds)
    try:
        _capture_browser(images_dir, plan, shots, receipt_context)
    finally:
        stop_local_app(process)


def _capture_browser(images_dir: Path, plan, shots: list, receipt_context: dict | None):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit(
            "Browser capture requires Playwright. Install the optional browser backend "
            "before executing capture_frontend_screenshots.py."
        ) from exc

    executable = choose_browser_executable()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=executable, headless=True)
        default_viewport = {"width": 1600, "height": 1000}
        default_scale = 1.25
        context = None
        page = None
        current_key = None
        for shot in shots:
            viewport = dict(default_viewport)
            viewport.update({k: int(v) for k, v in (shot.get("viewport") or plan.get("viewport") or {}).items() if k in {"width", "height"}})
            scale = float(shot.get("device_scale_factor") or plan.get("device_scale_factor") or default_scale)
            key = (viewport["width"], viewport["height"], scale)
            if key != current_key:
                if context is not None:
                    context.close()
                # 本地自签名 HTTPS 页面（如 WSL/虚拟机回环服务）需允许忽略证书错误；
                # 仅当计划显式声明 ignore_https_errors 时生效，不影响第三方页面采集。
                context = browser.new_context(
                    viewport=viewport,
                    device_scale_factor=scale,
                    ignore_https_errors=bool(plan.get("ignore_https_errors", False)),
                )
                page = context.new_page()
                # 提交类操作常带原生确认框；采集时按计划自动接受，模拟用户确认，避免采集被对话框阻塞。
                if plan.get("accept_dialogs", False):
                    page.on("dialog", lambda dialog: dialog.accept())
                current_key = key
            # 每张截图从独立会话开始，避免上一张的登录态串到下一张（如 admin 步骤因已登录而看不到登录框）。
            try:
                context.clear_cookies()
            except Exception:
                pass
            page.goto(normalize_url(plan, shot), wait_until="networkidle")
            for action in shot.get("actions", []):
                run_action(page, action, plan)
            if shot.get("wait_after_actions_ms"):
                page.wait_for_timeout(int(shot["wait_after_actions_ms"]))
            for selector in shot.get("expect_visible", []):
                page.locator(selector).first.wait_for(state="visible")
            target = images_dir / f"{shot['name']}.png"
            capture_shot(page, shot, target)
            if receipt_context is not None:
                write_capture_receipt(page, shot, target, receipt_context)
            print(f"Captured browser screenshot: {target}", flush=True)
        if context is not None:
            context.close()
        browser.close()


def main():
    args = parse_args()
    config_path = Path(args.config).expanduser().resolve()
    plan = load_json(config_path)
    images_dir = Path(args.output_dir).expanduser().resolve()

    if not plan.get("enabled", False):
        raise SystemExit("browser_capture_plan.json is not enabled")

    try:
        receipt_context = None
        if args.workflow is not None:
            shots = plan.get("screenshots")
            validate_shots(shots, managed=True)
            receipt_context = managed_receipt_context(args.workflow, args.step, images_dir, shots)
        capture_screenshots(images_dir, plan, receipt_context=receipt_context, timeout_seconds=args.timeout_seconds)
    except AutoFlowError as exc:
        raise SystemExit(f"Browser capture: {exc}") from exc


if __name__ == "__main__":
    main()
