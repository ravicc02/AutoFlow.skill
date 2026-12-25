from __future__ import annotations

import json
import re
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from autoflow_core import MODULE_ACTIONS, OFFICE_FORMATS, load_recipe, route_for_direct, route_for_workflow, validate_workflow_definition


class HTMLReferences(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.anchors = set()

    def handle_starttag(self, tag, attributes):
        for key, value in attributes:
            if key == "id" or (key == "name" and tag == "a"):
                self.anchors.add(value)
            elif key in {"href", "src"} and value:
                self.links.append(value)


def markdown_body(text):
    body = []
    fence = ""
    for line in text.splitlines():
        match = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if not fence:
            if match:
                fence = match[1]
            else:
                body.append(line)
        elif match and match[1].startswith(fence) and not match[2].strip():
            fence = ""
    return "\n".join(body)


def anchors(path):
    text = path.read_text(encoding="utf-8-sig")
    parser = HTMLReferences()
    if path.suffix.lower() == ".html":
        parser.feed(text)
        return parser.anchors
    text = markdown_body(text)
    parser.feed(text)
    slugs = set(parser.anchors)
    for heading in re.findall(r"(?m)^ {0,3}#{1,6}[ \t]+(.+?)\s*#*\s*$", text):
        plain = re.sub(r"!?\[([^]]+)\]\([^)]+\)", r"\1", heading)
        slug = re.sub(r"[^\w -]", "", plain.lower()).strip().replace(" ", "-")
        candidate = slug
        index = 1
        while candidate in slugs:
            candidate = f"{slug}-{index}"
            index += 1
        slugs.add(candidate)
    return slugs


def targets(document):
    text = document.read_text(encoding="utf-8-sig")
    parser = HTMLReferences()
    if document.suffix.lower() == ".html":
        parser.feed(text)
        return parser.links
    body = re.sub(r"(?<!`)(`+)(?!`)[^\n]*?\1(?!`)", "", markdown_body(text))
    parser.feed(body)
    inline = re.findall(r"\]\(\s*(<[^>]+>|[^\s)]+)", body)
    definitions = re.findall(r"(?m)^ {0,3}\[[^]\n]+\]:[ \t]*(<[^>]+>|[^\s]+)", body)
    return [item.strip("<>") for item in inline + definitions] + parser.links


class DocumentationRouteTests(unittest.TestCase):
    def assert_document(self, absolute_target):
        file, _, anchor = absolute_target.partition("#")
        document = Path(file)
        self.assertTrue(document.is_file(), absolute_target)
        if anchor:
            self.assertIn(unquote(anchor), anchors(document), absolute_target)

    def test_local_links_and_anchors_resolve(self):
        documents = list(ROOT.glob("*.md"))
        for folder in ("modules", "references", "examples", "display", "integrations", ".github"):
            documents.extend((ROOT / folder).rglob("*.md"))
        for document in documents:
            for target in targets(document):
                url = urlsplit(target)
                if url.scheme or url.netloc:
                    continue
                with self.subTest(document=document.relative_to(ROOT), target=target):
                    raw_path = unquote(url.path)
                    path = (document.parent / raw_path).resolve() if raw_path else document
                    self.assertTrue(path.exists(), f"链接目标不存在：{path}")
                    if url.fragment and path.suffix.lower() in {".md", ".html"}:
                        fragment = unquote(url.fragment)
                        self.assertIn(fragment, anchors(path))

    def assert_route(self, route, module, action, format_name=None, *, github_discovery=False):
        module_files = [ROOT / "modules" / f"{module}.md"]
        if module == "office" and action == "improve":
            module_files = [ROOT / "modules" / "improve.md"]
        elif format_name:
            module_files.append(ROOT / "modules" / "office" / f"{format_name}.md")
        primary = module_files[-1]
        if format_name == "word" and action != "improve":
            module_files.append(ROOT / "modules" / "improve.md")
        self.assertEqual(route["module_files"], [str(path) for path in module_files])
        if format_name == "word":
            self.assertIn(str(ROOT / "modules" / "improve.md"), route["module_files"])
        self.assertEqual(route["module_file"], str(primary))
        for path in module_files:
            self.assert_document(str(path))
        self.assertEqual(route["action"], action)
        expected_anchors = {
            "execute": "实操与取证", "build": "开发与选源",
            "research": "开发与选源" if github_discovery else "动作", "compute": "动作",
            "ai": "生图规范", "capture": "网页采集", "diagram": "dsl-结构图", "chart": "数据图表",
            "assemble": "action",
        }
        for route_action in route["actions"]:
            anchor = "actions" if module == "video" else "" if module == "office" else expected_anchors[route_action]
            expected = (
                str(ROOT / "modules" / "improve.md")
                if module == "office" and route_action == "improve"
                else str(primary) + (f"#{anchor}" if anchor else "")
            )
            self.assertEqual(route["action_docs"][route_action], expected)
            self.assert_document(expected)

    def test_all_direct_actions_and_office_formats_route_to_exact_docs(self):
        with patch("autoflow_core.workflow_capabilities", return_value={
            "office": {"status": "available"}, "video": {"status": "available"}, "image": {"actions": {}}
        }):
            for module, actions in MODULE_ACTIONS.items():
                for action in actions:
                    formats = ["word"] if module == "office" and action == "improve" else sorted(OFFICE_FORMATS) if module == "office" else [None]
                    for format_name in formats:
                        with self.subTest(module=module, action=action, format=format_name):
                            result = route_for_direct(module, action, format_name)
                            self.assertFalse(result["workflow_files_created"])
                            self.assertEqual(result["stop_gates"], [])
                            self.assert_route(result, module, action, format_name)

    def test_ai_routes_require_agent_review_between_structure_and_generation(self):
        backend = {"image": {"actions": {"ai": {"status": "available"}}}}
        step = {"id": "images", "module": "image", "action": "ai"}
        with patch("autoflow_core.workflow_capabilities", return_value=backend):
            direct = route_for_direct("image", "ai")
        managed = route_for_workflow({"steps": [step], "capabilities": backend}, {}, "images")
        for route in (direct, managed):
            path, anchor = route["action_docs"]["ai"].split("#")
            section = Path(path).read_text(encoding="utf-8").split(f"## {anchor}\n", 1)[1].split("\n## ", 1)[0]
            steps = ["--mode structure", "质检提示词", "[提示词结构规范](#提示词结构规范)",
                     "逐图自检", "未检查或未通过不得生图", "env-check --json", "generate_images.py", "成图检查"]
            positions = [section.index(label) for label in steps]
            self.assertEqual(positions, sorted(positions))
            self.assertIn("### 提示词结构规范", section)

    def test_capture_route_exposes_the_only_entrypoint_in_both_modes(self):
        policy = ROOT / "scripts" / "capture_frontend_screenshots.py"
        backend = {"image": {"actions": {"capture": {"status": "available", "files": [str(policy)]}}}}
        step = {"id": "pages", "module": "image", "action": "capture"}
        with patch("autoflow_core.workflow_capabilities", return_value=backend):
            direct = route_for_direct("image", "capture")
        managed = route_for_workflow({"steps": [step], "capabilities": backend}, {}, "pages")
        for route in (direct, managed):
            self.assertEqual(route["capture"]["entrypoint"], str(policy))
            self.assertFalse(route["capture"]["allow_backend_substitution"])
        self.assertFalse(direct["capture"]["receipt_required"])
        self.assertTrue(managed["capture"]["receipt_required"])

    def test_every_recipe_has_only_its_own_steps_and_routes_to_exact_docs(self):
        # 对照配方的初始动作、直接依赖和后置审批，不把可选素材当必需。
        steps = {
            "source": ("task", "research", None, [], "source"),
            "build": ("task", "build", None, ["source"], None),
            "execute": ("task", "execute", None, [], None),
            "image": ("image", "ai", None, ["execute"], "visual"),
            "word": ("office", "create", "word", [], None),
            "ppt": ("office", "create", "ppt", [], "visual"),
            "video": ("video", "create", None, [], "visual"),
            "package": ("package", "assemble", None, [], None),
            "task": ("task", "execute", None, [], None),
        }
        recipes = {
            "custom": {"task": None},
            "document": {"word": None},
            "presentation": {"ppt": None},
            # lab-report: image gate_after visual (样例/配图审批在 office 步前) + word gate_after visual (成稿审批在打包前)
            "lab-report": {"execute": None, "image": None, "word": (["image"], "fill", "visual"), "package": (["word"], None)},
            "report-and-slides": {"word": None, "ppt": None, "package": (["word", "ppt"], None)},
            "project-delivery": {"source": None, "build": None, "package": (["build"], None)},
            "project-and-report": {"source": None, "build": None, "word": (["build"], None), "package": (["build", "word"], None)},
            "project-report-and-slides": {"source": None, "build": None, "word": (["build"], None), "ppt": (["build"], None), "package": (["build", "word", "ppt"], None)},
            "video-delivery": {"video": None, "package": (["video"], None)},
        }
        self.assertEqual(set(recipes), {path.stem for path in (ROOT / "recipes").glob("*.json")})
        capabilities = {"office": {"status": "available"}, "video": {"status": "available"}, "image": {"actions": {}}}
        for name, expected_steps in recipes.items():
            recipe = load_recipe(name)
            workflow = {"$schema": "autoflow/1.0", "schema_version": "1.0", "capabilities": capabilities,
                        "steps": recipe["steps"]}
            validate_workflow_definition(workflow)
            self.assertEqual([step["id"] for step in recipe["steps"]], list(expected_steps), name)
            for step in recipe["steps"]:
                step_id = step["id"]
                with self.subTest(recipe=name, step=step_id):
                    module, action, format_name, needs, gate = steps[step_id]
                    if expected_steps[step_id]:
                        override = expected_steps[step_id]
                        needs, action_override = override[0], override[1]
                        if len(override) > 2:
                            gate = override[2]
                        action = action_override or action
                    self.assertEqual(step["needs"], needs)
                    self.assertEqual(step.get("gate_after"), gate)
                    if module == "office" and format_name == "word" and action != "improve":
                        self.assertIn("improve.report", step["outputs"])
                    route = route_for_workflow(workflow, {}, step_id)
                    self.assertEqual(route["actions"], [action])
                    self.assert_route(route, module, action, format_name, github_discovery=step_id == "source")

    def test_managed_interaction_rules_keep_visual_approval_and_recovery_gates(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        task = (ROOT / "modules" / "task.md").read_text(encoding="utf-8")
        image = (ROOT / "modules" / "image.md").read_text(encoding="utf-8")
        word = (ROOT / "modules" / "office" / "word.md").read_text(encoding="utf-8")
        gates = (ROOT / "references" / "stop-gates.md").read_text(encoding="utf-8")
        self.assertIn("批准前只做只读探查", skill)
        self.assertIn("写入或副作用，须先纳入计划", task)
        self.assertIn("If the user selects or changes only one property", gates)
        self.assertIn("未批准的阶段不得触发其下游步骤", gates)
        self.assertIn("对参数的选择只更新该参数", image)
        self.assertIn("质量修订遵循计划中声明的尝试预算", image)
        self.assertIn("按验收风险选择有代表性的样例", image)
        self.assertIn("用户说「停」时立即停止启动新操作", skill)
        self.assertIn("在源文件副本或可回滚副本上先做预演", word)

    def test_prompt_template_points_to_live_matrix(self):
        template = json.loads((ROOT / "examples" / "prompt_config.TEMPLATE.json").read_text(encoding="utf-8"))
        self.assertIn("modules/image.md#ai-image-size-matrix", template["_resolution_comment"])
        self.assert_document(str(ROOT / "modules" / "image.md") + "#ai-image-size-matrix")

    def test_report_and_image_rules_do_not_leak_into_other_formats(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("VMware", skill)
        word = ROOT / "modules" / "office" / "word.md"
        self.assertIn("生成后自动润色", word.read_text(encoding="utf-8"))
        improve = ROOT / "modules" / "improve.md"
        self.assertIn("七级工序必须严格按序", improve.read_text(encoding="utf-8"))
        office = (ROOT / "modules" / "office.md").read_text(encoding="utf-8")
        self.assertIn("PPT 与 Excel 不调用此模块", office)
        for file in ("office.md", "office/ppt.md", "office/excel.md", "image.md"):
            with self.subTest(file=file):
                text = (ROOT / "modules" / file).read_text(encoding="utf-8")
                self.assertNotIn("AutoFlowCode", text)
                self.assertNotIn("正文先润色再填入 Word", text)


if __name__ == "__main__":
    unittest.main()
