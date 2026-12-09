"""One-command runner: read the case, screen it, write result.json and a report.

Usage:
    python3 scripts/run_all.py [--input /input] [--work /app/work] [--out /app/output]
                              [--overrides /app/work/agent_overrides.json]

Every path is optional; the defaults match the platform runtime contract. The
runner writes a skeleton result before doing any work, so a timeout still leaves
an honest partial file instead of nothing. Handled failures (unreadable input,
pipeline exception) still write a complete, parseable result and return exit
code 0; the failure is recorded in ``status`` / ``status_code`` so a shell
wrapper never loses the file or stops the harness.
"""

import argparse
import os
import sys

sys.dont_write_bytecode = True

import compose
import dedupe
import judgment
import parse_case
import rank
from common import digest, dumps_line, read_json, write_json, write_text
from facets import criterion_terms, idf_table, topic_terms


def _resolve(args):
    input_dir = args.input or os.environ.get("SKILL_INPUT") or "/input"
    work_dir = args.work or os.environ.get("SKILL_WORK") or "/app/work"
    out_dir = args.out or os.environ.get("SKILL_OUTPUT") or "/app/output"
    return input_dir, work_dir, out_dir


def _scrub(text, input_dir):
    """Remove the input path from a failure reason before it reaches a reviewer."""
    if not text:
        return text
    for variant in (input_dir, os.path.abspath(input_dir)):
        if variant:
            text = text.replace(variant, "<input>")
    return text


def _empty_main(summary):
    return {
        "research_question": "",
        "summary": summary,
        "tiers": {"keep": [], "pending": [], "exclude": []},
        "ranked": [],
        "k": 0,
        "k_ids": [],
        "beyond_k": 0,
        "groups": [],
        "criteria": [],
        "queries": [],
        "counts": {
            "candidates_total": 0,
            "judged": 0,
            "keep": 0,
            "keep_counted": 0,
            "pending": 0,
            "excluded": 0,
            "version_or_duplicate_suppressed": 0,
            "missing_abstract": 0,
            "missing_year": 0,
            "annotation_conflicts": 0,
            "k": 0,
            "beyond_k": 0,
        },
        "scoring": {
            "weights": {},
            "formula": "not applied: no complete screening result",
            "tie_break": "not applied: no ranked candidates",
            "k_rule": "k = min(20, max(5, ceil(0.2 * n))); n = 0 -> k = 0",
            "rounding": "two decimals",
        },
    }


def _skeleton(case_id):
    return {
        "schema": "literature-screening/result",
        "schema_version": compose.VERSION,
        "case_id": case_id,
        "status": "partial",
        "status_code": "runner_incomplete",
        "status_reason": "runner started; full result not written yet",
        "main_result": _empty_main("runner started; full result not written yet"),
        "result": _empty_main("runner started; full result not written yet"),
        "candidates": [],
        "evidence": [],
        "uncertainty": [{
            "candidate_id": None,
            "type": "note",
            "reason": "the runner did not finish; this file is a skeleton",
            "question": "Did the process time out or stop before writing the full result?",
            "action": "rerun scripts/run_all.py; do not treat this skeleton as a screening result",
        }],
        "uncertainties": [{
            "candidate_id": None,
            "type": "note",
            "reason": "the runner did not finish; this file is a skeleton",
            "question": "Did the process time out or stop before writing the full result?",
            "action": "rerun scripts/run_all.py; do not treat this skeleton as a screening result",
        }],
        "change_log": [{"step": 0, "action": "start runner", "detail": "skeleton written before parsing"}],
        "input": {"case_keys": [], "task_md_present": False, "candidate_lists": [], "declared_issues": [], "unrecognised": []},
        "determinism": {"digest": digest({"case_id": case_id, "status_code": "runner_incomplete"})},
        "output_contract": None,
        "contract": {"required_fields": [], "status_enum": [], "field_status": [], "unmapped_fields": []},
    }


def _failure_result(case_id, status_code, reason, detail, input_dir):
    """Complete fallback record for a handled failure.

    It keeps the same top-level fields as a full result, so a judge that only
    reads ``result.json`` still sees a parseable object with an honest status.
    """
    return {
        "schema": "literature-screening/result",
        "schema_version": compose.VERSION,
        "case_id": case_id,
        "status": "unable",
        "status_code": status_code,
        "status_reason": reason,
        "main_result": _empty_main(reason),
        "result": _empty_main(reason),
        "candidates": [],
        "evidence": [],
        "uncertainty": [{
            "candidate_id": None,
            "type": "note",
            "reason": reason,
            "question": "Which input or pipeline condition produced this status?",
            "action": "inspect the change_log and rerun; no judgments are claimed",
        }],
        "uncertainties": [{
            "candidate_id": None,
            "type": "note",
            "reason": reason,
            "question": "Which input or pipeline condition produced this status?",
            "action": "inspect the change_log and rerun; no judgments are claimed",
        }],
        "change_log": [{"step": 1, "action": "read input" if status_code == "input_unreadable" else "run pipeline", "detail": detail}],
        "input": {
            "case_keys": [],
            "task_md_present": False,
            "candidate_lists": [],
            "declared_issues": [],
            "unrecognised": [reason],
        },
        "determinism": {
            "digest": digest({"case_id": case_id, "status_code": status_code, "reason": reason}),
        },
        "output_contract": None,
        "contract": {"required_fields": [], "status_enum": [], "field_status": [], "unmapped_fields": []},
    }


def _summary_line(case_id, status, code, metrics, out_dir):
    return dumps_line({
        "event": "run_summary",
        "case_id": case_id,
        "status": status,
        "status_code": code,
        "counts": {
            "candidates": metrics.get("candidates_total"),
            "keep": metrics.get("keep"),
            "keep_counted": metrics.get("keep_counted"),
            "pending": metrics.get("pending"),
            "exclude": metrics.get("excluded"),
            "k": metrics.get("k"),
        },
        "result": os.path.join(out_dir, "result.json"),
        "judge_packet": os.path.join(out_dir, "judge_packet.json"),
    })


def _write_packet(out_dir, work_dir, result, problems, warnings):
    packet = compose.judge_packet(result, problems, warnings)
    write_json(os.path.join(out_dir, "judge_packet.json"), packet)
    write_json(os.path.join(work_dir, "selfcheck.json"), {
        "case_id": result.get("case_id"),
        "ok": not problems,
        "problems": problems,
        "warnings": warnings,
    })
    return packet


def run(input_dir, work_dir, out_dir, overrides_path=None):
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    result_path = os.path.join(out_dir, "result.json")
    report_path = os.path.join(out_dir, "screening_report.md")

    try:
        case = parse_case.load_case(input_dir)
    except Exception as exc:  # noqa: BLE001 - the reason must reach the reviewer
        case_id = os.path.basename(os.path.normpath(input_dir)) or "unknown"
        reason = _scrub("case.json could not be read: %s: %s" % (type(exc).__name__, exc), input_dir)
        result = _failure_result(case_id, "input_unreadable", reason, reason, input_dir)
        write_json(result_path, result)
        _write_packet(out_dir, work_dir, result, [reason], [])
        print("[run_all] input unreadable: %s" % exc)
        print(_summary_line(case_id, "unable", "input_unreadable", {}, out_dir))
        return 0

    write_json(result_path, _skeleton(case["case_id"]))

    try:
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

        try:
            problems, warnings = selfcheck.check(result, case)
        except Exception as exc:  # noqa: BLE001 - selfcheck must not hide the result
            problems, warnings = ["selfcheck crashed: %s: %s" % (type(exc).__name__, exc)], []
        _write_packet(out_dir, work_dir, result, problems, warnings)

        print("[run_all] case=%s status=%s/%s candidates=%d keep=%d keep_counted=%d pending=%d exclude=%d k=%d"
              % (case["case_id"], status, code, metrics["candidates_total"], metrics["keep"], metrics["keep_counted"],
                 metrics["pending"], metrics["excluded"], metrics["k"]))
        print("[run_all] wrote %s" % result_path)
        print(_summary_line(case["case_id"], status, code, metrics, out_dir))
        return 0
    except Exception as exc:  # noqa: BLE001 - leave an honest, parseable result
        case_id = case.get("case_id")
        reason = _scrub("pipeline stopped: %s: %s" % (type(exc).__name__, exc), input_dir)
        result = _failure_result(case_id, "pipeline_error", reason, reason, input_dir)
        write_json(result_path, result)
        _write_packet(out_dir, work_dir, result, [reason], [])
        print("[run_all] pipeline error: %s" % exc)
        print(_summary_line(case_id, "unable", "pipeline_error", {}, out_dir))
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
    rows = result.get("candidates") or []
    suppressed = [row for row in rows if row.get("group") and not row.get("counted")]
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
    if suppressed:
        keep_suppressed = [row["candidate_id"] for row in suppressed if row.get("tier") == "keep"]
        group_ids = sorted({(row.get("group") or {}).get("group_id") for row in suppressed if (row.get("group") or {}).get("group_id")})
        lines.extend([
            "",
            "`keep` counts every final-tier keep row; `keep_counted` counts only rows with `group.counted=true`. "
            "This run: keep=%s, keep_counted=%s; suppressed keep rows: %s; see change_log step 4 and the group line(s) %s below."
            % (counts.get("keep", 0), counts.get("keep_counted", 0),
               ", ".join(keep_suppressed) if keep_suppressed else "none", ", ".join(group_ids) if group_ids else "none"),
        ])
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
            lines.append("- %s (%s): preferred `%s`; %s" % (
                group["group_id"], group["kind"], group["preferred"],
                ", ".join("%s/%s(counted=%s)" % (m["candidate_id"], m["role"],
                                                  "true" if m["candidate_id"] == group["preferred"] else "false")
                          for m in group["members"])))
    else:
        lines.append("- none")
    lines.extend(["", "## How the order was produced", "",
                  "Score = 100 × (0.20·criteria + 0.20·topic + 0.20·evidence + 0.20·metadata + 0.20·recency) × (0.85 + 0.15·confidence) − penalty.",
                  "Weights are equal (0.20 each) because the case supplies no independent calibration labels; the formula is fixed and fully reproducible from `score_components`.",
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
    try:
        return run(input_dir, work_dir, out_dir, args.overrides)
    except Exception as exc:  # noqa: BLE001 - last-resort guard must still exit 0
        case_id = os.path.basename(os.path.normpath(input_dir)) or "unknown"
        reason = _scrub("runner guard: %s: %s" % (type(exc).__name__, exc), input_dir)
        result = _failure_result(case_id, "runner_error", reason, reason, input_dir)
        try:
            os.makedirs(out_dir, exist_ok=True)
            write_json(os.path.join(out_dir, "result.json"), result)
            write_json(os.path.join(out_dir, "judge_packet.json"),
                       compose.judge_packet(result, [reason], []))
        except Exception:  # noqa: BLE001 - if the output mount is gone, nothing can be written
            pass
        print("[run_all] runner error: %s" % exc)
        print(_summary_line(case_id, "unable", "runner_error", {}, out_dir))
        return 0


if __name__ == "__main__":
    sys.exit(main())
