"""Regression tests for the 2026-12-25 hardening plan (budget/circuit-breaker/
approval binding/independent review/inheritance/visual gate/package whitelist)."""
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from autoflow_core import (  # noqa: E402
    AutoFlowError, approve_gate, close_run, initialize_run, load_json, load_run,
    record_iteration, revise_step, save_json, save_run, set_gate_state,
    transition_step, validate_requirement_map, validate_run,
)
from package_skill import collect  # noqa: E402

PLAN = """# Plan
## 目标
x 目标说明文字足够长。
## 需求与证据
x 需求映射说明。
## 工作流
x 步骤说明。
## 产物
x 产物说明。
## 信息替换
无。
## 范围与约束
x 约束说明。
## 验收策略
x 验收说明文字，包含结构检查、视觉检查、运行验证与最终签收方法，逐项对照需求。x 验收说明文字，包含结构检查、视觉检查、运行验证与最终签收方法，逐项对照需求。x 验收说明文字，包含结构检查、视觉检查、运行验证与最终签收方法，逐项对照需求。
"""


class HardeningTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.request = self.root / "request.md"
        self.request.write_text("做一份实验报告", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def init(self, recipe="document"):
        wp = initialize_run(self.request, self.root / "run", recipe)
        workflow, state, manifest, paths = load_run(wp)
        paths["work_plan"].write_text(PLAN, encoding="utf-8")
        evidence = [a for s in workflow["steps"] if not s.get("optional") for a in s.get("outputs", [])]
        save_json(paths["requirement_map"], {
            "$schema": "autoflow/requirement-map/1.0", "workflow_id": workflow["workflow_id"],
            "status": "planning", "target_tier": "complete", "source_files": [str(self.request)],
            "requirements": [{"id": "R1", "description": "done", "required": True,
                              "acceptance": ["ok"], "evidence_artifacts": evidence,
                              "validation": {"status": "pending"}}],
            "planned_figures": []})
        return wp, workflow, state, manifest, paths

    def test_budget_written_and_revise_does_not_reset_cumulative(self):
        _, workflow, state, manifest, paths = self.init()
        self.assertEqual(workflow["budget"]["max_revisions"], 3)
        self.assertTrue(paths["facts"].is_file())
        self.assertTrue(paths["checkpoint"].is_file())
        state["revision"] = 3
        state["steps"]["word"]["status"] = "completed"
        with self.assertRaisesRegex(AutoFlowError, "Budget exceeded"):
            revise_step(workflow, state, manifest, paths, "word", "again")

    def test_total_attempts_budget_blocks_running(self):
        _, workflow, state, manifest, paths = self.init()
        office = workflow.get("capabilities", {}).get("office", {})
        if office:
            office["status"] = office["officecli_status"] = "available"
            office["word_backend"]["status"] = "available"
        with patch("autoflow_core.workflow_capabilities", return_value=workflow["capabilities"]):
            approve_gate(workflow, state, manifest, paths, "plan", "ok", user_ref="msg-1")
        state["steps"]["word"]["attempts"] = 30
        with self.assertRaisesRegex(AutoFlowError, "total attempt budget"):
            transition_step(workflow, state, manifest, paths, "word", "running", "", {})

    def test_approve_without_user_ref_rejected(self):
        _, workflow, state, manifest, paths = self.init()
        with self.assertRaisesRegex(AutoFlowError, "user-ref"):
            approve_gate(workflow, state, manifest, paths, "plan", "self approved")

    def test_iteration_cap_and_fingerprint_circuit_breaker(self):
        _, workflow, state, manifest, paths = self.init()
        for _ in range(2):
            record_iteration(workflow, state, "word", "failed", failed_checks=["caption_dup"])
        state["steps"]["word"]["status"] = "failed"
        with self.assertRaisesRegex(AutoFlowError, "circuit breaker"):
            revise_step(workflow, state, manifest, paths, "word", "retry same way")
        for _ in range(3):
            record_iteration(workflow, state, "word", "failed", failed_checks=["other"])
        with self.assertRaisesRegex(AutoFlowError, "iteration budget"):
            record_iteration(workflow, state, "word", "failed", failed_checks=["x"])

    def test_inherited_requirements_cannot_shrink(self):
        _, workflow, state, manifest, paths = self.init()
        data = load_json(paths["requirement_map"])
        data["inherited_requirement_ids"] = ["R1", "R2", "R3"]
        save_json(paths["requirement_map"], data)
        with self.assertRaisesRegex(AutoFlowError, "inherited"):
            validate_requirement_map(paths["requirement_map"], workflow)

    def test_visual_gate_mandatory_for_word(self):
        _, workflow, state, manifest, paths = self.init()
        self.assertTrue(state["gates"]["visual"]["required"])
        with self.assertRaisesRegex(AutoFlowError, "mandatory for Word"):
            set_gate_state(workflow, state, paths, "visual", "not_applicable", "skip")

    def test_submit_junk_and_stale_deliverable_flagged(self):
        _, workflow, state, manifest, paths = self.init()
        (paths["submit"] / "report.docx.bak").write_text("x")
        (paths["submit"] / "~$report.docx").write_text("x")
        workflow["deliverables"] = [{"id": "d1", "stale": True, "pdf_path": "x.pdf",
                                     "docx_sha256": "a", "pdf_source_docx_sha256": "b"}]
        errors = validate_run(workflow, state, manifest, paths, deep=False)
        self.assertTrue(any("junk" in e for e in errors), errors)
        self.assertTrue(any("stale" in e for e in errors), errors)
        self.assertTrue(any("PDF" in e for e in errors), errors)

    def test_close_abandoned_run(self):
        _, workflow, state, manifest, paths = self.init()
        close_run(workflow, state, "user abandoned", user_ref="msg-2")
        self.assertEqual(state["status"], "closed")

    def test_init_inside_skill_tree_rejected(self):
        skill_root = SCRIPTS.parent
        with self.assertRaisesRegex(AutoFlowError, "skill tree"):
            initialize_run(self.request, skill_root / "output", "document")

    def test_package_whitelist_excludes_residue(self):
        root = self.root / "skill"
        for rel in ["SKILL.md", "scripts/a.py", ".env", "output/x.zip", ".autoflow/y.json",
                    "display/z.png", ".newmax/s.json", "integrations/m/bin/app.exe",
                    "references/r.md", "submit/report.docx"]:
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x")
        included, excluded = collect(root)
        names = {p.relative_to(root).as_posix() for p in included}
        self.assertEqual(names, {"SKILL.md", "scripts/a.py", "references/r.md"})
        self.assertGreaterEqual(len(excluded), 7)


if __name__ == "__main__":
    unittest.main()
