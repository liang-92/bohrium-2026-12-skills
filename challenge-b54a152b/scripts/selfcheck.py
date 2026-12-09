"""Delivery gate for the discussion-drafting skill.

Exit 0 only when the result is structurally complete and the body passes
`verify.py`; unreadable input still yields a non-empty partial body plus
uncertainty. Also checks the word count, locked text, and that no local absolute
path leaked.
"""

import argparse
import json
import os
import re
import sys

import parse_case
import plan as planner
import verify
from common import read_json, word_count

ABS_PATH_RE = re.compile(r"[A-Za-z]:\\\\|/Users/|/home/|/private/|/var/folders/")


def check(result, case):
    problems = []
    warnings = []
    plan = planner.build(case)
    plan["case_path"] = case.get("case_path", "")

    if result.get("case_id") != case.get("case_id"):
        problems.append({"code": "case_id_mismatch",
                         "message": "result case_id %r != input %r" % (result.get("case_id"), case.get("case_id"))})
    if result.get("status") not in ("success", "partial"):
        problems.append({"code": "bad_status", "message": "unexpected status %r" % result.get("status")})
    if result.get("status_code") == "draft_rejected":
        gate = result.get("draft_gate") or {}
        if gate.get("marker") != "rejected_draft" or not gate.get("problems"):
            problems.append({"code": "draft_gate_missing",
                             "message": "draft_rejected result lacks rejected_draft marker or failed checks"})

    main = result.get("main_result") or {}
    draft = main.get("discussion") or result.get("discussion") or ""
    for field in ("case_id", "result", "evidence", "status", "uncertainties"):
        if field not in result:
            problems.append({"code": "contract_field_missing",
                             "message": "required top-level field missing: %s" % field})
    if result.get("result") != draft:
        problems.append({"code": "result_alias_mismatch",
                         "message": "top-level result is not the discussion body"})
    if result.get("uncertainties") != result.get("uncertainty"):
        problems.append({"code": "uncertainties_alias_mismatch",
                         "message": "top-level uncertainties is not the uncertainty list"})
    if not draft.strip():
        problems.append({"code": "empty_discussion", "message": "discussion body is empty"})
    actual_words = word_count(draft)
    if main.get("word_count") != actual_words:
        problems.append({"code": "word_count_mismatch",
                         "message": "reported %r, actual %d" % (main.get("word_count"), actual_words)})

    checks = verify.verify(draft, plan)
    for problem in checks.get("problems", []):
        problems.append({"code": "verify_" + problem.get("code", "unknown"),
                         "message": problem.get("message", "")})
    warnings.extend(checks.get("warnings", []))

    if result.get("status") == "success" and not main.get("source_map"):
        problems.append({"code": "source_map_empty",
                         "message": "successful result has no source map"})

    required = (result.get("contract") or {}).get("required_fields") or []
    for field in required:
        if field not in result:
            problems.append({"code": "contract_field_missing",
                             "message": "required contract field missing: %s" % field})
    for field in (result.get("contract") or {}).get("unmapped_fields") or []:
        warnings.append("contract field fell back to main_result: %s" % field)

    blob = json.dumps(result, ensure_ascii=False)
    for match in ABS_PATH_RE.findall(blob):
        problems.append({"code": "absolute_path_in_result",
                         "message": "absolute path fragment in result: %s" % match})

    return problems, warnings, {
        "words": actual_words,
        "source_map": len(main.get("source_map") or []),
        "sections": len(main.get("sections") or []),
        "problems": len(problems),
        "warnings": len(warnings),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a discussion-drafting result before delivery")
    parser.add_argument("--result", required=True)
    parser.add_argument("--input", default=None)
    parser.add_argument("--case", default=None)
    args = parser.parse_args(argv)
    input_dir = args.input or args.case
    if not input_dir:
        print("selfcheck: --input is required", file=sys.stderr)
        return 2
    result = read_json(args.result)
    case = parse_case.load_case(input_dir)
    problems, warnings, counts = check(result, case)
    payload = {"ok": not problems, "problems": problems, "warnings": warnings, "counts": counts}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
