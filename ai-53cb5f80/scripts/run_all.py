"""One-command entry point: locate -> prepare -> judge -> assemble -> check.

The heuristic fill is only a safe first draft.  For a high-stakes run, an
agent should read packet.json, fill.json and the rubric, replace uncertain
entries, then run assemble.py and selfcheck.py again.  No network calls are
made by this script.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

import assemble
import common
import judge
import prepare
import selfcheck


def _default_input() -> str:
    for candidate in (Path("input") / "input.json", Path("input"), Path("cases"), Path(".")):
        if candidate.is_file():
            return str(candidate)
        if candidate.is_dir():
            try:
                prepare.locate_input(str(candidate))
                return str(candidate)
            except FileNotFoundError:
                continue
    return "."


def run(
    input_value: str,
    out_dir: Path,
    *,
    example: bool = False,
    fill_path: str = "",
    prepare_only: bool = False,
    work_dir: str | Path | None = None,
) -> dict[str, Any]:
    started = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    work = Path(work_dir).expanduser().resolve() if work_dir else (out_dir.parent / "work").resolve()
    work.mkdir(parents=True, exist_ok=True)
    packet = prepare.build_packet(input_value, example=example)
    common.write_json(work / "packet.json", packet)
    if prepare_only:
        print(f"run_all: prepared {packet['case_id']} candidates={packet['counts']['candidates']}")
        return {"status": packet.get("status"), "packet": packet, "result": None}

    if fill_path:
        fill = common.load_json(fill_path, default={})
        if isinstance(fill, list):
            fill = {"decisions": fill}
        fill.setdefault("case_id", packet.get("case_id", ""))
        mode = "agent"
    else:
        fill = judge.build_fill(packet, example=example)
        mode = "heuristic"
    common.write_json(work / "fill.json", fill)

    result = assemble.assemble(packet, fill, example=example, mode=mode)
    common.write_json(out_dir / "result.json", result)
    problems = selfcheck.check_result(result, packet, formal=not (example or packet.get("EXAMPLE")))
    elapsed = round(time.time() - started, 3)
    run_log = {
        "skill": "ai53-context-judge",
        "case_id": packet.get("case_id", ""),
        "mode": mode,
        "input": packet.get("source", {}).get("input", ""),
        "docx": packet.get("source", {}).get("docx", ""),
        "docx_sha256": packet.get("source", {}).get("docx_sha256", ""),
        "steps": [
            {"name": "prepare", "status": packet.get("status"), "candidates": packet.get("counts", {}).get("candidates", 0)},
            {"name": "judge", "mode": mode, "candidates": len(fill.get("decisions", []))},
            {"name": "assemble", "status": result.get("status"), "candidates": len(result.get("result", []))},
            {"name": "selfcheck", "problems": len(problems)},
        ],
        "status": result.get("status"),
        "candidate_count": len(result.get("result", [])),
        "decision_counts": result.get("summary", {}).get("decisions", {}),
        "selfcheck_problems": problems,
        "seconds": elapsed,
        "network": False,
        "EXAMPLE": bool(example or packet.get("EXAMPLE")),
    }
    common.write_json(work / "run-log.json", run_log)
    print(
        f"run_all: case={result['case_id']} status={result['status']} "
        f"candidates={len(result['result'])} selfcheck={'OK' if not problems else str(len(problems)) + ' problem(s)'} "
        f"out={out_dir.name}"
    )
    if problems:
        for problem in problems[:10]:
            print("  " + problem)
    return {"status": result["status"], "packet": packet, "result": result, "problems": problems}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the context-judgment Skill end to end.")
    parser.add_argument("--input", default="", help="case directory, input JSON, or DOCX")
    parser.add_argument("--out", default="output", help="output directory (result.json is written here)")
    parser.add_argument("--work", default="", help="work directory for packet/fill/run-log (default: sibling work/)")
    parser.add_argument("--example", action="store_true", help="mark output as EXAMPLE")
    parser.add_argument("--fill", default="", help="optional agent fill.json (otherwise a conservative draft is used)")
    parser.add_argument("--prepare-only", action="store_true", help="only create packet.json")
    args = parser.parse_args(argv)
    input_value = args.input or _default_input()
    out_dir = Path(args.out).expanduser().resolve()
    try:
        outcome = run(
            input_value,
            out_dir,
            example=args.example,
            fill_path=args.fill,
            prepare_only=args.prepare_only,
            work_dir=args.work or None,
        )
    except Exception as exc:
        fallback = {
            "schema_version": "1.0",
            "skill": "ai53-context-judge",
            "case_id": "unknown",
            "result": [],
            "evidence": [],
            "status": "cannot_determine",
            "status_reason": f"{type(exc).__name__}: {exc}",
            "uncertainties": [f"输入无法读取或解析失败：{type(exc).__name__}"],
            "summary": {
                "candidates_total": 0,
                "candidates_reported": 0,
                "coverage": 0.0,
                "decisions": {},
            },
        }
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            common.write_json(out_dir / "result.json", fallback)
        except Exception:
            pass
        print(f"run_all: failed: {type(exc).__name__}: {exc}")
        return 2
    if outcome.get("packet", {}).get("status") == "cannot_determine":
        return 2
    if outcome.get("problems"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
