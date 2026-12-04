from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from hashlib import sha256
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate_office.py"


def write_docx(path: Path, body_xml: str) -> None:
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
    document = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>{body_xml}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr></w:body>
</w:document>"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("word/document.xml", document)


def paragraph(text: str, drawing: bool = False) -> str:
    visual = "<w:r><w:drawing/></w:r>" if drawing else ""
    return f"<w:p><w:r><w:t>{text}</w:t></w:r>{visual}</w:p>"


def heading(text: str, level: int = 1) -> str:
    return (
        f'<w:p><w:pPr><w:pStyle w:val="Heading{level}"/></w:pPr>'
        f"<w:r><w:t>{text}</w:t></w:r></w:p>"
    )


def write_xlsx(path: Path, cell_texts: list[str]) -> None:
    rows = "".join(
        f'<row r="{i+1}"><c r="A{i+1}" t="inlineStr"><is><t>{text}</t></is></c></row>'
        for i, text in enumerate(cell_texts)
    )
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>"""
    rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""
    workbook = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets>
</workbook>"""
    wb_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>"""
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetData>" + rows + "</sheetData></worksheet>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)


class OfficeValidationTests(unittest.TestCase):
    def test_generated_report_rejects_comments_and_unboxed_code(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            template, raw, clean = (root / name for name in ("template.docx", "raw.docx", "clean.docx"))
            code = '<w:p><w:pPr><w:pStyle w:val="AutoFlowCode"/></w:pPr><w:r><w:t>printf</w:t></w:r></w:p>'
            table = '<w:tbl><w:tr><w:tc>' + code + '</w:tc></w:tr></w:tbl>'
            write_docx(template, paragraph("Template"))
            write_docx(raw, paragraph("Report") + '<w:p><w:commentRangeStart w:id="0"/><w:commentRangeEnd w:id="0"/></w:p>' + code)
            result, report = self.run_validator(root, raw, template, {"expected_code_blocks": 1})
            self.assertNotEqual(result.returncode, 0)
            checks = {check["name"]: check["status"] for check in report["checks"]}
            self.assertEqual(checks["no_review_comments"], "failed")
            self.assertEqual(checks["code_blocks_in_single_cell_tables"], "failed")
            write_docx(raw, paragraph("Report") + '<w:p><w:commentRangeStart w:id="0"/></w:p>' + table)
            subprocess.run([sys.executable, str(ROOT / "scripts" / "clean_docx_comments.py"), str(raw), str(clean)], check=True)
            result, report = self.run_validator(root, clean, template, {"expected_code_blocks": 1})
            checks = {check["name"]: check["status"] for check in report["checks"]}
            for key in ("no_review_comments", "code_blocks_in_single_cell_tables", "table_structure_preserved"):
                self.assertEqual(checks[key], "passed")

    def run_validator(self, root: Path, document: Path, template: Path, plan: dict):
        plan_path = root / "office-plan.json"
        report_path = root / "office-validation.json"
        plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--document",
                str(document),
                "--format",
                "word",
                "--template",
                str(template),
                "--plan",
                str(plan_path),
                "--report",
                str(report_path),
            ],
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
        )
        return result, json.loads(report_path.read_text(encoding="utf-8"))

    def test_required_word_improvement_must_review_actual_final_text(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template, document = root / "template.docx", root / "result.docx"
            write_docx(template, paragraph("模板"))
            excerpt = "我们把下单和扣库存放进同一个事务，避免只成功一半。"
            write_docx(document, paragraph(excerpt))
            plan = {"require_word_improvement": True, "require_visual_review": False}
            good = {
                "status": "passed", "document_sha256": sha256(document.read_bytes()).hexdigest(),
                "examples": [{"location": "订单设计", "excerpt": excerpt, "reason": "说明设计取舍，而非机械加主语。"}],
            }
            for review, expected in (
                (None, "failed"),
                (dict(good, status="failed"), "failed"),
                (dict(good, document_sha256="old"), "failed"),
                (dict(good, examples=[]), "failed"),
                (dict(good, examples=[dict(good["examples"][0], excerpt="未写进成稿")]), "failed"),
                (good, "passed"),
            ):
                with self.subTest(review=review):
                    result, report = self.run_validator(root, document, template, dict(plan, word_improvement_review=review))
                    checks = {item["name"]: item["status"] for item in report["checks"]}
                    self.assertEqual(checks["word_improvement_review"], expected)
                    self.assertEqual(result.returncode == 0, expected == "passed")

    def strict_plan(self):
        return {
            "$schema": "autoflow/office-plan/1.0",
            "minimum_image_count": 1,
            "require_caption_pairing": True,
            "require_lead_in": True,
            "require_analysis_after_caption": True,
            "require_sequential_captions": True,
            "preserve_section_settings": True,
            "preserve_table_structure": True,
            "require_toc_if_template_has_toc": True,
            "require_student_voice": True,
            "require_visual_review": True,
            "student_voice_review": {"status": "passed", "evidence": "Student narration sampled"},
            "visual_review": {"status": "passed", "evidence": "All rendered pages inspected"},
        }

    def test_strict_template_report_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = root / "template.docx"
            document = root / "result.docx"
            body = "".join(
                [
                    paragraph("下面展示我的系统运行结果。"),
                    paragraph("", drawing=True),
                    paragraph("图1 系统运行结果"),
                    paragraph("从图中可以看出我开发的系统功能运行正常。"),
                ]
            )
            write_docx(template, body)
            write_docx(document, body)
            result, report = self.run_validator(root, document, template, self.strict_plan())
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(report["overall_pass"])
            self.assertEqual(report["metrics"]["document_images"], 1)
            self.assertEqual(report["metrics"]["captions"], 1)

    def test_placeholder_and_missing_caption_fail(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = root / "template.docx"
            document = root / "result.docx"
            template_body = paragraph("模板正文")
            output_body = paragraph("请在此处填写 {{student_name}}") + paragraph("", drawing=True)
            write_docx(template, template_body)
            write_docx(document, output_body)
            result, report = self.run_validator(root, document, template, self.strict_plan())
            self.assertNotEqual(result.returncode, 0)
            failed = {item["name"] for item in report["checks"] if item["status"] == "failed"}
            self.assertIn("no_unresolved_placeholders", failed)
            self.assertIn("figure_caption_pairing", failed)

    def test_format_instructions_reviewed_not_hard_failed(self):
        # R4：模板指令/示例残留由 Agent 判断，脚本只给 template_instruction_review 线索（info），不阻断。
        for body in (
            paragraph("格式要求：正文使用宋体小四。") + paragraph("这是我在课程中完成的学习总结正文。"),
        ):
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                template = root / "template.docx"
                document = root / "result.docx"
                write_docx(template, paragraph("课程报告模板"))
                write_docx(document, body)
                plan = self.strict_plan()
                plan.update({"minimum_image_count": 0, "require_caption_pairing": False})
                result, report = self.run_validator(root, document, template, plan)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                checks = {item["name"]: item for item in report["checks"]}
                self.assertEqual(checks["template_instruction_review"]["status"], "info")

    def test_complex_word_plan_requires_title_heading_and_toc_field(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = root / "template.docx"
            document = root / "result.docx"
            body = (
                '<w:p><w:pPr><w:pStyle w:val="Title"/></w:pPr><w:r><w:t>实验报告</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>1 项目概述</w:t></w:r></w:p>'
                '<w:p><w:r><w:fldChar w:fldCharType="begin"/><w:instrText> TOC \\"1-3\\" </w:instrText><w:fldChar w:fldCharType="end"/></w:r></w:p>'
                + paragraph("我在本次实验中完成了项目概述与结果整理。")
            )
            write_docx(template, body)
            write_docx(document, body)
            plan = self.strict_plan()
            plan.update(
                {
                    "minimum_image_count": 0,
                    "require_caption_pairing": False,
                    "require_title": True,
                    "minimum_heading_count": 1,
                    "require_toc": True,
                }
            )
            result, report = self.run_validator(root, document, template, plan)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertEqual(checks["title_style_present"]["status"], "passed")
            self.assertEqual(checks["heading_styles_present"]["status"], "passed")
            self.assertEqual(checks["toc_field_present"]["status"], "passed")


    def test_first_person_report_review_clean(self):
        # R5：人称/语气是语义判断，脚本只给线索；第一人称正文下两条线索应显示「未命中」。
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = root / "template.docx"
            document = root / "result.docx"
            write_docx(template, paragraph("课程报告模板"))
            write_docx(document, paragraph("我在本次实验中完成了环境搭建与结果分析。"))
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False})
            result, report = self.run_validator(root, document, template, plan)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertEqual(checks["first_person_review"]["status"], "info")
            self.assertNotIn("no first-person", checks["first_person_review"]["evidence"])
            self.assertEqual(checks["student_third_person_review"]["status"], "info")
            self.assertIn("none", checks["student_third_person_review"]["evidence"])

    def test_third_person_and_missing_first_person_are_advisory(self):
        # R5：第三人称引用学生、缺少第一人称都只是线索，不再硬判失败。
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = root / "template.docx"
            document = root / "result.docx"
            write_docx(template, paragraph("课程报告模板"))
            write_docx(document, paragraph("该学生完成了实验，作者本人负责结果整理。"))
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False})
            result, report = self.run_validator(root, document, template, plan)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertEqual(checks["student_third_person_review"]["status"], "info")
            self.assertNotIn("none", checks["student_third_person_review"]["evidence"])

    def test_empty_slot_note_is_advisory(self):
        # R7：空槽占位说明由 Agent 判断，脚本只给 empty_slot_note_review 线索，不阻断。
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = root / "template.docx"
            document = root / "result.docx"
            write_docx(template, paragraph("课程报告模板"))
            write_docx(document, paragraph("我完成了实验。此处信息缺失，待补充。"))
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False})
            result, report = self.run_validator(root, document, template, plan)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertEqual(checks["empty_slot_note_review"]["status"], "info")
            self.assertNotIn("none", checks["empty_slot_note_review"]["evidence"])

    def test_blank_slot_paragraph_has_no_note_clue(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = root / "template.docx"
            document = root / "result.docx"
            write_docx(template, paragraph("课程报告模板"))
            write_docx(document, paragraph("我完成了实验环境搭建。") + paragraph(""))
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False})
            result, report = self.run_validator(root, document, template, plan)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertEqual(checks["empty_slot_note_review"]["status"], "info")
            self.assertIn("none", checks["empty_slot_note_review"]["evidence"])

    def test_na_cell_is_not_treated_as_empty_slot_note(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = root / "template.docx"
            document = root / "result.docx"
            write_docx(template, paragraph("课程报告模板"))
            write_docx(document, paragraph("我的实验数据见附表：N/A 表示该项不适用。"))
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False})
            result, report = self.run_validator(root, document, template, plan)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertIn("none", checks["empty_slot_note_review"]["evidence"])


    def test_delivery_note_labels_are_advisory_only(self):
        # R2/R3：辅助标签与平台归属由 Agent 判断，脚本只产出 status=info 的提示线索，不阻断交付。
        # 即便稿件含明显 localhost 地址与 WSL 字样，整体仍可 returncode 0；
        # 但必须产出 delivery_note_review 线索，并在 evidence 中列出候选段落供 Agent 复核。
        bad = "我运行于 Ubuntu，内核 6.6.87.2-microsoft-standard-WSL2，并在 https://localhost:8443 登录。"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = root / "template.docx"
            document = root / "result.docx"
            write_docx(template, paragraph("课程报告模板"))
            write_docx(document, paragraph("我完成了系统部署。" + bad))
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False})
            result, report = self.run_validator(root, document, template, plan)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            by_name = {item["name"]: item for item in report["checks"]}
            self.assertIn("delivery_note_review", by_name)
            review = by_name["delivery_note_review"]
            self.assertEqual(review["status"], "info")
            self.assertIn("localhost", review["evidence"])

    def test_outline_is_advisory_and_flags_copied_guidebook(self):
        # R1：目录是否照搬清单由 Agent 判断。脚本只给 status=info 线索：
        # 照搬清单时线索应显示高同名占比与证据类标题，但不阻断交付。
        guide = ["1 项目概述", "2 Linux 环境与需求", "3 系统设计", "4 运行证据",
                 "5 测试与结果", "6 安全、问题与总结", "附录"]
        copied = "".join(heading(item) for item in guide) + paragraph("我完成了系统部署。")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = root / "template.docx"
            document = root / "result.docx"
            write_docx(template, paragraph("课程报告模板"))
            write_docx(document, copied)
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False,
                         "guidebook_outline": guide})
            result, report = self.run_validator(root, document, template, plan)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            review = {item["name"]: item for item in report["checks"]}["outline_review"]
            self.assertEqual(review["status"], "info")
            self.assertIn("运行证据", review["evidence"])

    def test_platform_markers_are_advisory_only(self):
        # R2：平台归属是语义判断。无论正文含 WSL 还是 Windows 字样，脚本都不判失败，
        # 只由 delivery_note_review 线索提示 Agent 按声明的平台复核。
        for text in (
            "运行于 Ubuntu 24.04，内核 6.6.87.2-microsoft-standard-WSL2。",
            "我在 Windows 桌面客户端完成配置。",
        ):
            with self.subTest(text=text):
                with tempfile.TemporaryDirectory() as temp:
                    root = Path(temp)
                    template = root / "template.docx"
                    document = root / "result.docx"
                    write_docx(template, paragraph("课程报告模板"))
                    write_docx(document, paragraph("我完成了系统部署。" + text))
                    plan = self.strict_plan()
                    plan.update({"minimum_image_count": 0, "require_caption_pairing": False})
                    result, report = self.run_validator(root, document, template, plan)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    statuses = {item["name"]: item["status"] for item in report["checks"]}
                    self.assertEqual(statuses.get("delivery_note_review"), "info")

    def test_excel_branch_empty_slot_note_is_advisory(self):
        # R7：无论 word/ppt/excel，空槽占位说明都只给线索，不阻断。
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = root / "result.xlsx"
            write_xlsx(document, ["我在分析数据。待补充"])
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False})
            report_path = root / "office-validation.json"
            plan_path = root / "office-plan.json"
            plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable, str(SCRIPT),
                    "--document", str(document),
                    "--format", "excel",
                    "--plan", str(plan_path),
                    "--report", str(report_path),
                ],
                text=True, encoding="utf-8", errors="replace", capture_output=True, check=False,
            )
            report = json.loads(report_path.read_text(encoding="utf-8"))
            checks = {item["name"]: item for item in report["checks"]}
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(checks["empty_slot_note_review"]["status"], "info")
            self.assertNotIn("none", checks["empty_slot_note_review"]["evidence"])

if __name__ == "__main__":
    unittest.main()
