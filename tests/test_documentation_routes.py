from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from autoflow_core import route_for_direct


class DocumentationRouteTests(unittest.TestCase):
    def test_local_markdown_links_resolve(self):
        documents = [ROOT / "SKILL.md", ROOT / "README.md", ROOT / "integrations" / "README.md"]
        documents += list((ROOT / "modules").rglob("*.md"))
        documents += list((ROOT / "references").glob("*.md"))
        documents += list((ROOT / "docs" / "prompts").glob("*.md"))
        links = re.compile(r"(?<!!)\[[^]]+\]\(([^)]+)\)")
        for document in documents:
            with self.subTest(document=document.relative_to(ROOT)):
                content = document.read_text(encoding="utf-8")
                for target in links.findall(content):
                    if target.startswith(("http://", "https://", "mailto:", "#")):
                        continue
                    path, _, anchor = target.partition("#")
                    resolved = (document.parent / path).resolve()
                    self.assertTrue(resolved.is_file(), f"{document}: missing {target}")
                    if anchor == "ai-image-size-matrix":
                        self.assertIn("## AI image size matrix", resolved.read_text(encoding="utf-8"))

    def test_all_module_routes_include_existing_guidance(self):
        routes = [("task", "research", None), ("image", "ai", None),
                  ("office", "edit", "word"), ("office", "create", "ppt"),
                  ("office", "fill", "excel"), ("video", "analyze", None),
                  ("package", "assemble", None)]
        for module, action, format_name in routes:
            with self.subTest(module=module, action=action, format=format_name):
                result = route_for_direct(module, action, format_name)
                files = result["module_files"]
                self.assertEqual(files[-1], result["module_file"])
                self.assertTrue(all(Path(path).is_file() for path in files))
                if module == "office":
                    self.assertEqual(Path(files[0]), ROOT / "modules" / "office.md")
                    self.assertEqual(Path(files[1]), ROOT / "modules" / "office" / f"{format_name}.md")
                else:
                    self.assertEqual(files, [result["module_file"]])

    def test_prompt_template_points_to_live_matrix(self):
        template = json.loads((ROOT / "examples" / "prompt_config.TEMPLATE.json").read_text(encoding="utf-8"))
        self.assertIn("references/image-routing-taxonomy.md#ai-image-size-matrix", template["_resolution_comment"])
        for obsolete in ("references/image-parameter-matrix.md", "references/integration-contract.md",
                         "docs/prompts/submission_package_rules.md"):
            self.assertFalse((ROOT / obsolete).exists())

    def test_deliverable_wording_rule_present_and_no_leak(self):
        # 对外表述规范必须存在：按运行结果陈述、禁用降级词、缺材料不停工。
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("对外交付物表述规范", skill)
        self.assertIn("缺材料不停工", skill)
        self.assertIn("不把生成图标为原始取证", skill)
        # 平台规则必须通用：按声明的运行平台核对，而非只写死某一个平台的兼容层。
        self.assertIn("不得用其他平台的运行环境冒充", skill)
        self.assertIn("先确定本次交付声明的运行平台", skill)
        self.assertIn("避免不必要的辅助标签与说明。让布局本身发挥解释作用", (ROOT / "modules" / "task.md").read_text(encoding="utf-8"))

        # 会进入交付物的旧指令必须已改写，残留即视为泄漏。
        deliverable_docs = [
            ROOT / "modules" / "office" / "word.md",
            ROOT / "modules" / "image.md",
            ROOT / "modules" / "image" / "vmware.md",
            ROOT / "docs" / "prompts" / "image_prompt_rules.md",
            ROOT / "references" / "image-routing-taxonomy.md",
        ]
        leak_markers = (
            "统一说明为基于本地真实产物制作",
            "不写成个人实测或指定环境原始截图",
            "统一说明生成配图的来源",
            "示意提示符不代表实际运行账号",
            "生成图不是原始截图",
        )
        for document in deliverable_docs:
            with self.subTest(document=document.relative_to(ROOT)):
                content = document.read_text(encoding="utf-8")
                for marker in leak_markers:
                    self.assertNotIn(marker, content)


if __name__ == "__main__":
    unittest.main()
