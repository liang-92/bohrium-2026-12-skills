"""Regression suite: four fixtures, two runs each, byte-identical output.

Usage:
    python3 scripts/selftest.py

Exits non-zero on the first failed expectation and prints what differed.
"""

import json
import os
import shutil
import sys
import tempfile

import judgment
import parse_case
import run_all
import selfcheck
from common import digest, read_json

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXAMPLES = os.path.join(ROOT, "examples")

FIXTURES = [
    ("case-01-clean", "success"),
    ("case-02-messy", "success"),
    ("case-03-empty", "partial"),
    ("case-04-keyed", "success"),
]


def run_once(name, tmp):
    out = os.path.join(tmp, name, "out")
    work = os.path.join(tmp, name, "work")
    code = run_all.run(os.path.join(EXAMPLES, name), work, out, None)
    result_path = os.path.join(out, "result.json")
    if code != 0 or not os.path.exists(result_path):
        raise AssertionError("%s: runner failed with code %s" % (name, code))
    with open(result_path, "r", encoding="utf-8") as handle:
        return json.load(handle), result_path


def main():
    failures = []
    tmp = tempfile.mkdtemp(prefix="lit-screening-selftest-")
    try:
        for name, expected_status in FIXTURES:
            first, path = run_once(name, tmp)
            second_dir = os.path.join(tmp, name, "second")
            run_all.run(os.path.join(EXAMPLES, name), os.path.join(second_dir, "work"),
                        os.path.join(second_dir, "out"), None)
            with open(os.path.join(second_dir, "out", "result.json"), "r", encoding="utf-8") as handle:
                second = json.load(handle)
            if digest(first) != digest(second):
                failures.append("%s: two runs are not identical" % name)
            if first.get("status") != expected_status:
                failures.append("%s: status %s, expected %s" % (name, first.get("status"), expected_status))

            case = parse_case.load_case(os.path.join(EXAMPLES, name))
            problems, warnings = selfcheck.check(first, case)
            if problems:
                failures.append("%s: selfcheck problems: %s" % (name, problems[:3]))
            if warnings:
                failures.append("%s: unexpected selfcheck warnings: %s" % (name, warnings[:3]))

            expected_path = os.path.join(EXAMPLES, name, "expected.json")
            if os.path.exists(expected_path):
                expected = read_json(expected_path)
                tiers = {row["candidate_id"]: row["tier"] for row in first["candidates"]}
                for cid, tier in expected.get("tiers", {}).items():
                    if tiers.get(cid) != tier:
                        failures.append("%s: %s tier %s, expected %s" % (name, cid, tiers.get(cid), tier))
                suppressed = [row["candidate_id"] for row in first["candidates"] if not row.get("counted", True)]
                for cid in expected.get("suppressed", []):
                    if cid not in suppressed:
                        failures.append("%s: %s should be suppressed" % (name, cid))
                ranked = [row["candidate_id"] for row in first["main_result"]["ranked"]]
                if expected.get("ranked_first") and ranked and ranked[0] != expected["ranked_first"]:
                    failures.append("%s: first ranked %s, expected %s" % (name, ranked[0], expected["ranked_first"]))

        # Override gate: a fabricated quote must be rejected, a real one applied.
        case = parse_case.load_case(os.path.join(EXAMPLES, "case-01-clean"))
        from facets import idf_table, topic_terms
        idf = idf_table(case["candidates"])
        case["_research_terms"] = topic_terms(case["research_question"], idf)
        for criterion in case["criteria"]:
            criterion["_terms"] = None
        rows = [judgment.judge_candidate(case, candidate, idf, case.get("annotations")) for candidate in case["candidates"]]
        bad = judgment.apply_overrides(rows, {"decisions": [{"candidate_id": "c008", "tier": "keep", "quote": "this sentence is not in the record"}]}, case["candidates"])
        if not bad:
            failures.append("override with a fabricated quote was accepted")
        good_quote = case["candidates"][7]["title"]
        good = judgment.apply_overrides(rows, {"decisions": [{"candidate_id": "c008", "tier": "keep", "quote": good_quote}]}, case["candidates"])
        if good:
            failures.append("override with a verbatim title was rejected: %s" % good)
        if rows[7]["tier"] != "keep":
            failures.append("accepted override did not change the tier")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print("SELFTEST: FAIL")
        for line in failures:
            print(" - " + line)
        return 1
    print("SELFTEST: PASS (%d fixtures, 2 runs each, selfcheck clean, override gate verified)" % len(FIXTURES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
