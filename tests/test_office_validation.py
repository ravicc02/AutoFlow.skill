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


def write_docx(path: Path, body_xml: str, section_extra: str = "") -> None:
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
    document = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
  xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <w:body>{body_xml}<w:sectPr>{section_extra}<w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr></w:body>
</w:document>"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("word/document.xml", document)


def paragraph(text: str, drawing: bool = False) -> str:
    visual = "<w:r><w:drawing/></w:r>" if drawing else ""
    return f"<w:p><w:r><w:t>{text}</w:t></w:r>{visual}</w:p>"


def write_improve_fixture(root: Path, document: Path, captions: tuple[str, str] = ("图 1 系统模块结构", "图 2 测试结果分布")) -> dict:
    source = root / "source.docx"
    write_docx(source, paragraph("原始报告草稿"))
    excerpt_opening = "本报告说明本次交付的范围。"
    excerpt_result = "本次共完成 12 项检查，结果见图表。"
    excerpt_revision = "正文已根据记录统一术语。"
    body = (
        paragraph(excerpt_opening)
        + paragraph(excerpt_result)
        + paragraph("结构统计：12 项检查，3 张表，2 张图。")
        + paragraph("number_crosscheck 统计数字为 12。")
        + paragraph("number_crosscheck 表格数量为 3。")
        + paragraph("number_crosscheck 图像数量为 2。")
        + paragraph("图 1 内容为系统模块关系。")
        + paragraph("", drawing=True) + paragraph(captions[0])
        + paragraph("图 2 内容为测试结果分布。")
        + paragraph("", drawing=True) + paragraph(captions[1])
        + paragraph(excerpt_revision)
    )
    write_docx(document, body)
    document_hash = sha256(document.read_bytes()).hexdigest()
    source_hash = sha256(source.read_bytes()).hexdigest()
    number_crosscheck = [
        {"name": "检查项", "value": "12", "locations": ["结果段：12 项", "统计段：12 项"], "evidence_source": "run.log 第 12 项"},
        {"name": "表格数量", "value": "3", "locations": ["统计段：3 张表"], "evidence_source": "report-tables.json 的表清单"},
        {"name": "图像数量", "value": "2", "locations": ["统计段：2 张图"], "evidence_source": "成稿中的图 1、图 2"},
    ]
    figure_audit = [
        {"figure": "图 1", "location": "图 1", "actual_content": "系统模块关系", "caption": captions[0], "assessment": "画面与题注一致", "status": "passed"},
        {"figure": "图 2", "location": "图 2", "actual_content": "测试结果分布", "caption": captions[1], "assessment": "画面与题注一致", "status": "passed"},
    ]
    improve_path = root / "improve.report.json"
    save = {
        "source_document_sha256": source_hash,
        "polished_document_sha256": document_hash,
        "revisions": [{"location": "正文", "before": "原措辞", "after": "正文已根据记录统一术语。", "reason": "统一已记录术语"}],
        "term_table": [{"term": "检查项", "variants": ["测试项"], "locations": ["结果段"]}],
        "number_crosscheck": number_crosscheck,
        "figure_audit": figure_audit,
        "unresolved_items": [],
    }
    improve_path.write_text(json.dumps(save, ensure_ascii=False), encoding="utf-8")
    return {
        "status": "passed",
        "document_sha256": document_hash,
        "improve_report_sha256": sha256(improve_path.read_bytes()).hexdigest(),
        "source_document": str(source.resolve()),
        "improve_report": str(improve_path.resolve()),
        "examples": [
            {"location": "开头", "section": "opening", "excerpt": excerpt_opening, "reason": "准确界定报告内容"},
            {"location": "结果", "section": "result", "excerpt": excerpt_result, "reason": "数字与记录相符"},
            {"location": "本轮改动处", "section": "revision", "excerpt": excerpt_revision, "reason": "反映本轮术语调整"},
        ],
        "number_crosscheck": number_crosscheck,
        "figure_audit": figure_audit,
    }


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

    def run_validator(self, root: Path, document: Path, template: Path | None, plan: dict):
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
                *(["--template", str(template)] if template is not None else []),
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
            good = write_improve_fixture(root, document)
            plan = {"require_word_improvement": True, "require_visual_review": False}
            cases = []
            cases.append((None, "缺少复核对象"))
            cases.append((dict(good, status="failed"), "复核状态失败"))
            cases.append((dict(good, document_sha256="old"), "成稿哈希不符"))
            cases.append((dict(good, examples=[]), "抽核示例不足"))
            cases.append((dict(good, examples=good["examples"][:2]), "少于三条抽核示例"))
            cases.append((dict(good, examples=[dict(good["examples"][0], excerpt="未写进成稿"), *good["examples"][1:]]), "摘录不在成稿"))
            cases.append((dict(good, number_crosscheck=[]), "数字对照缺失"))
            cases.append((dict(good, number_crosscheck=good["number_crosscheck"][:2]), "数字对照少于三项"))
            cases.append((dict(good, figure_audit=[]), "图审计缺失"))
            cases.append((dict(good, figure_audit=good["figure_audit"][:1]), "图审计少于两项"))
            cases.append((dict(good, number_crosscheck=[dict(good["number_crosscheck"][0], locations=[]), *good["number_crosscheck"][1:]]), "数字缺出现位置"))
            cases.append((dict(good, figure_audit=[dict(good["figure_audit"][0], status="failed"), good["figure_audit"][1]]), "图审计状态失败"))
            cases.append((good, "完整复核通过"))
            for review, label in cases:
                with self.subTest(case=label):
                    selected = dict(plan)
                    if review is not None:
                        review = dict(review)
                        if label == "完整复核通过":
                            review["improve_report_sha256"] = sha256(Path(review["improve_report"]).read_bytes()).hexdigest()
                        improve_path = Path(review["improve_report"])
                        report_data = json.loads(improve_path.read_text(encoding="utf-8"))
                        report_data["number_crosscheck"] = review["number_crosscheck"]
                        report_data["figure_audit"] = review["figure_audit"]
                        improve_path.write_text(json.dumps(report_data, ensure_ascii=False), encoding="utf-8")
                        review["improve_report_sha256"] = sha256(improve_path.read_bytes()).hexdigest()
                        selected["word_improvement_review"] = review
                    result, report = self.run_validator(root, document, template, selected)
                    checks = {item["name"]: item["status"] for item in report["checks"]}
                    expected = "passed" if label == "完整复核通过" else "failed"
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
            # 目录域与缓存条目都要有：只放 fldChar 而没有任何 toc 样式条目，
            # 属于「目录域从未生成」，toc_matches_headings 会如实判失败。
            body = (
                '<w:p><w:pPr><w:pStyle w:val="Title"/></w:pPr><w:r><w:t>实验报告</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>1 项目概述</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="toc 1"/></w:pPr><w:r><w:t>1 项目概述</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>1</w:t></w:r></w:p>'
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
            self.assertEqual(checks["toc_matches_headings"]["status"], "passed")

    def test_stale_toc_cache_fails_even_when_toc_field_exists(self):
        # 模板自带的目录缓存原样留在成稿里：域在、条目在，但条目与正文标题不一致。
        # 现实案例：删掉「附录B」但目录仍列它，新增「3.2.1」但目录里没有。
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template, document = root / "template.docx", root / "result.docx"
            stale_body = (
                '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>第1章 概述</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>1.1 背景</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="toc 1"/></w:pPr><w:r><w:t>第1章 概述</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>1</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="toc 1"/></w:pPr><w:r><w:t>附录B 提交前自检清单</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>9</w:t></w:r></w:p>'
                '<w:p><w:r><w:fldChar w:fldCharType="begin"/><w:instrText> TOC \\"1-3\\" </w:instrText><w:fldChar w:fldCharType="end"/></w:r></w:p>'
                + paragraph("我在本次实验中完成了背景梳理。")
            )
            write_docx(template, paragraph("模板"))
            write_docx(document, stale_body)
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False, "require_toc": True})
            result, report = self.run_validator(root, document, template, plan)
            self.assertNotEqual(result.returncode, 0)
            check = {item["name"]: item for item in report["checks"]}["toc_matches_headings"]
            self.assertEqual(check["status"], "failed")
            self.assertIn("附录B", check["evidence"])
            self.assertIn("1.1", check["evidence"])

    def test_footer_reference_loss_fails(self):
        # 页脚文件仍在，但分节不再引用它：正文整段没有页码。
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template, document = root / "template.docx", root / "result.docx"
            footer_ref = '<w:footerReference w:type="default" r:id="rId9"/>'
            write_docx(
                template,
                paragraph("模板正文"),
                section_extra=footer_ref,
            )
            write_docx(document, paragraph("成稿正文"))
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False})
            result, report = self.run_validator(root, document, template, plan)
            self.assertNotEqual(result.returncode, 0)
            check = {item["name"]: item for item in report["checks"]}["footer_references_preserved"]
            self.assertEqual(check["status"], "failed")
            self.assertIn("rId9", check["evidence"])

    def test_table_row_missing_borders_fails(self):
        # 模板骨架表末行不带 tcBorders，按末行克隆的扩展行会整行丢框。
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template, document = root / "template.docx", root / "result.docx"
            bordered = (
                '<w:tc><w:tcPr><w:tcBorders><w:top w:val="single" w:sz="6"/></w:tcBorders></w:tcPr>'
                '<w:p><w:r><w:t>有框</w:t></w:r></w:p></w:tc>'
            )
            unbordered = '<w:tc><w:tcPr/><w:p><w:r><w:t>无框</w:t></w:r></w:p></w:tc>'
            table = (
                "<w:tbl>"
                f"<w:tr>{bordered}{bordered}</w:tr>"
                f"<w:tr>{bordered}{bordered}</w:tr>"
                f"<w:tr>{unbordered}{unbordered}</w:tr>"
                "</w:tbl>"
            )
            write_docx(template, paragraph("模板"))
            write_docx(document, paragraph("我完成了表格整理。") + table)
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False, "preserve_table_structure": False})
            result, report = self.run_validator(root, document, template, plan)
            self.assertNotEqual(result.returncode, 0)
            check = {item["name"]: item for item in report["checks"]}["table_borders_complete"]
            self.assertEqual(check["status"], "failed")
            self.assertIn("rows=[2]", check["evidence"])

    def test_numeric_claim_mismatch_fails(self):
        # 附录标题写「全部 84 项」，编号表实际只有 55 行：数字与产物不符，属确定性错误。
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template, document = root / "template.docx", root / "result.docx"

            def row(entry: str) -> str:
                return f"<w:tr><w:tc><w:p><w:r><w:t>{entry}</w:t></w:r></w:p></w:tc></w:tr>"

            table = (
                "<w:tbl>"
                + row("用例编号")
                + "".join(row(f"TA-{i:02d}") for i in range(1, 4))
                + "</w:tbl>"
            )
            body = (
                '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>附录A 全部测试用例</w:t></w:r></w:p>'
                + paragraph("以下按测试类汇总全部 84 项后端测试的方法名与结论。")
                + table
            )
            write_docx(template, paragraph("模板"))
            write_docx(document, body)
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False,
                         "preserve_table_structure": False, "require_toc": False})
            result, report = self.run_validator(root, document, template, plan)
            self.assertNotEqual(result.returncode, 0)
            check = {item["name"]: item for item in report["checks"]}["numeric_claims_match_tables"]
            self.assertEqual(check["status"], "failed")
            self.assertIn("84", check["evidence"])
            self.assertIn("3", check["evidence"])

    def test_matching_numeric_claim_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template, document = root / "template.docx", root / "result.docx"

            def row(entry: str) -> str:
                return f"<w:tr><w:tc><w:p><w:r><w:t>{entry}</w:t></w:r></w:p></w:tc></w:tr>"

            table = "<w:tbl>" + row("用例编号") + "".join(row(f"TA-{i:02d}") for i in range(1, 4)) + "</w:tbl>"
            body = paragraph("以下汇总全部 3 项后端测试。") + table
            write_docx(template, paragraph("模板"))
            write_docx(document, body)
            plan = self.strict_plan()
            plan.update({"minimum_image_count": 0, "require_caption_pairing": False,
                         "preserve_table_structure": False, "require_toc": False})
            result, report = self.run_validator(root, document, template, plan)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            checks = {item["name"]: item["status"] for item in report["checks"]}
            self.assertEqual(checks["numeric_claims_match_tables"], "passed")

    def test_toc_ignores_heading_levels_outside_default_range(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = root / "result.docx"
            body = (
                heading("项目概述")
                + heading("实现细节", 4)
                + '<w:p><w:pPr><w:pStyle w:val="toc 1"/></w:pPr>'
                '<w:r><w:t>项目概述</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>1</w:t></w:r></w:p>'
                '<w:p><w:r><w:instrText> TOC \\o "1-3" </w:instrText></w:r></w:p>'
            )
            write_docx(document, body)
            result, report = self.run_validator(root, document, None, {"require_visual_review": False})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertEqual(checks["toc_matches_headings"]["status"], "passed")

    def test_mixed_identifier_table_is_not_treated_as_numbered_entries(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = root / "result.docx"
            table = "<w:tbl>" + "".join(
                f"<w:tr><w:tc>{paragraph(text)}</w:tc></w:tr>"
                for text in ("编号", "TA-01", "说明")
            ) + "</w:tbl>"
            write_docx(document, paragraph("以下汇总全部 1 项测试及说明。") + table)
            result, report = self.run_validator(root, document, None, {"require_visual_review": False})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertEqual(checks["numeric_claims_match_tables"]["status"], "passed")

    def test_numeric_claims_with_ambiguous_scope_need_semantic_review(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = root / "result.docx"
            table = "<w:tbl>" + "".join(
                f"<w:tr><w:tc>{paragraph(text)}</w:tc></w:tr>"
                for text in ("编号", "TA-01", "TA-02", "TA-03")
            ) + "</w:tbl>"
            body = (
                heading("总计 12 项功能")
                + paragraph("以下列出全部 3 项测试，覆盖共 2 个角色。")
                + table
            )
            write_docx(document, body)
            result, report = self.run_validator(root, document, None, {"require_visual_review": False})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertEqual(checks["numeric_claims_match_tables"]["status"], "passed")
            self.assertIn("需语义复核", checks["numeric_claims_match_tables"]["evidence"])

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
