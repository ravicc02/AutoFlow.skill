import importlib.util
import json
import os
import sys
import tempfile
import unittest
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
MODULE_PATH = ROOT / "scripts" / "capture_frontend_screenshots.py"
SPEC = importlib.util.spec_from_file_location("capture_frontend_screenshots", MODULE_PATH)
CAPTURE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CAPTURE)


class FakeLocator:
    def __init__(self):
        self.calls = []

    def screenshot(self, **kwargs):
        self.calls.append(kwargs)


class FakePage:
    def __init__(self):
        self.page_calls = []
        self.selector = None
        self.locator_instance = FakeLocator()

    def screenshot(self, **kwargs):
        self.page_calls.append(kwargs)

    def locator(self, selector):
        self.selector = selector
        return self.locator_instance


class CaptureScopeTests(unittest.TestCase):
    def test_browser_path_uses_explicit_cross_platform_configuration(self):
        with tempfile.TemporaryDirectory() as temp:
            browser = Path(temp) / "browser"
            browser.touch()
            with patch.dict(os.environ, {"AUTOFLOW_BROWSER_PATH": str(browser)}):
                self.assertEqual(CAPTURE.choose_browser_executable(), str(browser))

    def test_selector_scope_captures_the_complete_selected_board(self):
        page = FakePage()

        CAPTURE.capture_shot(
            page,
            {"capture_scope": "selector", "capture_selector": "#orders-board"},
            Path("orders.png"),
        )

        self.assertEqual(page.selector, "#orders-board")
        self.assertEqual(page.page_calls, [])
        self.assertEqual(page.locator_instance.calls, [{"path": "orders.png"}])

    def test_page_and_viewport_scopes_use_the_expected_page_capture_mode(self):
        page = FakePage()

        CAPTURE.capture_shot(page, {"capture_scope": "page"}, Path("page.png"))
        CAPTURE.capture_shot(page, {"capture_scope": "viewport"}, Path("viewport.png"))

        self.assertEqual(
            page.page_calls,
            [
                {"path": "page.png", "full_page": True},
                {"path": "viewport.png", "full_page": False},
            ],
        )

    def test_managed_capture_emits_receipt_only_after_final_visible_assertion(self):
        browser_driver = MagicMock()
        flow = browser_driver.return_value.__enter__.return_value
        context = flow.chromium.launch.return_value.new_context.return_value
        page = context.new_page.return_value
        page.url = "http://127.0.0.1:8000/results?token=private"
        page.locator.return_value.first.wait_for.side_effect = [None, RuntimeError("expected state missing")]
        plan = {"base_url": "http://127.0.0.1:8000", "screenshots": [
            {"name": "P01", "capture_scope": "viewport", "expect_visible": ["#result"]},
            {"name": "P02", "capture_scope": "viewport", "expect_visible": ["#confirmed"]},
        ]}
        from PIL import Image

        image = BytesIO()
        Image.new("RGB", (8, 8)).save(image, "PNG")
        png = image.getvalue()
        run = {"$schema": "autoflow/browser-capture/1.0", "backend": "capture_frontend_screenshots.py",
               "workflow_id": "af-test", "step_id": "pages", "revision": 2}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "P02.capture.json").write_text("old receipt", encoding="utf-8")
            with patch.dict(sys.modules, {"playwright.sync_api": SimpleNamespace(sync_playwright=browser_driver)}), \
                    patch.object(CAPTURE, "choose_browser_executable", return_value="browser"), \
                    patch.object(CAPTURE, "capture_shot", side_effect=lambda _page, _shot, path: path.write_bytes(png)), \
                    self.assertRaisesRegex(RuntimeError, "expected state missing"):
                CAPTURE.capture_screenshots(root, plan, receipt_context=run)
            self.assertFalse((root / "P02.capture.json").exists())
            self.assertFalse((root / "P02.png").exists())
            first = json.loads((root / "P01.capture.json").read_text(encoding="utf-8"))
            self.assertEqual(first["figure_id"], "P01")
            self.assertEqual(first["expect_visible"], ["#result"])
            self.assertEqual(first["sha256"], sha256(png).hexdigest())
            self.assertEqual(first["pixels"], [8, 8])
            self.assertEqual(first["url"], "http://127.0.0.1:8000/results")
            self.assertEqual(first["revision"], 2)

    def test_startup_failure_invalidates_requested_receipt_but_keeps_other_shots(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("P01", "P02"):
                (root / f"{name}.capture.json").write_text("old receipt", encoding="utf-8")
            plan = {"base_url": "http://127.0.0.1:8000", "screenshots": [{"name": "P01", "expect_visible": ["#saved"]}]}
            with patch.object(CAPTURE, "start_local_app", side_effect=SystemExit("application unavailable")) as start, \
                    self.assertRaisesRegex(SystemExit, "application unavailable"):
                CAPTURE.capture_screenshots(root, plan, receipt_context={"revision": 1})
            start.assert_called_once()
            self.assertFalse((root / "P01.capture.json").exists())
            self.assertTrue((root / "P02.capture.json").exists())

    def test_failed_startup_readiness_check_stops_spawned_process(self):
        with tempfile.TemporaryDirectory() as folder:
            process = MagicMock()
            process.poll.return_value = None
            plan = {"base_url": "http://127.0.0.1:8000", "startup_command": "local demo", "startup_cwd": folder}
            with patch.object(CAPTURE.subprocess, "Popen", return_value=process), \
                    patch.object(CAPTURE, "wait_for_url", side_effect=SystemExit("not ready")), \
                    self.assertRaisesRegex(SystemExit, "not ready"):
                CAPTURE.start_local_app(plan, 1)
            process.terminate.assert_called_once()
            process.wait.assert_called_once()

    def test_selector_scope_requires_a_selector(self):
        with self.assertRaisesRegex(SystemExit, "requires capture_selector"):
            CAPTURE.capture_shot(FakePage(), {"capture_scope": "selector"}, Path("missing.png"))


if __name__ == "__main__":
    unittest.main()
