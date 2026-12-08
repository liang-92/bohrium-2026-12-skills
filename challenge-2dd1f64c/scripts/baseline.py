"""Reproducible title-only baseline for the example fixtures.

This is intentionally a simple, deterministic proxy for a base Agent: it ranks
by research-question term overlap in the title, uses no inclusion/exclusion
criteria, does not verify evidence, and does not group duplicates or versions.
It exists so the example comparison can be rerun instead of asserted in prose.

Usage:
    python3 scripts/baseline.py --input examples/case-01-clean \
        --out /tmp/baseline-case-01.json
"""

import argparse
import os
import sys

import parse_case
from common import read_json, tokens, write_json


def _query_terms(question):
    return set(tokens(question or ""))


def _title_overlap(candidate, query_terms):
    title_terms = set(tokens(candidate.get("title", "")))
    if not query_terms:
        return 0.0
    return round(len(title_terms & query_terms) / float(len(query_terms)), 4)


def run(input_dir, expected_path=None):
    case = parse_case.load_case(input_dir)
    query_terms = _query_terms(case.get("research_question", ""))
    rows = []
    for candidate in case.get("candidates", []):
        overlap = _title_overlap(candidate, query_terms)
        rows.append({
            "candidate_id": candidate["candidate_id"],
            "title": candidate.get("title", ""),
            "year": candidate.get("year"),
            "title_overlap": overlap,
            "tier": "keep" if overlap > 0 else "exclude",
        })
    rows.sort(key=lambda row: (-row["title_overlap"], -(row["year"] or 0), row["candidate_id"]))
    for index, row in enumerate(rows):
        row["rank"] = index + 1
    ranked = [row for row in rows if row["tier"] == "keep"]

    metrics = {
        "candidates": len(rows),
        "keep": len(ranked),
        "exclude": len(rows) - len(ranked),
        "top1": ranked[0]["candidate_id"] if ranked else None,
    }
    result = {
        "case_id": case.get("case_id"),
        "baseline": "title-only lexical overlap; no criteria, dedupe, evidence, or confidence",
        "metrics": metrics,
        "ranked": ranked,
        "tiers": {
            "keep": [row["candidate_id"] for row in ranked],
            "exclude": [row["candidate_id"] for row in rows if row["tier"] == "exclude"],
        },
    }

    if expected_path and os.path.exists(expected_path):
        expected = read_json(expected_path)
        expected_tiers = expected.get("tiers") or {}
        matches = sum(1 for row in rows if expected_tiers.get(row["candidate_id"]) == row["tier"])
        result["comparison"] = {
            "expected": expected_path,
            "tier_matches": matches,
            "tier_total": len(expected_tiers),
            "tier_accuracy": round(matches / float(len(expected_tiers)), 4) if expected_tiers else None,
            "top1_expected": expected.get("ranked_first"),
            "top1_match": bool(ranked and expected.get("ranked_first") == ranked[0]["candidate_id"]),
        }
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the title-only baseline on a screening fixture")
    parser.add_argument("--input", required=True, help="directory containing case.json")
    parser.add_argument("--expected", default=None, help="optional expected.json for a label comparison")
    parser.add_argument("--out", default=None, help="optional path for a JSON audit record")
    args = parser.parse_args(argv)
    expected_path = args.expected or os.path.join(args.input, "expected.json")
    result = run(args.input, expected_path)
    if args.out:
        write_json(args.out, result)
    print("[baseline] case=%s candidates=%d keep=%d top1=%s" % (
        result.get("case_id"), result["metrics"]["candidates"], result["metrics"]["keep"],
        result["metrics"]["top1"],
    ))
    if "comparison" in result:
        comparison = result["comparison"]
        print("[baseline] tier_matches=%d/%d top1_match=%s" % (
            comparison["tier_matches"], comparison["tier_total"], comparison["top1_match"],
        ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
