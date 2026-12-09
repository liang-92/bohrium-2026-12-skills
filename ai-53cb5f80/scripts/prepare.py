"""Normalize an input case into a context packet.

Supported inputs:
  * a case directory containing input.json/case.json plus a .docx
  * a single input.json that names a .docx
  * a single .docx (candidate spans then come from yellow highlights)
  * a JSON-only fixture with explicit paragraphs (used by the examples)

The packet is a read-only view of the author's text.  It does not judge the
candidates; judgment happens in judge.py after an agent or model has read the
context.
"""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path
from typing import Any

import common
import docx_reader


def _as_path(value: Any, base: Path) -> Path | None:
    if isinstance(value, dict):
        value = common.first_nonempty(
            value.get("path"),
            value.get("file"),
            value.get("name"),
            value.get("filename"),
            value.get("staged_path"),
            default="",
        )
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip().replace("\\", "/")
    p = Path(raw)
    if p.is_absolute():
        return p
    return (base / p).resolve()


def _docx_path_candidates(value: Any, base: Path) -> list[Path]:
    """Resolve a material path against the case dir and its ancestors.

    The public C01/C02/C03 inputs use ``material.path`` such as
    ``materials/C01_固定案例.docx``.  That path is not necessarily relative
    to the input.json itself; the platform may mount the same material under
    ``resources/materials`` or ``/app/materials``.  Try the bounded ancestors
    before falling back to a filename search.
    """
    if isinstance(value, dict):
        raw = common.first_nonempty(
            value.get("path"),
            value.get("file"),
            value.get("name"),
            value.get("filename"),
            value.get("staged_path"),
            default="",
        )
    else:
        raw = value
    if not isinstance(raw, str) or not raw.strip():
        return []
    raw = raw.strip().replace("\\", "/")
    p = Path(raw)
    if p.is_absolute():
        return [p]
    roots = [base, base.parent, base.parent.parent, base.parent.parent.parent]
    out: list[Path] = []
    for root in roots:
        candidate = (root / p).resolve()
        if candidate not in out:
            out.append(candidate)
    return out


def _collect_docx_paths(value: Any, base: Path, out: list[Path]) -> None:
    if isinstance(value, str):
        candidates = _docx_path_candidates(value, base)
        for p in candidates:
            if p.suffix.lower() == ".docx" and p not in out:
                out.append(p)
    elif isinstance(value, dict):
        for key in ("path", "file", "name", "filename", "staged_path", "docx", "word", "document"):
            if key in value:
                _collect_docx_paths(value[key], base, out)
        for key in ("files", "materials", "resources", "attachments", "material"):
            if key in value:
                _collect_docx_paths(value[key], base, out)
    elif isinstance(value, list):
        for item in value:
            _collect_docx_paths(item, base, out)


def _find_docx(data: dict[str, Any], base: Path, *, allow_glob: bool = True) -> Path | None:
    expected_sha = _material_sha(data)
    found: list[Path] = []
    for key in (
        "docx",
        "docx_file",
        "word",
        "word_file",
        "document",
        "document_file",
        "source_docx",
        "manuscript",
        "material",
        "source_material",
        "file",
        "files",
        "materials",
        "resources",
    ):
        if key in data:
            _collect_docx_paths(data[key], base, found)
    # An explicitly resolved path is authoritative: return it even if the
    # recorded hash differs, so the packet can report the version mismatch
    # instead of silently pretending the file is absent.
    for p in found:
        if p.is_file():
            return p
    # A material path may be relative to a mounted resources root rather than
    # to input.json.  Search the filename in the bounded case/output roots.
    # When input.json records a SHA-256, a fallback file with a different hash
    # is not treated as the requested material: otherwise a sibling fixture
    # with the same filename can contaminate the candidate set.
    for p in found:
        for root in (base, base.parent, base.parent.parent, base.parent.parent.parent):
            if not root.is_dir() or root == Path(root.anchor):
                continue
            try:
                matches = (q for q in root.rglob(p.name) if q.is_file())
                for match in matches:
                    if expected_sha:
                        try:
                            if common.sha256_file(match).lower() != expected_sha.lower():
                                continue
                        except OSError:
                            continue
                    return match
            except OSError:
                continue
    if allow_glob:
        for p in sorted(base.glob("*.docx")):
            if not p.is_file():
                continue
            if expected_sha:
                try:
                    if common.sha256_file(p).lower() != expected_sha.lower():
                        continue
                except OSError:
                    continue
            return p
    return None


def _load_json(path: Path) -> dict[str, Any]:
    data = common.load_json(path, default=None)
    if isinstance(data, dict):
        return data
    if isinstance(data, list):
        return {"candidates": data}
    return {}


def _find_case_json(base: Path) -> Path | None:
    for name in ("input.json", "case.json", "candidates.json", "case_input.json"):
        p = base / name
        if p.is_file():
            return p
    matches = sorted(base.glob("*.json"))
    for p in matches:
        try:
            data = _load_json(p)
        except Exception:
            continue
        if any(key in data for key in ("case_id", "candidates", "candidate_list", "paragraphs", "docx", "word_file")):
            return p
    return None


def locate_input(value: str) -> tuple[Path, dict[str, Any], Path]:
    """Return (json_or_docx_path, data, base_dir)."""
    p = Path(value).expanduser().resolve()
    if p.is_dir():
        case_json = _find_case_json(p)
        if case_json is not None:
            return case_json, _load_json(case_json), p
        docx_files = sorted(p.glob("*.docx"))
        if docx_files:
            return docx_files[0], {}, p
        # A case root may contain environment/cases/C0X/input.json.
        nested = sorted(p.glob("**/input.json"))
        if nested:
            chosen = nested[0]
            return chosen, _load_json(chosen), chosen.parent
        raise FileNotFoundError(f"未在目录中找到 input.json、case.json 或 .docx：{p.name}")
    if p.is_file() and p.suffix.lower() == ".json":
        return p, _load_json(p), p.parent
    if p.is_file() and p.suffix.lower() == ".docx":
        return p, {}, p.parent
    raise FileNotFoundError(f"输入不存在或不是 JSON/DOCX：{p}")


def _normalize_candidate_id(raw: Any, case_id: str, index: int) -> str:
    if raw is None or str(raw).strip() == "":
        return f"{case_id}-{index}"
    value = str(raw).strip()
    # Preserve any id that already carries a prefix or separator: the task
    # requires candidate ids to match the input verbatim, including leading
    # zeros and mixed case such as C03-01.
    if re.fullmatch(r"\d+", value):
        return f"{case_id}-{value}"
    return value


def _candidate_items(data: dict[str, Any], base: Path) -> list[Any]:
    for key in (
        "candidates",
        "candidate_list",
        "candidate_items",
        "flagged_candidates",
        "items",
        "anchors",
        "candidate_phrases",
    ):
        value = data.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            nested = value.get("items") or value.get("candidates")
            if isinstance(nested, list):
                return nested
            # A mapping of candidate_id -> text or candidate object.
            out: list[dict[str, Any]] = []
            for cid, item in value.items():
                if isinstance(item, dict):
                    item = dict(item)
                    item.setdefault("candidate_id", cid)
                    out.append(item)
                else:
                    out.append({"candidate_id": cid, "text": str(item)})
            if out:
                return out
    for name in ("candidates.json", "candidate-list.json", "candidate_list.json"):
        p = base / name
        if p.is_file():
            loaded = common.load_json(p, default=[])
            if isinstance(loaded, list):
                return loaded
            if isinstance(loaded, dict):
                return _candidate_items(loaded, base)
    return []


def _candidate_groups(data: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ("candidate_groups", "candidate_group", "groups", "grouped_candidates"):
        value = data.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
        if isinstance(value, dict):
            nested = value.get("items") or value.get("groups") or value.get("candidates")
            if isinstance(nested, list):
                return [item for item in nested if isinstance(item, dict)]
            if value.get("id") or value.get("members"):
                return [value]
    return []


def _group_id(group: dict[str, Any], case_id: str, index: int) -> str:
    raw = common.first_nonempty(
        group.get("id"),
        group.get("candidate_id"),
        group.get("candidate_no"),
        default=None,
    )
    return _normalize_candidate_id(raw, case_id, index)


def _group_members(group: dict[str, Any]) -> list[str]:
    raw = group.get("members")
    if isinstance(raw, str):
        return [raw]
    if isinstance(raw, list):
        out: list[str] = []
        for item in raw:
            if isinstance(item, dict):
                value = common.first_nonempty(item.get("text"), item.get("quote"), item.get("value"), default="")
            else:
                value = item
            if str(value).strip():
                out.append(str(value).strip())
        return out
    return []


def _group_anchor(group: dict[str, Any]) -> str:
    return str(
        common.first_nonempty(
            group.get("paragraph_anchor"),
            group.get("anchor"),
            group.get("paragraph"),
            group.get("quote"),
            default="",
        )
    ).strip()


def _find_paragraph_by_anchor(paragraphs: list[dict[str, Any]], anchor: str) -> dict[str, Any] | None:
    if not anchor:
        return None
    for para in paragraphs:
        if anchor in para.get("text", ""):
            return para
    for para in paragraphs:
        if common.find_quote_loose(para.get("text", ""), anchor):
            return para
    return None


def _member_spans(paragraph_text: str, members: list[str]) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    cursor = 0
    for member in members:
        member = str(member).strip()
        if not member:
            continue
        pos = paragraph_text.find(member, cursor)
        end = pos + len(member) if pos >= 0 else -1
        if pos < 0:
            found = common.find_quote_loose(paragraph_text[cursor:], member)
            if found:
                pos = cursor + found["start"]
                end = cursor + found["end"]
        if pos < 0 or end <= pos:
            continue
        spans.append({"start": pos, "end": end, "text": paragraph_text[pos:end]})
        cursor = end
    return spans


def _attach_group(
    group: dict[str, Any],
    index: int,
    case_id: str,
    document: dict[str, Any],
) -> dict[str, Any]:
    paragraphs = document.get("paragraphs", [])
    gid = _group_id(group, case_id, index)
    anchor = _group_anchor(group)
    members = _group_members(group)
    anchor_para = _find_paragraph_by_anchor(paragraphs, anchor)
    para = anchor_para
    spans: list[dict[str, int]] = []
    if para is not None:
        spans = _member_spans(para.get("text", ""), members)
    if members and (para is None or len(spans) < len(members)):
        best_para = para
        best_spans = spans
        for candidate_para in paragraphs:
            candidate_spans = _member_spans(candidate_para.get("text", ""), members)
            if len(candidate_spans) > len(best_spans):
                best_para, best_spans = candidate_para, candidate_spans
        para, spans = best_para, best_spans
    if para is None:
        return {
            "candidate_id": gid,
            "text": anchor or " ".join(members),
            "paragraph_id": paragraphs[0].get("paragraph_id", "P000") if paragraphs else "P000",
            "char_start": 0,
            "char_end": 0,
            "sentence": "",
            "paragraph_text": paragraphs[0].get("text", "") if paragraphs else "",
            "section": paragraphs[0].get("section", "") if paragraphs else "",
            "highlighted": False,
            "source": "candidate_group",
            "anchor_status": "unmatched",
            "anchor_precision": "none",
            "group": {
                "members": members,
                "member_spans": [],
                "scope": str(group.get("scope") or ""),
                "label_on": str(group.get("label_on") or ""),
                "reference_boundary": str(group.get("reference_boundary") or ""),
                "paragraph_anchor": anchor,
            },
        }

    ptext = para.get("text", "")
    if spans:
        start = spans[0]["start"]
        end = spans[-1]["end"]
    else:
        found = common.find_quote_loose(ptext, anchor) if anchor else None
        start = found["start"] if found else 0
        end = found["end"] if found else 0
    if end <= start:
        start, end = 0, min(len(ptext), max(1, len(anchor)))
    quote = ptext[start:end]
    comments: list[dict[str, Any]] = []
    seen_comments: set[str] = set()
    for source_para in (anchor_para, para):
        if source_para is None:
            continue
        for comment in source_para.get("comments", []) or []:
            if not isinstance(comment, dict):
                continue
            key = str(comment.get("comment_id") or comment.get("text") or "")
            if key and key in seen_comments:
                continue
            if key:
                seen_comments.add(key)
            comments.append(comment)
    return {
        "candidate_id": gid,
        "text": quote,
        "paragraph_id": para.get("paragraph_id", "P000"),
        "char_start": start,
        "char_end": end,
        "sentence": ptext,
        "paragraph_text": ptext,
        "section": para.get("section", ""),
        "highlighted": True,
        "source": "candidate_group",
        "anchor_status": "matched",
        "anchor_precision": "group",
        "comments": comments,
        "group": {
            "members": members,
            "member_spans": spans,
            "scope": str(group.get("scope") or ""),
            "label_on": str(group.get("label_on") or ""),
            "reference_boundary": str(group.get("reference_boundary") or ""),
            "paragraph_anchor": anchor,
        },
    }


def _candidate_text(item: Any) -> str:
    if isinstance(item, str):
        return item
    if not isinstance(item, dict):
        return str(item)
    for key in (
        "text",
        "quote",
        "surface",
        "surface_form",
        "candidate_text",
        "matched_text",
        "highlight_text",
        "content",
        "span",
        "value",
        "phrase",
        "original",
        "sentence",
        "paragraph_anchor",
    ):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    anchor = item.get("anchor")
    if isinstance(anchor, dict):
        return _candidate_text(anchor)
    return ""


def _candidate_para(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    for key in ("paragraph_id", "para_id", "paragraph", "para", "block_id", "locator", "paragraph_index", "para_index"):
        value = item.get(key)
        if isinstance(value, (int, float)):
            return str(int(value))
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict):
            inner = common.first_nonempty(value.get("paragraph_id"), value.get("id"), value.get("para"), default="")
            if inner:
                return str(inner)
    return ""


def _candidate_offsets(item: Any) -> tuple[int | None, int | None]:
    if not isinstance(item, dict):
        return None, None
    start = common.first_nonempty(item.get("char_start"), item.get("start"), item.get("start_offset"), item.get("offset"), default=None)
    end = common.first_nonempty(item.get("char_end"), item.get("end"), item.get("end_offset"), default=None)
    try:
        start_i = int(start) if start is not None else None
    except (TypeError, ValueError):
        start_i = None
    try:
        end_i = int(end) if end is not None else None
    except (TypeError, ValueError):
        end_i = None
    if start_i is not None and start_i < 0:
        start_i = None
    if end_i is not None and end_i < 0:
        end_i = None
    return start_i, end_i


def _candidate_occurrence(item: Any) -> int:
    """Read a 1-based occurrence hint without treating a list index as one."""
    if not isinstance(item, dict):
        return 0
    for key in ("occurrence", "occurrence_index", "occurrence_no", "nth_occurrence"):
        value = item.get(key)
        if isinstance(value, bool):
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number > 0:
            return number
    return 0


def _occurrences(text: str, quote: str) -> list[dict[str, Any]]:
    """All non-overlapping placements of quote in text, exact first.

    The caller uses the index in this list as the 1-based occurrence, so a
    repeated quote is never silently collapsed onto the first hit.
    """
    text = text or ""
    quote = (quote or "").strip()
    if not quote:
        return []
    exact: list[dict[str, Any]] = []
    cursor = 0
    while cursor <= len(text):
        pos = text.find(quote, cursor)
        if pos < 0:
            break
        exact.append({"start": pos, "end": pos + len(quote), "precision": "exact"})
        cursor = pos + max(1, len(quote))
    if exact:
        return exact
    loose: list[dict[str, Any]] = []
    cursor = 0
    while cursor < len(text):
        found = common.find_quote_loose(text[cursor:], quote)
        if not found:
            break
        start = cursor + int(found["start"])
        end = cursor + int(found["end"])
        loose.append({"start": start, "end": end, "precision": found.get("precision", "loose")})
        cursor = max(end, cursor + 1)
    return loose


def _candidate_id(item: Any, case_id: str, index: int) -> str:
    if isinstance(item, dict):
        raw = common.first_nonempty(
            item.get("candidate_id"),
            item.get("id"),
            item.get("candidate_no"),
            item.get("candidate_number"),
            item.get("anchor_id"),
            item.get("label"),
            item.get("key"),
            default=None,
        )
    else:
        raw = None
    return _normalize_candidate_id(raw, case_id, index)


def _resolve_para_id(value: str, paragraphs: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not value:
        return None
    raw = value.strip()
    direct = {p["paragraph_id"].casefold(): p for p in paragraphs}
    if raw.casefold() in direct:
        return direct[raw.casefold()]
    for p in paragraphs:
        names = {str(x).casefold() for x in p.get("bookmarks", [])}
        if raw.casefold() in names:
            return p
    keyword = re.search(r"(?:paragraph|para|block|段落)\s*[#:]?\s*(\d+)", raw, re.I)
    if keyword:
        pid = f"P{int(keyword.group(1)):03d}"
        if pid.casefold() in direct:
            return direct[pid.casefold()]
    match = re.search(r"(?:p|para|paragraph|¶|block|段落)?[\s_\-:#]*(\d+)$", raw, re.I)
    if match:
        pid = f"P{int(match.group(1)):03d}"
        if pid.casefold() in direct:
            return direct[pid.casefold()]
    return None


def _paragraphs_from_data(data: dict[str, Any]) -> list[dict[str, Any]]:
    raw = data.get("paragraphs")
    if raw is None and isinstance(data.get("document"), dict):
        raw = data["document"].get("paragraphs")
    if isinstance(raw, dict):
        raw = [{"paragraph_id": k, "text": v} for k, v in raw.items()]
    if not isinstance(raw, list):
        text = common.first_nonempty(data.get("text"), data.get("body"), data.get("content"), default="")
        if isinstance(text, str) and text.strip():
            raw = [{"text": block.strip()} for block in re.split(r"\n\s*\n", text) if block.strip()]
    if not isinstance(raw, list):
        return []
    paragraphs: list[dict[str, Any]] = []
    current_section = ""
    for index, item in enumerate(raw, start=1):
        if isinstance(item, str):
            text = item
            pid = f"P{index:03d}"
            style = ""
            heading = 0
            section_value = ""
            bookmarks: list[str] = []
        elif isinstance(item, dict):
            text = common.first_nonempty(item.get("text"), item.get("content"), item.get("paragraph"), default="")
            pid = str(common.first_nonempty(item.get("paragraph_id"), item.get("id"), default=f"P{index:03d}"))
            if not pid.upper().startswith("P"):
                pid = f"P{index:03d}"
            style = str(item.get("style") or "")
            section_value = str(item.get("section") or "")
            raw_bookmarks = item.get("bookmarks")
            bookmarks = [str(x) for x in raw_bookmarks] if isinstance(raw_bookmarks, list) else []
            try:
                heading = int(item.get("heading_level") or 0)
            except (TypeError, ValueError):
                heading = 0
        else:
            continue
        if section_value:
            current_section = section_value
        elif heading > 0 and str(text).strip():
            current_section = str(text).strip()
        text = str(text or "")
        paragraphs.append(
            {
                "paragraph_id": pid,
                "index": index,
                "text": text,
                "style": style,
                "heading_level": heading,
                "is_heading": heading > 0,
                "section": section_value or current_section,
                "bookmarks": bookmarks,
                "in_table": False,
                "table": {},
                "highlight_spans": item.get("highlight_spans", []) if isinstance(item, dict) else [],
                "runs": [],
            }
        )
    return paragraphs


def _attach_candidate(
    raw_item: Any,
    index: int,
    case_id: str,
    document: dict[str, Any],
    used_spans: set[tuple[str, int, int]],
) -> dict[str, Any]:
    paragraphs = document.get("paragraphs", [])
    text = _candidate_text(raw_item).strip()
    cid = _candidate_id(raw_item, case_id, index)
    para_hint = _candidate_para(raw_item)
    start_hint, end_hint = _candidate_offsets(raw_item)
    occurrence_hint = _candidate_occurrence(raw_item)

    target = _resolve_para_id(para_hint, paragraphs)

    def _choose(para: dict[str, Any]) -> tuple[dict[str, Any], int, int, str, int, int] | None:
        ptext = str(para.get("text") or "")
        if not ptext:
            return None
        spans = _occurrences(ptext, text) if text else []
        total = len(spans)
        if start_hint is not None and end_hint is not None and 0 <= start_hint < end_hint <= len(ptext):
            sliced = ptext[start_hint:end_hint]
            if not text or common.norm_ws(sliced) == common.norm_ws(text):
                key = (str(para.get("paragraph_id", "")), start_hint, end_hint)
                if key not in used_spans:
                    return para, start_hint, end_hint, "offset", occurrence_hint or 1, total or 1
        if not text:
            return None
        if occurrence_hint:
            if occurrence_hint > total:
                return None
            span = spans[occurrence_hint - 1]
            key = (str(para.get("paragraph_id", "")), int(span["start"]), int(span["end"]))
            if key in used_spans:
                return None
            return (
                para,
                int(span["start"]),
                int(span["end"]),
                str(span.get("precision", "exact")),
                occurrence_hint,
                total,
            )
        for position, span in enumerate(spans, start=1):
            key = (str(para.get("paragraph_id", "")), int(span["start"]), int(span["end"]))
            if key in used_spans:
                continue
            return (
                para,
                int(span["start"]),
                int(span["end"]),
                str(span.get("precision", "exact")),
                position,
                total,
            )
        return None

    # A supplied paragraph id is authoritative.  If it does not contain the
    # requested occurrence, report unmatched instead of silently moving the
    # candidate to another paragraph.
    if target is not None:
        best = _choose(target)
    else:
        best = None
        for para in paragraphs:
            best = _choose(para)
            if best is not None:
                break

    if best is None:
        # Keep the item visible but never fabricate an anchor.
        para = target or (paragraphs[0] if paragraphs else {"paragraph_id": "P000", "text": "", "section": ""})
        return {
            "candidate_id": cid,
            "text": text,
            "paragraph_id": para.get("paragraph_id", "P000"),
            "char_start": 0,
            "char_end": 0,
            "occurrence": occurrence_hint or 0,
            "occurrence_total": 0,
            "sentence": "",
            "paragraph_text": para.get("text", ""),
            "section": para.get("section", ""),
            "comments": para.get("comments", []),
            "highlighted": bool(isinstance(raw_item, dict) and raw_item.get("highlighted")),
            "source": "unmatched",
            "anchor_status": "unmatched",
            "anchor_precision": "none",
        }

    para, start, end, precision, occurrence, occurrence_total = best
    used_spans.add((para["paragraph_id"], start, end))
    sentence_info = common.sentence_around(para["text"], start, end)
    highlighted = bool(isinstance(raw_item, dict) and raw_item.get("highlighted"))
    for span in para.get("highlight_spans", []):
        if start < int(span["end"]) and end > int(span["start"]):
            highlighted = True
            break
    return {
        "candidate_id": cid,
        "text": para["text"][start:end],
        "paragraph_id": para["paragraph_id"],
        "char_start": start,
        "char_end": end,
        "occurrence": occurrence,
        "occurrence_total": occurrence_total,
        "sentence": sentence_info["sentence"],
        "paragraph_text": para["text"],
        "section": para.get("section", ""),
        "comments": para.get("comments", []),
        "highlighted": highlighted,
        "source": "input" if text else "docx_highlight",
        "anchor_status": "matched",
        "anchor_precision": precision,
    }


def _resolve_common_text(value: Any, base: Path) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    raw = value.strip().replace("\\", "/")
    p = Path(raw)
    roots = [base, base.parent, base.parent.parent, base.parent.parent.parent]
    candidates = [p] if p.is_absolute() else [(root / p).resolve() for root in roots]
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
    return ""


def _material_sha(data: dict[str, Any]) -> str:
    material = data.get("material")
    if isinstance(material, dict):
        return str(material.get("sha256") or "").strip()
    return str(data.get("material_sha256") or "").strip()


def _renumber_candidates(candidates: list[dict[str, Any]], case_id: str, reserved: set[str]) -> None:
    """Assign unpadded ids after group members have been removed."""
    used = set(reserved)
    number = 1
    for candidate in candidates:
        while f"{case_id}-{number}" in used:
            number += 1
        candidate["candidate_id"] = f"{case_id}-{number}"
        used.add(candidate["candidate_id"])
        number += 1


def _covered_by_group(candidate: dict[str, Any], group_spans: set[tuple[str, int, int]]) -> bool:
    pid = str(candidate.get("paragraph_id", ""))
    start = int(candidate.get("char_start") or 0)
    end = int(candidate.get("char_end") or 0)
    for span_pid, span_start, span_end in group_spans:
        if pid == span_pid and start >= span_start and end <= span_end:
            return True
    return False


def _sort_candidates(candidates: list[dict[str, Any]], document: dict[str, Any]) -> None:
    order = {
        str(para.get("paragraph_id", "")): index
        for index, para in enumerate(document.get("paragraphs", []), start=1)
    }
    candidates.sort(
        key=lambda item: (
            order.get(str(item.get("paragraph_id", "")), 10**9),
            int(item.get("char_start") or 0),
            str(item.get("candidate_id", "")),
        )
    )


def build_packet(input_value: str, case_id_override: str = "", example: bool = False) -> dict[str, Any]:
    source_path, data, base = locate_input(input_value)
    if not isinstance(data, dict):
        data = {}
    case_value = common.first_nonempty(
        case_id_override,
        data.get("case_id"),
        data.get("caseId"),
        data.get("case_no"),
        data.get("case"),
        default="",
    )
    if isinstance(case_value, dict):
        case_value = common.first_nonempty(
            case_value.get("case_id"), case_value.get("caseId"), case_value.get("id"), default=""
        )
    case_id = str(case_value).strip()
    name_blob = f"{source_path.stem} {source_path.parent.name}"
    tag_in_name = re.search(r"(?<![A-Za-z0-9])([CP]\d{2})(?![0-9])", name_blob, re.I)
    if tag_in_name and not re.fullmatch(r"[CP]\d{2}", case_id, re.I):
        case_id = tag_in_name.group(1).upper()
    if not case_id:
        if tag_in_name:
            case_id = tag_in_name.group(1).upper()
        else:
            stem_clean = re.sub(r"[^A-Za-z0-9_-]+", "-", source_path.stem).strip("-_")
            case_id = "CASE" if stem_clean.lower() in {"input", "case", "data", "task", "index", ""} else stem_clean
    if not re.fullmatch(r"[A-Za-z0-9_-]+", case_id):
        embedded = re.search(r"([CP]\d{2})", case_id, re.I)
        if embedded:
            case_id = embedded.group(1).upper()
        else:
            case_id = re.sub(r"[^A-Za-z0-9_-]+", "-", case_id).strip("-_") or "CASE"

    inline_paragraphs = _paragraphs_from_data(data)
    if source_path.suffix.lower() == ".docx":
        docx_path = source_path
    else:
        docx_path = _find_docx(data, base, allow_glob=not inline_paragraphs)
    warnings: list[str] = []
    notes: list[str] = []
    document: dict[str, Any]
    if docx_path is not None:
        try:
            document = docx_reader.parse_docx(docx_path)
        except docx_reader.DocxError as exc:
            document = {"source": docx_path.name, "sha256": "", "paragraphs": [], "warnings": [str(exc)]}
            warnings.append(f"DOCX解析失败：{exc}")
    else:
        paragraphs = _paragraphs_from_data(data)
        document = {
            "source": source_path.name,
            "sha256": "",
            "paragraphs": paragraphs,
            "warnings": [] if paragraphs else ["未提供 .docx，且输入中没有 paragraphs 字段"],
        }
        if paragraphs:
            notes.append("输入使用 paragraphs 文本夹具，未读取 .docx")

    warnings.extend(str(item) for item in document.get("warnings", []) if str(item).strip())

    raw_source_candidates = _candidate_items(data, base)
    raw_candidates = raw_source_candidates if document.get("paragraphs") else []
    highlight_candidates: list[dict[str, Any]] = []
    if not raw_candidates and document.get("paragraphs"):
        highlight_candidates = docx_reader.extract_highlight_candidates(document, case_id)

    source_groups = _candidate_groups(data)
    groups = source_groups if document.get("paragraphs") else []
    if not document.get("paragraphs") and (raw_source_candidates or source_groups):
        warnings.append("输入含候选或候选组，但缺少可定位的段落/Word，未输出候选，避免伪造 P000 锚点")
    group_candidates: list[dict[str, Any]] = []
    group_spans: set[tuple[str, int, int]] = set()
    group_ids: set[str] = set()
    group_incomplete = False
    if groups:
        for index, group in enumerate(groups, start=1):
            item = _attach_group(group, index, case_id, document)
            group_candidates.append(item)
            group_ids.add(str(item.get("candidate_id", "")))
            for span in item.get("group", {}).get("member_spans", []):
                group_spans.add((str(item.get("paragraph_id", "")), int(span["start"]), int(span["end"])))
            if item.get("anchor_status") == "matched":
                group_spans.add(
                    (str(item.get("paragraph_id", "")), int(item.get("char_start") or 0), int(item.get("char_end") or 0))
                )
            if item.get("anchor_status") != "matched":
                group_incomplete = True
                warnings.append(f"{item['candidate_id']} 候选组未能在原稿中定位，不能伪造组内引句")
            member_spans = item.get("group", {}).get("member_spans", [])
            member_count = len(item.get("group", {}).get("members", []))
            if not member_spans:
                group_incomplete = True
                warnings.append(f"{item['candidate_id']} 候选组未找到任何成员，按段落锚点保守定位")
            elif member_count and len(member_spans) < member_count:
                group_incomplete = True
                warnings.append(
                    f"{item['candidate_id']} 候选组仅找到 {len(member_spans)}/{member_count} 个成员，组跨度可能不完整"
                )

    if highlight_candidates and not raw_candidates:
        notes.append("候选清单缺失，按黄色高亮生成候选编号")
    if group_candidates:
        highlight_candidates = [c for c in highlight_candidates if not _covered_by_group(c, group_spans)]
        _renumber_candidates(highlight_candidates, case_id, group_ids)
        group_paragraphs = {
            str(item.get("paragraph_id", ""))
            for item in group_candidates
            if item.get("anchor_status") == "matched"
        }
        for extra in highlight_candidates:
            if str(extra.get("paragraph_id", "")) in group_paragraphs:
                warnings.append(
                    f"{extra.get('candidate_id', '候选')} 与候选组同段但在组跨度外，已保留为独立候选，需核对是否应并入组"
                )
        raw_candidates = [
            c for c in raw_candidates
            if str(c.get("candidate_id") or c.get("id") or "") not in group_ids
            and not _covered_by_group(c, group_spans)
        ]

    if raw_candidates:
        combined = raw_candidates + group_candidates
    else:
        combined = highlight_candidates + group_candidates

    candidates: list[dict[str, Any]] = []
    used_spans: set[tuple[str, int, int]] = set()
    for index, raw in enumerate(combined, start=1):
        if isinstance(raw, dict) and raw.get("anchor_status") == "matched" and raw.get("source") == "candidate_group":
            item = raw
        else:
            item = _attach_candidate(raw, index, case_id, document, used_spans)
        if not item.get("text"):
            warnings.append(f"{item['candidate_id']} 没有可读候选文本")
        if item.get("anchor_status") != "matched":
            warnings.append(f"{item['candidate_id']} 未能在原稿中定位，不能伪造引句")
        candidates.append(item)

    _sort_candidates(candidates, document)
    if not candidates and not raw_source_candidates and not source_groups:
        warnings.append("未找到候选清单，也没有可作为候选的黄色高亮")

    material_expected = _material_sha(data)
    material_actual = str(document.get("sha256", ""))
    material_match = not material_expected or (
        bool(material_actual) and material_expected.lower() == material_actual.lower()
    )
    if material_expected and not material_actual:
        warnings.append("material.sha256 已提供，但未能读取 Word 计算哈希，材料版本未核对")
    elif material_expected and not material_match:
        warnings.append("Word 文件的 SHA-256 与 input.json 记录不一致，需核对材料版本")

    status = "ready"
    if not document.get("paragraphs") or not candidates:
        status = "cannot_determine"
    elif any(c.get("anchor_status") != "matched" for c in candidates) or not material_match or group_incomplete:
        status = "partial"

    author_scope = common.first_nonempty(
        data.get("author_scope"),
        data.get("edit_scope"),
        data.get("scope"),
        data.get("author_instructions"),
        default="",
    )
    comment_texts = [
        str(comment.get("text", "")).strip()
        for comment in document.get("comments", [])
        if isinstance(comment, dict) and str(comment.get("text", "")).strip()
    ]
    if comment_texts:
        joined = "\n".join(f"[Word批注] {text}" for text in comment_texts)
        author_scope = f"{author_scope}\n{joined}".strip() if author_scope else joined
        notes.append("已将 Word 原生批注文本并入 author_scope 供核对")

    body_scope_hits = [
        str(para.get("text", "")).strip()
        for para in document.get("paragraphs", [])
        if re.search(r"(作者要求|编辑范围|只判断候选|不改写原文|锁定要求|不得修改)", str(para.get("text", "")))
    ]
    if body_scope_hits:
        joined = "\n".join(f"[Word正文说明] {text}" for text in body_scope_hits)
        author_scope = f"{author_scope}\n{joined}".strip() if author_scope else joined
        notes.append("已将 Word 正文中的作者要求/编辑范围段落并入 author_scope 供核对")

    research_design = common.first_nonempty(
        data.get("research_design"), data.get("design"), data.get("context_notes"), default={}
    )
    if not research_design:
        design_hits = [
            str(para.get("text", "")).strip()
            for para in document.get("paragraphs", [])
            if re.search(
                r"本研究[^。！？]{0,30}(观察性|横断面|队列|野外|田间|随机对照|实验组|对照组|干预试验)",
                str(para.get("text", "")),
            )
        ]
        if design_hits:
            research_design = {"source": "word_text", "evidence": design_hits[:3]}
            notes.append("research_design 为空，已从 Word 中‘本研究……’句提取设计线索")

    common_task_ref = str(data.get("common_task") or "").strip()
    common_output_ref = str(data.get("common_output") or "").strip()
    task_instruction = _resolve_common_text(common_task_ref, base)
    output_requirements = _resolve_common_text(common_output_ref, base)
    if common_task_ref and not task_instruction:
        warnings.append("common_task 指向的共用任务说明未能读取，模型看不到完整任务口径")
        if status != "cannot_determine":
            status = "partial"
    if common_output_ref and not output_requirements:
        warnings.append("common_output 指向的共用输出要求未能读取，模型看不到完整输出契约")
        if status != "cannot_determine":
            status = "partial"

    packet = {
        "schema_version": "1.0",
        "skill": "ai53-context-judge",
        "case_id": case_id,
        "status": status,
        "source": {
            "input": source_path.name,
            "docx": docx_path.name if docx_path else "",
            "docx_sha256": material_actual,
            "docx_sha256_expected": material_expected,
            "docx_sha256_match": material_match,
            "input_sha256": common.sha256_file(source_path) if source_path.is_file() else "",
        },
        "author_scope": author_scope,
        "locked_requirements": common.flatten_strings(
            common.first_nonempty(
                data.get("locked_requirements"),
                data.get("locked"),
                data.get("constraints"),
                data.get("locked_segments"),
                data.get("protected_segments"),
                default=[],
            )
        ),
        "task_instruction": task_instruction,
        "output_requirements": output_requirements,
        "input_instruction": str(data.get("instruction") or "").strip(),
        "terminology": common.first_nonempty(data.get("terminology"), data.get("terms"), data.get("term_base"), default={}),
        "research_design": research_design,
        "comments": document.get("comments", []),
        "document": document,
        "candidates": candidates,
        "counts": {
            "paragraphs": len(document.get("paragraphs", [])),
            "candidates": len(candidates),
            "highlights": sum(len(p.get("highlight_spans", [])) for p in document.get("paragraphs", [])),
            "candidate_groups": len(group_candidates),
            "comments": len(document.get("comments", [])),
            "matched": sum(1 for c in candidates if c.get("anchor_status") == "matched"),
        },
        "warnings": warnings,
        "notes": notes,
        "EXAMPLE": bool(example or data.get("EXAMPLE") or data.get("example")),
    }
    return packet


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a context packet from a case input.")
    parser.add_argument("--input", required=True, help="case directory, input JSON, or DOCX")
    parser.add_argument("--out", required=True, help="packet JSON path")
    parser.add_argument("--case-id", default="", help="override case id")
    parser.add_argument("--example", action="store_true", help="mark packet as EXAMPLE")
    args = parser.parse_args(argv)
    packet = build_packet(args.input, args.case_id, args.example)
    common.write_json(args.out, packet)
    counts = packet["counts"]
    print(
        f"prepare: status={packet['status']} case={packet['case_id']} "
        f"paragraphs={counts['paragraphs']} candidates={counts['candidates']} "
        f"matched={counts['matched']} out={Path(args.out).name}"
    )
    for warning in packet.get("warnings", [])[:5]:
        print(f"prepare: warning: {warning}")
    return 0 if packet["status"] != "cannot_determine" else 2


if __name__ == "__main__":
    raise SystemExit(main())
