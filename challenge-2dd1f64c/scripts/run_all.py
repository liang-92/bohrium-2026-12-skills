"""One-command runner: read the case, screen it, write result.json and a report.

Usage:
    python3 scripts/run_all.py [--input /input] [--work /app/work] [--out /app/output]
                              [--overrides /app/work/agent_overrides.json]

Every path is optional; the defaults match the platform runtime contract. The
runner writes a skeleton result before doing any work, so a timeout still leaves
an honest partial file instead of nothing.
"""

import argparse
import os
import sys

import compose
import dedupe
import judgment
import parse_case
import rank
from common import read_json, write_json, write_text
from facets import criterion_terms, idf_table, topic_terms


def _resolve(args):
    input_dir = args.input or os.environ.get("SKILL_INPUT") or "/input"
    work_dir = args.work or os.environ.get("SKILL_WORK") or "/app/work"
    out_dir = args.out or os.environ.get("SKILL_OUTPUT") or "/app/output"
    return input_dir, work_dir, out_dir


def _skeleton(case_id):
    return {
        "case_id": case_id,
        "status": "partial",
        "status_code": "running",
        "status_reason": "runner started; full result not written yet",
        "main_result": {},
        "candidates": [],
        "evidence": [],
        "uncertainty": [],
        "change_log": [],
    }


def run(input_dir, work_dir, out_dir, overrides_path=None):
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    result_path = os.path.join(out_dir, "result.json")
    report_path = os.path.join(out_dir, "screening_report.md")

    try:
        case = parse_case.load_case(input_dir)
    except Exception as exc:  # noqa: BLE001 - the reason must reach the reviewer
        write_json(result_path, {
            "case_id": os.path.basename(os.path.normpath(input_dir)),
            "status": "unable",
            "status_code": "input_unreadable",
            "status_reason": "case.json could not be read: %s" % exc,
            "main_result": {}, "candidates": [], "evidence": [], "uncertainty": [],
            "change_log": [{"step": 1, "action": "read input", "detail": "failed: %s" % exc}],
        })
        print("[run_all] input unreadable: %s" % exc)
        return 2

    write_json(result_path, _skeleton(case["case_id"]))

    candidates = case["candidates"]
    criteria = case["criteria"]
    idf = idf_table(candidates) if candidates else {}
    case["_research_terms"] = topic_terms(case.get("research_question", ""), idf) if idf else []
    for criterion in criteria:
        criterion["_terms"] = criterion_terms(criterion, idf) if idf else []

    groups, group_map = ([], {})
    if candidates:
        groups, group_map = dedupe.group_candidates(candidates)

    judgments = []
    for candidate in candidates:
        row = judgment.judge_candidate(case, candidate, idf, case.get("annotations"))
        info = group_map.get(candidate["candidate_id"]) or {}
        row["group_counted"] = info.get("counted", True)
        judgments.append(row)

    notes = []
    if overrides_path and os.path.exists(overrides_path):
        problems = judgment.apply_overrides(judgments, read_json(overrides_path), candidates)
        if problems:
            notes.append("model overrides rejected: %s" % "; ".join(problems[:5]))
    elif overrides_path:
        notes.append("override file not found: %s" % os.path.basename(overrides_path))

    if candidates:
        ranked = rank.rank(judgments, candidates, case)
    else:
        ranked = {"ranked": [], "excluded": [], "k": 0, "k_ids": [], "beyond_k": 0, "max_year": 0}

    status, code, reason = _status(case, judgments, ranked, notes)
    result, metrics = compose.build(case, judgments, groups, ranked, status, code, reason, notes)
    unmapped = (result.get("contract") or {}).get("unmapped_fields") or []
    if unmapped and result.get("status_code") == "complete":
        result["status_code"] = "complete_with_unmapped_fields"
        result["status_reason"] = "contract fields without a dedicated builder: %s" % ", ".join(unmapped)

    write_json(result_path, result)
    write_text(report_path, _report(result))
    write_json(os.path.join(work_dir, "judgments.json"), {
        "case_id": case["case_id"],
        "judgments": judgments,
        "groups": groups,
        "rank": ranked,
    })

    print("[run_all] case=%s status=%s/%s candidates=%d keep=%d pending=%d exclude=%d k=%d"
          % (case["case_id"], status, code, metrics["candidates_total"], metrics["keep_counted"],
             metrics["pending"], metrics["excluded"], metrics["k"]))
    print("[run_all] wrote %s" % result_path)
    return 0


def _status(case, judgments, ranked, notes):
    total = len(case["candidates"])
    if total == 0:
        return "partial", "empty_input", "no candidate records in the input; no ranking was produced"
    if not case["criteria"]:
        return "partial", "missing_criteria", "no screening criteria recognised; tiers follow research-question coverage only"
    missing = len([j for j in judgments if "abstract" in j["metadata_gaps"]])
    if missing and missing * 2 >= total:
        return "partial", "metadata_poor", "%d of %d records lack an abstract" % (missing, total)
    if case.get("unrecognised"):
        return "partial", "partial_parse", "; ".join(case["unrecognised"])
    if notes:
        return "success", "complete_with_notes", "; ".join(notes)
    return "success", "complete", "all candidates judged against every recognised criterion"


def _report(result):
    main = result["main_result"]
    counts = main.get("counts") or {}
    lines = [
        "# Literature screening report (generated)",
        "",
    ]
    if str(result.get("case_id", "")).startswith("EXAMPLE"):
        lines.extend(["**EXAMPLE (synthetic fixture) — not a formal case result.**", ""])
    lines.extend([
        "Case: `%s`  " % result["case_id"],
        "Status: **%s** (%s) — %s" % (result["status"], result.get("status_code"), result.get("status_reason")),
        "",
        "## Counts",
        "",
        "| metric | value |",
        "| --- | --- |",
    ])
    for key in ("candidates_total", "judged", "keep", "keep_counted", "pending", "excluded",
                "version_or_duplicate_suppressed", "missing_abstract", "annotation_conflicts", "k", "beyond_k"):
        lines.append("| %s | %s |" % (key, counts.get(key, 0)))
    lines.extend(["", "## Reading list (top %d)" % counts.get("k", 0), "",
                  "| rank | id | score | tier | year | title |", "| --- | --- | --- | --- | --- | --- |"])
    for row in main.get("ranked", [])[: counts.get("k", 0)]:
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            row["rank"], row["candidate_id"], row["score"], row["tier"], row.get("year") or "-",
            (row.get("title") or "")[:80]))
    lines.extend(["", "## Needs review", ""])
    pending = main.get("tiers", {}).get("pending", [])
    if pending:
        for row in pending:
            lines.append("- `%s` — %s" % (row["candidate_id"], row.get("review_question", "")))
    else:
        lines.append("- none")
    lines.extend(["", "## Excluded", ""])
    excluded = main.get("tiers", {}).get("exclude", [])
    if excluded:
        for row in excluded:
            lines.append("- `%s` — %s: %s" % (row["candidate_id"], row["rule"], row["reason"]))
    else:
        lines.append("- none")
    lines.extend(["", "## Version and duplicate groups", ""])
    groups = main.get("groups", [])
    if groups:
        for group in groups:
            lines.append("- %s (%s): preferred `%s`, members %s" % (
                group["group_id"], group["kind"], group["preferred"],
                ", ".join("%s/%s" % (m["candidate_id"], m["role"]) for m in group["members"])))
    else:
        lines.append("- none")
    lines.extend(["", "## How the order was produced", "",
                  "Score = 100 × (0.50·criteria + 0.20·topic + 0.10·evidence + 0.10·metadata + 0.10·recency) × (0.85 + 0.15·confidence) − penalty.",
                  "Ties are broken by score, year, evidence role, confidence, candidate id; k = min(20, max(5, ceil(0.2·n))).",
                  "Every tier comes from a named rule (R1–R8); every quote in `evidence` is checked against the record text.", ""])
    if result.get("uncertainty"):
        lines.extend(["## Uncertainty", ""])
        for item in result["uncertainty"][:20]:
            lines.append("- [%s] %s" % (item.get("type"), item.get("reason")))
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Screen a literature candidate set and write result.json")
    parser.add_argument("--input", default=None, help="input directory holding case.json and task.md")
    parser.add_argument("--work", default=None, help="working directory for intermediate files")
    parser.add_argument("--out", default=None, help="output directory for result.json")
    parser.add_argument("--overrides", default=None, help="optional model-review decisions")
    args = parser.parse_args(argv)
    input_dir, work_dir, out_dir = _resolve(args)
    return run(input_dir, work_dir, out_dir, args.overrides)


if __name__ == "__main__":
    sys.exit(main())
