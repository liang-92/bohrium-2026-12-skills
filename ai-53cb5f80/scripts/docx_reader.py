"""Minimal, dependency-free DOCX reader for candidate anchors.

The reader keeps paragraph order, character offsets, run-level yellow
highlighting and table context.  It intentionally does not try to reproduce
Word layout; a paragraph id plus character offsets is the stable anchor used
by the Skill.
"""

from __future__ import annotations

import hashlib
import re
import zipfile
from pathlib import Path
from typing import Any, Iterator
from xml.etree import ElementTree as ET

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class DocxError(RuntimeError):
    pass


def qn(tag: str) -> str:
    return f"{W}{tag}"


def _attr(el: ET.Element | None, name: str) -> str:
    if el is None:
        return ""
    return str(el.get(qn(name)) or el.get(name) or "")


def _props_highlight(rpr: ET.Element | None) -> bool | None:
    if rpr is None:
        return None
    highlight = rpr.find(qn("highlight"))
    if highlight is not None:
        value = _attr(highlight, "val").strip().lower()
        if value in {"yellow", "darkyellow"}:
            return True
        return False
    shd = rpr.find(qn("shd"))
    if shd is not None:
        fill = _attr(shd, "fill").strip().lower()
        if fill in {"ffff00", "fff200", "ffeb3b", "yellow", "ffc000"}:
            return True
    return None


def _load_styles(archive: zipfile.ZipFile) -> dict[str, dict[str, Any]]:
    styles: dict[str, dict[str, Any]] = {}
    try:
        raw = archive.read("word/styles.xml")
    except KeyError:
        return styles
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return styles
    for style in root.findall(qn("style")):
        sid = _attr(style, "styleId")
        if not sid:
            continue
        based = style.find(qn("basedOn"))
        styles[sid] = {
            "highlight": _props_highlight(style.find(qn("rPr"))),
            "based_on": _attr(based, "val"),
            "name": _attr(style.find(qn("name")), "val"),
        }
    return styles


def _style_highlight(styles: dict[str, dict[str, Any]], sid: str) -> bool | None:
    seen: set[str] = set()
    current = sid
    while current and current not in seen:
        seen.add(current)
        item = styles.get(current) or {}
        value = item.get("highlight")
        if value is not None:
            return bool(value)
        current = str(item.get("based_on") or "")
    return None


def _run_text(run: ET.Element) -> str:
    parts: list[str] = []
    for child in run.iter():
        if child.tag == qn("t"):
            parts.append(child.text or "")
        elif child.tag == qn("tab"):
            parts.append("\t")
        elif child.tag in {qn("br"), qn("cr")}:
            parts.append("\n")
    return "".join(parts)


def _comment_text(comment: ET.Element) -> str:
    paragraphs: list[str] = []
    for para in comment.findall(qn("p")):
        paragraphs.append(_run_text(para))
    if not paragraphs:
        return _run_text(comment)
    return "\n".join(part for part in paragraphs if part).strip()


def _comment_part_name(archive: zipfile.ZipFile) -> str:
    """Resolve the comments part through document.xml.rels when possible."""
    rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    try:
        raw = archive.read("word/_rels/document.xml.rels")
        root = ET.fromstring(raw)
    except (KeyError, ET.ParseError):
        return "word/comments.xml"
    for rel in root.findall(f"{{{rel_ns}}}Relationship"):
        if str(rel.get("Type", "")).endswith("/comments"):
            target = str(rel.get("Target", "")).strip().replace("\\", "/")
            if not target:
                continue
            target = target.lstrip("/")
            if target.startswith("word/"):
                return target
            return "word/" + target
    return "word/comments.xml"


def _load_comments(archive: zipfile.ZipFile) -> dict[str, dict[str, Any]]:
    """Read native Word comments so author instructions are not lost."""
    try:
        raw = archive.read(_comment_part_name(archive))
    except KeyError:
        return {}
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return {}
    comments: dict[str, dict[str, Any]] = {}
    for comment in root.findall(qn("comment")):
        cid = _attr(comment, "id").strip()
        if not cid:
            continue
        comments[cid] = {
            "comment_id": cid,
            "author": _attr(comment, "author").strip(),
            "date": _attr(comment, "date").strip(),
            "text": _comment_text(comment),
        }
    return comments


def _run_highlight(run: ET.Element, styles: dict[str, dict[str, Any]]) -> bool:
    rpr = run.find(qn("rPr"))
    direct = _props_highlight(rpr)
    if direct is not None:
        return direct
    if rpr is not None:
        style_el = rpr.find(qn("rStyle"))
        if style_el is not None:
            style_value = _style_highlight(styles, _attr(style_el, "val"))
            if style_value is not None:
                return style_value
    return False


def _paragraph_style(p: ET.Element) -> str:
    ppr = p.find(qn("pPr"))
    if ppr is None:
        return ""
    style = ppr.find(qn("pStyle"))
    return _attr(style, "val")


def _heading_level(p: ET.Element) -> int:
    style = _paragraph_style(p)
    match = re.search(r"(?:heading|标题)\s*([1-9])", style, re.I)
    if match:
        return int(match.group(1))
    ppr = p.find(qn("pPr"))
    if ppr is not None:
        outline = ppr.find(qn("outlineLvl"))
        if outline is not None:
            try:
                value = int(_attr(outline, "val"))
                if 0 <= value < 9:
                    return value + 1
            except ValueError:
                pass
    return 0


def _bookmarks(p: ET.Element) -> list[str]:
    names: list[str] = []
    for child in p.iter():
        if child.tag == qn("bookmarkStart"):
            name = _attr(child, "name").strip()
            if name and name != "_GoBack":
                names.append(name)
    return names


def _iter_blocks(parent: ET.Element, table_ctx: dict[str, Any] | None = None) -> Iterator[tuple[ET.Element, dict[str, Any] | None]]:
    """Yield paragraphs in document order, including paragraphs in tables."""
    for child in list(parent):
        if child.tag == qn("p"):
            yield child, table_ctx
        elif child.tag == qn("tbl"):
            table_ctx = table_ctx or {}
            table_index = int(table_ctx.get("table_index", 0)) + 1
            for row_index, row in enumerate(child.findall(qn("tr")), start=1):
                for cell_index, cell in enumerate(row.findall(qn("tc")), start=1):
                    ctx = {
                        "in_table": True,
                        "table_index": table_index,
                        "row_index": row_index,
                        "cell_index": cell_index,
                    }
                    yield from _iter_blocks(cell, ctx)
        elif child.tag in {qn("sdt"), qn("sdtContent"), qn("txbxContent"), qn("body")}:
            yield from _iter_blocks(child, table_ctx)
        else:
            # Nested content controls and text boxes can contain paragraphs.
            for grandchild in list(child):
                if grandchild.tag in {qn("p"), qn("tbl"), qn("sdt"), qn("sdtContent"), qn("txbxContent")}:
                    yield from _iter_blocks(child, table_ctx)
                    break


def _highlight_spans(paragraph_text: str, runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for run in runs:
        if not run["highlighted"] or not run["text"]:
            continue
        start, end = int(run["start"]), int(run["end"])
        if current is None:
            current = {"start": start, "end": end}
        elif start - int(current["end"]) <= 1 and not paragraph_text[int(current["end"]):start].strip():
            current["end"] = end
        else:
            spans.append(current)
            current = {"start": start, "end": end}
    if current is not None:
        spans.append(current)

    cleaned: list[dict[str, Any]] = []
    for span in spans:
        start, end = int(span["start"]), int(span["end"])
        while start < end and paragraph_text[start].isspace():
            start += 1
        while end > start and paragraph_text[end - 1].isspace():
            end -= 1
        if end > start:
            cleaned.append(
                {
                    "start": start,
                    "end": end,
                    "text": paragraph_text[start:end],
                }
            )
    return cleaned


def parse_docx(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        raise DocxError(f"DOCX not found: {p.name}")
    try:
        archive = zipfile.ZipFile(p)
    except (zipfile.BadZipFile, OSError) as exc:
        raise DocxError(f"not a readable DOCX: {p.name}") from exc
    with archive:
        try:
            raw = archive.read("word/document.xml")
        except KeyError as exc:
            raise DocxError(f"missing word/document.xml: {p.name}") from exc
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as exc:
            raise DocxError(f"invalid document.xml: {p.name}") from exc
        styles = _load_styles(archive)
        comments_map = _load_comments(archive)
        tracked_changes = {
            "insertions": sum(1 for _ in root.iter(qn("ins"))),
            "deletions": sum(1 for _ in root.iter(qn("del"))),
        }

    body = root.find(qn("body"))
    if body is None:
        raise DocxError(f"missing body: {p.name}")

    paragraphs: list[dict[str, Any]] = []
    section_stack: list[str] = []
    for index, (para, table_ctx) in enumerate(_iter_blocks(body), start=1):
        text_parts: list[str] = []
        runs: list[dict[str, Any]] = []
        for run in para.iter(qn("r")):
            value = _run_text(run)
            if not value:
                continue
            start = sum(len(x) for x in text_parts)
            text_parts.append(value)
            runs.append(
                {
                    "text": value,
                    "start": start,
                    "end": start + len(value),
                    "highlighted": _run_highlight(run, styles),
                    "style": _attr(run.find(qn("rPr")), "rStyle") if run.find(qn("rPr")) is not None else "",
                }
            )
        text = "".join(text_parts)
        comment_ids: list[str] = []
        for child in para.iter():
            if child.tag in {qn("commentRangeStart"), qn("commentReference")}:
                cid = _attr(child, "id").strip()
                if cid and cid not in comment_ids:
                    comment_ids.append(cid)
        paragraph_comments = [comments_map[cid] for cid in comment_ids if cid in comments_map]
        style = _paragraph_style(para)
        level = _heading_level(para)
        heading = level > 0 and bool(text.strip())
        if heading:
            section_stack = section_stack[: level - 1]
            section_stack.append(text.strip())
        section = " > ".join(section_stack)
        paragraphs.append(
            {
                "paragraph_id": f"P{index:03d}",
                "index": index,
                "text": text,
                "style": style,
                "heading_level": level,
                "is_heading": heading,
                "section": section,
                "bookmarks": _bookmarks(para),
                "in_table": bool(table_ctx),
                "table": table_ctx or {},
                "comments": paragraph_comments,
                "highlight_spans": _highlight_spans(text, runs),
                "runs": runs,
            }
        )

    try:
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        digest = ""

    warnings: list[str] = []
    if not paragraphs:
        warnings.append("文档未解析出任何段落")
    if tracked_changes["insertions"] or tracked_changes["deletions"]:
        warnings.append(
            f"文档含修订痕迹（插入 {tracked_changes['insertions']}、删除 {tracked_changes['deletions']}），需核对是否以接受修订后的文本为准"
        )

    return {
        "source": p.name,
        "sha256": digest,
        "paragraphs": paragraphs,
        "comments": list(comments_map.values()),
        "tracked_changes": tracked_changes,
        "warnings": warnings,
    }


def extract_highlight_candidates(document: dict[str, Any], case_id: str = "CASE") -> list[dict[str, Any]]:
    """Create a deterministic candidate list from highlighted spans.

    This is only a fallback for inputs that do not provide a candidate list.
    It never guesses which natural-language phrases are "AI-like".
    """
    candidates: list[dict[str, Any]] = []
    ordinal = 0
    for para in document.get("paragraphs", []):
        for span in para.get("highlight_spans", []):
            ordinal += 1
            candidates.append(
                {
                    "candidate_id": f"{case_id}-{ordinal}",
                    "text": span["text"],
                    "paragraph_id": para["paragraph_id"],
                    "char_start": span["start"],
                    "char_end": span["end"],
                    "highlighted": True,
                    "source": "docx_highlight",
                }
            )
    return candidates
