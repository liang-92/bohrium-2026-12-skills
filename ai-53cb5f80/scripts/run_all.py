"""One-command entry point: locate -> prepare -> judge -> assemble -> check.

The rule draft is only a local draft.  A real run must pass --fill; without it
this script writes a conservative keep draft with status=partial and exits 0.
An agent should read packet.json, fill.json and the rubric, replace uncertain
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
    # The platform mounts the case at /input and may run the Skill from
    # /app/submission or the Skill root, so relative "input" alone is brittle.
    candidates = (
        Path("/input"),
        Path("/app/input"),
        Path("input") / "input.json",
        Path("input"),
        Path("cases"),
        Path("."),
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
        if candidate.is_dir():
            try:
                prepare.locate_input(str(candidate))
                return str(candidate)
            except FileNotFoundError:
                continue
    return "."


def _default_out() -> str:
    # Official harness contract: /app/output/result.json.
    if Path("/app").exists():
        return "/app/output"
    return "output"


def _default_work() -> str:
    if Path("/app").exists():
        return "/app/work"
    return ""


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

    missing_fill = not bool(fill_path)
    fill_metadata = None
    if fill_path:
        fill = common.load_json(fill_path, default={})
        if isinstance(fill, list):
            fill = {"decisions": fill}
        fill.setdefault("case_id", packet.get("case_id", ""))
        mode = "agent"
        meta = fill.get("fill_metadata") if isinstance(fill.get("fill_metadata"), dict) else fill
        fill_metadata = {
            "model_version": str(meta.get("model_version") or meta.get("model") or ""),
            "temperature": meta.get("temperature"),
            "seed": meta.get("seed"),
            "fill_path": str(Path(fill_path).expanduser()),
        }
        meta_missing = not (fill_metadata["model_version"] and fill_metadata["temperature"] is not None and fill_metadata["seed"] is not None)
        common.write_json(work / "fill.json", fill)
        result = assemble.assemble(packet, fill, example=example, mode=mode)
        if meta_missing:
            result["status"] = "partial"
            result.setdefault("uncertainties", []).append(
                "fill_metadata_missing：--fill 缺少 model_version/temperature/seed，无法证明是真模型判断"
            )
            result["status_code"] = "fill_metadata_missing"
    else:
        # No agent fill: emit a conservative keep draft with anchors, never
        # success.  This keeps coverage visible without pretending the rule
        # engine is an agent judgment.
        fill = judge.build_fill(packet, example=example)
        candidate_map = {
            str(c.get("candidate_id", "")): c
            for c in packet.get("candidates", [])
            if isinstance(c, dict)
        }
        for item in fill.get("decisions", []):
            source = candidate_map.get(str(item.get("candidate_id", "")), {})
            functions = judge._protected_functions(source) if source else []
            if functions:
                protected, _ = functions[0]
            else:
                protected = "一般陈述"
            function_anchor = str(source.get("text") or "")
            item["decision"] = "keep"
            item["decision_zh"] = "应保留"
            item["protected_function"] = protected
            item["function_anchor"] = function_anchor
            item["action"] = "保留原句及其定义、条件、顺序、数值和引用；未提供 --fill，不做删除。"
            item["loss_if_deleted"] = "无法证明删除无损失；未提供 agent fill，保守保留。"
        fill.setdefault("uncertainties", []).append(
            "agent_fill_missing：未提供 --fill，输出保守 keep 草案，不声称模型判断"
        )
        common.write_json(work / "fill.json", fill)
        result = assemble.assemble(packet, fill, example=example, mode="conservative_keep")
        result["status"] = "partial"
        result["status_code"] = "agent_fill_missing"
        result.setdefault("uncertainties", []).append(
            "agent_fill_missing：未提供 --fill，输出保守 keep 草案，不声称模型判断"
        )
        mode = "conservative_keep"
    common.write_json(out_dir / "result.json", result)
    problems = selfcheck.check_result(result, packet, formal=not (example or packet.get("EXAMPLE")))
    if problems:
        if result.get("status") == "success":
            result["status"] = "partial"
        if not result.get("status_code"):
            result["status_code"] = "selfcheck_failed"
        result.setdefault("uncertainties", []).extend(problems)
        common.write_json(out_dir / "result.json", result)
    elapsed = round(time.time() - started, 3)
    decision_counts = {"revise": 0, "keep": 0}
    for item in result.get("result", []):
        decision = str(item.get("decision", ""))
        if decision in decision_counts:
            decision_counts[decision] += 1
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
        "status_code": result.get("status_code", ""),
        "candidate_count": len(result.get("result", [])),
        "decisions": {str(i.get("candidate_id", "")): i.get("decision", "") for i in result.get("result", [])},
        "decision_counts": decision_counts,
        "selfcheck_problems": problems,
        "fill_metadata": fill_metadata,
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


def _fallback_case_id(input_value: str) -> str:
    """Derive a case id from the input even when the full parse failed."""
    path = Path(input_value).expanduser()
    candidates = [path] if path.is_file() else [path / "input.json", path / "case.json"]
    for item in candidates:
        try:
            data = common.load_json(item, default={})
        except Exception:
            continue
        if isinstance(data, dict):
            case_id = str(data.get("case_id") or data.get("id") or "").strip()
            if case_id:
                return case_id
    name = path.name if path.name and path.name != "input" else path.parent.name
    return name or "unknown"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the context-judgment Skill end to end.")
    parser.add_argument("--input", default="", help="case directory, input JSON, or DOCX")
    parser.add_argument("--out", default="", help="output directory (default: /app/output on the platform, else output/)")
    parser.add_argument("--work", default="", help="work directory for packet/fill/run-log (default: /app/work on the platform, else sibling work/)")
    parser.add_argument("--example", action="store_true", help="mark output as EXAMPLE")
    parser.add_argument("--fill", default="", help="agent fill.json; without it the result is partial, never success")
    parser.add_argument("--prepare-only", action="store_true", help="only create packet.json")
    args = parser.parse_args(argv)
    input_value = args.input or _default_input()
    out_dir = Path(args.out or _default_out()).expanduser().resolve()
    try:
        outcome = run(
            input_value,
            out_dir,
            example=args.example,
            fill_path=args.fill,
            prepare_only=args.prepare_only,
            work_dir=args.work or _default_work() or None,
        )
    except Exception as exc:
        fallback = {
            "case_id": _fallback_case_id(input_value),
            "result": [],
            "evidence": [],
            "status": "cannot_determine",
            "uncertainties": [f"输入无法读取或解析失败：{type(exc).__name__}：{exc}"],
        }
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            common.write_json(out_dir / "result.json", fallback)
        except Exception:
            print(f"run_all: failed to write result.json: {type(exc).__name__}: {exc}")
            return 2
        print(f"run_all: degraded: {type(exc).__name__}: {exc}")
        # A readable result.json is the contract; partial/cannot_determine
        # exits 0 because the status is carried in the JSON.
        return 0
    if outcome.get("status") != "success":
        print(f"run_all: status={outcome.get('status')}; status is carried in result.json")
    if outcome.get("problems"):
        print(f"run_all: selfcheck reported {len(outcome['problems'])} problem(s); result.json is still written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
