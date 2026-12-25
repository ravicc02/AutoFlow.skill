from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from hashlib import sha256 as hashlib_sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from validate_office import inspect_docx, word_improvement_review  # noqa: E402


def write_docx(path: Path, text: str, *, drawings: int = 2) -> None:
    runs = f"<w:r><w:t>{text}</w:t></w:r>" + "<w:r><w:drawing/></w:r>" * drawings
    document = (
        '<?xml version="1.0" encoding="UTF-8"?><w:document '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p>{runs}</w:p><w:sectPr/></w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?><Types '
        'xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("word/document.xml", document)


def sha256(path: Path) -> str:
    digest = hashlib_sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


class ImproveAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.document = self.root / "polished.docx"
        self.source = self.root / "source.docx"
        self.report = self.root / "improve.report.json"
        write_docx(self.document, "开头内容。结果包含 12 项。图 1 系统模块结构。图 2 测试结果分布。本轮改动完成。")
        write_docx(self.source, "原始初稿内容。")
        self.numbers = [
            {"name": "检查项", "value": "12", "locations": ["结果段：12 项"], "evidence_source": "run.log 第 12 项"},
            {"name": "表格数", "value": "3", "locations": ["统计段：3 张表"], "evidence_source": "tables.json 表清单"},
            {"name": "图数", "value": "2", "locations": ["统计段：2 张图"], "evidence_source": "成稿图清单"},
        ]
        self.figures = [
            {"figure": "图 1", "location": "第 2 页", "actual_content": "系统模块关系", "caption": "图 1 系统模块结构", "assessment": "画面内容与题注一致", "status": "passed"},
            {"figure": "图 2", "location": "第 3 页", "actual_content": "测试结果分布", "caption": "图 2 测试结果分布", "assessment": "画面内容与题注一致", "status": "passed"},
        ]
        self.save_report()
        self.review = {
            "status": "passed",
            "document_sha256": sha256(self.document),
            "source_document": str(self.source.resolve()),
            "improve_report": str(self.report.resolve()),
            "examples": [
                {"location": "开头", "section": "opening", "excerpt": "开头内容。", "reason": "确认开头表述"},
                {"location": "结果与结论", "section": "result", "excerpt": "结果包含 12 项。", "reason": "核对结果与数字"},
                {"location": "本轮改动处", "section": "revision", "excerpt": "本轮改动完成。", "reason": "回读本轮修改"},
            ],
            "number_crosscheck": self.numbers,
            "figure_audit": self.figures,
        }

    def tearDown(self):
        self.temp.cleanup()

    def save_report(self, **overrides):
        payload = {
            "source_document_sha256": sha256(self.source),
            "polished_document_sha256": sha256(self.document),
            "revisions": [{"location": "正文", "before": "旧句", "after": "新句", "reason": "表达清楚"}],
            "term_table": [{"term": "检查项", "variants": ["测试项"], "locations": ["结果段"]}],
            "number_crosscheck": self.numbers if hasattr(self, "numbers") else [],
            "figure_audit": self.figures if hasattr(self, "figures") else [],
            "unresolved_items": [],
        }
        payload.update(overrides)
        self.report.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def check(self, review=None):
        plan = {"word_improvement_review": self.review if review is None else review}
        return word_improvement_review(plan, inspect_docx(self.document)["paragraphs"], sha256(self.document))

    def test_missing_improve_report_fails(self):
        self.report.unlink()
        passed, evidence = self.check()
        self.assertFalse(passed)
        self.assertIn("无法读取", evidence)

    def test_source_and_polished_hash_mismatch_fail(self):
        self.save_report(source_document_sha256="wrong")
        passed, evidence = self.check()
        self.assertFalse(passed)
        self.assertIn("source_document_sha256", evidence)
        self.save_report(polished_document_sha256="wrong")
        passed, evidence = self.check()
        self.assertFalse(passed)
        self.assertIn("polished_document_sha256", evidence)

    def test_examples_fewer_than_three_fail(self):
        passed, evidence = self.check(dict(self.review, examples=self.review["examples"][:2]))
        self.assertFalse(passed)
        self.assertIn("至少 3 条", evidence)

    def test_number_crosscheck_missing_or_under_three_fails(self):
        for entries in (None, self.numbers[:2]):
            review = dict(self.review)
            if entries is None:
                review.pop("number_crosscheck")
            else:
                review["number_crosscheck"] = entries
            passed, evidence = self.check(review)
            self.assertFalse(passed)
            self.assertIn("number_crosscheck", evidence)

    def test_figure_audit_missing_or_under_two_fails(self):
        for entries in (None, self.figures[:1]):
            review = dict(self.review)
            if entries is None:
                review.pop("figure_audit")
            else:
                review["figure_audit"] = entries
            passed, evidence = self.check(review)
            self.assertFalse(passed)
            self.assertIn("figure_audit", evidence)

    def rebuild_with_images(self, drawings: int, figure_count: int, number_count: int):
        """重建成稿（drawings 张图、图注齐全）与对应复核记录，用于抽样缩放测试。"""
        captions = [f"图{i} 操作界面{i}" for i in range(1, figure_count + 1)]
        text = (
            "开头内容。结果包含 12 项。本轮改动完成。" + "。".join(captions) + "。"
        )
        write_docx(self.document, text, drawings=drawings)
        self.figures = [
            {"figure": f"图{i}", "location": f"第 {i + 1} 页", "actual_content": f"操作界面{i}",
             "caption": captions[i - 1], "assessment": "画面内容与题注一致", "status": "passed"}
            for i in range(1, figure_count + 1)
        ]
        self.numbers = [
            {"name": f"结构性数字{i}", "value": str(i), "locations": [f"正文第{i}处"],
             "evidence_source": f"run.log 第 {i} 项"}
            for i in range(1, number_count + 1)
        ]
        self.save_report()
        return dict(self.review, document_sha256=sha256(self.document),
                    number_crosscheck=self.numbers, figure_audit=self.figures)

    def test_figure_audit_scales_with_image_total(self):
        # 10 张图要求 figure_audit >= max(2, ceil(10*0.5)) = 5，只核 2 张必须失败。
        review = self.rebuild_with_images(drawings=10, figure_count=2, number_count=3)
        passed, evidence = self.check(review)
        self.assertFalse(passed)
        self.assertIn("figure_audit 至少 5 张", evidence)
        review = self.rebuild_with_images(drawings=10, figure_count=5, number_count=3)
        passed, evidence = self.check(review)
        self.assertTrue(passed, evidence)
        self.assertIn("图 5 张", evidence)

    def test_number_crosscheck_scales_with_image_total(self):
        # 20 张图要求数字核对 >= max(3, ceil(20*0.25)) = 5，只核 3 项必须失败。
        review = self.rebuild_with_images(drawings=20, figure_count=10, number_count=3)
        passed, evidence = self.check(review)
        self.assertFalse(passed)
        self.assertIn("number_crosscheck 至少 5 个", evidence)
        review = self.rebuild_with_images(drawings=20, figure_count=10, number_count=5)
        passed, evidence = self.check(review)
        self.assertTrue(passed, evidence)
        self.assertIn("数字 5 项；图 10 张", evidence)

    def test_complete_report_passes(self):
        passed, evidence = self.check()
        self.assertTrue(passed, evidence)
        self.assertIn("数字 3 项；图 2 张", evidence)


if __name__ == "__main__":
    unittest.main()
