"""Assemble the contract-shaped result.json and the plain discussion body."""

import os
import re

from common import digest

VERSION = "1.0.0"
DEFAULT_FIELDS = ["case_id", "status", "discussion", "word_count", "source_map", "uncertainty", "change_log"]

STATUS_FALLBACK = {
    "success": ("success", "partial", "unable"),
    "partial": ("partial", "success", "unable"),
    "unable": ("unable", "partial", "success"),
}


def _key(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _uncertainty(plan):
    items = []
    for item in plan.get("open", []):
        items.append({
            "type": "to_verify",
            "question": item.get("question") or item.get("text", ""),
            "action": "verify against the research record before treating it as a finding",
            "source": item.get("path", ""),
        })
    for warning in plan.get("warnings", []):
        items.append({"type": "drafting_note", "question": warning, "action": "", "source": ""})
    for item in plan.get("ignored", []):
        items.append({"type": "ignored_outline_item", "question": item.get("text", ""),
                      "action": item.get("reason", ""), "source": item.get("path", "")})
    return items


def _change_log(plan, rendered, checks, status=None):
    render_detail = "skipped; no findings" if status == "unable" else "words=%d, range=%s-%s" % (
        rendered.get("word_count"), rendered.get("min_words"), rendered.get("max_words"))
    return [
        {"step": 1, "action": "read input", "detail": "case_id=%s" % plan.get("case_id")},
        {"step": 2, "action": "separate source statuses",
         "detail": "findings=%d, negative=%d, limitations=%d, open=%d, speculation=%d, external=%d, locked=%d" % (
             len(plan.get("findings", [])), len(plan.get("negative", [])),
             len(plan.get("limitations", [])), len(plan.get("open", [])),
             len(plan.get("speculation", [])), len(plan.get("external", [])),
             len(plan.get("locked", [])),
         )},
        {"step": 3, "action": "render discussion", "detail": render_detail},
        {"step": 4, "action": "verify draft", "detail": "problems=%d, warnings=%d" % (
            len(checks.get("problems", [])), len(checks.get("warnings", [])))},
    ]


def build(plan, rendered, status, status_code, status_reason, checks):
    coverage = {
        "findings": len(plan.get("findings", [])),
        "negative": len(plan.get("negative", [])),
        "limitations": len(plan.get("limitations", [])),
        "open_questions": len(plan.get("open", [])),
        "speculation": len(plan.get("speculation", [])),
        "external": len(plan.get("external", [])),
        "locked": len(plan.get("locked", [])),
    }
    main_result = {
        "research_question": plan.get("research_question", ""),
        "discussion": rendered.get("text", ""),
        "word_count": rendered.get("word_count", 0),
        "word_range": {"min": rendered.get("min_words"), "max": rendered.get("max_words")},
        "language": (plan.get("style") or {}).get("language", ""),
        "genre": (plan.get("style") or {}).get("genre", "discussion"),
        "sections": rendered.get("sections", []),
        "source_map": rendered.get("source_map", []),
        "coverage": coverage,
        "checks": {
            "ok": checks.get("ok", False),
            "problems": checks.get("problems", []),
            "warnings": checks.get("warnings", []),
        },
    }

    result = {
        "schema": "discussion-drafting/1.0",
        "schema_version": VERSION,
        "case_id": plan.get("case_id"),
        "status": status,
        "status_code": status_code,
        "status_reason": status_reason,
        "main_result": main_result,
        "discussion": rendered.get("text", ""),
        "evidence": rendered.get("source_map", []),
        "uncertainty": _uncertainty(plan),
        "change_log": _change_log(plan, rendered, checks, status),
        "input": {
            "case_path": os.path.basename(plan.get("case_path", "")),
            "unrecognised": plan.get("unrecognised", []),
            "ignored_outline_items": plan.get("ignored", []),
            "downgraded_verified_items": plan.get("downgraded", []),
            "injection_detected": plan.get("injection_detected", False),
        },
        "determinism": {
            "digest": digest({
                "case_id": plan.get("case_id"),
                "discussion": rendered.get("text", ""),
                "word_count": rendered.get("word_count", 0),
            }),
            "method": "sha256 over case_id, discussion and word_count",
        },
    }
    result["output_contract"] = (plan.get("contract") or {}).get("raw")
    result["contract"] = _map_contract(plan, result)
    return result


def _summary(plan):
    return "Drafted %d words from %d findings, %d negative results and %d limitations; %d outline question(s) kept as open." % (
        plan.get("word_count", 0), len(plan.get("findings", [])),
        len(plan.get("negative", [])), len(plan.get("limitations", [])),
        len(plan.get("open", [])),
    )


def _map_contract(plan, result):
    contract = plan.get("contract") or {}
    required = contract.get("required_fields") or []
    fields = required or DEFAULT_FIELDS
    enum = contract.get("status_enum") or []

    if enum and result["status"] not in enum:
        for candidate in STATUS_FALLBACK.get(result["status"], ("partial",)):
            if candidate in enum:
                result["status"] = candidate
                break
        else:
            result["status"] = enum[0]

    builders = _builders(result)
    mapped = {}
    field_status = []
    unmapped = []
    for name in fields:
        key = _key(name)
        if key in builders:
            mapped[name] = builders[key]()
            field_status.append({"field": name, "mapped_to": key, "status": "mapped"})
        else:
            mapped[name] = result["main_result"]
            field_status.append({"field": name, "mapped_to": "main_result", "status": "unmapped_fallback"})
            unmapped.append(name)
    for key, value in mapped.items():
        if key not in result:
            result[key] = value
    return {
        "required_fields": fields,
        "status_enum": enum,
        "field_status": field_status,
        "unmapped_fields": unmapped,
        "raw": contract.get("raw"),
    }


def _builders(result):
    main = result["main_result"]

    def limitations():
        return [{"text": item.get("text", ""), "source": item.get("path", "")}
                for item in main.get("sections", []) if item.get("kind") == "limitations"]

    return {
        "caseid": lambda: result["case_id"],
        "status": lambda: result["status"],
        "mainresult": lambda: main,
        "discussion": lambda: main["discussion"],
        "discussiontext": lambda: main["discussion"],
        "draft": lambda: main["discussion"],
        "article": lambda: main["discussion"],
        "content": lambda: main["discussion"],
        "body": lambda: main["discussion"],
        "text": lambda: main["discussion"],
        "wordcount": lambda: main["word_count"],
        "sourcemap": lambda: main["source_map"],
        "evidence": lambda: result["evidence"],
        "trace": lambda: result["evidence"],
        "sources": lambda: main["source_map"],
        "uncertainty": lambda: result["uncertainty"],
        "uncertainties": lambda: result["uncertainty"],
        "openquestions": lambda: [item for item in result["uncertainty"] if item.get("type") == "to_verify"],
        "limitations": limitations,
        "coverage": lambda: main["coverage"],
        "checks": lambda: main["checks"],
        "changelog": lambda: result["change_log"],
        "summary": lambda: _summary({"word_count": main["word_count"],
                                     "findings": [1] * main["coverage"]["findings"],
                                     "negative": [1] * main["coverage"]["negative"],
                                     "limitations": [1] * main["coverage"]["limitations"],
                                     "open": [1] * main["coverage"]["open_questions"]}),
        "report": lambda: main["discussion"],
        "markdown": lambda: main["discussion"],
        "markdownreport": lambda: main["discussion"],
    }
