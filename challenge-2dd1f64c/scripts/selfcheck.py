"""Delivery gate. Exit 0 only when the result is complete and traceable.

Usage:
    python3 scripts/selfcheck.py --result /app/output/result.json [--case /input/case.json]

With no `--case`, only the internal structure is checked and quote verification
is skipped with a warning; pass the case to get the full gate.
"""

import argparse
import json
import math
import os
import sys

sys.dont_write_bytecode = True

import parse_case
from common import contains_abs_path, quote_in

ALLOWED_TIERS = ("keep", "pending", "exclude")
ALLOWED_CONDITIONS = ("met", "not_met", "unknown")
ALLOWED_RULES = ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "M1")
CORE_JUDGE_FIELDS = ("case_id", "status", "main_result", "evidence", "uncertainty")
ALIASES = (("main_result", "result"), ("uncertainty", "uncertainties"))


def _reject_nonstandard_json(value):
    raise ValueError("non-standard JSON constant: %s" % value)


def _walk_strings(node, path=""):
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for key, value in node.items():
            for item in _walk_strings(value, "%s.%s" % (path, key)):
                yield item
    elif isinstance(node, list):
        for index, value in enumerate(node):
            for item in _walk_strings(value, "%s[%d]" % (path, index)):
                yield item


def _load_case(path):
    if not path:
        return None
    if os.path.isdir(path):
        return parse_case.load_case(path)
    directory = os.path.dirname(os.path.abspath(path))
    case = parse_case.load_case(directory)
    return case


def check(result, case=None):
    problems = []
    warnings = []

    if not isinstance(result, dict):
        return ["result.json is not a JSON object"], warnings

    for field in ("case_id", "status", "main_result", "evidence", "uncertainty", "change_log"):
        if field not in result:
            problems.append("missing top-level field: %s" % field)
    for field in CORE_JUDGE_FIELDS:
        if field not in result:
            problems.append("missing judge core field: %s" % field)
    for canonical, alias in ALIASES:
        if alias not in result:
            problems.append("missing English alias: %s" % alias)
        elif result.get(alias) != result.get(canonical):
            problems.append("English alias %s does not equal %s" % (alias, canonical))

    rows = result.get("candidates")
    if not isinstance(rows, list):
        problems.append("candidates must be a list")
        rows = []

    if case:
        if str(result.get("case_id")) != str(case["case_id"]):
            problems.append("case_id mismatch: result=%s case=%s" % (result.get("case_id"), case["case_id"]))
        expected = {c["candidate_id"] for c in case["candidates"]}
        got = [row.get("candidate_id") for row in rows]
        missing = expected - set(got)
        extra = set(got) - expected
        if missing:
            problems.append("candidates missing from result: %s" % ", ".join(sorted(missing)))
        if extra:
            problems.append("unknown candidate ids in result: %s" % ", ".join(sorted(extra)))
        if len(got) != len(set(got)):
            problems.append("duplicate candidate rows in result")
        required = (case.get("contract") or {}).get("required_fields") or []
        for name in required:
            if name not in result:
                problems.append("contract field not emitted: %s" % name)
        enum = (case.get("contract") or {}).get("status_enum") or []
        if enum and result.get("status") not in enum:
            problems.append("status %r not in contract enum %s" % (result.get("status"), enum))
        criterion_ids = {c["criterion_id"] for c in case["criteria"]}
        text_by_id = {c["candidate_id"]: c for c in case["candidates"]}
    else:
        criterion_ids = set()
        text_by_id = {}
        warnings.append("no case supplied: quote verification and coverage checks skipped")

    for row in rows:
        cid = row.get("candidate_id")
        if row.get("tier") not in ALLOWED_TIERS:
            problems.append("%s: invalid tier %r" % (cid, row.get("tier")))
        if not row.get("reason"):
            problems.append("%s: empty reason" % cid)
        if row.get("rule") not in ALLOWED_RULES:
            problems.append("%s: unknown rule %r" % (cid, row.get("rule")))
        confidence = row.get("confidence")
        if not isinstance(confidence, (int, float)) or not 0.0 <= confidence <= 1.0:
            problems.append("%s: confidence out of range" % cid)
        hits = row.get("criteria_hits")
        if case and case["criteria"] and not hits:
            problems.append("%s: no criteria_hits although the case has criteria" % cid)
        for hit in hits or []:
            if hit.get("criterion_id") not in criterion_ids and case:
                problems.append("%s: hit for unknown criterion %r" % (cid, hit.get("criterion_id")))
            if hit.get("condition") not in ALLOWED_CONDITIONS:
                problems.append("%s/%s: invalid condition %r" % (cid, hit.get("criterion_id"), hit.get("condition")))
            if hit.get("condition") != "unknown":
                if not hit.get("quote") and not hit.get("constraint"):
                    problems.append("%s/%s: decisive hit has neither quote nor constraint" % (cid, hit.get("criterion_id")))
                if hit.get("quote") and not hit.get("quote_verified"):
                    problems.append("%s/%s: quote not verified against the record" % (cid, hit.get("criterion_id")))
        if row.get("tier") == "pending" and not row.get("review_question"):
            problems.append("%s: pending row has no review_question" % cid)
        group = row.get("group")
        if group and group.get("role") != "preferred" and row.get("counted"):
            problems.append("%s: non-preferred group member is counted" % cid)

    if case:
        for item in result.get("evidence") or []:
            cid = item.get("candidate_id")
            quote = item.get("quote") or ""
            candidate = text_by_id.get(cid)
            if not candidate:
                problems.append("evidence cites unknown candidate %s" % cid)
                continue
            if not quote_in(quote, candidate.get("title", "")) and not quote_in(quote, candidate.get("abstract", "")):
                problems.append("evidence quote not found in %s" % cid)
            if not item.get("anchor"):
                problems.append("evidence without anchor for %s" % cid)

    ranked = (result.get("main_result") or {}).get("ranked") or []
    ranked_ids = [row.get("candidate_id") for row in ranked]
    judged = [row.get("candidate_id") for row in rows
              if row.get("tier") in ("keep", "pending") and row.get("counted", True)]
    if sorted(ranked_ids) != sorted(judged):
        problems.append("ranked list does not cover exactly the counted keep and pending candidates")
    if len(ranked_ids) != len(set(ranked_ids)):
        problems.append("ranked list contains duplicates")
    ranks = [row.get("rank") for row in ranked]
    if ranks != list(range(1, len(ranked) + 1)):
        problems.append("rank numbers are not 1..n")
    scores = [row.get("score") for row in ranked]
    if any(a < b for a, b in zip(scores, scores[1:])):
        problems.append("ranking is not sorted by score")

    k = (result.get("main_result") or {}).get("k")
    if ranked and k != len(ranked[:k]):
        problems.append("k exceeds the ranked list")
    total = len(case["candidates"]) if case else len(rows)
    if total:
        expected_k = min(20, max(5, int(math.ceil(0.2 * total))))
        expected_k = min(expected_k, len(ranked))
        if k != expected_k:
            problems.append("k=%s but the documented rule gives %s" % (k, expected_k))
    k_ids = (result.get("main_result") or {}).get("k_ids") or []
    if k_ids != ranked_ids[:k]:
        problems.append("k_ids does not match the first k ranked candidates")

    groups = (result.get("main_result") or {}).get("groups") or []
    for group in groups:
        members = group.get("members") or []
        ids = [m.get("candidate_id") for m in members]
        if len(ids) != len(set(ids)):
            problems.append("%s: duplicate member" % group.get("group_id"))
        if group.get("preferred") not in ids:
            problems.append("%s: preferred record is not a member" % group.get("group_id"))
        if sum(1 for m in members if m.get("role") == "preferred") != 1:
            problems.append("%s: expected exactly one preferred member" % group.get("group_id"))

    counts = (result.get("main_result") or {}).get("counts") or {}
    if counts:
        for tier, key in (("keep", "keep"), ("pending", "pending"), ("exclude", "excluded")):
            actual = len([row for row in rows if row.get("tier") == tier])
            if counts.get(key) != actual:
                problems.append("count %s=%s but rows say %s" % (key, counts.get(key), actual))

    for path, text in _walk_strings(result):
        if contains_abs_path(text):
            problems.append("absolute path leaked at %s" % path)
            break

    if not (result.get("determinism") or {}).get("digest"):
        problems.append("missing determinism digest")

    if result.get("status") == "success" and not rows:
        warnings.append("status success but no candidate rows")

    return problems, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a screening result before delivery")
    parser.add_argument("--result", required=True)
    parser.add_argument("--case", default=None)
    args = parser.parse_args(argv)

    try:
        with open(args.result, "r", encoding="utf-8") as handle:
            result = json.load(handle, parse_constant=_reject_nonstandard_json)
    except Exception as exc:  # noqa: BLE001 - always return a parseable verdict
        print(json.dumps({
            "result": os.path.basename(args.result),
            "ok": False,
            "problems": ["result.json unreadable: %s: %s" % (type(exc).__name__, exc)],
            "warnings": [],
        }, ensure_ascii=False, indent=2))
        return 2

    try:
        case = _load_case(args.case) if args.case else None
    except Exception as exc:  # noqa: BLE001 - a broken case must not hide the result
        case = None
        case_error = "case unreadable: %s: %s" % (type(exc).__name__, exc)
    else:
        case_error = None

    problems, warnings = check(result, case)
    if case_error:
        problems.append(case_error)

    print(json.dumps({
        "result": os.path.basename(args.result),
        "case_id": result.get("case_id"),
        "status": result.get("status"),
        "candidates": len(result.get("candidates") or []),
        "problems": problems,
        "warnings": warnings,
        "top_level_fields": sorted(result.keys()),
        "core_fields_present": all(field in result for field in CORE_JUDGE_FIELDS),
        "aliases": {
            "%s=%s" % (canonical, alias): (alias in result and result.get(alias) == result.get(canonical))
            for canonical, alias in ALIASES
        },
        "ok": not problems,
    }, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
