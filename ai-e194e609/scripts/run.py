# -*- coding: utf-8 -*-
"""One-command entry: extract -> diagnose -> wait for rewrites -> assemble -> selfcheck."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)


def run_script(name, args):
    return subprocess.run([sys.executable, os.path.join(HERE, name)] + args,
                          capture_output=False).returncode


def seed_example(work, case_dir):
    os.makedirs(work, exist_ok=True)
    for name in ("manuscript.json", "targets.json", "rewrites.json"):
        src = os.path.join(case_dir, name)
        if os.path.isfile(src):
            shutil.copyfile(src, os.path.join(work, name))
    case = os.path.join(case_dir, "case.json")
    return case if os.path.isfile(case) else ""


def example_dir(name: str) -> str:
    base = os.path.join(SKILL, "examples")
    candidate = os.path.join(base, name)
    if os.path.isdir(candidate):
        return candidate
    return base


def write_cannot_determine(out: str, reason: str, case_id: str = "unknown") -> str:
    os.makedirs(out, exist_ok=True)
    result = {
        "case_id": case_id,
        "status": "cannot_determine",
        "status_reason": reason,
        "result": {"case_id": case_id, "paragraphs": [], "replacements": [], "checklist": []},
        "evidence": [],
        "uncertainties": [{"code": "extract_error", "item": "输入无法解析",
                           "why": reason, "next": "确认 .docx 正文与编号后重跑", "blocking": True}],
        "issues": [],
        "warnings": [],
        "checklist": [],
        "manuscript_text": "",
        "contract_coverage": {"declared": [], "mapped": {}, "missing": []},
    }
    path = os.path.join(out, "result.json")
    common.write_json(path, result)
    common.write_text(os.path.join(out, "replacements.md"), "# 无可替换目标\n")
    common.write_text(os.path.join(out, "fidelity-checklist.md"), "# 无可核对目标\n")
    return path


def run_one(input_dir: str, work: str, out: str, case_path: str, prepare_only: bool) -> int:
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    if not os.path.isfile(os.path.join(work, "targets.json")):
        rc = run_script("extract_docx.py", ["--input", input_dir, "--work", work])
        if rc != 0:
            reason = common.text(common.as_dict(
                common.read_json(os.path.join(work, "extract-error.json"), {})).get("reason")) \
                or "extract_docx.py 返回 %d" % rc
            case_doc = common.as_dict(common.read_json(case_path, {})) if case_path else {}
            if not case_doc:
                found = common.find_case_file(input_dir)
                case_doc = common.as_dict(common.read_json(found, {})) if found else {}
            case_dir = (os.path.dirname(case_path) or input_dir) if case_path else input_dir
            if case_dir:
                for name in ("input.json", "case.json"):
                    other = os.path.join(case_dir, name)
                    if os.path.isfile(other) and (not case_path or
                                                  os.path.abspath(other) != os.path.abspath(case_path)):
                        doc = common.as_dict(common.read_json(other, {}))
                        for key, value in common.as_dict(doc.get("case")).items():
                            case_doc.setdefault(key, value)
                        for key, value in doc.items():
                            if key != "case":
                                case_doc.setdefault(key, value)
            nested = common.as_dict(case_doc.get("case"))
            if nested:
                for key, value in case_doc.items():
                    if key != "case":
                        nested.setdefault(key, value)
                case_doc = nested
            case_id = common.normalize_case_id(
                case_doc.get("case_id") or case_doc.get("caseId") or case_doc.get("id") or
                case_doc.get("case") or case_doc.get("name") or "unknown")
            print("RUN cannot_determine: %s" % reason)
            write_cannot_determine(out, reason, case_id)
            return 2
    if os.path.isfile(os.path.join(work, "targets.json")) and not os.path.isfile(os.path.join(work, "diagnosis.json")):
        run_script("diagnose.py", ["--work", work])
    if prepare_only:
        print("PREPARE done: read %s/rewrite-plan.md and %s/diagnosis.md" % (work, work))
        return 0
    if not os.path.isfile(os.path.join(work, "rewrites.json")):
        print("NEED_REWRITES 请按 %s/rewrite-plan.md 写入 targets[] 后重跑" % work)
        return 0
    rc = run_script("assemble.py", ["--work", work, "--out", out,
                                    "--case", case_path, "--input", input_dir])
    if rc != 0:
        return rc
    result = os.path.join(out, "result.json")
    if os.path.isfile(os.path.join(work, "targets.json")):
        rc = run_script("selfcheck.py", ["--result", result,
                                         "--targets", os.path.join(work, "targets.json")])
        if rc != 0:
            return rc
    print("RUN complete: %s" % result)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--case", default="")
    ap.add_argument("--example", nargs="?", const="C01", default=None)
    ap.add_argument("--all-examples", action="store_true")
    ap.add_argument("--prepare-only", action="store_true")
    args = ap.parse_args(argv)

    if args.all_examples:
        rc = 0
        for name in ("C01", "C02", "C03"):
            print("=== EXAMPLE %s ===" % name)
            cdir = example_dir(name)
            w = os.path.join(args.work, name)
            o = os.path.join(args.out, name)
            cp = seed_example(w, cdir)
            rc = run_one(cdir, w, o, cp, False) or rc
        return rc

    if args.example:
        case_dir = example_dir(args.example)
        case_path = seed_example(args.work, case_dir)
        print("RUN example fixtures -> %s" % args.work)
        return run_one(case_dir, args.work, args.out, case_path, args.prepare_only)

    case_path = args.case
    if not case_path:
        candidate = common.find_case_file(args.input)
        case_path = candidate or ""
    return run_one(args.input, args.work, args.out, case_path, args.prepare_only)


if __name__ == "__main__":
    raise SystemExit(main())
