from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from scripts.skill_packages import canonical_github_url, delete_skill, install_skill, installed_skills


class SkillPackageTests(unittest.TestCase):
    def test_git_url_and_managed_delete(self):
        self.assertEqual(canonical_github_url("https://github.com/Owner/repo.git")[1], "owner--repo")
        for url in ("http://github.com/o/r", "https://evil.test/o/r", "https://github.com/o/r/tree/main", "https://github.com/o/r.git?x=1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                canonical_github_url(url)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outside = root / "keep.txt"
            outside.write_text("keep", encoding="utf-8")

            def fake_run(args, **kwargs):
                if "clone" in args:
                    source = Path(args[-1]); source.mkdir(parents=True)
                    (source / "SKILL.md").write_text("# Example", encoding="utf-8")
                    return type("Result", (), {"returncode": 0, "stdout": ""})()
                return type("Result", (), {"returncode": 0, "stdout": "abcd1234\n"})()

            with patch("scripts.skill_packages.subprocess.run", side_effect=fake_run):
                item = install_skill(root, "https://github.com/Owner/repo.git")
            self.assertEqual(item["status"], "available")
            self.assertEqual(item["id"], "github:owner--repo")
            self.assertEqual(len(installed_skills(root)), 1)
            with self.assertRaises(ValueError):
                delete_skill(root, "../keep.txt")
            delete_skill(root, item["id"])
            self.assertEqual(installed_skills(root), [])
            self.assertTrue(outside.is_file())

    def test_explicit_missing_word_skill_blocks_instead_of_fallback(self):
        from scripts.autoflow_core import AutoFlowError, detect_office_backend, route_for_direct, route_for_workflow
        with patch("scripts.autoflow_core.load_skill_env", return_value={"WORD_AUTHORING_SKILL": "github:missing"}), patch(
            "scripts.autoflow_core.installed_skills", return_value=[]
        ):
            backend = detect_office_backend()
        self.assertEqual(backend["word_backend"]["selected"], "github:missing")
        self.assertEqual(backend["word_backend"]["status"], "missing")
        self.assertEqual(backend["status"], "blocked")
        with patch("scripts.autoflow_core.load_skill_env", return_value={"WORD_AUTHORING_SKILL": "officecli"}):
            route = route_for_direct("office", "edit", "word")
        self.assertEqual(route["authoring_skill"], "officecli")
        self.assertTrue(any(Path(path).name == "SKILL.md" for path in route["skill_files"]))
        step = {"id": "word", "module": "office", "action": "edit", "format": "word"}
        workflow = {"workflow_id": "test", "steps": [step], "capabilities": {
            "office": {"word_backend": {"selected": "github:gone", "skill_file": "missing/SKILL.md"}}}}
        with self.assertRaisesRegex(AutoFlowError, "no longer installed"):
            route_for_workflow(workflow, {"steps": {"word": {"status": "ready"}}}, "word")


if __name__ == "__main__":
    unittest.main()
