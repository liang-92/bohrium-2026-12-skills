"""Minimal base-Agent proxy: title + abstract lexical overlap, nothing else.

The official platform compares the submitted Skill against a base Agent that
receives the same case but no Skill. We cannot run the platform's private base
Agent locally, so this script provides a reproducible stand-in with the
properties that matter for the comparison:

* reads only the research question and each record's title/abstract;
* ignores inclusion/exclusion criteria, annotations and publication type;
* does no duplicate/version grouping and verifies no quote;
* produces a deterministic three-tier label and a reading order.

It is deliberately weaker than ``run_all.py``. It is not the official baseline
and its scores are not platform scores.

Usage:
    python3 scripts/base_agent.py --input examples/case-01-clean
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import parse_case
from baseline import _expected_order, _expected_tiers, _input_dir, _year
from common import digest, dumps_line, read_json, tokens, write_json

SCHEMA_VERSION = "1.0.1"
AGENT_NAME = "basic lexical Agent: title+abstract overlap; no criteria, dedupe, evidence, or confidence"
KEEP_THRESHOLD = 0.10


def _terms(text):
    return set(tokens(text or ""))


def _overlap(text, query_terms):
    if not query_terms:
        return 0.0
    return len(_terms(text) & query_terms) / float(len(query_terms))


def run(input_path, expected_path=None):
    case = parse_case.load_case(input_path)
    query_terms = _terms(case.get("research_question", ""))
    rows = []
    for candidate in case.get("candidates", []):
        title_overlap = round(_overlap(candidate.get("title", ""), query_terms), 4)
        abstract_overlap = round(_overlap(candidate.get("abstract", ""), query_terms), 4)
        score = round(0.6 * title_overlap + 0.4 * abstract_overlap, 4)
        if score >= KEEP_THRESHOLD:
            tier = "keep"
        elif score > 0:
            tier = "pending"
        else:
            tier = "exclude"
        rows.append({
            "candidate_id": candidate["candidate_id"],
            "title": candidate.get("title", ""),
            "year": _year(candidate.get("year")),
            "title_overlap": title_overlap,
            "abstract_overlap": abstract_overlap,
            "score": score,
            "tier": tier,
        })
    rows.sort(key=lambda row: (-row["score"], -(row["year"] or 0), row["candidate_id"]))
    for index, row in enumerate(rows):
        row["rank"] = index + 1
    ranked = [row for row in rows if row["tier"] in ("keep", "pending")]

    result = {
        "schema": "literature-screening/base-agent",
        "schema_version": SCHEMA_VERSION,
        "case_id": case.get("case_id"),
        "agent": AGENT_NAME,
        "metrics": {
            "candidates": len(rows),
            "keep": len([row for row in rows if row["tier"] == "keep"]),
            "pending": len([row for row in rows if row["tier"] == "pending"]),
            "exclude": len([row for row in rows if row["tier"] == "exclude"]),
            "top1": ranked[0]["candidate_id"] if ranked else None,
        },
        "rows": rows,
        "ranked": ranked,
        "tiers": {
            "keep": [row["candidate_id"] for row in rows if row["tier"] == "keep"],
            "pending": [row["candidate_id"] for row in rows if row["tier"] == "pending"],
            "exclude": [row["candidate_id"] for row in rows if row["tier"] == "exclude"],
        },
        "determinism": digest({
            "case_id": case.get("case_id"),
            "order": [(row["candidate_id"], row["score"], row["year"]) for row in rows],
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
    parser = argparse.ArgumentParser(description="Run the minimal base-Agent proxy")
    parser.add_argument("--input", required=True, help="input directory or case.json path")
    parser.add_argument("--expected", default=None, help="optional expected fixture")
    parser.add_argument("--out", default=None, help="optional path for a JSON audit record")
    args = parser.parse_args(argv)
    result = run(args.input, _resolve_expected(args.input, args.expected))
    if args.out:
        write_json(args.out, result)
    print(dumps_line(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
