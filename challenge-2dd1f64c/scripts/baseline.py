"""Reproducible title-only baseline for the example fixtures.

This is intentionally a simple, deterministic proxy for a base Agent: it ranks
by research-question term overlap in the title, uses no inclusion/exclusion
criteria, does not verify evidence, and does not group duplicates or versions.
It exists so the example comparison can be rerun instead of asserted in prose.

Output is a single JSON object on stdout by default, so a harness or judge can
parse it without scraping log lines. Use --format text for the old human view.

Usage:
    python3 scripts/baseline.py --input examples/case-01-clean
    python3 scripts/baseline.py --input /input/case.json --out /tmp/baseline.json
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import parse_case
from common import digest, dumps_line, read_json, tokens, write_json

SCHEMA_VERSION = "1.0.1"
BASELINE_NAME = "title-only lexical overlap; no criteria, dedupe, evidence, or confidence"


def _year(value):
    """Coerce a metadata year to int without raising on strings or blanks."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(str(value).strip()))
        except (TypeError, ValueError):
            return None


def _query_terms(question):
    return set(tokens(question or ""))


def _overlap(text, query_terms):
    terms = set(tokens(text or ""))
    if not query_terms:
        return 0.0
    return round(len(terms & query_terms) / float(len(query_terms)), 4)


def _input_dir(input_path):
    if os.path.isfile(input_path):
        return os.path.dirname(os.path.abspath(input_path)) or "."
    return input_path


def _expected_tiers(expected):
    """Accept either {id: tier} or [{candidate_id, tier}] from a fixture."""
    tiers = expected.get("tiers") if isinstance(expected, dict) else None
    out = {}
    if isinstance(tiers, dict):
        for cid, tier in tiers.items():
            out[str(cid)] = tier
    elif isinstance(tiers, list):
        for row in tiers:
            if isinstance(row, dict) and row.get("candidate_id"):
                out[str(row["candidate_id"])] = row.get("tier")
    return out


def _expected_order(expected):
    if not isinstance(expected, dict):
        return []
    if isinstance(expected.get("ranked"), list):
        return [str(item) for item in expected["ranked"]]
    first = expected.get("ranked_first")
    return [str(first)] if first else []


def run(input_path, expected_path=None):
    case = parse_case.load_case(input_path)
    query_terms = _query_terms(case.get("research_question", ""))
    rows = []
    for candidate in case.get("candidates", []):
        overlap = _overlap(candidate.get("title", ""), query_terms)
        rows.append({
            "candidate_id": candidate["candidate_id"],
            "title": candidate.get("title", ""),
            "year": _year(candidate.get("year")),
            "title_overlap": overlap,
            "tier": "keep" if overlap > 0 else "exclude",
        })
    rows.sort(key=lambda row: (-row["title_overlap"], -(row["year"] or 0), row["candidate_id"]))
    for index, row in enumerate(rows):
        row["rank"] = index + 1
        row["score"] = row["title_overlap"]
    ranked = [row for row in rows if row["tier"] == "keep"]

    metrics = {
        "candidates": len(rows),
        "keep": len(ranked),
        "exclude": len(rows) - len(ranked),
        "top1": ranked[0]["candidate_id"] if ranked else None,
    }
    result = {
        "schema": "literature-screening/baseline",
        "schema_version": SCHEMA_VERSION,
        "case_id": case.get("case_id"),
        "baseline": BASELINE_NAME,
        "metrics": metrics,
        "rows": rows,
        "ranked": ranked,
        "tiers": {
            "keep": [row["candidate_id"] for row in ranked],
            "exclude": [row["candidate_id"] for row in rows if row["tier"] == "exclude"],
        },
        "determinism": digest({
            "case_id": case.get("case_id"),
            "order": [(row["candidate_id"], row["title_overlap"], row["year"]) for row in rows],
        }),
    }

    if expected_path and os.path.exists(expected_path):
        expected = read_json(expected_path)
        expected_tiers = _expected_tiers(expected)
        actual_tiers = {row["candidate_id"]: row["tier"] for row in rows}
        universe = set(expected_tiers) | set(actual_tiers)
        matches = sum(1 for cid in universe if expected_tiers.get(cid) == actual_tiers.get(cid))
        expected_order = _expected_order(expected)
        result["comparison"] = {
            "expected": os.path.basename(expected_path),
            "tier_matches": matches,
            "tier_total": len(universe),
            "tier_accuracy": round(matches / float(len(universe)), 4) if universe else None,
            "top1_expected": expected_order[0] if expected_order else None,
            "top1_match": bool(ranked and expected_order and ranked[0]["candidate_id"] == expected_order[0]),
        }
    return result


def _resolve_expected(input_path, expected_path):
    if expected_path:
        return expected_path
    directory = _input_dir(input_path)
    for name in ("expected.json", "expected_baseline.json"):
        candidate = os.path.join(directory, name)
        if os.path.exists(candidate):
            return candidate
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the title-only baseline on a screening fixture")
    parser.add_argument("--input", required=True, help="input directory or case.json path")
    parser.add_argument("--expected", default=None, help="optional expected fixture for a label comparison")
    parser.add_argument("--out", default=None, help="optional path for a JSON audit record")
    parser.add_argument("--format", choices=("json", "text"), default="json",
                        help="stdout format; json is one parseable object per run")
    args = parser.parse_args(argv)
    result = run(args.input, _resolve_expected(args.input, args.expected))
    if args.out:
        write_json(args.out, result)
    if args.format == "json":
        print(dumps_line(result))
    else:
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
