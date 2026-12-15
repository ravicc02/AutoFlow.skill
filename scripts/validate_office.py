from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import re
import sys
import zipfile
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
# 图注：以“图 N 标题”开头；排除“图 N 中/里/所…”这类正文引子句（它们是分析段，不是图注）。
CAPTION_RE = re.compile(r"^\s*图\s*([0-9]+(?:[-.]\d+)*)\s+(?![中里所示，,。.])")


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
            paragraphs = list(root.iter(f"{W}p"))
            records = []
            for paragraph in paragraphs:
                drawing_count = len(list(paragraph.iter(f"{W}drawing"))) + len(list(paragraph.iter(f"{W}pict")))
                records.append(
                    {
                        "text": paragraph_text(paragraph),
                        "style": style_names.get(paragraph_style(paragraph), paragraph_style(paragraph)),
                        "drawing_count": drawing_count,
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
            # 标题层级：识别 Heading 1/2 或“1（3）标题”式编号段落，供目录结构检查使用。
            headings = []
            for item in records:
                text = (item["text"] or "").strip()
                style_key = (item["style"] or "").casefold()
                level = None
                if style_key.startswith("heading"):
                    digits = "".join(ch for ch in style_key if ch.isdigit())
                    level = int(digits) if digits else None
                if level is not None and text:
                    headings.append({"level": level, "text": text})
            return {
                "paragraphs": records,
                "headings": headings,
                "full_text": full_text,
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
                "headers": sorted(name for name in names if re.fullmatch(r"word/header\d+\.xml", name)),
                "footers": sorted(name for name in names if re.fullmatch(r"word/footer\d+\.xml", name)),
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


def empty_slot_notes(text: str) -> list[str]:
    """Return explanatory notes that were written into a slot meant to stay empty."""
    return [pattern.pattern for pattern in EMPTY_SLOT_NOTE_PATTERNS if pattern.search(text)]


def student_person_findings(text: str) -> tuple[list[str], bool]:
    """Return (third-person-to-student patterns matched, first-person evidence found)."""
    third = [pattern.pattern for pattern in STUDENT_THIRD_PERSON_PATTERNS if pattern.search(text)]
    first = any(pattern.search(text) for pattern in STUDENT_FIRST_PERSON_PATTERNS)
    return third, first


def review_passed(plan: dict, key: str) -> tuple[bool, str]:
    review = plan.get(key) or {}
    evidence = str(review.get("evidence", "")).strip()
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

    numbers = records("number_crosscheck", 3, ("name", "value", "evidence_source"))
    if numbers is None or len({item["name"] for item in numbers}) < 3:
        return False, "number_crosscheck 至少 3 个不同结构性数字，含 name、value、locations、evidence_source"
    for item in numbers:
        positions = item.get("locations")
        if (not isinstance(positions, list) or not positions
                or any(not isinstance(p, str) or not p.strip() for p in positions)):
            return False, "number_crosscheck 每项须记录全部出现位置 → 证据来源"
    figures = records("figure_audit", 2, ("figure", "location", "actual_content", "caption", "assessment", "status"))
    if figures is None or len({item["figure"] for item in figures}) < 2:
        return False, "figure_audit 至少 2 张不同图，须写画面实际内容 → 题注/说明是否一致"
    if sum(p.get("drawing_count", 0) for p in paragraphs) < 2:
        return False, "figure_audit 的两张图须实际存在于当前 Word"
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

    if format_name == "word":
        full_text = document_info["full_text"]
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
        instruction_hits = [
            pattern.pattern
            for pattern in FORMAT_INSTRUCTION_PATTERNS
            if pattern.search(full_text)
            and (template_info is None or not pattern.search(template_info["full_text"]))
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
        forbidden_phrases = [str(p) for p in (plan.get("forbidden_phrases") or []) if str(p).strip()]
        note_hits = []
        for p in document_info["paragraphs"]:
            text = p["text"] or ""
            if (p["style"] or "").casefold() in {s.casefold() for s in document_info.get("code_styles", [])}:
                continue
            literal = any(pattern.search(text) for pattern in DELIVERY_LABEL_PATTERNS)
            phrase = any(phrase in text for phrase in forbidden_phrases)
            if literal or phrase:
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
        # R1 目录是否照搬清单、证据是否单独成章属语义判断，由 Agent 依当前指导书负责
        # （references/judgment-rules.md R1）。脚本只给提示性线索（一级标题与清单同名占比、
        # 以证据命名的一级标题），status=info，不阻断交付，也不套用跨文档的固定阈值。
        l1 = [h for h in document_info.get("headings", []) if h["level"] == 1]
        guide_entries = plan.get("guidebook_outline") or []
        guide_norm = (
            {_normalize_heading(str(item)) for item in guide_entries if str(item).strip()}
            if isinstance(guide_entries, (list, tuple)) else set()
        )
        guide_norm.discard("")
        l1_norm = [_normalize_heading(h["text"]) for h in l1]
        matched = [h["text"] for h, n in zip(l1, l1_norm) if n and n in guide_norm]
        ratio = len(matched) / len(l1) if l1 else 0.0
        evidence_like = [
            h["text"] for h in l1
            if re.search(r"(运行证据|实证截图|截图合集|截图汇总|运行截图|证据汇总|证据索引|运行实录|实测记录)", h["text"], re.IGNORECASE)
        ]
        checks.append({
            "name": "outline_review",
            "status": "info",
            "evidence": (
                f"level1={len(l1)}, matched_guidebook={len(matched)}, ratio={ratio:.2f}, "
                f"evidence_named_headings={evidence_like or 'none'} "
                "(Agent 依 R1 判断目录是否照搬清单，仅为提示，不是失败)"
            ),
        })
        required_code = plan.get("expected_code_blocks")
        if required_code is not None or document_info["unboxed_code_count"]:
            count = len(document_info["code_tables"])
            checks.append(check("code_blocks_in_single_cell_tables", not document_info["unboxed_code_count"] and (required_code is None or count == required_code), f"expected={required_code}, found={count}, unboxed={document_info['unboxed_code_count']}"))
        paragraphs = document_info["paragraphs"]
        nonempty = [item for item in paragraphs if item["text"]]
        if plan.get("require_title", False):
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
        if plan.get("require_toc", False):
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
        minimum_images = int(plan.get("minimum_image_count", 0) or 0)
        checks.append(
            check(
                "minimum_image_count",
                len(image_indices) >= minimum_images,
                f"document_images={len(image_indices)}, required={minimum_images}",
            )
        )

        if plan.get("require_caption_pairing", False):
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

        metrics = {
            "paragraphs": len(paragraphs),
            "document_images": len(image_indices),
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
