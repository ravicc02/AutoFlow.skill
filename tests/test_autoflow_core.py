import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from autoflow_core import (  # noqa: E402
    AutoFlowError,
    _image_env_status,
    approve_gate,
    detect_impeccable_backend,
    detect_image_backend,
    detect_office_backend,
    detect_video_backend,
    gate_review_packet,
    hash_path,
    integration_catalog,
    initialize_run,
    load_json,
    load_run,
    refresh_ready,
    register_step_artifacts,
    recommend_recipe,
    record_iteration,
    revise_step,
    save_json,
    save_run,
    set_gate_state,
    sync_planning_state,
    transition_step,
    validate_run,
    validate_capabilities,
    validate_environment_report,
    validate_office_acceptance,
    validate_package_acceptance,
    validate_requirement_map,
    validate_unpacked_final_locations,
    validate_video_acceptance,
    validate_workflow_definition,
    route_for_workflow,
    route_for_direct,
    workflow_capabilities,
)


COMPLETE_PLAN = """# Work Plan

## 目标
完成用户要求的真实产物，并用可复现验证证明结果满足要求。这里补充足够的目标说明，避免模板被误认为已经完成。

## 需求与证据
把每项需求映射到 workflow 声明的真实产物，并在 requirement_map.json 中记录验收条件、证据和状态。

## 工作流
先执行任务模块，再生成或捕获证据，然后装配目标文档或交付包。所有依赖、STOP 和验证都记录在 AutoFlow 状态文件中。

## 产物
产出 workflow 声明的全部文件、目录或压缩包；每个产物都有绝对路径、生产步骤、消费者和 SHA-256。

## 信息替换
本测试没有模板身份信息替换项，明确记录为无，不猜测或制造用户信息。

## 范围与约束
不制造虚假证据，不跳过用户批准，不把未声明的缓存或敏感文件装入交付包，所有测试只在临时目录运行。

## 验收策略
逐步检查声明产物、哈希、模块验证报告、需求证据映射和最终 delivery_review.json，再请求用户签收。
"""


class AutoFlowTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.request = self.root / "request.md"
        self.request.write_text("Build the requested deliverables.", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def init(self, recipe, *, steps=None, figures=()):
        workflow_path = initialize_run(self.request, self.root / "run", recipe)
        workflow, state, manifest, paths = load_run(workflow_path)
        if steps is not None:
            workflow["steps"] = steps
            sync_planning_state(workflow, state)
        self.make_routing_capabilities_available(workflow)
        save_json(workflow_path, workflow)
        paths["work_plan"].write_text(COMPLETE_PLAN, encoding="utf-8")
        evidence = [
            artifact_id
            for step in workflow["steps"]
            if not step.get("optional", False)
            for artifact_id in step.get("outputs", [])
        ]
        save_json(
            paths["requirement_map"],
            {
                "$schema": "autoflow/requirement-map/1.0",
                "workflow_id": workflow["workflow_id"],
                "status": "planning",
                "target_tier": "tests-complete",
                "source_files": [str(self.request)],
                "requirements": [
                    {
                        "id": "R1",
                        "description": "Complete the declared workflow outputs",
                        "required": True,
                        "acceptance": ["Declared outputs exist and validate"],
                        "evidence_artifacts": evidence,
                        "validation": {"status": "pending", "evidence": ""},
                    }
                ],
                "planned_figures": list(figures),
            },
        )
        with patch("autoflow_core.workflow_capabilities", return_value=workflow["capabilities"]):
            approve_gate(workflow, state, manifest, paths, "plan", "User approved the complete work plan", user_ref="test-user-msg-1")
        save_run(state, manifest, paths)
        return workflow_path, workflow, state, manifest, paths

    def test_plan_review_shows_image_actions_and_input_evidence(self):
        _, workflow, state, manifest, paths = self.init("lab-report")
        state["gates"]["plan"].update(active=True, status="pending")
        with patch("autoflow_core.workflow_capabilities", return_value=workflow["capabilities"]):
            review = gate_review_packet(workflow, state, manifest, paths, "plan")
        image = next(step for step in review["summary"]["steps"] if step["id"] == "image")
        self.assertEqual(image["operation"], "image.ai")
        self.assertIn("ai", image["actions"])
        self.assertEqual(image["needs"], ["execute"])
        self.assertIn("task.run_artifacts", image["inputs"])

    def make_routing_capabilities_available(self, workflow):
        image = workflow.get("capabilities", {}).get("image", {})
        for action in image.get("actions", {}).values():
            action["status"] = "available"
        office = workflow.get("capabilities", {}).get("office", {})
        if office:
            office["status"] = office["officecli_status"] = "available"
            office["word_backend"]["status"] = "available"

    def make_artifact(self, name, content="artifact"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_init_uses_hidden_control_dir_and_submit_dir(self):
        output = self.root / "autoflow"
        workflow_path = initialize_run(self.request, output, "document")
        expected_workflow = output / ".autoflow" / "config" / "workflow.json"
        self.assertEqual(workflow_path, expected_workflow)
        self.assertFalse((output / "workflow.json").exists())
        workflow, _, _, paths = load_run(workflow_path)
        self.assertEqual(paths["root"], output.resolve())
        self.assertEqual(paths["submit"], (output / "submit").resolve())
        self.assertEqual(paths["plans"], (output / ".autoflow" / "intermediate" / "plans").resolve())
        self.assertEqual(workflow["run_layout"], "autoflow/run-layout/1.0")
        self.assertEqual(Path(workflow["request_file"]), output / ".autoflow" / "config" / "request.md")
        self.assertTrue(Path(workflow["request_file"]).is_file())
        for directory in ("scripts", "intermediate", "config", "plans", "artifacts", "submit"):
            self.assertTrue(paths[directory].is_dir(), directory)

    def test_init_defaults_output_dir_to_request_file_directory(self):
        # Session workspace is the parent of the task project; the request file
        # lives inside the task project, so the run must be created there and
        # not at the workspace root.
        task_project = self.root / "task"
        task_project.mkdir()
        request = task_project / "request.md"
        request.write_text("Build the requested deliverables.", encoding="utf-8")
        workflow_path = initialize_run(request, None, "document")
        self.assertEqual(workflow_path, task_project / ".autoflow" / "config" / "workflow.json")
        self.assertTrue(workflow_path.is_file())
        workflow, _, _, paths = load_run(workflow_path)
        self.assertEqual(paths["root"], task_project.resolve())
        self.assertEqual(workflow["output_dir"], str(task_project.resolve()))

    def complete_step(self, workflow, state, manifest, paths, step_id, artifacts):
        refresh_ready(workflow, state)
        transition_step(workflow, state, manifest, paths, step_id, "running", "started", {})
        record_iteration(workflow, state, step_id, "passed")
        transition_step(workflow, state, manifest, paths, step_id, "completed", "verified", artifacts)

    def make_office_artifacts(self, base=None, format_name="word", *, include_improve_report=True):
        import zipfile

        base = Path(base) if base else self.root
        base.mkdir(parents=True, exist_ok=True)
        suffix = {"word": ".docx", "ppt": ".pptx", "excel": ".xlsx"}[format_name]
        document = base / f"result{suffix}"
        review = None
        artifacts = {"office.document": document}
        if format_name == "word":
            paragraphs = [
                ("opening", "本报告说明本次交付的范围。", False),
                ("result", "本次共完成 12 项检查，结果见图表。", False),
                ("data", "结构统计：12 项检查，3 张表，2 张图。", False),
                ("number", "统计数字为 12。", False),
                ("number", "表格数量为 3。", False),
                ("number", "图像数量为 2。", False),
                ("figure", "图 1 内容为系统模块关系。", False),
                ("drawing", "", True), ("caption", "图 1 系统模块结构", False),
                ("figure", "图 2 内容为测试结果分布。", False),
                ("drawing", "", True), ("caption", "图 2 测试结果分布", False),
                ("revision", "正文已根据记录统一术语。", False),
            ]
            body = "".join(
                f"<w:p><w:r><w:t>{text}</w:t></w:r>{'<w:r><w:drawing/></w:r>' if drawing else ''}</w:p>"
                for _, text, drawing in paragraphs
            )
            content_types = ('<?xml version="1.0" encoding="UTF-8"?><Types '
                             'xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                             '<Default Extension="xml" ContentType="application/xml"/>'
                             '<Override PartName="/word/document.xml" '
                             'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                             '</Types>')
            document_xml = ('<?xml version="1.0" encoding="UTF-8"?><w:document '
                            'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                            f'<w:body>{body}<w:sectPr/></w:body></w:document>')
            with zipfile.ZipFile(document, "w") as archive:
                archive.writestr("[Content_Types].xml", content_types)
                archive.writestr("word/document.xml", document_xml)
            source = base / "source.docx"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("[Content_Types].xml", content_types)
                archive.writestr("word/document.xml", document_xml.replace("本报告说明本次交付的范围。", "原始报告草稿"))
            improve_report = base / "improve-report.json"
            number_crosscheck = [
                {"name": "检查项", "value": "12", "locations": ["结果段：12 项", "统计段：12 项"], "evidence_source": "run.log 第 12 项"},
                {"name": "表格数量", "value": "3", "locations": ["统计段：3 张表"], "evidence_source": "report-tables.json 的表清单"},
                {"name": "图像数量", "value": "2", "locations": ["统计段：2 张图"], "evidence_source": "成稿中的图 1、图 2"},
            ]
            figure_audit = [
                {"figure": "图 1", "location": "图 1", "actual_content": "系统模块关系", "caption": "图 1 系统模块结构", "assessment": "画面与题注一致", "status": "passed"},
                {"figure": "图 2", "location": "图 2", "actual_content": "测试结果分布", "caption": "图 2 测试结果分布", "assessment": "画面与题注一致", "status": "passed"},
            ]
            revisions = [{"location": "正文", "before": "原措辞", "after": "正文已根据记录统一术语。", "reason": "统一已记录术语"}]
            terms = [{"term": "检查项", "variants": ["测试项"], "locations": ["结果段"]}]
            improve_payload = {
                "source_document_sha256": hash_path(source),
                "polished_document_sha256": hash_path(document),
                "revisions": revisions,
                "term_table": terms,
                "number_crosscheck": number_crosscheck,
                "figure_audit": figure_audit,
                "unresolved_items": [],
            }
            save_json(improve_report, improve_payload)
            review = {
                "status": "passed", "document_sha256": hash_path(document),
                "source_document": str(source.resolve()), "improve_report": str(improve_report.resolve()),
                "improve_report_sha256": hash_path(improve_report),
                "examples": [
                    {"location": "开头", "section": "opening", "excerpt": "本报告说明本次交付的范围。", "reason": "准确界定报告内容"},
                    {"location": "结果", "section": "result", "excerpt": "本次共完成 12 项检查，结果见图表。", "reason": "数字与记录相符"},
                    {"location": "本轮改动处", "section": "revision", "excerpt": "正文已根据记录统一术语。", "reason": "反映本轮术语调整"},
                ],
                "number_crosscheck": number_crosscheck,
                "figure_audit": figure_audit,
            }
            if include_improve_report:
                artifacts["improve.report"] = improve_report
        else:
            document.write_text("minimal test document", encoding="utf-8")
        report = base / "office-validation.json"
        validation = {
            "$schema": "autoflow/office-validation/1.0",
            "format": format_name,
            "document": {
                "path": str(document.resolve()),
                "sha256": hash_path(document),
                "size": document.stat().st_size,
            },
            "checks": ([{"name": "test_validation", "status": "passed", "evidence": "fixture"}]
                       + ([{"name": "word_improvement_review", "status": "passed", "evidence": "fixture"}]
                          if format_name == "word" else [])),
            "overall_pass": True,
        }
        if review is not None:
            validation["word_improvement_review"] = review
        save_json(report, validation)
        artifacts["office.validation"] = report
        return artifacts

    def test_managed_word_requires_improvement_review_before_completion(self):
        _, workflow, state, manifest, paths = self.init("document")
        artifacts = self.make_office_artifacts(paths["submit"])
        report = load_json(artifacts["office.validation"])
        report["checks"] = [{"name": "first_person_review", "status": "info", "evidence": "命中‘我们’"}]
        save_json(artifacts["office.validation"], report)
        transition_step(workflow, state, manifest, paths, "word", "running", "", {})
        with self.assertRaisesRegex(AutoFlowError, "word_improvement_review"):
            transition_step(workflow, state, manifest, paths, "word", "completed", "", artifacts)
        self.assertFalse(manifest["artifacts"])
        report["checks"].append({"name": "word_improvement_review", "status": "passed", "evidence": "对照当前成稿复核"})
        report["word_improvement_review"] = {
            "status": "passed", "improve_report": "relative.json", "improve_report_sha256": "placeholder"
        }
        save_json(artifacts["office.validation"], report)
        with self.assertRaisesRegex(AutoFlowError, "improve_report"):
            transition_step(workflow, state, manifest, paths, "word", "completed", "", artifacts)
        self.assertFalse(manifest["artifacts"])
        self.assertEqual(state["steps"]["word"]["status"], "running")
        artifacts = self.make_office_artifacts(paths["submit"])
        report = load_json(artifacts["office.validation"])
        record_iteration(workflow, state, "word", "passed")
        transition_step(workflow, state, manifest, paths, "word", "completed", "", artifacts)
        self.assertEqual(state["steps"]["word"]["status"], "completed")
        legacy_artifacts = self.make_office_artifacts(paths["submit"])
        legacy_report = load_json(legacy_artifacts["office.validation"])
        legacy_report["checks"] = [{"name": "first_person_review", "status": "info", "evidence": "advisory"}]
        legacy_report.pop("word_improvement_review", None)
        save_json(legacy_artifacts["office.validation"], legacy_report)
        legacy_step = {**workflow["steps"][0], "outputs": ["office.document", "office.validation"]}

        # 旧版已登记、尚未签收的 Word 同样必须补齐润色复核。
        register_step_artifacts(workflow, manifest, legacy_step, {
            "office.document": legacy_artifacts["office.document"],
            "office.validation": legacy_artifacts["office.validation"],
        })
        self.prepare_delivery_review(workflow, manifest, paths)
        packet = gate_review_packet(workflow, state, manifest, paths, "delivery")
        self.assertFalse(packet["ready_for_decision"])
        self.assertTrue(any("word_improvement_review" in error for error in packet["validation_errors"]))

    def test_requires_word_improvement_excludes_improve_action_without_recursion(self):
        from autoflow_core import requires_word_improvement

        self.assertFalse(requires_word_improvement({"module": "office", "format": "word", "action": "improve"}))
        self.assertTrue(requires_word_improvement({"module": "office", "format": "word", "action": "create"}))
        self.assertFalse(requires_word_improvement({"module": "office", "format": "ppt", "action": "create"}))

    def test_only_word_edit_can_explicitly_exempt_mechanical_changes_from_polish(self):
        _, workflow, state, manifest, paths = self.init("document")
        step = workflow["steps"][0]
        step["word_improvement_exempt"] = "只改页边距"
        with self.assertRaisesRegex(AutoFlowError, "word_improvement_exempt"):
            validate_workflow_definition(workflow)
        step["action"] = "edit"
        validate_workflow_definition(workflow)
        self.assertFalse(__import__("autoflow_core").requires_word_improvement(step))
        artifacts = self.make_office_artifacts(paths["submit"])
        report = load_json(artifacts["office.validation"])
        report["checks"] = report["checks"][:1]
        report.pop("word_improvement_review", None)
        save_json(artifacts["office.validation"], report)
        self.complete_step(workflow, state, manifest, paths, "word", artifacts)
        self.assertEqual(state["steps"]["word"]["status"], "completed")

    def test_capture_completion_rejects_missing_wrong_or_stale_official_receipts(self):
        from PIL import Image

        steps = [{"id": "pages", "module": "image", "action": "capture", "needs": [], "inputs": ["request"],
                  "outputs": ["image.assets"], "validator": "artifacts_exist"}]
        figures = [{"id": "P01", "route": "capture", "source": "保存后显示已更新", "expect_visible": ["#saved"],
                    "requirement_ids": ["R1"]},
                   {"id": "P02", "route": "capture", "source": "刷新后仍显示已更新", "expect_visible": ["#persisted"],
                    "requirement_ids": ["R1"]}]
        _, workflow, state, manifest, paths = self.init("custom", steps=steps, figures=figures)
        batch = paths["submit"] / "pages"
        batch.mkdir()
        output = {"image.assets": batch}
        receipts = {}
        for figure in figures:
            name = figure["id"]
            png = batch / f"{name}.png"
            Image.new("RGB", (8, 8)).save(png)
            receipts[name] = {
                "$schema": "autoflow/browser-capture/1.0", "backend": "capture_frontend_screenshots.py",
                "workflow_id": workflow["workflow_id"],
                "step_id": "pages", "revision": 0, "figure_id": name, "file": png.name,
                "sha256": hash_path(png), "url": "http://127.0.0.1:3000/", "scope": "viewport",
                "capture_time": "2026-12-04T22:30:00+08:00", "expect_visible": figure["expect_visible"], "pixels": [8, 8],
            }
        transition_step(workflow, state, manifest, paths, "pages", "running", "", {})
        save_json(batch / "capture_review.json", {"status": "passed", "backend": "AutoFlow"})
        with self.assertRaisesRegex(AutoFlowError, "P01.*receipt|P01.capture.json"):
            transition_step(workflow, state, manifest, paths, "pages", "completed", "", output)
        save_json(batch / "P01.capture.json", receipts["P01"])
        with self.assertRaisesRegex(AutoFlowError, "P02.*receipt|P02.capture.json"):
            transition_step(workflow, state, manifest, paths, "pages", "completed", "", output)
        for bad in ({"sha256": "tampered"}, {"workflow_id": "other-run"}, {"expect_visible": ["#other-scenario"]},
                    {"file": "P01.png"}, {"backend": "host-browser"}, {"pixels": [1, 1]}):
            with self.subTest(bad=bad), self.assertRaises(AutoFlowError):
                save_json(batch / "P02.capture.json", dict(receipts["P02"], **bad))
                transition_step(workflow, state, manifest, paths, "pages", "completed", "", output)
        self.assertFalse(manifest["artifacts"])
        save_json(batch / "P02.capture.json", receipts["P02"])
        record_iteration(workflow, state, "pages", "passed")
        transition_step(workflow, state, manifest, paths, "pages", "completed", "", output)
        self.assertEqual(state["steps"]["pages"]["status"], "completed")
        # 模拟旧版已登记但未留回执的截图；就算整个目录哈希匹配，也不能作为新签收的凭据。
        (batch / "P02.capture.json").unlink()
        register_step_artifacts(workflow, manifest, steps[0], output)
        self.prepare_delivery_review(workflow, manifest, paths)
        packet = gate_review_packet(workflow, state, manifest, paths, "delivery")
        self.assertFalse(packet["ready_for_decision"])
        self.assertTrue(any("P02" in error for error in packet["validation_errors"]))
        save_json(batch / "P02.capture.json", receipts["P02"])
        revise_step(workflow, state, manifest, paths, "pages", "重新执行同一场景")
        transition_step(workflow, state, manifest, paths, "pages", "running", "", {})
        with self.assertRaisesRegex(AutoFlowError, "revision"):
            transition_step(workflow, state, manifest, paths, "pages", "completed", "", output)

    def test_office_acceptance_allows_info_but_blocks_failed(self):
        # 判断类规则产出 status=info 的提示线索不阻断交付；只有 status=failed 阻断。
        artifacts = self.make_office_artifacts()
        report_path = artifacts["office.validation"]
        report = load_json(report_path)
        report["checks"] = [
            {"name": "test_validation", "status": "passed", "evidence": "fixture"},
            {"name": "delivery_note_review", "status": "info", "evidence": "advisory"},
            {"name": "outline_review", "status": "info", "evidence": "advisory"},
        ]
        save_json(report_path, report)
        validate_office_acceptance(artifacts)  # 不应抛异常

        report["checks"] = [{"name": "no_review_comments", "status": "failed", "evidence": "comment remains"}]
        save_json(report_path, report)
        with self.assertRaisesRegex(AutoFlowError, "failed checks"):
            validate_office_acceptance(artifacts)

    def prepare_delivery_review(self, workflow, manifest, paths):
        requirement_map = load_json(paths["requirement_map"])
        requirement_map["status"] = "verified"
        for item in requirement_map["requirements"]:
            item["validation"] = {"status": "passed", "evidence": "Automated test evidence passed"}
        save_json(paths["requirement_map"], requirement_map)
        save_json(
            paths["delivery_review"],
            {
                "$schema": "autoflow/delivery-review/1.0",
                "workflow_id": workflow["workflow_id"],
                "review_completed": True,
                "requirement_results": [
                    {
                        "id": item["id"],
                        "present": True,
                        "correct": True,
                        "evidence_artifacts": item["evidence_artifacts"],
                        "notes": "verified",
                    }
                    for item in requirement_map["requirements"]
                    if item["required"]
                ],
                "artifact_results": [
                    {"id": item["id"], "producer": item["producer"], "present": True, "correct": True, "notes": "verified"}
                    for item in manifest["artifacts"]
                ],
                "issues_found": [],
                "overall_pass": True,
                "reviewer_notes": "test review",
                "independent_review": {
                    "reviewer_id": "reviewer-agent", "executor_id": "executor-agent",
                    "record_id": "review-1",
                    "items": [{"requirement_id": item["id"], "status": "passed",
                               "location": "submit artifact"} for item in requirement_map["requirements"]
                              if item["required"]],
                },
            },
        )

    def test_word_only_recipe_can_finish_and_requires_delivery_stop(self):
        _, workflow, state, manifest, paths = self.init("document")
        self.assertEqual(refresh_ready(workflow, state), ["word"])
        self.complete_step(workflow, state, manifest, paths, "word", self.make_office_artifacts(paths["submit"]))
        self.assertTrue(state["gates"]["delivery"]["active"])
        self.assertEqual(state["gates"]["delivery"]["status"], "pending")
        with self.assertRaisesRegex(AutoFlowError, "not marked passed|delivery_review"):
            approve_gate(workflow, state, manifest, paths, "delivery", "User accepted the Word delivery", user_ref="test-user-msg-1")
        self.prepare_delivery_review(workflow, manifest, paths)
        review = gate_review_packet(workflow, state, manifest, paths, "delivery")
        self.assertEqual(review["gate"], "delivery")
        self.assertEqual(len(review["artifacts"]), 3)
        self.assertTrue(review["ready_for_decision"])
        self.assertEqual(review["validation_errors"], [])
        self.assertTrue(Path(review["review_file"]).is_absolute())
        self.assertIn("known limitations or an explicit statement that none remain", review["required_display"])
        approve_gate(workflow, state, manifest, paths, "delivery", "User accepted the Office delivery", user_ref="test-user-msg-1")
        self.assertEqual(state["status"], "completed")

    def test_delivery_review_detects_misplaced_or_incomplete_inventory_before_signoff(self):
        _, workflow, state, manifest, paths = self.init("document")
        self.complete_step(workflow, state, manifest, paths, "word", self.make_office_artifacts(paths["submit"]))
        placeholder = load_json(paths["delivery_review"])
        self.prepare_delivery_review(workflow, manifest, paths)
        good = load_json(paths["delivery_review"])
        misplaced = paths["submit"] / "delivery_review.json"
        save_json(misplaced, good)
        save_json(paths["delivery_review"], placeholder)
        packet = gate_review_packet(workflow, state, manifest, paths, "delivery")
        self.assertFalse(packet["ready_for_decision"])
        self.assertEqual(Path(packet["review_file"]), paths["config"] / "delivery_review.json")
        self.assertTrue(any(str(paths["delivery_review"]) in error for error in packet["validation_errors"]))
        misplaced.unlink()
        for broken in (dict(good, requirement_results=[]), dict(good, artifact_results=[]),
                       dict(good, requirement_results=good["requirement_results"] * 2),
                       dict(good, artifact_results=good["artifact_results"] * 2)):
            save_json(paths["delivery_review"], broken)
            packet = gate_review_packet(workflow, state, manifest, paths, "delivery")
            self.assertFalse(packet["ready_for_decision"])
            self.assertTrue(packet["validation_errors"])
            with self.assertRaises(AutoFlowError):
                approve_gate(workflow, state, manifest, paths, "delivery", "签收", user_ref="test-user-msg-1")
        save_json(paths["delivery_review"], good)
        self.assertTrue(gate_review_packet(workflow, state, manifest, paths, "delivery")["ready_for_decision"])

    def test_delivery_review_disambiguates_shared_word_and_ppt_artifact_ids(self):
        steps = [
            {"id": fmt, "module": "office", "action": "create", "format": fmt, "needs": [], "inputs": ["request"],
             "outputs": ["office.document", "office.validation", *(["improve.report"] if fmt == "word" else [])],
             "validator": "office_acceptance"}
            for fmt in ("word", "ppt")
        ]
        _, workflow, state, manifest, paths = self.init("custom", steps=steps)
        for fmt in ("word", "ppt"):
            self.complete_step(workflow, state, manifest, paths, fmt, self.make_office_artifacts(paths["submit"] / fmt, fmt))
        self.prepare_delivery_review(workflow, manifest, paths)
        review_file = paths["delivery_review"]
        review = load_json(review_file)
        ambiguous = [dict(item) for item in review["artifact_results"]]
        shared_validation = next(item for item in ambiguous if item["id"] == "office.validation")
        del shared_validation["producer"]
        save_json(review_file, dict(review, artifact_results=ambiguous))
        packet = gate_review_packet(workflow, state, manifest, paths, "delivery")
        self.assertFalse(packet["ready_for_decision"])
        self.assertTrue(any("producer" in error for error in packet["validation_errors"]))
        save_json(review_file, review)
        packet = gate_review_packet(workflow, state, manifest, paths, "delivery")
        self.assertTrue(packet["ready_for_decision"], packet["validation_errors"])
        approve_gate(workflow, state, manifest, paths, "delivery", "确认 Word 和 PPT", user_ref="test-user-msg-1")
        self.assertEqual(state["status"], "completed")

    def test_word_delivery_does_not_require_out_of_scope_course_evidence(self):
        _, workflow, state, manifest, paths = self.init("document")
        self.complete_step(workflow, state, manifest, paths, "word", self.make_office_artifacts(paths["submit"]))
        self.prepare_delivery_review(workflow, manifest, paths)
        requirement_map = load_json(paths["requirement_map"])
        requirement_map["target_tier"] = "Word 报告制作，不含课程实测验收"
        requirement_map["requirements"].append({
            "id": "COURSE-RUN",
            "source": "课程指导书",
            "description": "证明 systemd 服务真实运行",
            "acceptance": "提交与个人身份匹配的原始运行截图",
            "required": False,
            "evidence_artifacts": [],
            "validation": {"status": "pending", "evidence": ""},
            "notes": "未委托实操或取证，未提供原始证据。",
        })
        save_json(paths["requirement_map"], requirement_map)
        review = gate_review_packet(workflow, state, manifest, paths, "delivery")
        self.assertTrue(review["ready_for_decision"], review["validation_errors"])
        approve_gate(workflow, state, manifest, paths, "delivery", "确认 Word 交付范围", user_ref="test-user-msg-1")
        self.assertEqual(state["status"], "completed")
        self.assertEqual(load_json(paths["requirement_map"])["requirements"][-1]["validation"]["status"], "pending")

    def test_plan_stop_requires_requirement_evidence_map(self):
        workflow_path = initialize_run(self.request, self.root / "unmapped", "custom")
        workflow, state, manifest, paths = load_run(workflow_path)
        paths["work_plan"].write_text(COMPLETE_PLAN, encoding="utf-8")
        with self.assertRaisesRegex(AutoFlowError, "at least one requirement"):
            approve_gate(workflow, state, manifest, paths, "plan", "User approved the plan", user_ref="test-user-msg-1")

    def test_office_acceptance_rejects_stale_validation_report(self):
        _, workflow, state, manifest, paths = self.init("document")
        artifacts = self.make_office_artifacts()
        artifacts["office.document"].write_text("changed after validation", encoding="utf-8")
        refresh_ready(workflow, state)
        transition_step(workflow, state, manifest, paths, "word", "running", "started", {})
        with self.assertRaisesRegex(AutoFlowError, "SHA-256"):
            transition_step(workflow, state, manifest, paths, "word", "completed", "done", artifacts)

    def test_failed_step_sets_workflow_failed(self):
        _, workflow, state, manifest, paths = self.init("custom")
        transition_step(workflow, state, manifest, paths, "task", "running", "started", {})
        transition_step(workflow, state, manifest, paths, "task", "failed", "real execution failed", {})
        self.assertEqual(state["steps"]["task"]["status"], "failed")
        self.assertEqual(state["status"], "failed")

    def test_revision_attempt_budget_requires_diagnosis_before_more_retries(self):
        workflow_path, workflow, state, manifest, paths = self.init("custom")
        workflow["steps"][0]["max_attempts"] = 2
        for attempt in range(2):
            transition_step(workflow, state, manifest, paths, "task", "running", f"attempt {attempt + 1}", {})
            transition_step(workflow, state, manifest, paths, "task", "failed", "repeat failure", {})
        with self.assertRaisesRegex(AutoFlowError, "attempt budget"):
            transition_step(workflow, state, manifest, paths, "task", "running", "unbounded retry", {})

        revise_step(workflow, state, manifest, paths, "task", "Diagnosed repeated failure")
        transition_step(workflow, state, manifest, paths, "task", "running", "new revision", {})
        self.assertEqual(state["steps"]["task"]["revision_attempts"], 1)
        self.assertFalse(state["gates"]["delivery"]["active"])

    def test_video_acceptance_requires_matching_metadata_and_hash(self):
        media = self.make_artifact("demo.mp4", "video-bytes")
        report = self.root / "video-validation.json"
        save_json(
            report,
            {
                "$schema": "autoflow/video-validation/1.0",
                "file": str(media.resolve()),
                "sha256": hash_path(media),
                "metadata": {"duration_seconds": 3.0, "width": 1280, "height": 720, "codec": "h264"},
                "checks": [{"name": "probe", "status": "passed", "evidence": "fixture"}],
                "overall_pass": True,
            },
        )
        validate_video_acceptance({"video.media": media, "video.validation": report})
        media.write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(AutoFlowError, "SHA-256"):
            validate_video_acceptance({"video.media": media, "video.validation": report})

    def test_package_acceptance_requires_manifest_checks_and_requirement_ids(self):
        submit_root = self.root / "submit"
        output_folder = submit_root / "delivery"
        output_folder.mkdir(parents=True)
        (output_folder / "report.docx").write_text("report", encoding="utf-8")
        bundle = submit_root / "submit.zip"
        bundle.write_text("archive", encoding="utf-8")
        # The manifest is run metadata: it lives outside submit/, in the run managed area
        plans_dir = self.root / ".autoflow" / "intermediate" / "plans"
        plans_dir.mkdir(parents=True)
        manifest_path = plans_dir / "submit_manifest.json"
        save_json(
            manifest_path,
            {
                "$schema": "autoflow/package-manifest/1.0",
                "output_zip": str(bundle.resolve()),
                "output_folder": str(output_folder.resolve()),
                "files": [
                    {
                        "source": str(bundle),
                        "archive_path": "report.docx",
                        "size": 7,
                        "sha256": "abc",
                        "requirement_ids": ["R1"],
                    }
                ],
                "checks": [{"name": "listing", "status": "passed", "evidence": "fixture"}],
                "overall_pass": True,
            },
        )
        validate_package_acceptance({"package.bundle": bundle, "package.manifest": manifest_path}, submit_root)
        data = load_json(manifest_path)
        data["files"][0]["requirement_ids"] = []
        save_json(manifest_path, data)
        with self.assertRaisesRegex(AutoFlowError, "requirement_ids"):
            validate_package_acceptance({"package.bundle": bundle, "package.manifest": manifest_path}, submit_root)

    def test_package_acceptance_rejects_final_artifacts_outside_submit(self):
        submit_root = self.root / "submit"
        submit_root.mkdir()
        outside_folder = self.root / "outside-delivery"
        outside_folder.mkdir()
        bundle = self.make_artifact("outside.zip", "archive")
        manifest_path = self.root / "outside-manifest.json"
        save_json(manifest_path, {
            "$schema": "autoflow/package-manifest/1.0",
            "output_zip": str(bundle.resolve()),
            "output_folder": str(outside_folder.resolve()),
            "files": [{"archive_path": "report.docx", "sha256": "abc", "requirement_ids": ["R1"]}],
            "checks": [{"name": "listing", "status": "passed"}],
            "overall_pass": True,
        })
        with self.assertRaisesRegex(AutoFlowError, "autoflow/submit"):
            validate_package_acceptance({"package.bundle": bundle, "package.manifest": manifest_path}, submit_root)

    def test_unpacked_terminal_outputs_must_be_below_submit(self):
        submit_root = self.root / "submit"
        submit_root.mkdir()
        workflow = {"steps": [{"id": "word", "module": "office", "format": "word", "needs": []}]}
        step = workflow["steps"][0]
        outside = self.make_artifact("outside.docx", "doc")
        with self.assertRaisesRegex(AutoFlowError, "autoflow/submit"):
            validate_unpacked_final_locations(workflow, step, {"office.document": outside}, submit_root)
        inside = submit_root / "report.docx"
        inside.write_text("doc", encoding="utf-8")
        validate_unpacked_final_locations(workflow, step, {"office.document": inside}, submit_root)

    def test_visual_stop_blocks_word_until_user_approval(self):
        _, workflow, state, manifest, paths = self.init("lab-report")
        execute, image, word, package = workflow["steps"]
        self.assertEqual((execute["module"], execute["action"]), ("task", "execute"))
        self.assertEqual(image["needs"], ["execute"])
        self.assertTrue(set(execute["outputs"]).issubset(image["inputs"]))
        self.assertIn("task.result", word["inputs"])
        self.assertEqual(package["inputs"], ["office.document"])
        self.assertEqual(refresh_ready(workflow, state), ["execute"])
        transition_step(workflow, state, manifest, paths, "execute", "running", "本地运行", {})
        result = self.make_artifact("task.json", '{"status":"passed"}')
        with self.assertRaises(AutoFlowError):
            transition_step(workflow, state, manifest, paths, "execute", "completed", "缺少产物", {"task.result": result})
        self.assertNotIn("image", refresh_ready(workflow, state))
        log = self.make_artifact("local-run/stdout.log", "本地运行输出")
        transition_step(workflow, state, manifest, paths, "execute", "completed", "本地运行完成", {
            "task.result": result, "task.run_artifacts": log.parent,
        })
        self.assertEqual(refresh_ready(workflow, state), ["image"])
        image_dir = self.root / "images"
        image_dir.mkdir()
        (image_dir / "screen.png").write_bytes(b"png")
        self.complete_step(workflow, state, manifest, paths, "image", {"image.assets": image_dir})
        self.assertEqual(refresh_ready(workflow, state), [])
        self.assertEqual(state["gates"]["visual"]["status"], "pending")
        review = gate_review_packet(workflow, state, manifest, paths, "visual")
        self.assertEqual(review["gate"], "visual")
        self.assertEqual(review["artifacts"][0]["id"], "image.assets")
        self.assertIn("the actual images, rendered slides, or sampled video frames", review["required_display"])
        approve_gate(workflow, state, manifest, paths, "visual", "User approved the displayed screenshots", user_ref="test-user-msg-1")
        self.assertIn("word", refresh_ready(workflow, state))

    def test_vmware_batch_resume_rejects_unfinished_figures(self):
        from PIL import Image

        workflow_path, workflow, state, manifest, paths = self.init("lab-report")
        data = load_json(paths["requirement_map"])
        data["planned_figures"] = [
            {"id": key, "route": "ai", "scene": "vmware", "requirement_ids": ["R1"]}
            for key in ("linux-start", "linux-result")
        ]
        save_json(paths["requirement_map"], data)
        log = self.make_artifact("local/stdout.log", "result = 42")
        self.complete_step(workflow, state, manifest, paths, "execute", {
            "task.result": self.make_artifact("task.json", '{"status":"passed"}'),
            "task.run_artifacts": log.parent,
        })
        transition_step(workflow, state, manifest, paths, "image", "running", "开始制图", {})
        save_run(state, manifest, paths)
        batch = self.root / "ready-images"
        batch.mkdir()
        first = batch / "linux-start.png"
        Image.new("RGB", (160, 90)).save(first)

        # 模拟会话中断后重新加载真实状态，不重复启动图像步骤或上游执行。
        workflow, state, manifest, paths = load_run(workflow_path)
        output = {"image.assets": batch}
        with self.assertRaisesRegex(AutoFlowError, "vmware_review.json"):
            transition_step(workflow, state, manifest, paths, "image", "completed", "只有底板", output)
        ident = {"prompt_username": "student", "prompt_hostname": "JAVAdxm-24软件2班-202408764210",
                 "prompt": "student@JAVAdxm-24软件2班-202408764210:~$"}
        figures = {"linux-start": {"file": first.name, "sha256": hash_path(first), "scene_passed": True,
                                  "content_passed": True, **ident}}
        review_path = batch / "vmware_review.json"
        save_json(review_path, {"figures": figures})
        with self.assertRaisesRegex(AutoFlowError, "linux-result"):
            transition_step(workflow, state, manifest, paths, "image", "completed", "缺图", output)
        second = batch / "linux-result.png"
        Image.new("RGB", (160, 90)).save(second)
        figures["linux-result"] = {"file": second.name, "sha256": hash_path(second),
                                   "scene_passed": True, "content_passed": False, **ident}
        save_json(review_path, {"figures": figures})
        with self.assertRaisesRegex(AutoFlowError, "content_passed"):
            transition_step(workflow, state, manifest, paths, "image", "completed", "正文仍为空", output)
        figures["linux-result"]["content_passed"] = True
        Image.new("RGB", (160, 100)).save(second)
        save_json(review_path, {"figures": figures})
        with self.assertRaisesRegex(AutoFlowError, "hash"):
            transition_step(workflow, state, manifest, paths, "image", "completed", "文件已变", output)
        figures["linux-result"]["sha256"] = hash_path(second)
        save_json(review_path, {"figures": figures})
        with self.assertRaisesRegex(AutoFlowError, "16:9"):
            transition_step(workflow, state, manifest, paths, "image", "completed", "比例不符", output)
        self.assertEqual(state["steps"]["image"]["status"], "running")
        self.assertFalse(state["gates"]["visual"]["active"])
        Image.new("RGB", (160, 90)).save(second)
        figures["linux-result"]["sha256"] = hash_path(second)
        save_json(review_path, {"figures": figures})
        record_iteration(workflow, state, "image", "passed")
        transition_step(workflow, state, manifest, paths, "image", "completed", "整批完成", output)
        self.assertEqual(state["steps"]["execute"]["attempts"], 1)
        self.assertEqual(state["steps"]["image"]["attempts"], 1)
        self.assertEqual(state["gates"]["visual"]["status"], "pending")
        self.assertNotIn("word", refresh_ready(workflow, state))
        self.assertEqual(gate_review_packet(workflow, state, manifest, paths, "visual")["gate"], "visual")

    def test_vmware_batch_rejects_placeholder_identity_and_platform(self):
        from PIL import Image

        workflow_path, workflow, state, manifest, paths = self.init("lab-report")
        data = load_json(paths["requirement_map"])
        data["planned_figures"] = [
            {"id": "F03", "route": "ai", "scene": "vmware", "requirement_ids": ["R1"]}
        ]
        save_json(paths["requirement_map"], data)
        log = self.make_artifact("local/env.log", "hostname\nJAVAdxm-x")
        self.complete_step(workflow, state, manifest, paths, "execute", {
            "task.result": self.make_artifact("task.json", '{"status":"passed"}'),
            "task.run_artifacts": log.parent,
        })
        transition_step(workflow, state, manifest, paths, "image", "running", "制图", {})
        save_run(state, manifest, paths)
        batch = self.root / "imgs"
        batch.mkdir()
        img = batch / "F03.png"
        Image.new("RGB", (160, 90)).save(img)
        review_path = batch / "vmware_review.json"
        output = {"image.assets": batch}
        base = {"file": img.name, "sha256": hash_path(img), "scene_passed": True, "content_passed": True}
        good = {"prompt_username": "student", "prompt_hostname": "JAVAdxm-x",
                "prompt": "student@JAVAdxm-x:~$"}

        def attempt(fig, pattern):
            save_json(review_path, {"figures": {"F03": {**base, **fig}}})
            with self.assertRaisesRegex(AutoFlowError, pattern):
                transition_step(workflow, state, manifest, paths, "image", "completed", "x", output)

        attempt({}, "requires a full")                                            # 缺完整提示符
        attempt({**good, "prompt_username": "netow"}, "placeholder")              # netow 占位账号
        attempt({**good, "prompt_hostname": ""}, "hostname")                      # 缺真实主机名
        attempt({**good, "hostname_output": "lhd-retest"}, "in-image")           # 主机名与输出不一致
        attempt({**good, "lines_displayed": ["Linux 6.6 WSL2"]}, "compatibility-layer marker")  # 兼容层标识
        # 声明 Windows 平台时，Windows 字样本身合法，不应被误判为冒充。
        data = load_json(paths["requirement_map"])
        for figure in data["planned_figures"]:
            if figure["id"] == "F03":
                figure["declared_platform"] = "windows"
        save_json(paths["requirement_map"], data)
        save_json(review_path, {"figures": {"F03": {**base, **good,
                                                   "lines_displayed": ["Windows 11 专业版"]}}})
        record_iteration(workflow, state, "image", "passed")
        transition_step(workflow, state, manifest, paths, "image", "completed", "ok", output)
        self.assertEqual(state["gates"]["visual"]["status"], "pending")

    def test_github_candidates_activate_source_stop(self):
        _, workflow, state, manifest, paths = self.init("project-delivery")
        refresh_ready(workflow, state)
        transition_step(workflow, state, manifest, paths, "source", "running", "searching", {})
        source_plan = {
            "status": "awaiting_user_choice",
            "queries": ["course system servlet jdbc"],
            "candidates": [
                {
                    "rank": rank,
                    "name": name,
                    "repository_url": f"https://github.com/{name}",
                    "revision": revision,
                    "license": "MIT",
                    "scores": {
                        "requirement_fit": 6 - rank,
                        "modification_distance": 4,
                        "stack": 5,
                        "buildability": 4,
                        "maintenance": 4,
                        "license": 5,
                    },
                    "judgment": "Usable fit with a buildable baseline",
                }
                for rank, name, revision in (
                    (1, "owner/repo", "abc123"),
                    (2, "owner/runner-up", "def456"),
                    (3, "owner/third-choice", "ghi789"),
                )
            ],
            "selected_candidate": {},
            "user_choice": {"status": "awaiting_user_choice"},
            "fallback": {"used": False, "reason": ""},
        }
        save_json(paths["source_plan"], source_plan)
        transition_step(
            workflow,
            state,
            manifest,
            paths,
            "source",
            "completed",
            "candidates inspected",
            {"source.plan": paths["source_plan"]},
        )
        self.assertEqual(state["gates"]["source"]["status"], "pending")
        self.assertEqual(refresh_ready(workflow, state), [])
        review = gate_review_packet(workflow, state, manifest, paths, "source")
        self.assertEqual(review["gate"], "source")
        self.assertEqual(len(review["candidates"]), 3)
        self.assertEqual(review["candidates"][0]["revision"], "abc123")
        self.assertTrue(Path(review["review_file"]).is_absolute())

        source_plan.update(
            {
                "status": "selected",
                "selected_candidate": {
                    "name": "owner/repo",
                    "repository_url": "https://github.com/owner/repo",
                    "selected_revision": "abc123",
                    "selection_rationale": "Best requirement fit",
                },
                "user_choice": {"status": "confirmed", "selected_rank": 1},
            }
        )
        save_json(paths["source_plan"], source_plan)
        approve_gate(workflow, state, manifest, paths, "source", "User selected candidate 1", user_ref="test-user-msg-1")
        self.assertIn("build", refresh_ready(workflow, state))
        self.assertEqual(validate_run(workflow, state, manifest, paths), [])

    def test_direct_route_rejects_unknown_actions_without_creating_state(self):
        payload = route_for_direct("image", "diagram")
        self.assertEqual(payload["execution_mode"], "direct")
        self.assertEqual(payload["stop_gates"], [])
        self.assertFalse(payload["workflow_files_created"])
        with self.assertRaisesRegex(AutoFlowError, "Unknown direct action"):
            route_for_direct("image", "unsupported")

    def test_no_candidate_uses_from_scratch_without_source_approval(self):
        _, workflow, state, manifest, paths = self.init("project-delivery")
        refresh_ready(workflow, state)
        transition_step(workflow, state, manifest, paths, "source", "running", "searching", {})
        source_plan = {
            "status": "no_suitable_project",
            "queries": ["very specific unsupported stack"],
            "candidates": [],
            "rejected_candidates": [{"repository_url": "https://github.com/owner/repo", "reason": "Wrong stack"}],
            "fallback": {"used": True, "reason": "No candidate satisfies the required stack and license"},
        }
        save_json(paths["source_plan"], source_plan)
        transition_step(
            workflow,
            state,
            manifest,
            paths,
            "source",
            "completed",
            "no suitable source",
            {"source.plan": paths["source_plan"]},
        )
        self.assertEqual(state["gates"]["source"]["status"], "not_applicable")
        self.assertIn("build", refresh_ready(workflow, state))

    def test_missing_artifact_rejects_completion(self):
        _, workflow, state, manifest, paths = self.init("custom")
        refresh_ready(workflow, state)
        transition_step(workflow, state, manifest, paths, "task", "running", "started", {})
        with self.assertRaises(AutoFlowError):
            transition_step(workflow, state, manifest, paths, "task", "completed", "done", {})

    def test_source_gate_cannot_be_skipped_without_no_candidate_record(self):
        _, workflow, state, _, paths = self.init("project-delivery")
        with self.assertRaises(AutoFlowError):
            set_gate_state(workflow, state, paths, "source", "not_applicable", "skip")

    def test_build_completion_rejects_placeholder_project(self):
        _, workflow, state, manifest, paths = self.init("project-delivery")
        refresh_ready(workflow, state)
        transition_step(workflow, state, manifest, paths, "source", "running", "searching", {})
        source_plan = {
            "status": "no_suitable_project",
            "queries": ["specific project"],
            "candidates": [],
            "fallback": {"used": True, "reason": "No compatible licensed repository"},
            "search_notes": "Search results did not contain a compatible repository.",
        }
        save_json(paths["source_plan"], source_plan)
        transition_step(
            workflow, state, manifest, paths, "source", "completed", "searched",
            {"source.plan": paths["source_plan"]},
        )
        refresh_ready(workflow, state)
        transition_step(workflow, state, manifest, paths, "build", "running", "building", {})
        project = self.root / "placeholder-project"
        project.mkdir()
        result = self.make_artifact("placeholder-result.json", "{}")
        with self.assertRaisesRegex(AutoFlowError, "empty|README|source_mode"):
            transition_step(
                workflow, state, manifest, paths, "build", "completed", "done",
                {"project.source": project, "task.result": result},
            )

    def test_build_workflow_requires_environment_artifact(self):
        workflow = {
            "$schema": "autoflow/1.0",
            "schema_version": "1.0",
            "steps": [{
                "id": "build", "module": "task", "action": "build", "needs": [],
                "inputs": ["request"], "outputs": ["project.source", "task.result"],
                "validator": "artifacts_exist",
            }],
        }
        with self.assertRaisesRegex(AutoFlowError, "task.environment"):
            validate_workflow_definition(workflow)

    def test_environment_report_accepts_agent_init_evidence(self):
        project = self.root / "agent-init-project"
        runtime = self.root / "agent-init-runtime"
        report_path = self.root / "agent-init-report.json"
        project.mkdir()
        runtime.mkdir()
        save_json(
            report_path,
            {
                "$schema": "autoflow/environment-report/1.0",
                "command": "agent-init",
                "project": str(project.resolve()),
                "runtime_root": str(runtime.resolve()),
                "status": "ready",
                "missing_tools": [],
                "checks": [{"name": "python --version", "status": "passed"}],
            },
        )

        report = validate_environment_report(report_path, project)

        self.assertEqual(report["command"], "agent-init")

    def test_cycle_is_rejected(self):
        workflow_path = initialize_run(self.request, self.root / "cycle", "custom")
        workflow = load_json(workflow_path)
        workflow["steps"][0]["needs"] = ["task"]
        with self.assertRaisesRegex(AutoFlowError, "cannot depend on itself|cycle"):
            validate_workflow_definition(workflow)

    def test_producer_qualified_inputs_are_accepted(self):
        workflow_path = initialize_run(self.request, self.root / "prod-qualified", "custom")
        workflow = load_json(workflow_path)
        workflow["steps"] = [
            {
                "id": "word",
                "module": "office",
                "action": "create",
                "format": "word",
                "needs": [],
                "inputs": ["request"],
                "outputs": ["office.document", "office.validation", "improve.report"],
                "validator": "office_acceptance",
            },
            {
                "id": "ppt",
                "module": "office",
                "action": "create",
                "format": "ppt",
                "needs": [],
                "inputs": ["request"],
                "outputs": ["office.document", "office.validation"],
                "validator": "office_acceptance",
            },
            {
                "id": "package",
                "module": "package",
                "action": "assemble",
                "needs": ["word", "ppt"],
                "inputs": ["word::office.document", "ppt::office.document"],
                "outputs": ["package.bundle", "package.manifest"],
                "validator": "package_acceptance",
            },
        ]
        validate_workflow_definition(workflow)

    def test_producer_qualified_inputs_reject_unknown_producer(self):
        workflow_path = initialize_run(self.request, self.root / "prod-bad", "custom")
        workflow = load_json(workflow_path)
        workflow["steps"] = [
            {
                "id": "word",
                "module": "office",
                "action": "create",
                "format": "word",
                "needs": [],
                "inputs": ["request"],
                "outputs": ["office.document", "office.validation", "improve.report"],
                "validator": "office_acceptance",
            },
            {
                "id": "package",
                "module": "package",
                "action": "assemble",
                "needs": ["word"],
                "inputs": ["mystery::office.document"],
                "outputs": ["package.bundle", "package.manifest"],
                "validator": "package_acceptance",
            },
        ]
        with self.assertRaisesRegex(AutoFlowError, "unknown producer artifact"):
            validate_workflow_definition(workflow)

    def test_producer_qualified_inputs_record_consumers(self):
        workflow = {
            "steps": [
                {
                    "id": "word",
                    "module": "office",
                    "action": "create",
                    "format": "word",
                    "needs": [],
                    "inputs": ["request"],
                    "outputs": ["office.document", "office.validation", "improve.report"],
                    "validator": "office_acceptance",
                },
                {
                    "id": "ppt",
                    "module": "office",
                    "action": "create",
                    "format": "ppt",
                    "needs": [],
                    "inputs": ["request"],
                    "outputs": ["office.document", "office.validation"],
                    "validator": "office_acceptance",
                },
                {
                    "id": "package",
                    "module": "package",
                    "action": "assemble",
                    "needs": ["word", "ppt"],
                    "inputs": ["word::office.document", "ppt::office.document"],
                    "outputs": ["package.bundle", "package.manifest"],
                    "validator": "package_acceptance",
                },
            ]
        }
        manifest = {"artifacts": [], "updated_at": ""}
        step = workflow["steps"][0]
        with tempfile.TemporaryDirectory() as td:
            document = Path(td) / "report.docx"
            document.write_bytes(b"docx-content")
            report = Path(td) / "validation.json"
            report.write_bytes(b"{}")
            improve_report = Path(td) / "improve.json"
            improve_report.write_text("{}", encoding="utf-8")
            register_step_artifacts(
                workflow, manifest, step, {
                    "office.document": document, "office.validation": report, "improve.report": improve_report
                }
            )
        records = {f"{item['producer']}::{item['id']}": item for item in manifest["artifacts"]}
        self.assertIn("package", records["word::office.document"]["consumers"])
        self.assertEqual(records["word::office.validation"]["consumers"], [])
        self.assertEqual(records["word::improve.report"]["consumers"], [])

    def test_custom_dag_can_sync_before_plan_only(self):
        workflow_path = initialize_run(self.request, self.root / "sync", "custom")
        workflow, state, manifest, paths = load_run(workflow_path)
        workflow["steps"].append(
            {
                "id": "package",
                "module": "package",
                "action": "assemble",
                "needs": ["task"],
                "inputs": ["task.result"],
                "outputs": ["package.bundle", "package.manifest"],
                "validator": "package_acceptance",
            }
        )
        sync_planning_state(workflow, state)
        self.assertEqual(set(state["steps"]), {"task", "package"})
        paths["work_plan"].write_text(COMPLETE_PLAN, encoding="utf-8")
        save_json(
            paths["requirement_map"],
            {
                "$schema": "autoflow/requirement-map/1.0",
                "workflow_id": workflow["workflow_id"],
                "status": "planning",
                "target_tier": "tests-complete",
                "source_files": [str(self.request)],
                "requirements": [
                    {
                        "id": "R1",
                        "description": "Create the custom package output",
                        "required": True,
                        "acceptance": "Package exists",
                        "evidence_artifacts": ["package.bundle", "package.manifest"],
                        "validation": {"status": "pending", "evidence": ""},
                    }
                ],
                "planned_figures": [],
            },
        )
        approve_gate(workflow, state, manifest, paths, "plan", "User approved the custom DAG", user_ref="test-user-msg-1")
        with self.assertRaises(AutoFlowError):
            sync_planning_state(workflow, state)

    def test_sync_populates_capabilities_for_custom_office_steps(self):
        workflow_path = initialize_run(self.request, self.root / "capabilities", "custom")
        workflow, state, _, _ = load_run(workflow_path)
        workflow["steps"] = [
            {
                "id": "word",
                "module": "office",
                "action": "create",
                "format": "word",
                "needs": [],
                "inputs": ["request"],
                "outputs": ["office.document", "office.validation", "improve.report"],
                "validator": "office_acceptance",
            },
            {
                "id": "ppt",
                "module": "office",
                "action": "create",
                "format": "ppt",
                "needs": [],
                "inputs": ["request"],
                "outputs": ["office.document", "office.validation"],
                "validator": "office_acceptance",
                "gate_after": "visual",
            },
        ]
        sync_planning_state(workflow, state)
        self.assertEqual(workflow["capabilities"]["office"]["backend"], "officecli")
        self.assertEqual(
            workflow["capabilities"]["office"]["status"],
            detect_office_backend()["status"],
        )

    def test_legacy_workflow_is_rejected(self):
        run = self.root / "legacy"
        run.mkdir()
        legacy = run / "workflow.json"
        legacy.write_text(json.dumps({"template_path": "old.docx", "output_docx": "result.docx"}), encoding="utf-8")
        with self.assertRaisesRegex(AutoFlowError, "Legacy workflow detected"):
            load_run(legacy)

    def test_registered_artifact_change_fails_validation(self):
        _, workflow, state, manifest, paths = self.init("custom")
        artifact = paths["submit"] / "result.txt"
        artifact.write_text("v1", encoding="utf-8")
        self.complete_step(workflow, state, manifest, paths, "task", {"task.result": artifact})
        artifact.write_text("v2", encoding="utf-8")
        errors = validate_run(workflow, state, manifest, paths)
        self.assertTrue(any("changed after validation" in error for error in errors))

    def test_office_recipe_discovers_officecli_backend(self):
        backend = detect_office_backend()
        self.assertIn(backend["status"], {"available", "blocked", "missing"})
        self.assertEqual(backend["backend"], "officecli")
        self.assertTrue(Path(backend["engine_script"]).is_file())
        self.assertTrue(Path(backend["validator_script"]).is_file())
        self.assertFalse(backend["external_skill_required"])
        workflow_path = initialize_run(self.request, self.root / "slides", "presentation")
        workflow = load_json(workflow_path)
        self.assertEqual(workflow["capabilities"]["office"]["status"], backend["status"])

    def test_minimax_word_backend_is_available_from_integration_package(self):
        with patch("autoflow_core.load_skill_env", return_value={"WORD_AUTHORING_SKILL": "auto"}):
            backend = detect_office_backend()

        minimax = next(item for item in backend["word_backend_options"] if item["backend"] == "minimaxdocx")
        self.assertIn("integrations", minimax["root"].replace("\\", "/"))
        self.assertEqual(
            backend["word_backend"]["selected"],
            "minimaxdocx" if minimax["status"] == "available" else "officecli",
        )
        self.assertIn("officecli", {item["backend"] for item in backend["word_backend_options"]})

    def test_video_backend_is_local_and_runtime_checked(self):
        backend = detect_video_backend()
        self.assertIn(backend["status"], {"available", "partial", "blocked", "missing"})
        self.assertEqual(backend["backend"], "integrated-video-process")
        self.assertFalse(backend["external_skill_required"])
        self.assertTrue(Path(backend["script"]).is_file())

    def test_image_backend_routes_actions_without_external_skill_fallback(self):
        backend = detect_image_backend(["diagram", "chart"])
        self.assertIn(backend["status"], {"available", "partial", "blocked", "missing"})
        self.assertEqual(backend["backend"], "integrated-image-assets")
        self.assertFalse(backend["external_skill_required"])
        self.assertIn("diagram", backend["actions"])
        self.assertIn("chart", backend["actions"])
        self.assertTrue(all(Path(path).is_file() for path in backend["actions"]["diagram"]["files"]))

    def test_image_diagram_route_exposes_local_renderer_files(self):
        workflow_path = initialize_run(self.request, self.root / "diagram-route", "custom")
        workflow, state, _, _ = load_run(workflow_path)
        workflow["steps"] = [
            {
                "id": "diagram",
                "module": "image",
                "action": "diagram",
                "needs": [],
                "inputs": ["request"],
                "outputs": ["image.assets"],
                "validator": "artifacts_exist",
                "gate_after": "visual",
            }
        ]
        sync_planning_state(workflow, state)
        route = route_for_workflow(workflow, state, "diagram")
        self.assertIn("image", route["capability_names"])
        self.assertTrue(all(Path(path).is_file() for path in route["capability_files"]))

    def test_document_recipe_routes_office_word_with_officecli_capability(self):
        workflow_path = initialize_run(self.request, self.root / "word", "document")
        workflow = load_json(workflow_path)
        word_step = next(step for step in workflow["steps"] if step["id"] == "word")
        self.assertEqual(word_step["module"], "office")
        self.assertEqual(word_step["format"], "word")
        self.assertEqual(word_step["validator"], "office_acceptance")
        self.assertEqual(
            workflow["capabilities"]["office"]["status"],
            detect_office_backend()["status"],
        )

    def test_image_route_reports_only_selected_action_capability(self):
        steps = [
            {
                "id": "capture",
                "module": "image",
                "action": "capture",
                "needs": [],
                "inputs": ["request"],
                "outputs": ["capture.result"],
                "validator": "artifacts_exist",
            },
            {
                "id": "ai",
                "module": "image",
                "action": "ai",
                "needs": [],
                "inputs": ["request"],
                "outputs": ["ai.result"],
                "validator": "artifacts_exist",
            },
        ]
        workflow = {
            "$schema": "autoflow/1.0",
            "schema_version": "1.0",
            "workflow_id": "image-route-isolation",
            "recipe": "custom",
            "steps": steps,
            "capabilities": {
                "image": {
                    "status": "blocked",
                    "backend": "integrated-image-assets",
                    "actions": {
                        "capture": {"status": "available", "message": "ready", "files": []},
                        "ai": {"status": "blocked", "message": "missing credentials", "files": []},
                    },
                }
            },
        }
        state = {"steps": {"capture": {"status": "pending"}, "ai": {"status": "pending"}}}

        capture_route = route_for_workflow(workflow, state, "capture")
        ai_route = route_for_workflow(workflow, state, "ai")

        self.assertEqual(capture_route["capabilities"]["image"]["status"], "available")
        self.assertEqual(set(capture_route["capabilities"]["image"]["actions"]), {"capture"})
        self.assertEqual(ai_route["capabilities"]["image"]["status"], "blocked")
        self.assertEqual(set(ai_route["capabilities"]["image"]["actions"]), {"ai"})

    def test_image_capability_accepts_colon_delimited_env_credentials(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".env").write_text(
                "BASEURL:https://images.example.test\nAPIKEY:non-placeholder-key\n",
                encoding="utf-8",
            )

            configured, detail = _image_env_status(root)

            self.assertTrue(configured)
            self.assertEqual(detail, "configured")

    def test_hash_path_ignores_maven_target_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "src").mkdir()
            (root / "src" / "App.java").write_text("class App {}", encoding="utf-8")
            initial = hash_path(root)
            (root / "target").mkdir()
            (root / "target" / "App.class").write_bytes(b"compiled")

            self.assertEqual(hash_path(root), initial)

    def test_integration_catalog_audits_every_checked_in_integration(self):
        catalog = integration_catalog()
        self.assertEqual(
            {item["name"] for item in catalog},
            {"impeccable", "minimax-docx", "nature-figure", "officecli"},
        )
        self.assertTrue(all(item["status"] in {"available", "missing", "blocked"} for item in catalog))
        for item in catalog:
            self.assertIn(item["type"], {"tool", "knowledge-only"})
            self.assertGreaterEqual(len(item["capabilities"]), 1)
        self.assertEqual({item["name"] for item in catalog if item["role"] == "engine"}, {"officecli"})
        self.assertTrue(all(item["check_status"] in {"available", "missing", "blocked"} for item in catalog))

    def _make_manifest(self, directory: Path, name: str, pkg_type: str, check: bool = True) -> None:
        manifest = {
            "$schema": "autoflow/integration-manifest/2.0",
            "name": name,
            "type": pkg_type,
            "capabilities": {"demo-cap": {"description": "demo"}},
            "upstream": "https://example.com/repo",
            "revision": "abc123",
            "license": "MIT",
            "self_contained": True,
            "external_user_skill_required": False,
            "source_checkout_required": False,
        }
        if check:
            manifest["check"] = {"entry": "scripts/check.py", "runtime": "python"}
        (directory / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    def test_integration_catalog_reports_missing_and_invalid_manifests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "nomanifest").mkdir()
            (root / "badmanifest").mkdir()
            (root / "badmanifest" / "manifest.json").write_text("{not json", encoding="utf-8")
            with patch("autoflow_core._integration_manifest_root", return_value=root):
                catalog = integration_catalog()
        by_name = {item["name"]: item for item in catalog}
        self.assertEqual(by_name["nomanifest"]["status"], "missing_manifest")
        self.assertEqual(by_name["badmanifest"]["status"], "invalid_manifest")

    def test_integration_catalog_runs_package_check_and_knowledge_only_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tool_pkg = root / "toolpkg"
            tool_pkg.mkdir()
            self._make_manifest(tool_pkg, "toolpkg", "tool")
            (tool_pkg / "scripts").mkdir()
            (tool_pkg / "scripts" / "check.py").write_text(
                'import json; print(json.dumps({"status": "missing", "version": None, "error": "dep not installed"}))',
                encoding="utf-8",
            )
            know_pkg = root / "knowledge"
            know_pkg.mkdir()
            self._make_manifest(know_pkg, "knowledge", "knowledge-only", check=False)
            with patch("autoflow_core._integration_manifest_root", return_value=root):
                catalog = integration_catalog()
            by_name = {item["name"]: item for item in catalog}
            self.assertEqual(by_name["toolpkg"]["status"], "missing")
            self.assertEqual(by_name["toolpkg"]["check_status"], "missing")
            self.assertIn("dep not installed", by_name["toolpkg"]["check_message"])
            self.assertEqual(by_name["knowledge"]["status"], "missing")  # no SKILL.md yet
            (know_pkg / "SKILL.md").write_text("# knowledge\n", encoding="utf-8")
            with patch("autoflow_core._integration_manifest_root", return_value=root):
                catalog = integration_catalog()
            by_name = {item["name"]: item for item in catalog}
            self.assertEqual(by_name["knowledge"]["status"], "available")
            self.assertEqual(by_name["knowledge"]["type"], "knowledge-only")

    def test_auto_recipe_recommends_project_report_and_slides_transparently(self):
        selection = recommend_recipe("学生管理系统源码、论文和答辩PPT")
        self.assertEqual(selection["selected"], "project-report-and-slides")
        self.assertEqual(selection["mode"], "deterministic_recommendation")
        self.assertTrue(selection["signals"]["project"])
        self.assertTrue(selection["signals"]["document"])
        self.assertTrue(selection["signals"]["slides"])

    def test_auto_recipe_routes_lab_report_with_figures_to_lab_recipe(self):
        # 已进入托管推荐时，操作系统、数据库、脚本是报告内容，不是开发交付物。
        selection = recommend_recipe("帮我填 Word 实验报告，要求 VMware Linux 操作系统截图、数据库脚本运行截图和一张架构图。")
        self.assertEqual(selection["selected"], "lab-report")
        self.assertTrue(selection["signals"]["lab"])
        self.assertIn("完整本地执行", selection["reason"])
        self.assertIn("实际产物配图", selection["reason"])
        self.assertEqual(recommend_recipe("这是我的实验报告撰写任务")["selected"], "lab-report")

    def test_auto_recipe_plain_report_with_figures_stays_document(self):
        # A plain report that merely wants a figure must NOT be escalated to a real-run
        # lab recipe; user asked for lightweight work, not task execution + packaging.
        self.assertEqual(recommend_recipe("写个课程报告，里面要放架构图")["selected"], "document")
        self.assertEqual(recommend_recipe("季度总结报告，配两张数据图表，输出 Word")["selected"], "document")

    def test_auto_recipe_only_materials_does_not_add_execution(self):
        for text in ("写份课程报告，加个示意图就行，不用跑实验", "只用已有材料填 Word 实验报告，不用跑实验"):
            with self.subTest(text=text):
                self.assertEqual(recommend_recipe(text)["selected"], "document")

    def test_auto_recipe_distinguishes_operation_from_development(self):
        expected = {
            "运行给定脚本并交日志": "custom",
            "运行数据库脚本并交实操报告": "lab-report",
            "实际运行实验并交报告和 PPT": "custom",
            "交付可运行项目和 PPT，不交 Word": "custom",
            "只分析现有视频": "custom",
            "整理已有资料做PPT": "presentation",
            "只用已有结果生成Word": "document",
            "交付可运行项目和PPT，不交Word": "custom",
        }
        for text, recipe in expected.items():
            with self.subTest(text=text):
                self.assertEqual(recommend_recipe(text)["selected"], recipe)
        self.assertEqual(recommend_recipe("录制真实操作视频并交付")["video_action"], "record")
        self.assertEqual(recommend_recipe("裁剪这段已有录屏视频")["video_action"], "process")

    def test_planned_figures_require_the_selected_image_action(self):
        _, workflow, _, _, paths = self.init("document")
        data = load_json(paths["requirement_map"])
        for route in ("capture", "diagram", "chart", "ai"):
            with self.subTest(route=route):
                figure = {"id": "F1", "route": route, "requirement_ids": ["R1"]}
                if route == "ai":
                    figure.update(scene="terminal", terminal_os="windows")
                data["planned_figures"] = [figure]
                save_json(paths["requirement_map"], data)
                with self.assertRaisesRegex(AutoFlowError, "image\\." + route):
                    validate_requirement_map(paths["requirement_map"], workflow)
        workflow["steps"].append({"id": "image", "module": "image", "action": "ai", "outputs": ["image.assets"]})
        self.assertEqual(validate_requirement_map(paths["requirement_map"], workflow)["planned_figures"], [figure])
        figure.pop("terminal_os")
        save_json(paths["requirement_map"], data)
        with self.assertRaisesRegex(AutoFlowError, "terminal_os"):
            validate_requirement_map(paths["requirement_map"], workflow)

    def test_workflow_rejects_input_without_dependency(self):
        _, workflow, _, _, _ = self.init("document")
        workflow["steps"].append({"id": "source", "module": "task", "action": "research", "needs": [],
                                  "inputs": ["request"], "outputs": ["notes"], "validator": "artifacts_exist"})
        workflow["steps"][0]["inputs"].append("notes")
        with self.assertRaisesRegex(AutoFlowError, "needs"):
            validate_workflow_definition(workflow)
        workflow["steps"][0]["needs"] = ["source"]
        validate_workflow_definition(workflow)

    def test_auto_recipe_plain_document_stays_document(self):
        selection = recommend_recipe("帮我写一份季度总结报告，输出 Word")
        self.assertEqual(selection["selected"], "document")

    def test_auto_recipe_code_request_is_project_not_custom(self):
        self.assertEqual(recommend_recipe("帮我写段 Python 代码，抓取网页数据")["selected"], "project-delivery")

    def test_auto_recipe_terminal_edit_is_not_mistaken_for_report(self):
        # A user-supplied terminal screenshot to edit is an image.ai direct edit,
        # never a report recipe.
        selection = recommend_recipe("这张终端截图里日期写错了，帮我改成 2026-11-29，其他内容别动。")
        self.assertEqual(selection["selected"], "custom")

    def test_auto_recipe_keeps_unknown_requests_custom(self):
        selection = recommend_recipe("请帮我分析一段没有交付格式说明的材料")
        self.assertEqual(selection["selected"], "custom")
        self.assertIn("custom DAG", selection["reason"])

    def test_auto_recipe_routes_video_to_verified_video_delivery(self):
        selection = recommend_recipe("请制作一个真实演示录屏视频并提交可播放文件")
        self.assertEqual(selection["selected"], "video-delivery")

    def test_route_for_build_step_returns_module_and_capability_paths(self):
        workflow_path = initialize_run(self.request, self.root / "route", "project-delivery")
        workflow, state, _, _ = load_run(workflow_path)
        self.make_routing_capabilities_available(workflow)
        save_json(workflow_path, workflow)
        route = route_for_workflow(workflow, state, "build", compact=False)
        self.assertEqual(route["step"]["id"], "build")
        self.assertTrue(Path(route["module_file"]).as_posix().endswith("modules/task.md"))
        self.assertTrue(all(Path(path).is_file() for path in route["skill_files"]))
        self.assertTrue(all(Path(path).is_file() for path in route["capability_files"]))

    def test_compact_route_skips_optional_skill_overlays(self):
        _, workflow, state, _, _ = self.init("project-delivery")
        route = route_for_workflow(workflow, state, "build")
        self.assertEqual(route["mode"], "compact")
        self.assertEqual(route["global_skill_names"], [])
        self.assertTrue(all(Path(path).is_file() for path in route["skill_files"]))

    def test_revise_invalidates_target_downstream_artifacts_and_delivery(self):
        workflow_path = initialize_run(self.request, self.root / "revision", "custom")
        workflow, state, manifest, paths = load_run(workflow_path)
        workflow["steps"] = [
            {"id": "task", "module": "task", "action": "execute", "needs": [], "inputs": ["request"], "outputs": ["task.result"], "validator": "artifacts_exist"},
            {"id": "downstream", "module": "task", "action": "compute", "needs": ["task"], "inputs": ["task.result"], "outputs": ["downstream.result"], "validator": "artifacts_exist"},
        ]
        sync_planning_state(workflow, state)
        paths["work_plan"].write_text(COMPLETE_PLAN, encoding="utf-8")
        save_json(paths["requirement_map"], {
            "$schema": "autoflow/requirement-map/1.0", "workflow_id": workflow["workflow_id"], "status": "planning",
            "target_tier": "revision-test", "source_files": [str(self.request)],
            "requirements": [{"id": "R1", "description": "Outputs", "required": True, "acceptance": "Both exist", "evidence_artifacts": ["task.result", "downstream.result"], "validation": {"status": "passed"}}],
            "planned_figures": [],
        })
        approve_gate(workflow, state, manifest, paths, "plan", "User approved", user_ref="test-user-msg-1")
        self.complete_step(workflow, state, manifest, paths, "task", {"task.result": self.make_artifact("task.json", "{}")})
        downstream = paths["submit"] / "downstream.txt"
        downstream.write_text("result", encoding="utf-8")
        self.complete_step(workflow, state, manifest, paths, "downstream", {"downstream.result": downstream})
        affected = revise_step(workflow, state, manifest, paths, "task", "Update implementation")
        self.assertEqual(affected, ["task", "downstream"])
        self.assertEqual(state["steps"]["task"]["status"], "ready")
        self.assertEqual(state["steps"]["downstream"]["status"], "pending")
        self.assertEqual(manifest["artifacts"], [])
        self.assertEqual(len(manifest["artifact_history"]), 2)
        self.assertEqual(state["gates"]["delivery"]["status"], "pending")
        self.assertFalse(state["gates"]["delivery"]["active"])

    def test_revise_rejects_delivered_workflow(self):
        _, workflow, state, manifest, paths = self.init("custom")
        done = paths["submit"] / "done.txt"
        done.write_text("done", encoding="utf-8")
        self.complete_step(workflow, state, manifest, paths, "task", {"task.result": done})
        state["status"] = "completed"
        state["gates"]["delivery"]["status"] = "approved"
        with self.assertRaisesRegex(AutoFlowError, "immutable"):
            revise_step(workflow, state, manifest, paths, "task", "Too late")

    def test_environment_report_requires_verified_matching_external_runtime(self):
        project = self.root / "environment-project"
        runtime = self.root / "environment-runtime"
        project.mkdir()
        runtime.mkdir()
        report_path = self.root / "environment.json"
        payload = {
            "$schema": "autoflow/environment-report/1.0",
            "command": "detect",
            "project": str(project),
            "runtime_root": str(runtime),
            "status": "ready",
            "project_kinds": ["python"],
            "missing_tools": [],
            "checks": [],
        }
        save_json(report_path, payload)
        with self.assertRaisesRegex(AutoFlowError, "must be agent-init"):
            validate_environment_report(report_path, project)
        payload["command"] = "agent-init"
        payload["checks"] = [{"name": "python_dependency_consistency", "status": "passed"}]
        save_json(report_path, payload)
        self.assertEqual(validate_environment_report(report_path, project)["status"], "ready")
        payload["project"] = str(self.root / "different-project")
        save_json(report_path, payload)
        with self.assertRaisesRegex(AutoFlowError, "does not match"):
            validate_environment_report(report_path, project)

    def test_image_step_declares_multiple_actions(self):
        workflow_path = initialize_run(self.request, self.root / "multi-image", "lab-report")
        workflow, state, _, _ = load_run(workflow_path)
        image_step = next(step for step in workflow["steps"] if step["module"] == "image")
        self.assertEqual(image_step["action"], "ai")
        self.assertEqual(set(workflow["capabilities"]["image"]["actions"]), {"ai"})
        image_step["actions"] = ["diagram"]
        sync_planning_state(workflow, state)
        routed = route_for_workflow(workflow, state, "image")
        self.assertEqual(set(routed["capabilities"]["image"]["actions"]), {"ai", "diagram"})
        self.assertTrue(routed["action_docs"]["ai"].endswith("#生图规范"))
        self.assertTrue(routed["action_docs"]["diagram"].endswith("#dsl-结构图"))

    def test_multiple_image_actions_reject_unknown_action(self):
        workflow_path = initialize_run(self.request, self.root / "bad-image", "custom")
        workflow = load_json(workflow_path)
        workflow["steps"] = [
            {
                "id": "image",
                "module": "image",
                "action": "ai",
                "actions": ["ai", "hologram"],
                "needs": [],
                "inputs": ["request"],
                "outputs": ["image.assets"],
                "validator": "artifacts_exist",
            }
        ]
        with self.assertRaisesRegex(AutoFlowError, "unsupported image actions"):
            validate_workflow_definition(workflow)

    def test_multiple_actions_only_allowed_on_image_module(self):
        workflow_path = initialize_run(self.request, self.root / "bad-module", "custom")
        workflow = load_json(workflow_path)
        workflow["steps"] = [
            {
                "id": "task",
                "module": "task",
                "action": "execute",
                "actions": ["execute", "build"],
                "needs": [],
                "inputs": ["request"],
                "outputs": ["task.result"],
                "validator": "artifacts_exist",
            }
        ]
        with self.assertRaisesRegex(AutoFlowError, "Only image steps may declare multiple actions"):
            validate_workflow_definition(workflow)

    def test_multi_action_image_step_blocks_when_any_action_unavailable(self):
        steps = [
            {
                "id": "image",
                "module": "image",
                "action": "ai",
                "actions": ["ai", "diagram"],
                "needs": [],
                "inputs": ["request"],
                "outputs": ["image.assets"],
                "validator": "artifacts_exist",
            }
        ]
        workflow = {
            "$schema": "autoflow/1.0",
            "schema_version": "1.0",
            "workflow_id": "multi-image-route",
            "recipe": "custom",
            "steps": steps,
            "capabilities": {
                "image": {
                    "status": "partial",
                    "backend": "integrated-image-assets",
                    "actions": {
                        "ai": {"status": "available", "message": "ready", "files": []},
                        "diagram": {"status": "blocked", "message": "missing renderers", "files": []},
                    },
                }
            },
        }
        state = {"steps": {"image": {"status": "pending"}}}

        route = route_for_workflow(workflow, state, "image")
        self.assertEqual(route["capabilities"]["image"]["status"], "blocked")
        self.assertEqual(set(route["capabilities"]["image"]["actions"]), {"ai", "diagram"})
        self.assertEqual(route["actions"], ["ai", "diagram"])

        # A single unavailable action blocks the whole step's capability check.
        with self.assertRaisesRegex(AutoFlowError, "image .*diagram"):
            validate_capabilities(workflow)

    def test_impeccable_is_an_integrated_offline_frontend_backend(self):
        backend = detect_impeccable_backend()
        self.assertEqual(backend["status"], "available")
        self.assertEqual(backend["backend"], "integrated-impeccable")
        self.assertFalse(backend["network_update_check"])
        self.assertTrue(Path(backend["skill_file"]).is_file())
        package = Path(backend["integration_root"])
        self.assertTrue((package / "scripts" / "impeccable_adapter.mjs").is_file())


if __name__ == "__main__":
    unittest.main()
