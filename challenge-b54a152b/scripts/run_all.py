"""One-command entry point: parse -> plan -> render -> verify -> write.

Usage:
    python3 scripts/run_all.py --input /input --work /app/work --out /app/output
    python3 scripts/run_all.py --input examples/case-01-basic --work .tmp/w --out .tmp/o
    python3 scripts/run_all.py ... --draft /app/work/agent_draft.md

The runner writes a small skeleton first, so a later failure still leaves an
honest partial result rather than an empty output directory.
"""

import argparse
import os
import sys

import compose
import parse_case
import plan as planner
import render
import verify
from common import read_text, write_json, write_text


def _resolve(args):
    input_dir = args.input
    if not input_dir:
        input_dir = "/input" if os.path.isdir("/input") else "."
    work_dir = args.work or "/app/work"
    out_dir = args.out or "/app/output"
    return input_dir, work_dir, out_dir


def _skeleton(case_id=""):
    return {
        "schema": "discussion-drafting/1.0",
        "schema_version": compose.VERSION,
        "case_id": case_id,
        "status": "partial",
        "status_code": "running",
        "status_reason": "the runner started but has not finished",
        "main_result": {"discussion": "", "word_count": 0},
        "discussion": "",
        "evidence": [],
        "uncertainty": [],
        "change_log": [{"step": 0, "action": "start", "detail": "skeleton written"}],
    }


def _status(plan, rendered, checks, draft_rejected=False):
    if not plan.get("findings") and not plan.get("negative"):
        return "unable", "no_findings", "no finding or negative result recognised; refusing to draft from outline alone"
    if draft_rejected:
        return "partial", "draft_rejected", "the supplied draft failed verification; deterministic fallback used"
    if checks.get("problems"):
        return "partial", "checks_failed", "; ".join(p["code"] for p in checks["problems"][:3])
    if plan.get("unrecognised"):
        return "partial", "partial_parse", "; ".join(plan["unrecognised"])
    if rendered.get("warnings"):
        return "success", "complete_with_notes", "; ".join(rendered["warnings"])
    if plan.get("warnings"):
        return "success", "complete_with_notes", "; ".join(plan["warnings"])
    return "success", "complete", "all required content is present and verified"


def run(input_dir, work_dir, out_dir, draft_path=None):
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    result_path = os.path.join(out_dir, "result.json")
    write_json(result_path, _skeleton())

    try:
        case = parse_case.load_case(input_dir)
    except Exception as exc:  # noqa: BLE001 - the message is part of the result
        write_json(result_path, dict(_skeleton(), status="unable", status_code="input_unreadable",
                                     status_reason=str(exc)[:300]))
        return 2

    plan = planner.build(case)
    plan["case_path"] = case.get("case_path", "")
    write_json(os.path.join(work_dir, "evidence_packet.json"), {
        "case_id": plan.get("case_id"),
        "research_question": plan.get("research_question"),
        "design": plan.get("design"),
        "population": plan.get("population"),
        "findings": plan.get("findings"),
        "negative": plan.get("negative"),
        "limitations": plan.get("limitations"),
        "open": plan.get("open"),
        "speculation": plan.get("speculation"),
        "external": plan.get("external"),
        "future": plan.get("future"),
        "locked": plan.get("locked"),
        "style": plan.get("style"),
        "warnings": plan.get("warnings"),
        "injection_detected": plan.get("injection_detected"),
    })

    if not plan.get("findings") and not plan.get("negative"):
        empty = {
            "text": "", "word_count": 0, "sections": [], "source_map": [],
            "min_words": (plan.get("style") or {}).get("min_words"),
            "max_words": (plan.get("style") or {}).get("max_words"),
            "warnings": [],
        }
        checks = {"ok": True, "problems": [], "warnings": [], "metrics": {"words": 0}}
        status, status_code, status_reason = _status(plan, empty, checks)
        result = compose.build(plan, empty, status, status_code, status_reason, checks)
        write_text(os.path.join(out_dir, "discussion.md"), "")
        write_json(result_path, result)
        return 1

    fallback = render.render(plan)
    write_text(os.path.join(work_dir, "fallback_draft.md"), fallback["text"] + "\n")

    chosen = fallback
    draft_rejected = False
    if draft_path and os.path.exists(draft_path):
        draft = read_text(draft_path).strip()
        draft_checks = verify.verify(draft, plan)
        if draft_checks["ok"]:
            chosen = dict(fallback)
            chosen["text"] = draft
            chosen["word_count"] = draft_checks["metrics"]["words"]
            chosen["sections"] = [{"kind": "model_draft", "text": draft, "sources": ["model_draft"]}]
            chosen["source_map"] = [{
                "sentence_id": "D001",
                "section": "model_draft",
                "text": draft,
                "sources": ["model_draft"],
            }]
            chosen["warnings"] = ["model draft accepted; sentence-level source anchors are not available"]
        else:
            draft_rejected = True
            write_text(os.path.join(work_dir, "rejected_draft.md"), draft + "\n")
            write_json(os.path.join(work_dir, "rejected_checks.json"), draft_checks)

    checks = verify.verify(chosen["text"], plan)
    status, status_code, status_reason = _status(plan, chosen, checks, draft_rejected)
    result = compose.build(plan, chosen, status, status_code, status_reason, checks)
    write_text(os.path.join(out_dir, "discussion.md"), chosen["text"].rstrip() + "\n")
    write_json(result_path, result)
    return 0 if status in ("success", "partial") else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="Draft a discussion section from a research record and outline")
    parser.add_argument("--input", default=None, help="directory holding input.json and task.md")
    parser.add_argument("--case", default=None, help="alias for --input")
    parser.add_argument("--work", default=None, help="working directory")
    parser.add_argument("--out", default=None, help="output directory")
    parser.add_argument("--draft", default=None, help="optional model-written draft to verify and use")
    args = parser.parse_args(argv)
    if not args.input and args.case:
        args.input = args.case
    input_dir, work_dir, out_dir = _resolve(args)
    code = run(input_dir, work_dir, out_dir, args.draft)
    result_path = os.path.join(out_dir, "result.json")
    if os.path.exists(result_path):
        import json
        with open(result_path, "r", encoding="utf-8") as handle:
            result = json.load(handle)
        print("[run_all] case=%s status=%s/%s words=%s out=%s" % (
            result.get("case_id"), result.get("status"), result.get("status_code"),
            (result.get("main_result") or {}).get("word_count"), result_path,
        ))
    return code


if __name__ == "__main__":
    sys.exit(main())
