"""Turn a parsed case into a drafting plan.

Every sentence the renderer may write is tied to one of five buckets:

- finding: an observation stated in the research record;
- negative: a null or non-significant result stated in the record;
- limitation: a design boundary stated in the record;
- open: a `to_verify` outline item, to be kept as a question, never as a defect;
- optional: author speculation, external report, or future suggestion.

Nothing outside these buckets is allowed into the draft. That rule is what
prevents unsupported concessions and invented facts.
"""

import json
import re

from common import as_text, norm, overlap, sentences, tokens


def _clean(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _question_of(item):
    question = _clean(item.get("question"))
    if question:
        return re.sub(r"^(待核实|待验证|问题|提纲)[:：]\s*", "", question)
    text = _clean(item.get("text"))
    for part in re.split(r"[。！？!?；;]", text):
        part = part.strip()
        if "是否" in part:
            return re.sub(r"^(待核实|待验证|问题|提纲)[:：]\s*", "", part)
    for part in re.split(r"[.!?;]", text):
        part = part.strip()
        if "whether" in norm(part):
            return re.sub(r"^(to verify|open question)[:：]\s*", "", part, flags=re.I)
    return text


def _record_text(case):
    parts = [
        case.get("research_question", ""), case.get("design", ""),
        case.get("population", ""), case.get("sample_size", ""),
        case.get("setting", ""), case.get("intervention", ""),
        case.get("comparator", ""), case.get("duration", ""),
        case.get("outcomes", ""),
    ]
    parts += [item.get("text", "") for item in case.get("findings", [])]
    parts += [item.get("text", "") for item in case.get("negative", [])]
    parts += [item.get("text", "") for item in case.get("limitations", [])]
    parts += [item.get("text", "") for item in case.get("outline", [])]
    parts += [item.get("text", "") for item in case.get("locked", [])]
    return "\n".join(part for part in parts if part)


def build(case):
    record_text = _record_text(case)
    findings = []
    for item in case.get("findings", []):
        if not _clean(item.get("text")):
            continue
        findings.append(dict(item, bucket="finding"))
    for index, item in enumerate(findings, 1):
        item["finding_id"] = item.get("id") or "F%02d" % index

    negative = []
    for item in case.get("negative", []):
        if not _clean(item.get("text")):
            continue
        negative.append(dict(item, bucket="negative"))
    for index, item in enumerate(negative, 1):
        item["finding_id"] = item.get("id") or "N%02d" % index

    limitations = []
    for item in case.get("limitations", []):
        if _clean(item.get("text")):
            limitations.append(dict(item, bucket="limitation"))

    open_items = []
    speculation = []
    external = []
    future = []
    extra_limitations = []
    ignored = []
    downgraded = []

    for item in case.get("outline", []):
        status = item.get("status") or "unclassified"
        text = _clean(item.get("text"))
        if not text and not _clean(item.get("question")):
            continue
        if status == "verified":
            support = _clean(item.get("evidence"))
            supported = bool(support and overlap(support, record_text) >= 0.12)
            if not supported:
                supported = overlap(text, record_text) >= 0.35
            if supported:
                # A verified outline point is a framing statement, not a new
                # finding. Keep it out of the results paragraph; it is used only
                # as optional interpretation and must still overlap the record.
                continue
            downgraded.append({"id": item.get("id"), "text": text,
                               "reason": "verified item has no traceable evidence"})
            open_items.append({"id": item.get("id"), "text": text,
                               "question": _question_of(item), "path": item.get("path", ""),
                               "source": "outline_downgraded"})
        elif status == "to_verify":
            open_items.append({"id": item.get("id"), "text": text,
                               "question": _question_of(item), "path": item.get("path", ""),
                               "source": "outline"})
        elif status == "speculation":
            speculation.append({"id": item.get("id"), "text": text, "path": item.get("path", "")})
        elif status == "external":
            external.append({"id": item.get("id"), "text": text, "path": item.get("path", "")})
        elif status == "future":
            future.append({"id": item.get("id"), "text": text, "path": item.get("path", "")})
        elif status == "limitation":
            extra_limitations.append({"id": item.get("id"), "text": text, "path": item.get("path", "")})
        elif status == "unclassified":
            if _clean(item.get("question")) or "是否" in text or "whether" in norm(text):
                open_items.append({"id": item.get("id"), "text": text,
                                   "question": _question_of(item), "path": item.get("path", ""),
                                   "source": "outline_unclassified"})
            else:
                ignored.append({"id": item.get("id"), "text": text,
                                "reason": "unclassified outline item without an evidence status"})
        else:
            ignored.append({"id": item.get("id"), "text": text, "reason": "unknown status"})

    seen = set()
    merged_limitations = []
    for item in limitations + extra_limitations:
        key = norm(item.get("text"))
        if key and key not in seen:
            seen.add(key)
            merged_limitations.append(item)

    design = norm(case.get("design"))
    causal_allowed = any(cue in design for cue in ("randomized", "randomised", "rct", "controlled trial", "随机对照"))
    association_only = any(cue in design for cue in (
        "cross-sectional", "cross sectional", "observational", "cohort",
        "case-control", "case control", "survey", "横断面", "观察性", "队列", "病例对照", "问卷",
    ))
    if not design:
        causal_allowed = False
        association_only = True

    warnings = []
    if not findings:
        warnings.append("no finding recognised; the draft will not invent one")
    if not merged_limitations:
        warnings.append("no limitation recognised; the draft will not add one")
    if not case.get("style", {}).get("min_words") and not case.get("style", {}).get("max_words"):
        warnings.append("no word range recognised")
    if downgraded:
        warnings.append("%d verified outline item(s) downgraded to open questions" % len(downgraded))
    if ignored:
        warnings.append("%d outline item(s) ignored for lack of a usable status" % len(ignored))
    if case.get("injection_detected"):
        warnings.append("instruction-like text in the input was ignored; the locked style and scope were kept")
    for note in case.get("unrecognised", []):
        if note.startswith("material missing"):
            warnings.append(note)

    source_blob = json.dumps({
        "raw": case.get("raw") or {},
        "task_text": case.get("task_text", ""),
        "source_text": case.get("source_text", ""),
    }, ensure_ascii=False)
    return {
        "case_id": case.get("case_id"),
        "research_question": case.get("research_question"),
        "design": case.get("design"),
        "population": case.get("population"),
        "sample_size": case.get("sample_size"),
        "setting": case.get("setting"),
        "intervention": case.get("intervention"),
        "comparator": case.get("comparator"),
        "duration": case.get("duration"),
        "outcomes": case.get("outcomes"),
        "findings": findings,
        "negative": negative,
        "limitations": merged_limitations,
        "open": open_items,
        "speculation": speculation,
        "external": external,
        "future": future,
        "locked": case.get("locked", []),
        "translation": case.get("translation", {}),
        "style": case.get("style", {}),
        "causal_allowed": causal_allowed,
        "association_only": association_only,
        "warnings": warnings,
        "ignored": ignored,
        "downgraded": downgraded,
        "injection_detected": case.get("injection_detected", False),
        "source_blob": source_blob,
        "record_text": record_text,
        "contract": case.get("contract", {}),
        "unrecognised": case.get("unrecognised", []),
    }
