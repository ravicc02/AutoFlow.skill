import sys
import unittest
import base64
import json
import tempfile
from datetime import datetime, timedelta, timezone
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import generate_images
import validate_prompt
from image_size import SIZE_MATRIX, normalize_resolution, resolve_batch_size
from validate_prompt import validate_structure


class PromptReviewTests(unittest.TestCase):
    def test_local_modes_hand_off_semantics_to_agent_without_upstream(self):
        config = json.loads((SCRIPTS.parent / "examples/prompt_config.TEMPLATE.json").read_text(encoding="utf-8"))
        config["global_prompt"] = "画面中不得出现文字。"
        config["images"][0]["prompt"] = "画一盏台灯，上方加一行标题。"
        with tempfile.TemporaryDirectory() as temp, patch("requests.sessions.Session.request") as request:
            path = Path(temp) / "prompt_config.json"
            output = Path(temp) / "report.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            for options in ([], ["--mode", "structure"], ["--mode", "full", "--fix"]):
                argv = ["validate_prompt.py", "--config", str(path), "--output", str(output), *options]
                with self.subTest(options=options), patch.object(sys, "argv", argv), \
                     patch.object(sys, "stdout", new_callable=StringIO) as log, self.assertRaises(SystemExit) as exit_code:
                    validate_prompt.main()
                self.assertEqual(exit_code.exception.code, 0)
                self.assertIn("modules/image.md#提示词结构规范", log.getvalue())
                report = json.loads(output.read_text(encoding="utf-8"))
                if "structure" in options:
                    self.assertEqual(report["overall_result"], "pass")
                else:
                    self.assertEqual(report["overall_result"], "warn")
                    self.assertFalse(report["can_generate_images"])
                    self.assertEqual([layer["name"] for layer in report["layers"]],
                                     ["structural", "requirement", "consistency"])
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), config)
            request.assert_not_called()

    def test_missing_prompt_stops_before_agent_handoff(self):
        config = json.loads((SCRIPTS.parent / "examples/prompt_config.TEMPLATE.json").read_text(encoding="utf-8"))
        del config["images"][0]["prompt"]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "prompt_config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            with patch.object(sys, "argv", ["validate_prompt.py", "--config", str(path), "--mode", "structure"]), \
                 patch.object(sys, "stdout", new_callable=StringIO) as log, self.assertRaises(SystemExit) as exit_code:
                validate_prompt.main()
        self.assertEqual(exit_code.exception.code, 1)
        self.assertIn("images[0].prompt", log.getvalue())
        self.assertNotIn("[Agent]", log.getvalue())


class GenerateImageTaskTests(unittest.TestCase):
    def test_batch_edit_uses_fallback_after_primary_retries(self):
        with tempfile.TemporaryDirectory() as temp:
            info = {"index": 1, "total": 1, "name": "edit", "prompt": "fix",
                    "output_dir": temp, "resolution": "2880x2880", "ref_image": "reference.png",
                    "max_retries": 2, "retry_delay": 0, "model": "primary", "fallback_model": "secondary"}
            calls = []

            def generate(**kwargs):
                calls.append(kwargs["model"])
                return "output.png" if kwargs["model"] == "secondary" else None

            with patch.object(generate_images, "generate_image_single", side_effect=generate):
                result = generate_images.generate_image_task(info)
            self.assertEqual(calls, ["primary", "primary", "secondary"])
            self.assertTrue(result["fallback_used"])
            self.assertEqual(result["model"], "secondary")

    def test_explicit_empty_fallback_does_not_inherit_batch_or_environment_model(self):
        cases = (
            ({"edit_fallback_model": "batch"}, {"fallback_model": ""}),
            ({"edit_fallback_model": ""}, {}),
        )
        for config, overrides in cases:
            with self.subTest(config=config, overrides=overrides), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                with patch.object(generate_images, "load_env_file", return_value={"IMAGE_EDIT_FALLBACK_MODEL": "env"}):
                    task, _, _ = generate_images.prepare_image_task(
                        root / "prompt_config.json", config,
                        {"terminal_os": "linux", "username": "lab-user", "model": "primary", **overrides},
                        1, 1, root, "4K", 1, 0, "https://images.example.test", "test-key", 5, True,
                    )
                with patch.object(generate_images, "generate_image_single", return_value=None) as generate:
                    result = generate_images.generate_image_task(task)
                self.assertFalse(result["success"])
                self.assertFalse(result["fallback_used"])
                generate.assert_called_once()
                self.assertEqual(generate.call_args.kwargs["model"], "primary")

    def test_parameter_matrix_matches_all_supported_tiers_and_ratios(self):
        self.assertEqual(SIZE_MATRIX, {
            "1K": {"1:1": "1024x1024", "3:2": "1536x1024", "2:3": "1024x1536",
                   "16:9": "1280x720", "9:16": "720x1280", "4:3": "1024x768",
                   "3:4": "768x1024", "21:9": "1280x544"},
            "2K": {"1:1": "2048x2048", "3:2": "2160x1440", "2:3": "1440x2160",
                   "16:9": "2560x1440", "9:16": "1440x2560", "4:3": "2048x1536",
                   "3:4": "1536x2048", "21:9": "2560x1088"},
            "4K": {"1:1": "2880x2880", "3:2": "3456x2304", "2:3": "2304x3456",
                   "16:9": "3840x2160", "9:16": "2160x3840", "4:3": "3200x2400",
                   "3:4": "2400x3200", "21:9": "3840x1600"},
        })
        self.assertEqual(normalize_resolution("2k_16_9"), "2560x1440")

    def test_auto_aspect_uses_reference_then_asset_type(self):
        with tempfile.TemporaryDirectory() as temp:
            reference = Path(temp) / "portrait.png"
            Image.new("RGB", (900, 1600)).save(reference)
            self.assertEqual(resolve_batch_size("4K", reference_image=str(reference)), ("2160x3840", "9:16"))
        self.assertEqual(resolve_batch_size("4K", asset_type="screenshot"), ("3840x2160", "16:9"))
        self.assertEqual(resolve_batch_size("4K", asset_type="illustration"), ("2880x2880", "1:1"))
        self.assertEqual(resolve_batch_size("2K", "21:9"), ("2560x1088", "21:9"))
        self.assertEqual(resolve_batch_size("4K", "3:2", asset_type="screenshot"), ("3456x2304", "3:2"))
        self.assertEqual(resolve_batch_size("2048x1152"), ("2048x1152", "16:9"))
        with self.assertRaisesRegex(ValueError, "conflicts"):
            resolve_batch_size("2048x1152", "9:16")
        with self.assertRaisesRegex(ValueError, "Unsupported aspect_ratio"):
            resolve_batch_size("4K", "5:4")

    def test_batch_default_is_4k_auto_without_upstream_request(self):
        with tempfile.TemporaryDirectory() as temp:
            config_path = Path(temp) / "prompt_config.json"
            config_path.write_text(json.dumps({
                "total_count": 2, "output_dir": str(Path(temp) / "output"),
                "images": [
                    {"name": "img_001", "asset_type": "screenshot", "prompt": "Terminal"},
                    {"name": "img_002", "asset_type": "illustration", "prompt": "Portrait", "aspect_ratio": "2:3"},
                ],
            }), encoding="utf-8")
            tasks = []

            def record_task(task):
                tasks.append(task)
                return {"name": task["name"], "success": True, "skipped": False}

            with patch.object(generate_images, "parse_upstream", return_value=("https://example.test", "key")), \
                 patch.object(generate_images, "load_env_file", return_value={}), \
                 patch.object(generate_images, "generate_image_task", side_effect=record_task):
                generate_images.generate_from_config(str(config_path))

            sizes = {task["name"]: task["resolution"] for task in tasks}
            self.assertEqual(sizes, {"img_001": "3840x2160", "img_002": "2304x3456"})

    def test_template_4k_auto_passes_structural_validation(self):
        template = Path(__file__).resolve().parents[1] / "examples" / "prompt_config.TEMPLATE.json"
        config = json.loads(template.read_text(encoding="utf-8"))
        config["total_count"] = 1
        report = validate_structure(config, template.parent)
        self.assertEqual(report["overall_result"], "pass", report["checks"])

        config["images"][0]["aspect_ratio"] = "9:16"
        self.assertEqual(validate_structure(config, template.parent)["overall_result"], "pass")
        config["images"][0]["resolution"] = "3840x2160"
        report = validate_structure(config, template.parent)
        self.assertEqual(report["overall_result"], "fail")
        self.assertTrue(any("conflicts" in check["issue"] for check in report["checks"]))

    def test_screenshot_lint_allows_java_annotation_package_name(self):
        policy = {"screenshot_forbidden_terms": ["annotation"]}

        errors = generate_images.lint_prompt(
            policy,
            "controller",
            "Use the actual import org.springframework.web.bind.annotation.* in the Java source.",
            "screenshot_strict",
        )

        self.assertEqual(errors, [])

    def test_single_request_sends_username_and_timezone_aware_current_time(self):
        response = Mock(json=Mock(return_value={"data": [{"b64_json": base64.b64encode(b"image-bytes").decode()}]}))
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(generate_images.requests, "post", return_value=response) as post:
            generated = generate_images.generate_image_single(
                prompt="A non-sensitive concept illustration.", output_dir=temp, filename="result",
                base_url="https://images.example.test", api_key="test-key", model="custom-image-model",
                username="demo-operator", current_time="2026-12-03T02:29:00+08:00",
            )

        self.assertTrue(generated.endswith("result.png"))
        request = post.call_args.kwargs["json"]
        self.assertEqual(request["model"], "custom-image-model")
        self.assertEqual(request["size"], "1024x1024")
        self.assertIn("username: demo-operator", request["prompt"])
        self.assertIn("current_time: 2026-12-03T02:29:00+08:00", request["prompt"])
        self.assertNotIn("username", request)
        self.assertNotIn("current_time", request)

    def test_batch_resolves_account_per_image_and_shares_one_current_time(self):
        with tempfile.TemporaryDirectory() as temp:
            config_path = Path(temp) / "prompt_config.json"
            config_path.write_text(json.dumps({
                "total_count": 2, "output_dir": str(Path(temp) / "output"),
                "scene_anchor": {"username": "batch-user"},
                "images": [
                    {"name": "img_001", "prompt": "First"},
                    {"name": "img_002", "prompt": "Second", "username": "other-user"},
                ],
            }), encoding="utf-8")
            response = Mock(json=Mock(return_value={"data": [{"b64_json": "eA=="}]}))
            before = datetime.now(timezone.utc).replace(microsecond=0)
            with patch.object(generate_images, "parse_upstream", return_value=("https://example.test", "key")), \
                 patch.object(generate_images.requests, "post", return_value=response) as post:
                generate_images.generate_from_config(str(config_path))
            contexts = [dict(line.split(": ", 1) for line in c.kwargs["json"]["prompt"].splitlines()
                             if line.startswith(("username: ", "current_time: ")))
                        for c in post.call_args_list]
            report = json.loads((config_path.parent / "image_generation_report.json").read_text(encoding="utf-8"))
        sent = {(ctx["username"], ctx["current_time"]) for ctx in contexts}
        self.assertEqual(sent, {(item["username"], item["current_time"]) for item in report["results"]})
        self.assertEqual(sorted(ctx["username"] for ctx in contexts), ["batch-user", "other-user"])
        self.assertEqual(len({ctx["current_time"] for ctx in contexts}), 1)
        stamp = datetime.fromisoformat(contexts[0]["current_time"])
        self.assertIsNotNone(stamp.utcoffset())
        self.assertLessEqual(before, stamp)
        self.assertLessEqual(stamp, datetime.now(timezone.utc) + timedelta(seconds=1))

    def test_terminal_configuration_rejects_missing_account_and_uses_default_base(self):
        template = SCRIPTS.parent / "examples" / "prompt_config.TEMPLATE.json"
        config = json.loads(template.read_text(encoding="utf-8"))
        config["total_count"] = 1
        config["scene_anchor"]["username"] = None
        config["images"][0].update(terminal_os="linux", username=None)
        report = validate_structure(config, template.parent)
        self.assertEqual(report["overall_result"], "fail")
        self.assertTrue(any(c["affected_field"] == "images[0].username" for c in report["checks"]))
        args = (template, config, config["images"][0], 1, 1, template.parent, "4K", 1, 0,
                "https://images.example.test", "test-key", 5, False)
        with self.assertRaisesRegex(SystemExit, "username"):
            generate_images.prepare_image_task(*args)
        config["images"][0]["username"] = "lab-user"
        self.assertEqual(validate_structure(config, template.parent)["overall_result"], "pass")
        task, _, is_edit = generate_images.prepare_image_task(*args)
        self.assertTrue(is_edit)
        self.assertEqual(Path(task["ref_image"]), SCRIPTS.parent / "assets" / "terminal" / "linux-terminal-base.png")
        self.assertEqual(task["username"], "lab-user")
        self.assertEqual(task["resolution"], "auto")
        config["images"][0]["reference_image"] = "missing.png"
        self.assertEqual(validate_structure(config, template.parent)["overall_result"], "fail")
        with self.assertRaisesRegex(SystemExit, "reference_image"):
            generate_images.prepare_image_task(*args)

    def test_windows_edit_uses_generation_clock_and_does_not_crop_system_chrome(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            task, _, is_edit = generate_images.prepare_image_task(
                root / "prompt_config.json", {}, {"terminal_os": "windows", "username": "tester",
                "mode": "screenshot_strict", "prompt": "按原始记录排入正文"},
                1, 1, root, "4K", 1, 0, "https://images.example.test", "test-key", 5, False,
            )
            self.assertTrue(is_edit)
            task["current_time"] = "2026-12-03T04:05:00+08:00"
            response = Mock(json=Mock(return_value={"data": [{"b64_json": "eA=="}]}))
            with patch.object(generate_images.requests, "post", return_value=response) as post:
                self.assertTrue(generate_images.generate_image_task(task)["success"])
        body = post.call_args.kwargs["data"]
        self.assertIn("username: tester", body["prompt"])
        self.assertIn("current_time: 2026-12-03T04:05:00+08:00", body["prompt"])
        self.assertIn("04:05", body["prompt"])
        self.assertIn("2026/12/3", body["prompt"])
        self.assertIn("右对齐", body["prompt"])
        self.assertNotIn("or system chrome", body["prompt"])

    def test_batch_without_valid_config_never_generates_from_examples(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(generate_images, "generate_from_config") as generate:
            for args in ([], ["--config", str(Path(temp) / "missing.json")]):
                with self.subTest(config_provided=bool(args)), \
                     patch.object(sys, "argv", ["generate_images.py", *args]), \
                     self.assertRaises(SystemExit):
                    generate_images.main()
        generate.assert_not_called()

    def test_batch_report_preserves_http_generation_error(self):
        task = {
            "index": 1,
            "total": 1,
            "name": "img_001",
            "prompt": "A non-sensitive prompt.",
            "output_dir": str(Path.cwd()),
            "resolution": "1024x1024",
            "max_retries": 1,
            "retry_delay": 0,
            "base_url": "https://images.example.test",
            "api_key": "test-key",
            "timeout": 5,
        }

        with patch.object(
            generate_images,
            "generate_image_single",
            side_effect=generate_images.ImageGenerationError(
                "HTTP 503 Service Unavailable at https://images.example.test/v1/images/generations"
            ),
        ):
            result = generate_images.generate_image_task(task)

        self.assertFalse(result["success"])
        self.assertIn("HTTP 503 Service Unavailable", result["error"])


class TerminalReferenceEditTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.reference = SCRIPTS.parent / "assets" / "terminal" / "linux-terminal-base.png"

    def test_full_reference_uploaded_and_model_response_saved_byte_for_byte(self):
        with Image.open(self.reference) as image:
            edited = image.convert("RGB")
        edited.paste("white", (95, 205, 190, 213))  # 跨越历史裁切框的左边界。
        edited.putpixel((0, 0), (200, 200, 200))
        buffer = BytesIO()
        edited.save(buffer, format="PNG")
        raw = buffer.getvalue()
        output = self.root / "figure.png"

        def post(url, *, files, data, **kwargs):
            self.assertTrue(url.endswith("/v1/images/edits"))
            self.assertEqual(files["image"][1].read(), self.reference.read_bytes())
            self.assertIn("VMware Workstation", data["prompt"])
            self.assertIn("不要裁剪", data["prompt"])
            self.assertEqual(data["size"], "auto")
            return Mock(json=Mock(return_value={"data": [{"b64_json": base64.b64encode(raw).decode("ascii")}]}))

        with patch.object(generate_images.requests, "post", side_effect=post):
            result = generate_images.generate_image_single(
                "只填写终端正文", output_dir=str(self.root), filename=output.stem,
                ref_image=str(self.reference), base_url="https://images.example.test",
                api_key="test-key", username="lab-user",
            )
        self.assertEqual(result, str(output))
        self.assertEqual(output.read_bytes(), raw)

    def test_custom_linux_reference_uses_native_auto_not_batch_or_single_config_size(self):
        reference = self.root / "custom.png"
        Image.new("RGB", (901, 507)).save(reference)
        template = SCRIPTS.parent / "examples" / "prompt_config.TEMPLATE.json"
        config = json.loads(template.read_text(encoding="utf-8"))
        config.update(edit_resolution="4K", aspect_ratio="1:1")
        image = config["images"][0]
        image.update(terminal_os="linux", reference_image=reference.name, username="lab-user",
                     resolution="auto", aspect_ratio="9:16")
        report = validate_structure(config, self.root)
        self.assertEqual(report["overall_result"], "pass")
        image["resolution"] = "2560x1440"
        report = validate_structure(config, self.root)
        self.assertEqual(report["overall_result"], "fail")
        self.assertTrue(any(c["affected_field"] == "images[0].resolution" and c["result"] == "fail"
                            for c in report["checks"]))
        image["resolution"] = "auto"
        task, _, is_edit = generate_images.prepare_image_task(
            self.root / "prompt_config.json", config, image, 1, 1, self.root, "4K", 1, 0,
            "https://images.example.test", "test-key", 5, False,
        )
        self.assertTrue(is_edit)
        self.assertEqual((task["resolution"], task["aspect_ratio"]), ("auto", "auto"))
        response = Mock(json=Mock(return_value={"data": [{"url": "https://images.example.test/result.png"}]}))
        buffer = BytesIO()
        Image.new("RGB", (320, 240), "navy").save(buffer, format="PNG")
        raw = buffer.getvalue()
        with patch.object(generate_images.requests, "post", return_value=response) as post, \
             patch.object(generate_images.requests, "get", return_value=Mock(content=raw)) as get:
            result = generate_images.generate_image_task(task)
        self.assertTrue(result["success"], result["error"])
        self.assertEqual(post.call_args.kwargs["data"]["size"], "auto")
        self.assertIn("不要裁剪", post.call_args.kwargs["data"]["prompt"])
        get.assert_called_once_with("https://images.example.test/result.png", timeout=30)
        self.assertEqual(Path(result["file"]).read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
