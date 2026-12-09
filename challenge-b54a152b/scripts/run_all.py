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
import hedges
import parse_case
import plan as planner
import render
import verify
from common import read_text, word_count, write_json, write_text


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
        "result": "",
        "hedge_ledger": [],
        "evidence": [],
        "uncertainty": [],
        "uncertainties": [],
        "change_log": [{"step": 0, "action": "start", "detail": "skeleton written"}],
    }


def _status(plan, rendered, checks, draft_rejected=False, draft_present=False):
    if draft_rejected:
        if checks.get("problems"):
            return "partial", "checks_failed", "; ".join(p["code"] for p in checks["problems"][:3])
        return "success", "complete_with_notes", "supplied draft rejected; deterministic verified body used"
    if not draft_present:
        detail = "no model draft supplied; deterministic body only"
        if checks.get("problems"):
            detail += "; " + "; ".join(p["code"] for p in checks["problems"][:3])
        return "partial", "draft_missing", detail
    if checks.get("problems"):
        return "partial", "checks_failed", "; ".join(p["code"] for p in checks["problems"][:3])
    if plan.get("unrecognised"):
        return "success", "complete_with_notes", "; ".join(plan["unrecognised"])
    if rendered.get("warnings"):
        return "success", "complete_with_notes", "; ".join(rendered["warnings"])
    if plan.get("warnings"):
        return "success", "complete_with_notes", "; ".join(plan["warnings"])
    return "success", "complete", "all required content is present and verified"


def _clean_text(text):
    return str(text or "").strip()


def _unreadable_body(exc):
    return (
        "输入材料无法按 JSON 解析，未能读取研究问题、设计、结果或提纲；"
        "因此本文不生成研究发现、不补写数据，也不把材料缺失写成研究结论。"
        "待核实：输入文件编码、JSON 语法与 materials 路径；修复输入后重新运行。"
    )



def run(input_dir, work_dir, out_dir, draft_path=None):
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    result_path = os.path.join(out_dir, "result.json")
    write_json(result_path, _skeleton())

    try:
        case = parse_case.load_case(input_dir)
    except Exception as exc:  # noqa: BLE001 - the message is part of the result
        body = _unreadable_body(exc)
        error_result = dict(
            _skeleton(),
            status="partial",
            status_code="input_unreadable",
            status_reason=str(exc)[:300],
            discussion=body,
            result=body,
            main_result={"discussion": body, "word_count": word_count(body)},
            uncertainty=[{
                "type": "input_unreadable",
                "question": "输入 JSON 无法解析，无法读取研究记录",
                "action": "修复输入编码或 JSON 语法后重跑",
                "source": "input.json",
            }],
            uncertainties=[{
                "type": "input_unreadable",
                "question": "输入 JSON 无法解析，无法读取研究记录",
                "action": "修复输入编码或 JSON 语法后重跑",
                "source": "input.json",
            }],
            change_log=[{
                "step": 1,
                "action": "read input",
                "detail": "input_unreadable: %s" % str(exc)[:200],
            }],
        )
        write_text(os.path.join(out_dir, "discussion.md"), body + "\n")
        write_json(result_path, error_result)
        return 0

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

    deterministic = render.render(plan)
    write_text(os.path.join(work_dir, "deterministic_draft.md"), deterministic["text"] + "\n")


    chosen = deterministic
    draft_rejected = False
    rejected_checks = None
    draft_present = bool(draft_path and os.path.exists(draft_path))
    if draft_present:
        draft = read_text(draft_path).strip()
        draft_checks = verify.verify(draft, plan)
        if draft_checks["ok"]:
            chosen = dict(deterministic)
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
            rejected_checks = draft_checks
            write_text(os.path.join(work_dir, "rejected_draft.md"), draft + "\n")
            write_json(os.path.join(work_dir, "rejected_checks.json"), draft_checks)

    checks = verify.verify(chosen["text"], plan)
    status, status_code, status_reason = _status(
        plan, chosen, checks, draft_rejected=draft_rejected, draft_present=draft_present)
    ledger = hedges.build_ledger(
        chosen["text"], plan,
        chosen.get("hedge_merges", []),
        sections=chosen.get("sections", []),
    )
    result = compose.build(plan, chosen, status, status_code, status_reason, checks, ledger)
    if draft_rejected:
        result["draft_gate"] = {
            "marker": "rejected_draft",
            "rejected": True,
            "status_code": status_code,
            "problems": rejected_checks.get("problems", []),
            "warnings": rejected_checks.get("warnings", []),
        }
        result.setdefault("change_log", []).append({
            "step": 5,
            "action": "reject supplied draft",
            "detail": "verification failed: %s" % "; ".join(
                problem.get("code", "unknown") for problem in rejected_checks.get("problems", [])[:3]
            ),
        })
    write_text(os.path.join(out_dir, "discussion.md"), chosen["text"].rstrip() + "\n")
    write_json(os.path.join(out_dir, "hedge_ledger.json"), ledger)
    write_text(os.path.join(out_dir, "hedge_ledger.md"), hedges.to_markdown(ledger))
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
