"""Build R3/R4 audit artifacts for the three examples.

Outputs one JSON file per case under evidence/audit/ and a combined
evidence/case-audit.json:
  - number_trace: every numeric token in the body with paragraph/char position
    and the exact source field/value in input.json;
  - paragraph_map: paragraph function, sentence count, word count;
  - claim_audit: design/claim strength and causal/trend issues.

The script is deterministic and reads only the package's own examples.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EVIDENCE = os.path.join(ROOT, "evidence")
AUDIT = os.path.join(EVIDENCE, "audit")
sys.path.insert(0, HERE)

from common import word_count  # noqa: E402

CASES = ("case-01-basic", "case-02-advanced", "case-03-challenge")
NUM_RE = re.compile(r"(?<![\d.])[-−]?\d+(?:\.\d+)?")
SENT_RE = re.compile(r"[^。！？]+[。！？]?")
CAUSAL_WORDS = ("导致", "引起", "造成", "影响", "治愈", "改善", "疗效", "证明", "证实", "预防", "proves", "causes")
TREND_WORDS = ("趋势", "逐渐", "持续", "随时间", "trend")


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def norm(text):
    return str(text).replace("−", "-").replace("–", "-")


def flatten(value, path=""):
    """Yield (json_path, scalar_text) with every scalar in the input."""
    if isinstance(value, dict):
        for key, item in value.items():
            child = str(key) if not path else path + "." + str(key)
            yield from flatten(item, child)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from flatten(item, path + "[%d]" % index)
    elif value is not None:
        yield path, str(value)


def paragraphs(body):
    out = []
    offset = 0
    for index, raw in enumerate([part.strip() for part in body.split("\n\n") if part.strip()], 1):
        start = body.find(raw, offset)
        end = start + len(raw) if start >= 0 else -1
        out.append({"index": index, "text": raw, "start": start, "end": end})
        if start >= 0:
            offset = end
    return out


def paragraph_function(text):
    has_question = "本研究探讨" in text or "研究问题是" in text
    has_design = "采用" in text and ("纳入" in text or "设计" in text)
    if has_question and has_design:
        return "问题/设计"
    if has_question:
        return "问题"
    if has_design:
        return "设计"
    if "这些结果提示" in text:
        return "结果解释"
    if "边界限制" in text:
        return "边界"
    if "待核实" in text:
        return "待核实"
    if "推测" in text:
        return "推测"
    if "外部报道" in text:
        return "外部报道"
    if "后续研究" in text:
        return "未来"
    if "综上" in text:
        return "结论"
    if any(cue in text for cue in ("伦理委员会", "知情同意", "赫尔辛基")):
        return "边界/锁定"
    if "该研究按" in text:
        return "设计"
    return "结果"


def sentences(text):
    return [part.strip() for part in SENT_RE.findall(text) if part.strip()]


def source_matches(token, units):
    needle = norm(token)
    matches = []
    pattern = re.compile(r"(?<![\d.])" + re.escape(needle) + r"(?![\d.])")
    for path, value in units:
        if pattern.search(norm(value)):
            matches.append({"path": path, "quote": value})
    return matches


def build_number_trace(body, units):
    rows = []
    unmatched = []
    paragraphs_by_pos = paragraphs(body)
    for match in NUM_RE.finditer(body):
        token = match.group(0)
        matches = source_matches(token, units)
        paragraph_index = None
        for paragraph in paragraphs_by_pos:
            if paragraph["start"] <= match.start() <= paragraph["end"]:
                paragraph_index = paragraph["index"]
                break
        row = {
            "token": token,
            "normalized": norm(token),
            "char_start": match.start(),
            "char_end": match.end(),
            "paragraph_index": paragraph_index,
            "source_matches": matches,
        }
        if not matches:
            unmatched.append(row)
        rows.append(row)
    return {
        "total": len(rows),
        "matched": len(rows) - len(unmatched),
        "unmatched": unmatched,
        "occurrences": rows,
    }


def build_paragraph_map(body, word_total):
    rows = []
    total_sentences = 0
    for paragraph in paragraphs(body):
        sent = sentences(paragraph["text"])
        total_sentences += len(sent)
        rows.append({
            "index": paragraph["index"],
            "function": paragraph_function(paragraph["text"]),
            "char_start": paragraph["start"],
            "char_end": paragraph["end"],
            "sentence_count": len(sent),
            "word_count": word_count(paragraph["text"]),
            "sentences": sent,
            "text": paragraph["text"],
        })
    return {
        "word_count": word_total,
        "paragraph_count": len(rows),
        "sentence_count": total_sentences,
        "paragraphs": rows,
    }


def design_is_observational(design):
    low = norm(design).lower()
    return any(cue in low for cue in ("cross-sectional", "cross sectional", "observational", "cohort", "横断面", "观察性"))


def build_claim_audit(body, design):
    observational = design_is_observational(design)
    rows = []
    issues = []
    for paragraph in paragraphs(body):
        function = paragraph_function(paragraph["text"])
        for sentence in sentences(paragraph["text"]):
            causal = [word for word in CAUSAL_WORDS if word in sentence]
            trend = [word for word in TREND_WORDS if word in sentence]
            in_boundary = function in ("边界", "待核实", "推测", "外部报道", "未来")
            issue = []
            if observational and causal and not in_boundary:
                issue.append("causal_word_in_observational_sentence")
            if observational and trend and not in_boundary:
                issue.append("trend_word_in_cross_sectional_sentence")
            row = {
                "paragraph_index": paragraph["index"],
                "function": function,
                "sentence": sentence,
                "design_strength": "observational" if observational else "randomized",
                "claim_strength": "association_only" if observational else "randomized_effect",
                "causal_words": causal,
                "trend_words": trend,
                "in_boundary_section": in_boundary,
                "issues": issue,
            }
            rows.append(row)
            if issue:
                issues.append(row)
    return {"design": design, "observational": observational, "issues": issues, "sentences": rows}


def build_render_contract(result):
    sections = (result.get("main_result") or {}).get("sections") or []
    rows = []
    for section in sections:
        rows.append({
            "kind": section.get("kind", ""),
            "anchor": section.get("anchor", ""),
            "finding_ids": section.get("finding_ids", []),
            "finding_id": section.get("finding_id", ""),
            "has_anchor": bool(section.get("anchor") or section.get("finding_ids")),
            "word_count": word_count(section.get("text", "")),
        })
    return {
        "section_count": len(rows),
        "ordered_kinds": [row["kind"] for row in rows],
        "four_required": len(rows) == 4,
        "each_anchored": all(row["has_anchor"] for row in rows),
        "sections": rows,
    }


def build_contract_audit(result):
    body = (result.get("main_result") or {}).get("discussion", "")
    required = ("case_id", "result", "evidence", "status", "uncertainties")
    fields = {field: field in result for field in required}
    return {
        "required": list(required),
        "present": fields,
        "all_present": all(fields.values()),
        "result_equals_discussion": result.get("result") == body,
        "uncertainties_equals_uncertainty": result.get("uncertainties") == result.get("uncertainty"),
    }


def main():
    combined = {}
    for case in CASES:
        case_dir = os.path.join(ROOT, "examples", case)
        case_input = read_json(os.path.join(case_dir, "input.json"))
        result = read_json(os.path.join(EVIDENCE, case + "-result.json"))
        body = result["main_result"]["discussion"]
        design = str((case_input.get("research_record") or {}).get("design") or case_input.get("design") or "")
        units = list(flatten(case_input))
        trace = build_number_trace(body, units)
        paragraph_map = build_paragraph_map(body, result["main_result"]["word_count"])
        claim_audit = build_claim_audit(body, design)
        render_contract = build_render_contract(result)
        contract_audit = build_contract_audit(result)
        payload = {
            "case_id": result.get("case_id"),
            "source_input": os.path.join("examples", case, "input.json"),
            "source_result": os.path.join("evidence", case + "-result.json"),
            "number_trace": trace,
            "paragraph_map": paragraph_map,
            "claim_audit": claim_audit,
            "render_contract": render_contract,
            "contract_audit": contract_audit,
        }
        combined[case] = payload
        write_json(os.path.join(AUDIT, case + ".json"), payload)
    write_json(os.path.join(EVIDENCE, "case-audit.json"), combined)
    print(json.dumps({
        case: {
            "word_count": payload["paragraph_map"]["word_count"],
            "paragraph_count": payload["paragraph_map"]["paragraph_count"],
            "sentence_count": payload["paragraph_map"]["sentence_count"],
            "numbers": payload["number_trace"]["total"],
            "unmatched_numbers": len(payload["number_trace"]["unmatched"]),
            "claim_issues": len(payload["claim_audit"]["issues"]),
            "four_sections": payload["render_contract"]["four_required"],
            "each_section_anchored": payload["render_contract"]["each_anchored"],
            "contract_all_present": payload["contract_audit"]["all_present"],
            "result_equals_discussion": payload["contract_audit"]["result_equals_discussion"],
            "uncertainties_equals_uncertainty": payload["contract_audit"]["uncertainties_equals_uncertainty"],
        }
        for case, payload in combined.items()
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
