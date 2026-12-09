"""Generate the auditable evidence files shipped with the Skill.

Run from any directory:
    python scripts/make_evidence.py

It writes only inside the package's evidence/ directory and a temporary folder
outside the package. No network, no credentials.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EVIDENCE = os.path.join(ROOT, "evidence")
sys.path.insert(0, HERE)

import run_all  # noqa: E402


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, payload):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def copy_case(case_name, tmp, evidence):
    case_dir = os.path.join(ROOT, "examples", case_name)
    out_dir = os.path.join(tmp, "out-" + case_name)
    run_all.run(case_dir, os.path.join(tmp, "work-" + case_name), out_dir, None)
    for filename, target in (
        ("result.json", case_name + "-result.json"),
        ("discussion.md", case_name + "-discussion.md"),
        ("hedge_ledger.json", case_name + "-hedge-ledger.json"),
        ("hedge_ledger.md", case_name + "-hedge-ledger.md"),
    ):
        shutil.copyfile(os.path.join(out_dir, filename), os.path.join(evidence, target))
    result = read_json(os.path.join(out_dir, "result.json"))
    main = result.get("main_result") or {}
    return {
        "status": result.get("status"),
        "status_code": result.get("status_code"),
        "word_count": main.get("word_count"),
        "ledger_entries": len(result.get("hedge_ledger") or []),
        "problems": [item.get("code") for item in (main.get("checks") or {}).get("problems", [])],
    }


def material_matrix(tmp, evidence):
    base = read_json(os.path.join(ROOT, "examples", "case-01-basic", "input.json"))
    record = base["research_record"]
    outline = base["outline"]
    outline_md = "## 待核实\n- 长期心血管结局是否改善，尚待核实\n"
    shapes = {
        "dict": {"research_record.json": record, "outline.md": outline_md},
        "list-dict": [
            {"name": "research_record.json", "content": record},
            {"name": "outline.md", "content": outline_md},
        ],
        "dict-json-string": {
            "research_record.json": json.dumps(record, ensure_ascii=False),
            "outline.md": outline_md,
        },
        "list-json-string": [json.dumps(record, ensure_ascii=False), json.dumps(outline, ensure_ascii=False)],
        "nested-files": {
            "case": {"materials": {"files": {
                "research_record.json": record,
                "outline.md": outline_md,
            }}},
        },
    }
    results = {}
    runs = {}
    for label, materials in shapes.items():
        case_dir = os.path.join(tmp, "matrix-" + label)
        os.makedirs(case_dir, exist_ok=True)
        payload = {
            "case_id": "MAT-" + label,
            "task": "根据研究记录起草350—500字中文讨论，只输出完整正文。",
            "materials": materials,
        }
        with open(os.path.join(case_dir, "input.json"), "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
        out_dir = os.path.join(case_dir, "out")
        exit_code = run_all.run(case_dir, os.path.join(case_dir, "work"), out_dir, None)
        result = read_json(os.path.join(out_dir, "result.json"))
        main = result.get("main_result") or {}
        results[label] = {
            "status": result.get("status"),
            "status_code": result.get("status_code"),
            "status_reason": result.get("status_reason"),
            "word_count": main.get("word_count"),
            "coverage": main.get("coverage"),
            "problems": [item.get("code") for item in (main.get("checks") or {}).get("problems", [])],
        }
        runs[label] = {
            "shape": label,
            "input": payload,
            "exit_code": exit_code,
            "status": result.get("status"),
            "status_code": result.get("status_code"),
            "status_reason": result.get("status_reason"),
            "word_count": main.get("word_count"),
            "findings": (main.get("coverage") or {}).get("findings"),
            "open_questions": (main.get("coverage") or {}).get("open_questions"),
            "problems": [item.get("code") for item in (main.get("checks") or {}).get("problems", [])],
            "discussion": main.get("discussion"),
        }

    path_dir = os.path.join(tmp, "matrix-relative-path")
    materials_dir = os.path.join(path_dir, "materials")
    os.makedirs(materials_dir, exist_ok=True)
    write_json(os.path.join(materials_dir, "evidence.json"), record)
    with open(os.path.join(materials_dir, "outline.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(outline_md)
    with open(os.path.join(path_dir, "input.json"), "w", encoding="utf-8") as handle:
        json.dump({
            "case_id": "MAT-relative-path",
            "task": "根据研究记录起草350—500字中文讨论，只输出完整正文。",
            "materials": ["materials/evidence.json", "materials/outline.md"],
        }, handle, ensure_ascii=False)
    out_dir = os.path.join(path_dir, "out")
    exit_code = run_all.run(path_dir, os.path.join(path_dir, "work"), out_dir, None)
    result = read_json(os.path.join(out_dir, "result.json"))
    main = result.get("main_result") or {}
    relative_input = {
        "case_id": "MAT-relative-path",
        "task": "根据研究记录起草350—500字中文讨论，只输出完整正文。",
        "materials": ["materials/evidence.json", "materials/outline.md"],
        "files": {
            "materials/evidence.json": record,
            "materials/outline.md": outline_md,
        },
    }
    results["relative-path"] = {
        "status": result.get("status"),
        "status_code": result.get("status_code"),
        "status_reason": result.get("status_reason"),
        "word_count": main.get("word_count"),
        "coverage": main.get("coverage"),
        "problems": [item.get("code") for item in (main.get("checks") or {}).get("problems", [])],
    }
    runs["relative-path"] = {
        "shape": "relative-path",
        "input": relative_input,
        "exit_code": exit_code,
        "status": result.get("status"),
        "status_code": result.get("status_code"),
        "status_reason": result.get("status_reason"),
        "word_count": main.get("word_count"),
        "findings": (main.get("coverage") or {}).get("findings"),
        "open_questions": (main.get("coverage") or {}).get("open_questions"),
        "problems": [item.get("code") for item in (main.get("checks") or {}).get("problems", [])],
        "discussion": main.get("discussion"),
    }
    write_json(os.path.join(evidence, "material_matrix.json"), results)
    write_json(os.path.join(evidence, "material_runs.json"), runs)
    return results


def selftest(evidence):
    proc = subprocess.run([sys.executable, os.path.join(HERE, "selftest.py")],
                          cwd=ROOT, text=True, capture_output=True, timeout=240)
    text = (proc.stdout or "") + (proc.stderr or "")
    with open(os.path.join(evidence, "selftest.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return {"code": proc.returncode, "text": text.strip().splitlines()[-1] if text.strip() else ""}


def main():
    os.makedirs(EVIDENCE, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="b54a-evidence-")
    try:
        cases = {}
        for case_name in ("case-01-basic", "case-02-advanced", "case-03-challenge"):
            cases[case_name] = copy_case(case_name, tmp, EVIDENCE)
        matrix = material_matrix(tmp, EVIDENCE)
        test = selftest(EVIDENCE)
        summary = {"cases": cases, "material_matrix": matrix, "selftest": test}
        write_json(os.path.join(EVIDENCE, "summary.json"), summary)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if test["code"] == 0 else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
