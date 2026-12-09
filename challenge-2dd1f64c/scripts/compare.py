"""Run the Skill, the title-only baseline and the base-Agent proxy on fixtures.

This produces the local comparison JSON used for the fixture checks. It is
not a platform score: the official fixed cases and the platform's own base
Agent are not available in this repository.

Usage:
    python3 scripts/compare.py
    python3 scripts/compare.py --fixtures case-01-clean case-06-tie-ladder
"""

import argparse
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import base_agent
import baseline
import parse_case
import run_all
import selfcheck
from common import dumps_line, read_json, write_json, write_text

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXAMPLES = os.path.join(ROOT, "examples")
DEFAULT_FIXTURES = ("case-01-clean", "case-02-messy", "case-04-keyed", "case-06-tie-ladder")


def _tiers_from_rows(rows):
    return {row.get("candidate_id"): row.get("tier") for row in rows or []}


def _accuracy(expected, actual):
    universe = set(expected) | set(actual)
    if not universe:
        return None, 0, 0
    matches = sum(1 for cid in universe if expected.get(cid) == actual.get(cid))
    return round(matches / float(len(universe)), 4), matches, len(universe)


def _top1(ranked):
    if not ranked:
        return None
    first = ranked[0]
    return first.get("candidate_id") if isinstance(first, dict) else str(first)


def _run_skill(fixture_dir, tmp):
    out_dir = os.path.join(tmp, "out")
    work_dir = os.path.join(tmp, "work")
    code = run_all.run(fixture_dir, work_dir, out_dir, None)
    result = read_json(os.path.join(out_dir, "result.json"))
    case = parse_case.load_case(fixture_dir)
    problems, warnings = selfcheck.check(result, case)
    return code, result, problems, warnings


def compare_fixture(name):
    fixture_dir = os.path.join(EXAMPLES, name)
    expected_path = os.path.join(fixture_dir, "expected.json")
    if not os.path.exists(expected_path):
        raise FileNotFoundError("%s has no expected.json" % name)
    expected = read_json(expected_path)
    expected_tiers = baseline._expected_tiers(expected)
    expected_order = baseline._expected_order(expected)

    tmp = tempfile.mkdtemp(prefix="lit-compare-%s-" % name)
    try:
        code, skill_result, problems, warnings = _run_skill(fixture_dir, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    skill_tiers = _tiers_from_rows(skill_result.get("candidates"))
    skill_acc, skill_matches, skill_total = _accuracy(expected_tiers, skill_tiers)
    skill_top1 = _top1((skill_result.get("main_result") or {}).get("ranked"))

    baseline_result = baseline.run(fixture_dir, expected_path)
    base_agent_result = base_agent.run(fixture_dir, expected_path)

    row = {
        "fixture": name,
        "candidates": len(skill_result.get("candidates") or []),
        "skill": {
            "runner_exit": code,
            "status": skill_result.get("status"),
            "status_code": skill_result.get("status_code"),
            "tier_accuracy": skill_acc,
            "tier_matches": skill_matches,
            "tier_total": skill_total,
            "top1": skill_top1,
            "top1_match": bool(expected_order and skill_top1 == expected_order[0]),
            "selfcheck_ok": not problems,
            "selfcheck_problems": problems[:5],
            "selfcheck_warnings": warnings[:5],
        },
        "baseline": {
            "tier_accuracy": baseline_result.get("comparison", {}).get("tier_accuracy"),
            "tier_matches": baseline_result.get("comparison", {}).get("tier_matches"),
            "tier_total": baseline_result.get("comparison", {}).get("tier_total"),
            "top1": baseline_result.get("metrics", {}).get("top1"),
            "top1_match": baseline_result.get("comparison", {}).get("top1_match"),
        },
        "base_agent": {
            "tier_accuracy": base_agent_result.get("comparison", {}).get("tier_accuracy"),
            "tier_matches": base_agent_result.get("comparison", {}).get("tier_matches"),
            "tier_total": base_agent_result.get("comparison", {}).get("tier_total"),
            "top1": base_agent_result.get("metrics", {}).get("top1"),
            "top1_match": base_agent_result.get("comparison", {}).get("top1_match"),
        },
    }
    return row


def _mean(values):
    values = [value for value in values if value is not None]
    return round(sum(values) / float(len(values)), 4) if values else None


def _markdown(report):
    lines = [
        "# Local comparison — Skill vs title-only baseline vs base-Agent proxy",
        "",
        "Synthetic fixtures only. These are **not** platform scores and not the official base Agent.",
        "",
        "| Fixture | Candidates | Skill tier acc. | Baseline tier acc. | Base-Agent tier acc. | Skill top-1 | Baseline top-1 | Base-Agent top-1 |",
        "|---|---:|---:|---:|---:|---|---|---|",
    ]
    for row in report["fixtures"]:
        lines.append("| %s | %d | %s | %s | %s | %s | %s | %s |" % (
            row["fixture"], row["candidates"],
            row["skill"]["tier_accuracy"], row["baseline"]["tier_accuracy"], row["base_agent"]["tier_accuracy"],
            "yes" if row["skill"]["top1_match"] else "no",
            "yes" if row["baseline"]["top1_match"] else "no",
            "yes" if row["base_agent"]["top1_match"] else "no",
        ))
    agg = report["aggregate"]
    lines.extend([
        "",
        "Mean tier accuracy across fixtures: Skill **%s**, title-only baseline **%s**, base-Agent proxy **%s**." % (
            agg["skill_tier_accuracy"], agg["baseline_tier_accuracy"], agg["base_agent_tier_accuracy"]),
        "",
        "The Skill's advantage is tier accuracy and duplicate/version handling, not title wording.",
        "Every number above is regenerated by `python3 scripts/compare.py`; no platform score is claimed.",
        "",
    ])
    return "\n".join(lines)


def run(fixtures=None):
    names = list(fixtures or DEFAULT_FIXTURES)
    rows = [compare_fixture(name) for name in names]
    report = {
        "schema": "literature-screening/comparison",
        "schema_version": "1.0.1",
        "fixtures": rows,
        "aggregate": {
            "fixtures": len(rows),
            "skill_tier_accuracy": _mean([row["skill"]["tier_accuracy"] for row in rows]),
            "baseline_tier_accuracy": _mean([row["baseline"]["tier_accuracy"] for row in rows]),
            "base_agent_tier_accuracy": _mean([row["base_agent"]["tier_accuracy"] for row in rows]),
            "skill_top1_matches": sum(1 for row in rows if row["skill"]["top1_match"]),
            "baseline_top1_matches": sum(1 for row in rows if row["baseline"]["top1_match"]),
            "base_agent_top1_matches": sum(1 for row in rows if row["base_agent"]["top1_match"]),
            "skill_selfcheck_clean": sum(1 for row in rows if row["skill"]["selfcheck_ok"]),
        },
    }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare Skill, baseline and base-Agent proxy")
    parser.add_argument("--fixtures", nargs="*", default=None)
    parser.add_argument("--out", default=os.path.join(EXAMPLES, "comparison.json"))
    parser.add_argument("--md", default=None, help="optional Markdown output path; default writes JSON only")
    args = parser.parse_args(argv)
    report = run(args.fixtures)
    write_json(args.out, report)
    if args.md:
        write_text(args.md, _markdown(report))
    print(dumps_line({"event": "comparison_summary", **report["aggregate"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
