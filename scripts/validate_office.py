from __future__ import annotations

import argparse
import hashlib
import json
import math
import posixpath
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from clean_docx_comments import MARKERS, WML, comment_part


SCHEMA = "autoflow/office-validation/1.0"
OFFICE_FORMATS = {"word", "ppt", "excel"}
FORMAT_SUFFIX = {"word": ".docx", "ppt": ".pptx", "excel": ".xlsx"}
WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DRAWINGML_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
SPREADSHEET_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
PRESENTATION_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
W = f"{{{WORD_NS}}}"
A = f"{{{DRAWINGML_NS}}}"
S = f"{{{SPREADSHEET_NS}}}"
P = f"{{{PRESENTATION_NS}}}"
REL = f"{{{REL_NS}}}"
# 页眉页脚引用上的 r:id；该属性在 Relationships 命名空间而非 wordprocessingml 命名空间。
R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PLACEHOLDER_PATTERNS = (
    re.compile(r"\{\{[^{}]+\}\}"),
    re.compile(r"\[(?:TODO|TBD)\]", re.IGNORECASE),
    re.compile(r"(?:请在此处填写|此处替换|示例内容|样例内容|占位符)"),
    re.compile(r"Update field to see table of contents", re.IGNORECASE),
)
FORMAT_INSTRUCTION_PATTERNS = (
    re.compile(r"(?:字号要求|字体要求|行距要求|格式要求|页边距要求)"),
    re.compile(r"(?:请使用|请设置).{0,12}(?:字号|字体|行距|页边距)"),
)
AGENT_VOICE_PATTERNS = (
    re.compile(r"\b(?:agent|assistant|claude|chatgpt)\b", re.IGNORECASE),
    re.compile(r"(?:我已经为你|根据你的要求生成|作为AI|作为人工智能)"),
)
# Notes left in a slot that should have been left empty ("TBD", "待补充", "信息缺失").
# These are rejected because the fill rules forbid explaining an empty slot.
EMPTY_SLOT_NOTE_PATTERNS = (
    re.compile(r"\b(?:TBD|TODO)\b"),
    re.compile(r"(?:待补充|待填写|待完善|待确认|待定)"),
    re.compile(r"(?:此处|这里|该项|此栏).{0,6}(?:缺失|空缺|待补|未提供|无法确定)"),
    re.compile(r"(?:信息|内容|数据)(?:缺失|暂缺|未提供|无法获取|无法确定)"),
)
# Third-person reference to the reporting student. The report must use first person.
# Only explicit reference to the student is flagged; generic third person stays valid.
STUDENT_THIRD_PERSON_PATTERNS = (
    re.compile(r"(?:该|本|此)(?:名)?学生"),
    re.compile(r"作者本人"),
    re.compile(r"\b(?:the|this|that|a)\s+student\b", re.IGNORECASE),
)
# Evidence that the report is narrated in the student's own first person.
STUDENT_FIRST_PERSON_PATTERNS = (
    re.compile(r"(?:我|本人)"),
    re.compile(r"\b(?:I|my|me|mine)\b"),
)
# 交付侧辅助标签的**脚本兜底**：仅匹配字面 localhost URL 与「访问地址：」这类明确标签。
# 是否属于「辅助标签」需要看它在句中承担的角色（真实回环配置属业务内容），
# 这一判断由 Agent 依 R3 执行；脚本只拦字面兜底，并可通过计划 `forbidden_phrases` 补充。
DELIVERY_LABEL_PATTERNS = (
    re.compile(r"https?://localhost[:/\d]", re.IGNORECASE),
    re.compile(r"(?:访问地址|测试地址|接口地址)\s*[:：]", re.IGNORECASE),
)
# 内部口径词：制作过程的术语不应出现在交付正文里（120 test 实测「指导书独立图片对象」
# 被写进正文）。命中即硬失败；plan.internal_terms 可追加，
# plan.allow_internal_terms=true 可整体关闭（例如报告本身在讨论写作规范时）。
DEFAULT_INTERNAL_TERMS = (
    "指导书独立图片对象",
    "独立图片对象",
    "图前说明：",
    "图前说明",
    "第一人称",
    "内部口径",
    "验收脚本",
    "figure_audit",
    "word_improvement_review",
    "outline_coverage",
    "planned_figures",
    "forbidden_aliases",
)
# 结果/总结类标题只有标题、没有正文是确定性空壳缺陷（120 test 实测）。
HEADING_CONTENT_KEYWORDS = (
    "实验结果",
    "结果报告",
    "结果分析",
    "结果讨论",
    "实验总结",
    "总结",
    "实验结论",
    "结论与展望",
    "心得体会",
)
HEADING_MIN_CONTENT_CHARS = 50
# visual_review 证据必须带页码级定位，套话（「全部页面已检查」）不算证据。
PAGE_EVIDENCE_RE = re.compile(r"第?\d+\s*页|\bpage\s*\d+|\bp\.\s*\d+", re.IGNORECASE)
# 内容硬指标默认值（plan 显式设置优先，新字段均可选）：
# 正文至少 1000 字（763 字短报告曾通过验收）；图片至多 80 张
# （整本指导书塞入 media=124/份曾通过验收）。
DEFAULT_MINIMUM_BODY_CHARS = 1000
DEFAULT_MAXIMUM_IMAGE_COUNT = 80
# 重复图片哈希：引用数 >=5 且「超出首次出现的重复占比」>40% 才判失败。
# 阈值取 40% 是为了容忍校徽、同一界面在不同章节的少量合理复用；
# 超过四成图位是重复内容，基本可判定为凑图/误插（同一张图反复贴）。
DEFAULT_MAX_DUPLICATE_IMAGE_RATIO = 0.4
# 章节图分布：图总数 >=10 时单章占比 >70% 判失败（47/53 图堆一章曾通过验收）。
DEFAULT_MAX_CHAPTER_FIGURE_RATIO = 0.7

# ---------------------------------------------------------------------------
# 目录（TOC）域一致性
#
# 目录域有两种常见失真，都是确定性缺陷，不需要语义判断：
#   1. 缓存条目与当前正文不符（模板自带的目录文本原样留着，不反映增删改后的标题）；
#   2. 域从未更新（缓存里仍是被删除章节的条目，或缺新增章节的条目）。
#
# 识别带 TOC 样式的目录缓存段落，与域指定层级（默认 1–3）的标题做双向比对。
_TOC_STYLE_RE = re.compile(r"toc\s*[1-9]", re.IGNORECASE)
_HEADING_STYLE_RE = re.compile(r"heading\s*([1-9])", re.IGNORECASE)
_TOC_RANGE_RE = re.compile(r'\\o\s+"([1-9])\s*-\s*([1-9])"', re.IGNORECASE)
# 目录条目的页码后缀：制表符或两个以上空格后跟数字（Word 更新后的结果）。
_TOC_PAGE_SUFFIX_RE = re.compile(r"(?:\t|\s{2,})\s*\d+\s*$")


def toc_consistency(root: ET.Element, style_names: dict[str, str], instructions: str) -> tuple[bool, str]:
    """对比目录缓存与正文标题；忽略页码、点线和空白，保留标题编号。"""
    range_match = _TOC_RANGE_RE.search(instructions)
    first_level, last_level = map(int, range_match.groups()) if range_match else (1, 3)
    if first_level > last_level:
        return False, "TOC 域的标题层级范围无效"

    cached: list[str] = []
    headings: list[str] = []
    for paragraph in root.iter(f"{W}p"):
        raw = paragraph_style(paragraph).strip()
        style = style_names.get(raw, raw).strip()
        if _TOC_STYLE_RE.fullmatch(style) or _TOC_STYLE_RE.fullmatch(raw):
            text = paragraph_text_with_tabs(paragraph)
            if text and text != "目录":
                cached.append(text)
        else:
            match = _HEADING_STYLE_RE.fullmatch(style) or _HEADING_STYLE_RE.fullmatch(raw)
            if match and first_level <= int(match.group(1)) <= last_level:
                text = paragraph_text(paragraph)
                if text:
                    headings.append(text)

    def identity(text: str) -> str:
        # 先剥页码后缀（依赖原始制表符），再统一制表符与空白。
        text = _TOC_PAGE_SUFFIX_RE.sub("", text)
        text = re.sub(r"\.{2,}|…{2,}", " ", text)
        return re.sub(r"\s+", "", text)

    cached_ids = {identity(t) for t in cached} - {""}
    heading_ids = {identity(t) for t in headings} - {""}
    if not heading_ids and not cached_ids:
        return True, "no headings or cached entries to compare"

    missing_in_toc = sorted(heading_ids - cached_ids)
    stale_in_toc = sorted(cached_ids - heading_ids)
    if missing_in_toc or stale_in_toc:
        parts = []
        if missing_in_toc:
            parts.append("not_in_toc=" + ", ".join(missing_in_toc[:6]))
        if stale_in_toc:
            parts.append("stale_toc_entries=" + ", ".join(stale_in_toc[:6]))
        return False, (
            f"toc_entries={len(cached_ids)}, headings={len(heading_ids)}; "
            + "; ".join(parts)
            + "（目录缓存与实际标题不一致，需在 Word 中更新整个目录域后保存）"
        )
    return True, f"toc_entries={len(cached_ids)}, headings={len(heading_ids)}, consistent"


def _normalize_heading(text: str) -> str:
    """去掉编号前缀（如 "1 "、"3.2 "、"A.1 "）和空白，用于与清单条目比对。"""
    stripped = re.sub(r"^[0-9A-Za-z]+(?:[.．、][0-9A-Za-z]+)*[.．、]?\s*", "", text or "")
    return re.sub(r"[\s　:：·.。、-]+", "", stripped).casefold()
# 图注：以“图 N 标题”开头（分隔可为空格、冒号或顿号；裸标签“图 N”也算图注，
# 以便检出题文为空）；排除“图 N 中/里/所…”这类正文引子句（它们是分析段，不是图注）。
CAPTION_RE = re.compile(r"^\s*图\s*([0-9]+(?:[-.]\d+)*)(?:\s*[:：.、]\s*|\s+|\s*$)(?![中里所示，,。.])")
EVIDENCE_HEADING_RE = re.compile(r"运行证据|实证截图|截图合集|截图汇总|运行截图|证据汇总|证据索引|证据链|运行实录|实测记录")


class ValidationFailure(RuntimeError):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_plan(path: Path | None) -> dict:
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationFailure(f"Cannot read office plan: {exc}") from exc
    if not isinstance(data, dict):
        raise ValidationFailure("Office plan must be a JSON object")
    schema = data.get("$schema")
    if schema and schema != "autoflow/office-plan/1.0":
        raise ValidationFailure("Office plan must use autoflow/office-plan/1.0")
    coverage = data.get("outline_coverage")
    if isinstance(coverage, str) and coverage.strip():
        data["outline_coverage"] = str((path.parent / coverage).resolve())
    return data


def load_engine_report(path: Path | None, document: Path) -> tuple[bool, str, dict | None]:
    """Validate the engine (officecli) report supplied by office_engine.py."""
    if path is None:
        return False, "No officecli engine report supplied", None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, f"Cannot read officecli engine report: {exc}", None
    recorded = data.get("document") or {}
    passed = (
        data.get("$schema") == "autoflow/office-engine-validation/1.0"
        and data.get("overall_pass") is True
        and Path(str(recorded.get("path", ""))).expanduser().resolve() == document.resolve()
        and recorded.get("sha256") == sha256(document)
    )
    mode = str(data.get("engine", {}).get("name", "officecli"))
    evidence = (
        f"officecli validation passed (engine={mode})" if passed else "officecli engine report is failed, stale, or for a different document"
    )
    return passed, evidence, data


def paragraph_text(paragraph: ET.Element) -> str:
    return "".join(node.text or "" for node in paragraph.iter(f"{W}t")).strip()


def paragraph_text_with_tabs(paragraph: ET.Element) -> str:
    """保留制表符的段落文本。

    目录条目的页码由 ``<w:tab/>`` 与数字 run 组成；``paragraph_text`` 只收 ``w:t``，
    会把页码直接粘在标题末尾（"1.1 选题背景1"），导致目录比对误判。这里把
    ``w:tab`` 还原成制表符，供目录一致性检查使用。
    """
    pieces: list[str] = []
    for node in paragraph.iter():
        if node.tag == f"{W}tab":
            pieces.append("\t")
        elif node.tag == f"{W}t":
            pieces.append(node.text or "")
    return "".join(pieces).strip()


def paragraph_style(paragraph: ET.Element) -> str:
    style = paragraph.find(f"{W}pPr/{W}pStyle")
    return style.get(f"{W}val", "") if style is not None else ""


def table_shapes(root: ET.Element) -> list[tuple[int, tuple[int, ...]]]:
    shapes: list[tuple[int, tuple[int, ...]]] = []
    for table in root.iter(f"{W}tbl"):
        rows = list(table.findall(f"{W}tr"))
        shapes.append((len(rows), tuple(len(row.findall(f"{W}tc")) for row in rows)))
    return shapes


SECTION_GEOMETRY_PARTS = ("pgSz", "pgMar", "cols", "docGrid")


def section_settings(root: ET.Element) -> list[dict[str, dict[str, str]]]:
    result: list[dict[str, dict[str, str]]] = []
    for section in root.iter(f"{W}sectPr"):
        record: dict[str, dict[str, str]] = {}
        for name in SECTION_GEOMETRY_PARTS:
            node = section.find(f"{W}{name}")
            if node is not None:
                record[name] = {key.split("}")[-1]: value for key, value in sorted(node.attrib.items())}
        result.append(record)
    return result


def section_footer_refs(root: ET.Element) -> list[dict[str, str]]:
    """每个分节实际引用的页眉页脚部件与页码起始值。

    只比对 ``header_footer_parts_preserved``（包内是否存在 headerN/footerN 文件）
    抓不到「部件还在、分节不再引用它」这种断链：Word 打开后该节页脚就是空白。
    这里记录每节 ``footerReference``/``headerReference`` 的 r:id 与 ``pgNumType@start``，
    与模板逐节比对才能发现页码丢失。
    """
    result: list[dict[str, str]] = []
    for section in root.iter(f"{W}sectPr"):
        record: dict[str, str] = {}
        for kind in ("footer", "header"):
            refs = [
                node.get(f"{R_ID}id", "")
                for node in section.findall(f"{W}{kind}Reference")
            ]
            record[kind] = ",".join(sorted(ref for ref in refs if ref))
        pg = section.find(f"{W}pgNumType")
        record["pgNumType"] = (pg.get(f"{W}start", "") if pg is not None else "") or ""
        result.append(record)
    return result


# 数量候选涵盖不同量词，用于区分同段中可能属于不同对象的统计。
_CLAIM_COUNT_RE = re.compile(r"(?:全部|共|合计|总计)\s*([0-9]{1,4})\s*(项|条|个|张|款)")
_ENTRY_ID_RE = re.compile(r"([A-Z]{2,3})-\d{1,3}")


def _numbered_table_rows(table: ET.Element) -> tuple[str, int] | None:
    """表头后的每行首列均为同前缀编号时，返回前缀和数据行数。"""
    rows = table.findall(f"{W}tr")
    if len(rows) < 2:
        return None
    prefixes: set[str] = set()
    for row in rows[1:]:
        cell = row.find(f"{W}tc")
        match = _ENTRY_ID_RE.fullmatch(paragraph_text(cell)) if cell is not None else None
        if match is None:
            return None
        prefixes.add(match.group(1))
    return (prefixes.pop(), len(rows) - 1) if len(prefixes) == 1 else None


def numeric_claim_consistency(root: ET.Element) -> tuple[bool, str]:
    """核对编号表前紧邻的单一条目数量声明；多种统计口径留待语义复核。"""
    body = root.find(f"{W}body")
    if body is None:
        return True, "no body"

    lead = ""
    found: list[str] = []
    mismatches: list[str] = []
    ambiguous: list[str] = []
    for child in body:
        if child.tag == f"{W}p":
            lead = paragraph_text(child) or lead
        elif child.tag == f"{W}tbl":
            numbered = _numbered_table_rows(child)
            if numbered:
                prefix, actual = numbered
                found.append(f"{prefix}:{actual}")
                matches = _CLAIM_COUNT_RE.findall(lead)
                if len(matches) > 1:
                    ambiguous.append(f"{prefix}- 表前段落有多项数量声明「{lead[:60]}」")
                elif matches and matches[0][1] in {"项", "条"}:
                    count, unit = matches[0]
                    if int(count) != actual:
                        mismatches.append(f"{prefix}- 表实际 {actual} 行，但前导声明「{lead[:60]}」为 {count} {unit}")
            lead = ""

    if not found:
        return True, "no numbered entry tables"
    evidence = "; ".join(mismatches[:6]) if mismatches else "numbered_tables=" + ", ".join(found)
    if ambiguous:
        evidence += "；需语义复核：" + "；".join(ambiguous[:6])
    return not mismatches, evidence


def table_border_issues(root: ET.Element) -> list[dict]:
    """数据表缺少可见框线的行。

    模板骨架表的末行有时不带 ``tcBorders``；一旦按末行克隆扩展行，新行就会沿袭
    无边框。把「表内已有多数行有 tcBorders、但个别行整行没有」判为缺陷，
    既覆盖这类扩展行，也不会误伤模板本来就没有框线的表。
    """
    issues: list[dict] = []
    for index, table in enumerate(root.iter(f"{W}tbl")):
        rows = table.findall(f"{W}tr")
        if len(rows) <= 1:
            continue
        bordered_rows = 0
        unbordered: list[int] = []
        for row_index, row in enumerate(rows):
            cells = row.findall(f"{W}tc")
            if not cells:
                continue
            has_borders = all(
                cell.find(f"{W}tcPr/{W}tcBorders") is not None for cell in cells
            )
            if has_borders:
                bordered_rows += 1
            else:
                unbordered.append(row_index)
        # 只有「多数行有边框、少量行没有」才是扩展行缺陷；
        # 整表无边框（模板无框线设计）不算。
        if bordered_rows > len(unbordered) and unbordered:
            issues.append({"table": index, "rows": unbordered, "bordered": bordered_rows})
    return issues


def relationship_errors(archive: zipfile.ZipFile) -> list[str]:
    names = set(archive.namelist())
    errors: list[str] = []
    for rel_name in sorted(name for name in names if name.endswith(".rels")):
        try:
            root = ET.fromstring(archive.read(rel_name))
        except ET.ParseError as exc:
            errors.append(f"Invalid relationships XML {rel_name}: {exc}")
            continue
        rel_path = Path(rel_name)
        if rel_name == "_rels/.rels":
            source_dir = ""
        else:
            source_name = rel_path.name[:-5]
            source_dir = str(rel_path.parent.parent).replace("\\", "/")
            if source_name and source_name not in {".rels", ""}:
                source_part = posixpath.join(source_dir, source_name)
                source_dir = posixpath.dirname(source_part)
        for relationship in root.findall(f"{REL}Relationship"):
            if relationship.get("TargetMode") == "External":
                continue
            target = relationship.get("Target", "")
            if target.startswith("/"):
                # Package-absolute target (e.g. "/word/settings.xml"): resolve from the archive root.
                resolved = posixpath.normpath(target.lstrip("/"))
            else:
                resolved = posixpath.normpath(posixpath.join(source_dir, target))
            if resolved not in names:
                errors.append(f"Broken relationship {rel_name} -> {target}")
    return errors


def style_display_names(archive: zipfile.ZipFile) -> dict[str, str]:
    """Resolve internal style IDs to their display names for backend-portable checks."""
    try:
        root = ET.fromstring(archive.read("word/styles.xml"))
    except (KeyError, ET.ParseError):
        return {}
    names: dict[str, str] = {}
    for style in root.findall(f"{W}style"):
        style_id = style.get(f"{W}styleId", "")
        if not style_id:
            continue
        name_node = style.find(f"{W}name")
        names[style_id] = (name_node.get(f"{W}val", "") if name_node is not None else "") or style_id
    return names


def _open_archive(path: Path, suffix: str) -> zipfile.ZipFile:
    if not path.is_file() or path.suffix.lower() != suffix:
        raise ValidationFailure(f"Not an existing {suffix} file: {path}")
    archive = zipfile.ZipFile(path)
    bad_member = archive.testzip()
    if bad_member:
        archive.close()
        raise ValidationFailure(f"Corrupt {suffix} member: {bad_member}")
    return archive


def embedded_image_hashes(archive: zipfile.ZipFile) -> dict[str, str]:
    rels = "word/_rels/document.xml.rels"
    if rels not in archive.namelist():
        return {}
    hashes = {}
    for rel in ET.fromstring(archive.read(rels)):
        if rel.get("TargetMode") == "External" or not rel.get("Type", "").endswith("/image"):
            continue
        target = posixpath.normpath(posixpath.join("word", rel.get("Target", ""))).lstrip("/")
        if target in archive.NameToInfo:
            hashes[rel.get("Id")] = hashlib.sha256(archive.read(target)).hexdigest()
    return hashes


def inspect_docx(path: Path) -> dict:
    try:
        with _open_archive(path, ".docx") as archive:
            names = set(archive.namelist())
            required = {"[Content_Types].xml", "word/document.xml"}
            missing = required - names
            if missing:
                raise ValidationFailure("DOCX is missing required parts: " + ", ".join(sorted(missing)))
            root = ET.fromstring(archive.read("word/document.xml"))
            style_names = style_display_names(archive)
            image_hashes = embedded_image_hashes(archive)
            paragraphs = list(root.iter(f"{W}p"))
            records = []
            for paragraph in paragraphs:
                drawings = list(paragraph.iter(f"{W}drawing")) + list(paragraph.iter(f"{W}pict"))
                raw_style = paragraph_style(paragraph)
                style = style_names.get(raw_style, raw_style)
                heading = _HEADING_STYLE_RE.fullmatch(style) or _HEADING_STYLE_RE.fullmatch(raw_style)
                hashes = []
                for drawing in drawings:
                    for image in drawing.iter():
                        if image.tag in (f"{A}blip", "{urn:schemas-microsoft-com:vml}imagedata"):
                            rid = image.get(f"{R_ID}embed") or image.get(f"{R_ID}id")
                            hashes.append(image_hashes.get(rid, ""))
                records.append(
                    {
                        "text": paragraph_text(paragraph),
                        "style": style,
                        "level": int(heading.group(1)) if heading else None,
                        "drawing_count": len(drawings),
                        "image_hashes": hashes,
                    }
                )
            full_text = "\n".join(item["text"] for item in records if item["text"])
            comment_hits = sorted(name for name in names if comment_part(name))
            for name in sorted(names):
                if not name.startswith("word/") or not name.endswith((".xml", ".rels")):
                    continue
                part = root if name == "word/document.xml" else ET.fromstring(archive.read(name))
                if any(
                    any(node.tag == f"{{{ns}}}{marker}" for ns in WML for marker in MARKERS)
                    or (node.tag == f"{REL}Relationship" and node.get("Type", "").rsplit("/", 1)[-1].casefold().startswith("comments"))
                    for node in part.iter()
                ):
                    comment_hits.append(name)
            code_paragraphs = {p for p in paragraphs if paragraph_style(p) == "AutoFlowCode"}
            code_tables = set()
            covered_code = set()
            for index, table in enumerate(root.iter(f"{W}tbl")):
                rows = table.findall(f"{W}tr")
                cells = rows[0].findall(f"{W}tc") if len(rows) == 1 else []
                if len(cells) != 1 or list(cells[0].iter(f"{W}tbl")):
                    continue
                cell_paragraphs = set(cells[0].findall(f"{W}p"))
                if cell_paragraphs and cell_paragraphs <= code_paragraphs:
                    code_tables.add(index)
                    covered_code.update(cell_paragraphs)
            instructions = " ".join(node.text or "" for node in root.iter(f"{W}instrText"))
            has_toc_field = "TOC" in instructions.upper()
            headings = [{"level": p["level"], "text": p["text"]} for p in records if p["level"] and p["text"]]
            header_parts = sorted(name for name in names if re.fullmatch(r"word/header\d+\.xml", name))
            footer_parts = sorted(name for name in names if re.fullmatch(r"word/footer\d+\.xml", name))
            # 页眉页脚文本也要进全文检查范围：别名/内部术语藏在页眉页脚同样是交付缺陷。
            header_footer_texts = []
            for part_name in header_parts + footer_parts:
                try:
                    part_root = ET.fromstring(archive.read(part_name))
                except ET.ParseError:
                    continue
                header_footer_texts.extend(
                    text for text in (paragraph_text(p) for p in part_root.iter(f"{W}p")) if text
                )
            header_footer_text = "\n".join(header_footer_texts)
            # 包内嵌 media 部件清单：整本指导书塞入时 drawing 数未必同步膨胀，
            # media 部件数是独立的硬指标（120 test 实测 media=124/份）。
            media_parts = sorted(
                name for name in names if name.startswith("word/media/") and not name.endswith("/")
            )
            media_hashes = [hashlib.sha256(archive.read(name)).hexdigest() for name in media_parts]
            return {
                "paragraphs": records,
                "headings": headings,
                "body_figures": word_outline_inventory(records),
                "full_text": full_text,
                "header_footer_text": header_footer_text,
                "search_text": "\n".join(part for part in (full_text, header_footer_text) if part),
                "media_parts": media_parts,
                "media_count": len(media_parts),
                "media_hashes": media_hashes,
                "has_toc": has_toc_field or any(item["text"] == "目录" for item in records),
                "has_toc_field": has_toc_field,
                "toc_consistency": toc_consistency(root, style_names, instructions),
                "numeric_claims": numeric_claim_consistency(root),
                "tables": table_shapes(root),
                "table_border_issues": table_border_issues(root),
                "code_tables": code_tables,
                "unboxed_code_count": len(code_paragraphs - covered_code),
                "comment_hits": comment_hits,
                "code_styles": ["AutoFlowCode"],
                "sections": section_settings(root),
                "section_footer_refs": section_footer_refs(root),
                "headers": header_parts,
                "footers": footer_parts,
                "relationship_errors": relationship_errors(archive),
            }
    except (zipfile.BadZipFile, ET.ParseError) as exc:
        raise ValidationFailure(f"Invalid DOCX package: {exc}") from exc


def inspect_pptx(path: Path) -> dict:
    try:
        with _open_archive(path, ".pptx") as archive:
            names = set(archive.namelist())
            required = {"[Content_Types].xml", "ppt/presentation.xml"}
            missing = required - names
            if missing:
                raise ValidationFailure("PPTX is missing required parts: " + ", ".join(sorted(missing)))
            presentation = ET.fromstring(archive.read("ppt/presentation.xml"))
            slide_ids = presentation.findall(f".//{P}sldId")
            slide_names = sorted(name for name in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", name))
            slide_texts: list[str] = []
            slide_titles: list[str] = []
            for slide_name in slide_names:
                try:
                    root = ET.fromstring(archive.read(slide_name))
                except ET.ParseError as exc:
                    raise ValidationFailure(f"Invalid slide XML {slide_name}: {exc}") from exc
                texts = [node.text or "" for node in root.iter(f"{A}t")]
                slide_texts.append(" ".join(text.strip() for text in texts if text.strip()))
                title_nodes: list[ET.Element] = []
                for sp in root.iter(f"{P}sp"):
                    nv_pr = sp.find(f"{P}nvSpPr")
                    if nv_pr is None:
                        continue
                    c_pr = nv_pr.find(f"{P}cNvPr")
                    shape_name = (c_pr.get("name") or "") if c_pr is not None else ""
                    # Accept standard "Title 1" placeholders and officecli's "Title" shape.
                    if shape_name == "Title" or shape_name.startswith("Title "):
                        title_nodes.append(sp)
                title_texts = [" ".join(node.text or "" for node in sp.iter(f"{A}t")).strip() for sp in title_nodes]
                slide_titles.append(next((t for t in title_texts if t), ""))
            return {
                "slide_count_declared": len(slide_ids),
                "slide_parts": slide_names,
                "slide_texts": slide_texts,
                "slide_titles": slide_titles,
                "relationship_errors": relationship_errors(archive),
            }
    except (zipfile.BadZipFile, ET.ParseError) as exc:
        raise ValidationFailure(f"Invalid PPTX package: {exc}") from exc


def inspect_xlsx(path: Path) -> dict:
    try:
        with _open_archive(path, ".xlsx") as archive:
            names = set(archive.namelist())
            required = {"[Content_Types].xml", "xl/workbook.xml"}
            missing = required - names
            if missing:
                raise ValidationFailure("XLSX is missing required parts: " + ", ".join(sorted(missing)))
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            sheets = workbook.findall(f"{S}sheets/{S}sheet")
            sheet_names = [sheet.get("name", "") for sheet in sheets]
            sheet_parts = sorted(name for name in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name))
            cell_texts: list[str] = []
            for sheet_part in sheet_parts:
                try:
                    root = ET.fromstring(archive.read(sheet_part))
                except ET.ParseError as exc:
                    raise ValidationFailure(f"Invalid worksheet XML {sheet_part}: {exc}") from exc
                for cell in root.iter(f"{S}c"):
                    value = cell.find(f"{S}v")
                    text = value.text if value is not None and value.text else ""
                    if not text:
                        # inlineStr cells store their text in <is><t>, not <v>.
                        inline = cell.find(f"{S}is")
                        if inline is not None:
                            text = "".join(
                                node.text or "" for node in inline.iter(f"{S}t")
                            )
                    if text:
                        cell_texts.append(text)
            return {
                "sheets": sheet_names,
                "worksheet_parts": sheet_parts,
                "cell_texts": cell_texts,
                "relationship_errors": relationship_errors(archive),
            }
    except (zipfile.BadZipFile, ET.ParseError) as exc:
        raise ValidationFailure(f"Invalid XLSX package: {exc}") from exc


def inspect(path: Path, format_name: str) -> dict:
    if format_name == "word":
        return inspect_docx(path)
    if format_name == "ppt":
        return inspect_pptx(path)
    return inspect_xlsx(path)


def check(name: str, passed: bool, evidence: str) -> dict:
    return {"name": name, "status": "passed" if passed else "failed", "evidence": evidence}


def advisory(name: str, clean: bool, evidence: str) -> dict:
    """判断类规则的提示线索：不阻断交付（status=info），由 Agent 结合指导书/上下文复核。

    命中只说明「脚本词表发现候选」，不等于违规——语义判断见 references/judgment-rules.md。
    """
    return {
        "name": name,
        "status": "info",
        "evidence": evidence if clean else f"{evidence} | 命中仅为待复核线索，Agent 依当前指导书判断",
    }


def outline_text(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def word_outline_inventory(paragraphs: list[dict]) -> list[dict]:
    """Bind each body image to the nearest heading and the adjacent caption below it."""
    heading = chapter = ""
    figures = []
    for i, paragraph in enumerate(paragraphs):
        if paragraph["level"] and paragraph["text"]:
            heading = outline_text(paragraph["text"])
            if paragraph["level"] == 1:
                chapter = heading
        if not heading or not paragraph["image_hashes"]:
            continue  # Front matter such as the cover logo is outside the body plan.
        caption = ""
        for following in paragraphs[i + 1:i + 4]:
            if following["level"] or following["drawing_count"]:
                break
            if following["text"]:
                if CAPTION_RE.match(following["text"]):
                    caption = outline_text(following["text"])
                break
        figures.extend({"sha256": digest, "heading": heading, "chapter": chapter, "caption": caption}
                       for digest in paragraph["image_hashes"])
    return figures


def needs_word_outline(document_info: dict) -> bool:
    """Apply by default to structured reports with a TOC or illustrated chapters."""
    return document_info["has_toc_field"] or (
        len([h for h in document_info["headings"] if h["level"] == 1]) >= 2
        and bool(document_info["body_figures"])
    )


def outline_candidates(document_info: dict) -> list[str]:
    """An appendix that only points readers to the body is a legitimate index."""
    candidates = []
    appendix = False
    for h in document_info["headings"]:
        title = outline_text(h["text"])
        if h["level"] == 1:
            appendix = title.startswith("附录")
        if h["level"] <= 3 and EVIDENCE_HEADING_RE.search(title):
            if appendix and title.endswith("证据索引") and not any(
                title in (fig["heading"], fig["chapter"]) for fig in document_info["body_figures"]
            ):
                continue
            candidates.append(title)
    return candidates


def validate_word_outline(document_info: dict, document_hash: str, plan: dict) -> tuple[list[dict], dict | None]:
    """Compare the saved plan with the current body, then check the semantic review record."""
    required = plan.get("require_outline_review") is True
    if not required and "outline_coverage" not in plan and "outline_structure_review" not in plan:
        return [], None
    path = plan.get("outline_coverage")
    try:
        if not outline_text(path):
            raise ValueError("缺少 outline_coverage.json 路径")
        coverage_path = Path(path).resolve()
        raw = coverage_path.read_bytes()
        coverage = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(coverage, dict):
            raise ValueError("outline_coverage.json 必须是对象")
    except (OSError, ValueError) as exc:
        return [check("outline_coverage", False, str(exc))], None

    coverage_hash = hashlib.sha256(raw).hexdigest()
    source = coverage.get("outline_source")
    errors = []
    if source not in ("authored", "fixed"):
        errors.append("outline_source 必须是 authored 或 fixed")
    if source == "fixed" and not outline_text(coverage.get("outline_fixed_reason")):
        errors.append("fixed 缺少 outline_fixed_reason（明确指定的章节及出处）")

    actual = [(h["level"], outline_text(h["text"])) for h in document_info["headings"]]
    counts = Counter(title for _, title in actual)
    planned = coverage.get("headings")
    if (not isinstance(planned, list) or not planned or any(
            not isinstance(h, dict) or type(h.get("level")) is not int or not 1 <= h["level"] <= 9
            or not outline_text(h.get("text")) for h in planned)):
        errors.append("headings 必须列出有层级和完整标题的正文目录")
    else:
        expected = [(h["level"], outline_text(h["text"])) for h in planned]
        if actual != expected:
            missing = list((Counter(expected) - Counter(actual)).elements())
            extra = list((Counter(actual) - Counter(expected)).elements())
            errors.append(f"成稿标题或顺序偏离计划，缺少={missing}，额外={extra}")

    requirements = coverage.get("coverage")
    ids = set()
    if not isinstance(requirements, list) or not requirements:
        errors.append("coverage 缺少必含项与落点的映射")
    else:
        for item in requirements:
            rid = outline_text(item.get("id")) if isinstance(item, dict) else ""
            targets = item.get("target_headings") if isinstance(item, dict) else None
            if not rid or rid in ids:
                errors.append(f"需求 ID 缺失或重复：{rid!r}")
            ids.add(rid)
            if not isinstance(targets, list) or not targets or any(counts[outline_text(t)] != 1 for t in targets):
                errors.append(f"{rid!r} 的目标标题缺失或无法唯一定位：{targets!r}")

    figure_pass, figure_evidence = validate_figure_placements(
        coverage.get("figure_placements"), document_info["body_figures"], counts
    )
    checks = [check("outline_coverage", not errors, "；".join(errors) or f"核对 {len(actual)} 个标题、{len(ids)} 个必含项"),
              check("figure_placements", figure_pass, figure_evidence)]
    review = plan.get("outline_structure_review")
    if required or "outline_structure_review" in plan:
        passed = (isinstance(review, dict) and review.get("status") == "passed"
                  and review.get("document_sha256") == document_hash
                  and review.get("outline_coverage_sha256") == coverage_hash
                  and all(outline_text(review.get(key)) for key in ("outline_evidence", "figure_evidence")))
        evidence = "目录组织及逐图归属已复核，绑定当前文件与计划" if passed else "缺少或过期的目录与图位语义复核"
        if source == "authored":
            reasons = review.get("heading_reasons") if isinstance(review, dict) else None
            unresolved = [title for title in outline_candidates(document_info)
                          if not isinstance(reasons, dict) or not outline_text(reasons.get(title))]
            if unresolved:
                passed = False
                evidence = f"请调整跨模块汇总章，或在 heading_reasons 逐项说明保留依据：{unresolved}"
        checks.append(check("outline_structure_review", passed, evidence))
    return checks, {"path": str(coverage_path), "sha256": coverage_hash, "review": review}


def validate_figure_placements(figures: object, actual_figures: list[dict], headings: Counter) -> tuple[bool, str]:
    if not isinstance(figures, list):
        return False, "figure_placements 必须为数组，无正文图时填写 []"
    errors = []
    image_ids = set()
    expected_figures = []
    seen_captions = set()
    by_hash = defaultdict(list)
    for i, item in enumerate(figures, 1):
        if not isinstance(item, dict):
            errors.append(f"图位 #{i} 必须为对象")
            continue
        image_id = outline_text(item.get("image_id"))
        target = outline_text(item.get("target_heading"))
        caption = outline_text(item.get("caption"))
        digest = outline_text(item.get("image_sha256"))
        label = CAPTION_RE.match(caption)
        if not image_id or image_id in image_ids:
            errors.append(f"图位 #{i} 的 image_id 缺失或重复：{image_id!r}")
        image_ids.add(image_id)
        if headings[target] != 1:
            errors.append(f"{image_id!r} 在成稿中无法唯一定位目标标题 {target!r}")
        if (not label or label.group(1) in seen_captions or not re.fullmatch(r"[a-f0-9]{64}", digest)
                or not outline_text(item.get("purpose"))):
            errors.append(f"{image_id!r} 的图注编号、图像哈希或用图目的无效")
            continue
        seen_captions.add(label.group(1))
        expected_figures.append((digest, target, caption))
        by_hash[digest].append((image_id, outline_text(item.get("reuse_reason"))))
    for entries in by_hash.values():
        if len(entries) > 1 and any(not reason for _, reason in entries):
            errors.append("图片内容重复且未说明复用理由：" + ", ".join(image_id for image_id, _ in entries))
    actual_counts = Counter((f["sha256"], f["heading"], f["caption"]) for f in actual_figures)
    expected_counts = Counter(expected_figures)
    for kind, difference in (("计划图位未匹配", expected_counts - actual_counts),
                             ("成稿多余、位置或题注不符", actual_counts - expected_counts)):
        for (digest, target, caption), count in difference.items():
            errors.append(f"{kind} ×{count}：{target} / {caption or '无相邻题注'} / {digest[:12] or '无内嵌图像'}")
    return not errors, "；".join(errors) or f"核对 {len(actual_figures)} 个正文图位"


def empty_slot_notes(text: str) -> list[str]:
    """Return explanatory notes that were written into a slot meant to stay empty."""
    return [pattern.pattern for pattern in EMPTY_SLOT_NOTE_PATTERNS if pattern.search(text)]


def student_person_findings(text: str) -> tuple[list[str], bool]:
    """Return (third-person-to-student patterns matched, first-person evidence found)."""
    third = [pattern.pattern for pattern in STUDENT_THIRD_PERSON_PATTERNS if pattern.search(text)]
    first = any(pattern.search(text) for pattern in STUDENT_FIRST_PERSON_PATTERNS)
    return third, first



def _string_list(value: object) -> list[str]:
    """plan 里的字符串清单字段：接受单个字符串或字符串数组，其余忽略。"""
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value if str(item).strip()]
    return []


def _plan_sources(plan: dict) -> list[dict]:
    """plan 本体与 plan.facts 都是可选字段的合法落点（facts.forbidden_aliases 等）。"""
    facts = plan.get("facts")
    return [plan, facts] if isinstance(facts, dict) else [plan]


def planned_figure_count(plan: dict) -> int | None:
    """plan.planned_figures 推导的计划图数：list 取长度，int 取值本身，未设返回 None。"""
    for source in _plan_sources(plan):
        value = source.get("planned_figures")
        if isinstance(value, (list, tuple)):
            return len(value)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def forbidden_terms(plan: dict) -> list[str]:
    """forbidden_phrases 与 forbidden_aliases（plan / plan.facts 两处）合并去重。"""
    terms: list[str] = []
    for source in _plan_sources(plan):
        for key in ("forbidden_phrases", "forbidden_aliases"):
            for term in _string_list(source.get(key)):
                if term not in terms:
                    terms.append(term)
    return terms


def _plan_number(plan: dict, key: str, default: float) -> float:
    """plan 数值字段：显式设置优先；缺失/None/无法解析时用默认值。"""
    value = plan.get(key)
    if value is None or isinstance(value, bool):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def normalize_compact(text: str) -> str:
    """规范化文本：去空白与标点、casefold，用于图题去重与模板重合比对。"""
    return re.sub(r"[\s\W_]+", "", text or "", flags=re.UNICODE).casefold()


def caption_title(text: str) -> str | None:
    """图注段落去掉编号标签后的题文；不是图注返回 None，裸标签返回空串。"""
    match = CAPTION_RE.match(text or "")
    if not match:
        return None
    return (text or "")[match.end():].strip(" \t:：.、-—")


def _is_toc_style(style: str) -> bool:
    return bool(_TOC_STYLE_RE.fullmatch((style or "").strip()))


def body_char_count(paragraphs: list[dict]) -> int:
    """正文字数：非标题、非目录条目、非图注段落的去空白字符数。"""
    total = 0
    for paragraph in paragraphs:
        if paragraph["level"] or _is_toc_style(paragraph["style"]):
            continue
        if CAPTION_RE.match(paragraph["text"]):
            continue
        total += len(re.sub(r"\s+", "", paragraph["text"]))
    return total


def heading_shell_findings(paragraphs: list[dict]) -> list[str]:
    """结果/总结类标题后到下一同级/更高级标题前正文 <50 字的空壳标题清单。"""
    findings = []
    for index, paragraph in enumerate(paragraphs):
        level, text = paragraph["level"], paragraph["text"]
        if not level or not any(keyword in text for keyword in HEADING_CONTENT_KEYWORDS):
            continue
        chars = 0
        for following in paragraphs[index + 1:]:
            if following["level"] and following["level"] <= level:
                break
            if following["level"] or _is_toc_style(following["style"]):
                continue
            if CAPTION_RE.match(following["text"]):
                continue
            chars += len(re.sub(r"\s+", "", following["text"]))
        if chars < HEADING_MIN_CONTENT_CHARS:
            findings.append(f"{text}（正文 {chars} 字）")
    return findings


def term_hits(terms: list[str] | tuple[str, ...], search_text: str) -> list[str]:
    """在全文（含页眉页脚、图注）中命中的词表项，大小写不敏感。"""
    haystack = (search_text or "").casefold()
    return [term for term in terms if term.casefold() in haystack]


def review_passed(plan: dict, key: str) -> tuple[bool, str]:
    review = plan.get(key) or {}
    raw_evidence = review.get("evidence", "")
    if isinstance(raw_evidence, (list, tuple)):
        evidence = "；".join(str(item).strip() for item in raw_evidence if str(item).strip())
    else:
        evidence = str(raw_evidence).strip()
    return review.get("status") == "passed" and bool(evidence), evidence or "No review evidence recorded"


def word_improvement_review(plan: dict, paragraphs: list[dict], document_hash: str) -> tuple[bool, str]:
    review = plan.get("word_improvement_review")
    if not isinstance(review, dict) or review.get("status") != "passed":
        return False, "尚未按 improve.md 完成成稿润色复核"
    if review.get("document_sha256") != document_hash:
        return False, "润色复核的 SHA-256 与当前 Word 不一致"
    examples = review.get("examples")
    if not isinstance(examples, list) or len(examples) < 3:
        return False, "润色复核 examples 至少 3 条，覆盖开头、结果或结论、本轮改动处"
    texts = [" ".join(p["text"].split()) for p in paragraphs if p["text"]]
    locations = []
    sections = set()
    samples = set()
    for sample in examples:
        if not isinstance(sample, dict) or any(
            not isinstance(sample.get(key), str) or not sample[key].strip()
            for key in ("location", "excerpt", "reason")
        ):
            return False, "每个润色样例都须记录 location、excerpt 和 reason"
        excerpt = " ".join(sample["excerpt"].split())
        if not any(excerpt in paragraph for paragraph in texts):
            return False, f"成稿中找不到原文摘录：{sample['location']}"
        sections.add(sample.get("section") if isinstance(sample.get("section"), str) else "")
        samples.add((sample["location"], excerpt))
        locations.append(sample["location"])
    if not {"opening", "result", "revision"}.issubset(sections) or len(samples) < 3:
        return False, "examples 须为不同抽核记录，section 覆盖 opening、result、revision"

    def records(key: str, minimum: int, fields: tuple[str, ...]) -> list[dict] | None:
        items = review.get(key)
        if not isinstance(items, list) or len(items) < minimum:
            return None
        if any(not isinstance(item, dict) or any(
            not isinstance(item.get(field), str) or not item[field].strip() for field in fields
        ) for item in items):
            return None
        return items

    # 抽样量随图片总数缩放：图越多，只抽 2 张越说明不了问题（53 张图只核 2 张曾通过）。
    # figure_audit 要求 max(2, ceil(图片总数×0.5))；图片总数取成稿 drawing 数，
    # 成稿无图时退回 plan.planned_figures 推导。数字核对同理按报告规模缩放：
    # 至少 3 项，且不少于 ceil(图片总数×0.25) 项结构性数字。
    drawing_total = sum(p.get("drawing_count", 0) for p in paragraphs)
    planned_total = planned_figure_count(plan) or 0
    image_total = drawing_total or planned_total
    required_figures = max(2, math.ceil(image_total * 0.5))
    required_numbers = max(3, math.ceil(image_total * 0.25))
    numbers = records("number_crosscheck", required_numbers, ("name", "value", "evidence_source"))
    if numbers is None or len({item["name"] for item in numbers}) < required_numbers:
        return False, (
            f"number_crosscheck 至少 {required_numbers} 个不同结构性数字"
            f"（图片总数={image_total}，下限随规模缩放），含 name、value、locations、evidence_source"
        )
    for item in numbers:
        positions = item.get("locations")
        if (not isinstance(positions, list) or not positions
                or any(not isinstance(p, str) or not p.strip() for p in positions)):
            return False, "number_crosscheck 每项须记录全部出现位置 → 证据来源"
    figures = records("figure_audit", required_figures, ("figure", "location", "actual_content", "caption", "assessment", "status"))
    if figures is None or len({item["figure"] for item in figures}) < required_figures:
        return False, (
            f"figure_audit 至少 {required_figures} 张不同图"
            f"（图片总数={image_total}，要求 max(2, ceil(总数×0.5))），须写画面实际内容 → 题注/说明是否一致"
        )
    if drawing_total < required_figures:
        return False, f"figure_audit 要求的 {required_figures} 张图须实际存在于当前 Word（成稿图片={drawing_total}）"
    for item in figures:
        if item.get("status") != "passed" or not any(
            " ".join(item["caption"].split()) in text for text in texts
        ):
            return False, "figure_audit 存在未通过项或成稿中不存在的题注"

    source_name, report_name = review.get("source_document"), review.get("improve_report")
    if not all(isinstance(name, str) and name.strip() and Path(name).is_absolute()
               for name in (source_name, report_name)):
        return False, "improve.report 和 source_document 须为可回读的绝对文件路径"
    source, report_path = Path(source_name), Path(report_name)
    if not source.is_file() or source.suffix.lower() != ".docx":
        return False, "source_document 初稿快照不存在"
    try:
        improvement = json.loads(report_path.read_text(encoding="utf-8"))
        source_hash = sha256(source)
    except (OSError, ValueError, UnicodeError) as exc:
        return False, f"无法读取 improve.report 或初稿：{exc}"
    if not isinstance(improvement, dict):
        return False, "improve.report 必须是 JSON 对象"
    if improvement.get("source_document_sha256") != source_hash:
        return False, "improve.report source_document_sha256 与初稿不一致"
    if improvement.get("polished_document_sha256") != document_hash:
        return False, "improve.report polished_document_sha256 与当前成稿不一致"
    for key in ("revisions", "term_table", "number_crosscheck", "figure_audit", "unresolved_items"):
        if not isinstance(improvement.get(key), list):
            return False, f"improve.report 缺少 {key} 数组"
    if improvement["unresolved_items"]:
        return False, "improve.report unresolved_items 非空，不得标记 passed"
    if improvement["number_crosscheck"] != numbers or improvement["figure_audit"] != figures:
        return False, "improve.report 的数字/图文对照与 word_improvement_review 不一致"
    for revision in improvement["revisions"]:
        if not isinstance(revision, dict) or any(
            not isinstance(revision.get(key), str) or not revision[key].strip()
            for key in ("location", "reason")
        ) or any(not isinstance(revision.get(key), str) for key in ("before", "after")):
            return False, "revisions 每项须记录 location、before、after、reason"
        if revision.get("kind") == "number" and any(
            not isinstance(revision.get(key), str) or not revision[key].strip()
            for key in ("old_value", "new_value", "evidence_source")
        ):
            return False, "数字修订须记录 old_value、new_value、evidence_source"
    for term in improvement["term_table"]:
        if (not isinstance(term, dict) or not isinstance(term.get("term"), str) or not term["term"].strip()
                or not isinstance(term.get("variants"), list) or not isinstance(term.get("locations"), list)):
            return False, "term_table 每项须记录 term、variants、locations"
    return True, f"已对照当前成稿核对：{'、'.join(locations)}；数字 {len(numbers)} 项；图 {len(figures)} 张"


def validate(
    document: Path,
    format_name: str,
    template: Path | None,
    plan: dict,
    engine_report_path: Path | None = None,
) -> dict:
    if format_name not in OFFICE_FORMATS:
        raise ValidationFailure(f"Unsupported office format: {format_name}")
    document_info = inspect(document, format_name)
    template_info = inspect(template, format_name) if template is not None else None
    document_hash = sha256(document)
    checks: list[dict] = []
    improvement_review = None
    outline_record = None

    if format_name == "word":
        full_text = document_info["full_text"]
        # 全文检查范围含页眉页脚与图注（图注本就在正文段落内）。
        search_text = document_info.get("search_text") or full_text
        if (plan.get("word_action") in ("create", "fill") and needs_word_outline(document_info)
                and (plan.get("require_word_improvement") is True or "word_improvement_review" in plan)):
            plan = {**plan, "require_outline_review": True}
        outline_checks, outline_record = validate_word_outline(document_info, document_hash, plan)
        checks.extend(outline_checks)
        if plan.get("require_word_improvement") is True or "word_improvement_review" in plan:
            passed, evidence = word_improvement_review(plan, document_info["paragraphs"], document_hash)
            checks.append(check("word_improvement_review", passed, evidence))
            if passed:
                improvement_review = dict(plan["word_improvement_review"])
                improvement_review["improve_report_sha256"] = sha256(Path(improvement_review["improve_report"]))
        # 字面占位符（{{x}}、[TODO]、TBD、"请在此处填写"、目录域提示）是确定性结构问题，保留硬判。
        placeholder_hits = [pattern.pattern for pattern in PLACEHOLDER_PATTERNS if pattern.search(full_text)]
        checks.append(check("no_unresolved_placeholders", not placeholder_hits, f"matched={placeholder_hits or 'none'}"))
        # R4 模板指令/示例残留、R5 叙述视角与语气、R7 空槽占位说明：措辞随模板和指导书而变，
        # 由 Agent 依 references/judgment-rules.md 判断。脚本只给 status=info 线索，不阻断交付。
        # 不再因「模板里也有」而豁免：模板自带的指令/示例原样留在成稿里正是残留本身；
        # 模板重合另有 template_overlap_ratio 硬检查（见下）。
        instruction_hits = [
            pattern.pattern
            for pattern in FORMAT_INSTRUCTION_PATTERNS
            if pattern.search(search_text)
        ]
        checks.append(advisory("template_instruction_review", not instruction_hits, f"matched={instruction_hits or 'none'}（R4）"))
        voice_hits = [pattern.pattern for pattern in AGENT_VOICE_PATTERNS if pattern.search(full_text)]
        checks.append(advisory("agent_voice_review", not voice_hits, f"matched={voice_hits or 'none'}（R5）"))
        note_hits = empty_slot_notes(full_text)
        checks.append(advisory("empty_slot_note_review", not note_hits, f"matched={note_hits or 'none'}（R7）"))
        # R3/R2 交付侧辅助标签、来源降级与平台归属是语义判断，由 Agent 依当前任务负责
        # （references/judgment-rules.md R2/R3）。脚本只给出**提示性线索**，不阻断交付：
        # 命中的只是待 Agent 复核的字面项，status=info，不构成失败结论。
        declared_platform = str(plan.get("declared_platform", "") or "").strip().casefold()
        note_hits = []
        for p in document_info["paragraphs"]:
            text = p["text"] or ""
            if (p["style"] or "").casefold() in {s.casefold() for s in document_info.get("code_styles", [])}:
                continue
            if any(pattern.search(text) for pattern in DELIVERY_LABEL_PATTERNS):
                note_hits.append(text)
        checks.append({
            "name": "delivery_note_review",
            "status": "info",
            "evidence": (
                f"declared_platform={declared_platform or 'unspecified'}, "
                f"candidate_paragraphs={note_hits[:5] if note_hits else 'none'} "
                "(Agent 依 R2/R3 判断，仅为待复核线索，不是失败)"
            ),
        })
        # forbidden_phrases / forbidden_aliases（plan 与 plan.facts）是事实口径硬约束：
        # 计划已声明禁用（如实际用 Lab30、禁用「夜神」），成稿再出现即与事实矛盾，
        # 不再只是 info 线索。全文含页眉页脚与图注。
        forbidden = forbidden_terms(plan)
        forbidden_hits = term_hits(forbidden, search_text)
        checks.append(check(
            "forbidden_phrases_absent",
            not forbidden_hits,
            f"forbidden={forbidden or 'none'}, matched={forbidden_hits or 'none'}（全文含页眉页脚图注）",
        ))
        # 内部口径词硬拦：默认词表 + plan.internal_terms 追加；
        # plan.allow_internal_terms=true 可关闭（报告本身讨论写作规范等场景）。
        if plan.get("allow_internal_terms") is True:
            checks.append(check("internal_terms_absent", True, "allow_internal_terms=true，已关闭内部术语检查"))
        else:
            internal_terms = list(DEFAULT_INTERNAL_TERMS)
            for term in _string_list(plan.get("internal_terms")):
                if term not in internal_terms:
                    internal_terms.append(term)
            internal_hits = term_hits(internal_terms, search_text)
            checks.append(check(
                "internal_terms_absent",
                not internal_hits,
                f"matched={internal_hits or 'none'}（全文含页眉页脚图注）",
            ))
        # 正文字数硬指标：默认至少 1000 字，plan.minimum_body_chars 可改，设 0 关闭。
        minimum_body_chars = int(_plan_number(plan, "minimum_body_chars", DEFAULT_MINIMUM_BODY_CHARS))
        body_chars = body_char_count(document_info["paragraphs"])
        if minimum_body_chars > 0:
            checks.append(check(
                "minimum_body_chars",
                body_chars >= minimum_body_chars,
                f"body_chars={body_chars}, required={minimum_body_chars}",
            ))
        # 结果/总结类标题空壳硬拦（只有标题、正文 <50 字）。
        shell_headings = heading_shell_findings(document_info["paragraphs"])
        checks.append(check(
            "heading_content_present",
            not shell_headings,
            f"empty_result_headings={shell_headings or 'none'}（正文须 >= {HEADING_MIN_CONTENT_CHARS} 字）",
        ))
        third_hits, has_first = student_person_findings(full_text)
        if plan.get("require_first_person", plan.get("require_student_voice", False)):
            checks.append(advisory("student_third_person_review", not third_hits, f"matched={third_hits or 'none'}（R5）"))
            checks.append(
                advisory(
                    "first_person_review",
                    bool(has_first),
                    "first-person narration found" if has_first else "no first-person narration found（R5）",
                )
            )
        checks.append(check("no_review_comments", not document_info["comment_hits"], str(document_info["comment_hits"])))
        # R1 的语义判断依实际任务。关键词和分布仅供定位，验收单独核对复核记录和计划。
        headings = [h for h in document_info["headings"] if h["level"] <= 3]
        guide_entries = plan.get("guidebook_outline") or []
        guide_norm = (
            {_normalize_heading(str(item)) for item in guide_entries if str(item).strip()}
            if isinstance(guide_entries, (list, tuple)) else set()
        )
        guide_norm.discard("")
        matched = [h["text"] for h in headings if _normalize_heading(h["text"]) in guide_norm]
        ratio = len(matched) / len(headings) if headings else 0.0
        evidence_like = outline_candidates(document_info)
        figures_by_chapter = Counter(f["chapter"] or "无一级标题" for f in document_info["body_figures"])
        checks.append({
            "name": "outline_review",
            "status": "info",
            "evidence": (
                f"headings_1_to_3={len(headings)}, matched_guidebook={len(matched)}, ratio={ratio:.2f}, "
                f"evidence_named_headings={evidence_like or 'none'} "
                f"figures_by_chapter={dict(figures_by_chapter)} "
                "(Agent 依 R1 判断目录是否照搬清单，仅为提示，不是失败)"
            ),
        })
        required_code = plan.get("expected_code_blocks")
        if required_code is not None or document_info["unboxed_code_count"]:
            count = len(document_info["code_tables"])
            checks.append(check("code_blocks_in_single_cell_tables", not document_info["unboxed_code_count"] and (required_code is None or count == required_code), f"expected={required_code}, found={count}, unboxed={document_info['unboxed_code_count']}"))
        paragraphs = document_info["paragraphs"]
        nonempty = [item for item in paragraphs if item["text"]]
        # require_title 默认开：plan 未显式设置时也检查标题存在；显式 false 可关。
        if plan.get("require_title", True):
            # 模板把论文题目放在封面表格/扉页，首段可能是空段或封面元素；只要有非空正文首段或标题样式即可。
            title_ok = bool(nonempty) and (
                nonempty[0]["style"].lower().startswith("title")
                or any(p["style"].lower().startswith("heading") for p in nonempty)
                or len(nonempty[0]["text"].strip()) > 4
            )
            first = nonempty[0] if nonempty else {"text": "", "style": ""}
            checks.append(check("title_style_present", title_ok, f"first_text={first['text'][:20]!r}, first_style={first['style'] or 'none'}"))
        minimum_headings = int(plan.get("minimum_heading_count", 0) or 0)
        if minimum_headings:
            heading_count = sum(1 for item in paragraphs if item["style"].lower().startswith("heading"))
            checks.append(check("heading_styles_present", heading_count >= minimum_headings, f"headings={heading_count}, required={minimum_headings}"))
        # require_toc：plan 显式设置优先；未设时文档含目录域才默认检查
        # （无目录域的短报告不强制目录，有目录域则必须真实存在且可更新）。
        if plan.get("require_toc", document_info.get("has_toc_field", False)):
            checks.append(check("toc_field_present", document_info.get("has_toc_field", False), "TOC field present" if document_info.get("has_toc_field", False) else "TOC field missing"))
    else:
        texts = (
            document_info["slide_texts"] if format_name == "ppt" else document_info["cell_texts"]
        )
        full_text = "\n".join(texts)
        # 字面占位符保留硬判；R5/R7 语义判断降为提示线索，由 Agent 依 judgment-rules.md 复核。
        placeholder_hits = [pattern.pattern for pattern in PLACEHOLDER_PATTERNS if pattern.search(full_text)]
        checks.append(check("no_unresolved_placeholders", not placeholder_hits, f"matched={placeholder_hits or 'none'}"))
        voice_hits = [pattern.pattern for pattern in AGENT_VOICE_PATTERNS if pattern.search(full_text)]
        checks.append(advisory("agent_voice_review", not voice_hits, f"matched={voice_hits or 'none'}（R5）"))
        note_hits = empty_slot_notes(full_text)
        checks.append(advisory("empty_slot_note_review", not note_hits, f"matched={note_hits or 'none'}（R7）"))
        third_hits, has_first = student_person_findings(full_text)
        checks.append(advisory("student_third_person_review", not third_hits, f"matched={third_hits or 'none'}（R5）"))
        checks.append(
            advisory(
                "first_person_review",
                bool(has_first),
                "first-person narration found" if has_first else "no first-person narration found（R5）",
            )
        )

    checks.append(
        check(
            "relationships_resolve",
            not document_info["relationship_errors"],
            "; ".join(document_info["relationship_errors"]) or "All internal relationships resolve",
        )
    )

    engine_passed, engine_evidence, engine_report = load_engine_report(engine_report_path, document)
    if plan.get("require_engine_validation", False) or engine_report_path is not None:
        checks.append(check("officecli_engine", engine_passed, engine_evidence))

    metrics: dict = {}
    if format_name == "word":
        paragraphs = document_info["paragraphs"]
        image_indices: list[int] = []
        for index, item in enumerate(paragraphs):
            image_indices.extend([index] * item["drawing_count"])
        captions = [(index, CAPTION_RE.match(item["text"])) for index, item in enumerate(paragraphs)]
        captions = [(index, match.group(1)) for index, match in captions if match]
        # minimum_image_count 未设时由 plan.planned_figures（list 长度或 int）推导；
        # plan 显式设置优先（含显式 0）。
        if plan.get("minimum_image_count") is not None:
            minimum_images = int(_plan_number(plan, "minimum_image_count", 0))
            minimum_source = "plan.minimum_image_count"
        else:
            planned_images = planned_figure_count(plan)
            minimum_images = planned_images or 0
            minimum_source = "plan.planned_figures" if planned_images is not None else "default"
        checks.append(
            check(
                "minimum_image_count",
                len(image_indices) >= minimum_images,
                f"document_images={len(image_indices)}, required={minimum_images}, source={minimum_source}",
            )
        )

        # require_caption_pairing 默认开（有图片时）；plan 显式 false 可关。
        require_caption_pairing = plan.get("require_caption_pairing", True)
        if require_caption_pairing and image_indices:
            paired: list[tuple[int, int]] = []
            for image_index in image_indices:
                next_nonempty = [
                    index
                    for index in range(image_index + 1, min(len(paragraphs), image_index + 4))
                    if paragraphs[index]["text"]
                ][:2]
                caption_index = next((index for index in next_nonempty if CAPTION_RE.match(paragraphs[index]["text"])), None)
                if caption_index is not None:
                    paired.append((image_index, caption_index))
            # 每个图注必须配一张图；封面校徽等无图注的装饰图不计入配对要求。
            checks.append(
                check(
                    "figure_caption_pairing",
                    len(paired) == len(captions) and len(paired) > 0,
                    f"images={len(image_indices)}, paired={len(paired)}, captions={len(captions)}",
                )
            )
            if plan.get("require_lead_in", True):
                lead_ins = sum(
                    1 for image_index, _ in paired if any(paragraphs[i]["text"] for i in range(max(0, image_index - 2), image_index))
                )
                checks.append(check("figure_lead_in", lead_ins == len(paired), f"paired={len(paired)}, lead_ins={lead_ins}"))
            if plan.get("require_analysis_after_caption", True):
                analyses = sum(
                    1
                    for _, caption_index in paired
                    if any(
                        paragraphs[i]["text"] and not CAPTION_RE.match(paragraphs[i]["text"])
                        for i in range(caption_index + 1, min(len(paragraphs), caption_index + 3))
                    )
                )
                checks.append(
                    check("figure_analysis_paragraph", analyses == len(paired), f"paired={len(paired)}, analyses={analyses}")
                )
            if plan.get("require_sequential_captions", True):
                labels = [label for _, label in captions]
                checks.append(check("caption_numbers_unique", len(labels) == len(set(labels)), f"labels={labels}"))

        # ---- 内容硬指标（word）----
        # 图片上限：drawing 数与包内 media 部件数取大者，默认 80，plan 可改。
        # 整本指导书的图片被塞进成稿时 media 部件先膨胀（实测 124/份）。
        maximum_images = int(_plan_number(plan, "maximum_image_count", DEFAULT_MAXIMUM_IMAGE_COUNT))
        media_count = int(document_info.get("media_count", 0))
        image_total = max(len(image_indices), media_count)
        checks.append(check(
            "maximum_image_count",
            image_total <= maximum_images,
            f"document_images={len(image_indices)}, media_parts={media_count}, maximum={maximum_images}",
        ))
        # 图注覆盖率与图题去重。目录条目样式的段落不是图注，不计入。
        caption_records = [
            (index, paragraphs[index]["text"])
            for index, _label in captions
            if not _is_toc_style(paragraphs[index]["style"])
        ]
        # 封面校徽等首个标题之前的装饰图不计入覆盖要求（与配对检查口径一致）；
        # 无标题时全部图片计入，captions=0 不能靠无标题绕过。
        first_heading_index = next(
            (index for index, item in enumerate(paragraphs) if item["level"]), None
        )
        if first_heading_index is None:
            effective_images = len(image_indices)
        else:
            effective_images = sum(
                item["drawing_count"] for item in paragraphs[first_heading_index:]
            )
        require_caption_coverage = plan.get("require_caption_coverage", require_caption_pairing)
        if require_caption_coverage and effective_images:
            checks.append(check(
                "caption_coverage",
                len(caption_records) >= effective_images,
                f"images={effective_images}, captions={len(caption_records)}（图注数须 >= 图片数）",
            ))
        # 图题题文去重：去掉编号标签后规范化题文重复即失败，题文为空也失败
        # （通用句图题重复 28 次曾通过验收）。plan.allow_duplicate_captions=true 可关。
        if plan.get("allow_duplicate_captions") is True:
            checks.append(check("caption_titles_unique", True, "allow_duplicate_captions=true，已关闭图题去重"))
        else:
            titles = [normalize_compact(caption_title(text) or "") for _index, text in caption_records]
            empty_titles = [text for (_index, text), title in zip(caption_records, titles) if not title]
            duplicate_titles = sorted(
                title for title, count in Counter(t for t in titles if t).items() if count > 1
            )
            checks.append(check(
                "caption_titles_unique",
                not empty_titles and not duplicate_titles,
                f"captions={len(caption_records)}, duplicate_titles={duplicate_titles[:5] or 'none'}, "
                f"empty_titles={empty_titles[:5] or 'none'}",
            ))
        # 重复图片哈希占比：引用哈希优先，无引用时用 media 部件哈希。
        referenced_hashes = [
            digest for item in paragraphs for digest in item["image_hashes"] if digest
        ]
        hash_pool = referenced_hashes or list(document_info.get("media_hashes") or [])
        max_duplicate_ratio = _plan_number(
            plan, "maximum_duplicate_image_ratio", DEFAULT_MAX_DUPLICATE_IMAGE_RATIO
        )
        if len(hash_pool) >= 5:
            duplicate_ratio = (len(hash_pool) - len(set(hash_pool))) / len(hash_pool)
            checks.append(check(
                "duplicate_image_hash_ratio",
                duplicate_ratio <= max_duplicate_ratio,
                f"image_refs={len(hash_pool)}, unique={len(set(hash_pool))}, "
                f"duplicate_ratio={duplicate_ratio:.2f}, maximum={max_duplicate_ratio:.2f}",
            ))
        else:
            checks.append(check(
                "duplicate_image_hash_ratio", True,
                f"image_refs={len(hash_pool)}（少于 5，不判重复占比）",
            ))
        # 章节图分布：图总数 >=10 时单章占比 >70% 失败（47/53 图堆一章）。
        # 归属用 outline inventory 的 chapter（无一级标题时退回最近标题）。
        body_figures = document_info["body_figures"]
        max_chapter_ratio = _plan_number(
            plan, "maximum_chapter_figure_ratio", DEFAULT_MAX_CHAPTER_FIGURE_RATIO
        )
        if len(body_figures) >= 10:
            figures_by_chapter = Counter(
                figure["chapter"] or figure["heading"] or "无标题" for figure in body_figures
            )
            top_chapter, top_count = figures_by_chapter.most_common(1)[0]
            top_ratio = top_count / len(body_figures)
            checks.append(check(
                "figure_chapter_distribution",
                top_ratio <= max_chapter_ratio,
                f"figures={len(body_figures)}, top_chapter={top_chapter!r} {top_count} 张"
                f"（{top_ratio:.0%}）, maximum={max_chapter_ratio:.0%}, "
                f"figures_by_chapter={dict(figures_by_chapter)}",
            ))
        else:
            checks.append(check(
                "figure_chapter_distribution", True,
                f"figures={len(body_figures)}（少于 10，不判章节分布）",
            ))

        # 表格缺框线是包内结构问题，不依赖模板比对：模板骨架末行本来就可能没有
        # tcBorders，按末行克隆出的扩展行会整行丢框。整表无框线的设计不在此判失败。
        # 目录域存在也不等于目录内容正确：模板自带的缓存条目会原样留在成稿里
        # （仍列被删除的章节、缺新增章节）。只要成稿含目录域就核对缓存与标题。
        if document_info.get("has_toc_field") and plan.get("require_toc_consistency", True):
            checks.append(check("toc_matches_headings", *document_info["toc_consistency"]))

        # 正文声明的「全部 N 项」与对应编号表的实际行数是否自洽。
        # 附录标题写 84 项、表里只有 55 行这类数字失真属确定性错误。
        if plan.get("require_numeric_consistency", True):
            checks.append(check("numeric_claims_match_tables", *document_info["numeric_claims"]))

        border_issues = document_info["table_border_issues"]
        if border_issues:
            checks.append(
                check(
                    "table_borders_complete",
                    False,
                    "缺框线的表/行: "
                    + "; ".join(f"table#{item['table']} rows={item['rows']}" for item in border_issues[:8]),
                )
            )
        else:
            checks.append(check("table_borders_complete", True, "所有数据表各行均有单元格框线"))

        if template is not None:
            assert template_info is not None
            checks.append(check("output_does_not_overwrite_template", document.resolve() != template.resolve(), str(template.resolve())))
            if plan.get("preserve_section_settings", True):
                checks.append(
                    check(
                        "section_settings_preserved",
                        document_info["sections"] == template_info["sections"],
                        f"template_sections={len(template_info['sections'])}, output_sections={len(document_info['sections'])}",
                    )
                )
            fixed_shapes = [shape for i, shape in enumerate(document_info["tables"]) if i not in document_info["code_tables"]]
            template_shapes = template_info["tables"]
            protected = plan.get("protected_template_tables")
            if plan.get("preserve_table_structure", True):
                checks.append(check("table_structure_preserved", fixed_shapes == template_shapes, f"template={template_shapes}, output excluding code tables={fixed_shapes}"))
            elif protected is not None:
                valid = isinstance(protected, list) and bool(protected) and all(
                    isinstance(pair, list) and len(pair) == 2
                    and all(type(index) is int for index in pair)
                    and 0 <= pair[0] < len(template_shapes)
                    and 0 <= pair[1] < len(document_info["tables"])
                    and pair[1] not in document_info["code_tables"]
                    and template_shapes[pair[0]] == document_info["tables"][pair[1]]
                    for pair in protected
                )
                if valid:
                    valid = all(len({pair[i] for pair in protected}) == len(protected) for i in (0, 1))
                checks.append(check("protected_template_tables_preserved", valid, f"protected={protected}"))
            checks.append(
                check(
                    "header_footer_parts_preserved",
                    document_info["headers"] == template_info["headers"]
                    and document_info["footers"] == template_info["footers"],
                    f"headers={document_info['headers']}, footers={document_info['footers']}",
                )
            )
            # 页脚部件存在 ≠ 分节仍在引用它。模板节 1/2 的 footerReference 一旦在
            # “删除说明段”时被连带清掉，页脚文件还在、正文却整段没有页码。
            if plan.get("preserve_footer_references", True):
                checks.append(
                    check(
                        "footer_references_preserved",
                        document_info["section_footer_refs"] == template_info["section_footer_refs"],
                        f"template={template_info['section_footer_refs']}, output={document_info['section_footer_refs']}",
                    )
                )
            if plan.get("require_toc_if_template_has_toc", True) and template_info["has_toc"]:
                checks.append(check("toc_preserved", document_info["has_toc"], "Template contains a TOC"))
            # 模板重合硬检查：长度 >=30 的正文段落与模板段落规范化后完全相同的
            # 字符占比 > plan.template_overlap_max_ratio（默认 0.6）即失败——
            # 模板示例/说明整段留在成稿里不因「模板自带」而豁免。
            # plan.template_overlap_allowlist（子串列表）命中的段落不计入分子分母，
            # 用于封面声明、固定格式说明等合法保留段。
            overlap_allowlist = _string_list(plan.get("template_overlap_allowlist"))
            overlap_max_ratio = _plan_number(plan, "template_overlap_max_ratio", 0.6)
            template_norms = {
                normalize_compact(item["text"])
                for item in template_info["paragraphs"]
                if len(normalize_compact(item["text"])) >= 30
            }
            eligible_chars = 0
            overlap_chars = 0
            overlap_examples: list[str] = []
            for item in paragraphs:
                if item["level"] or _is_toc_style(item["style"]) or CAPTION_RE.match(item["text"]):
                    continue
                normalized = normalize_compact(item["text"])
                if len(normalized) < 30:
                    continue
                if any(
                    allow in item["text"] or normalize_compact(allow) in normalized
                    for allow in overlap_allowlist
                ):
                    continue
                eligible_chars += len(normalized)
                if normalized in template_norms:
                    overlap_chars += len(normalized)
                    if len(overlap_examples) < 3:
                        overlap_examples.append(item["text"][:40])
            overlap_ratio = overlap_chars / eligible_chars if eligible_chars else 0.0
            checks.append(check(
                "template_overlap_ratio",
                overlap_ratio <= overlap_max_ratio,
                f"overlap_chars={overlap_chars}, eligible_chars={eligible_chars}, "
                f"ratio={overlap_ratio:.2f}, maximum={overlap_max_ratio:.2f}, "
                f"examples={overlap_examples or 'none'}",
            ))


        metrics = {
            "paragraphs": len(paragraphs),
            "body_chars": body_char_count(paragraphs),
            "document_images": len(image_indices),
            "media_parts": int(document_info.get("media_count", 0)),
            "captions": len(captions),
            "tables": len(document_info["tables"]),
            "has_toc": document_info["has_toc"],
            "has_toc_field": document_info.get("has_toc_field", False),
        }
    elif format_name == "ppt":
        declared = int(document_info["slide_count_declared"])
        parts = len(document_info["slide_parts"])
        checks.append(check("slide_parts_match_declared", declared == parts, f"declared={declared}, parts={parts}"))
        empty_titles = [i + 1 for i, title in enumerate(document_info["slide_titles"]) if not title]
        checks.append(check("slide_titles_present", not empty_titles, f"missing_titles={empty_titles or 'none'}"))
        duplicate_titles = [
            title
            for title in {t for t in document_info["slide_titles"] if t}
            if document_info["slide_titles"].count(title) > 1
        ]
        checks.append(check("slide_titles_unique", not duplicate_titles, f"duplicates={duplicate_titles or 'none'}"))
        metrics = {
            "slides": declared,
            "slide_parts": parts,
            "slides_with_text": sum(1 for text in document_info["slide_texts"] if text.strip()),
        }
    else:
        checks.append(
            check(
                "sheets_resolve",
                len(document_info["sheets"]) > 0 and len(document_info["sheets"]) == len(document_info["worksheet_parts"]),
                f"sheets={document_info['sheets']}, worksheet_parts={len(document_info['worksheet_parts'])}",
            )
        )
        metrics = {
            "sheets": len(document_info["sheets"]),
            "worksheet_parts": len(document_info["worksheet_parts"]),
            "non_empty_cells": len(document_info["cell_texts"]),
        }

    if plan.get("require_student_voice", False):
        passed, evidence = review_passed(plan, "student_voice_review")
        checks.append(check("student_voice_review", passed, evidence))
    if plan.get("require_visual_review", True):
        passed, evidence = review_passed(plan, "visual_review")
        # 页码级定位是硬要求：「全部页面已检查」这类套话无页码即失败。
        if passed and not PAGE_EVIDENCE_RE.search(evidence):
            passed = False
            evidence += " | visual_review evidence 缺少页码级定位（须含 第N页 / page N / p.N）"
        checks.append(check("rendered_document_review", passed, evidence))

    overall_pass = all(item["status"] != "failed" for item in checks)
    return {
        "$schema": SCHEMA,
        "format": format_name,
        "document": {
            "path": str(document.resolve()),
            "sha256": document_hash,
            "size": document.stat().st_size,
        },
        "template": str(template.resolve()) if template else "",
        "metrics": metrics,
        "engine_validation": {
            "required": bool(plan.get("require_engine_validation", False)),
            "report": str(engine_report_path.resolve()) if engine_report_path else "",
            "engine": (engine_report or {}).get("engine", {}).get("name", ""),
        },
        "checks": checks,
        **({"outline_coverage": outline_record} if outline_record is not None else {}),
        **({"word_improvement_review": improvement_review} if improvement_review is not None else {}),
        "overall_pass": overall_pass,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate an AutoFlow office artifact (.docx/.pptx/.xlsx) against its template and plan.")
    parser.add_argument("--document", required=True)
    parser.add_argument("--format", required=True, choices=sorted(OFFICE_FORMATS))
    parser.add_argument("--template")
    parser.add_argument("--plan")
    parser.add_argument("--engine-report", help="Report produced by office_engine.py validate.")
    parser.add_argument("--report", required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    report_path = Path(args.report).expanduser().resolve()
    try:
        report = validate(
            Path(args.document).expanduser().resolve(),
            args.format,
            Path(args.template).expanduser().resolve() if args.template else None,
            load_plan(Path(args.plan).expanduser().resolve() if args.plan else None),
            Path(args.engine_report).expanduser().resolve() if args.engine_report else None,
        )
    except ValidationFailure as exc:
        report = {
            "$schema": SCHEMA,
            "format": args.format,
            "document": {"path": str(Path(args.document).expanduser().resolve()), "sha256": "", "size": 0},
            "checks": [{"name": "office_package", "status": "failed", "evidence": str(exc)}],
            "overall_pass": False,
        }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("overall_pass") else 1


if __name__ == "__main__":
    sys.exit(main())
