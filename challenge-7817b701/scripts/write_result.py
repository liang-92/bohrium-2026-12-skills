#!/usr/bin/env python3
"""Write the unified result.json for one case or one turn.

The five outer fields are fixed:
    case_id, result, evidence, status, uncertainties

`result` contains one record per turn: the boundary plan plus the actual body
when `--body` is supplied. `evidence` lists the materials named by the plan,
with a SHA-256 when the file is visible. `status` is ready, needs_clarification
or partial. `uncertainties` lists unresolved items instead of hiding them.

CLI
  python3 scripts/write_result.py --case-dir examples/C03 --out out/C03/result.json
  python3 scripts/write_result.py --case-dir examples/C01 --bodies-json examples/bodies.json --out examples/C01/result.json
  python3 scripts/write_result.py --case-dir examples/C01 --body-dir <目录> --out examples/C01/result.json
  python3 scripts/write_result.py --request "把这段译成英文" --attachment source.txt \
      --case-id C03 --turn-id C03-T3 --body work/answer.md --out out/result.json
  python3 scripts/write_result.py --case-dir empty-dir --out out/result.json

Standard library only, no network, no absolute paths in the file itself.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from boundary import _load_contexts, build_plan, validate_plan

FIELDS = ("case_id", "result", "evidence", "status", "uncertainties")


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _find_material(name: str, roots: list[str]) -> str | None:
    if not name:
        return None
    if os.path.isabs(name) and os.path.exists(name):
        return name
    for root in roots:
        candidate = os.path.join(root, name)
        if os.path.exists(candidate):
            return candidate
    if os.path.exists(name):
        return name
    return None


def _material_record(name: str, roots: list[str]) -> dict:
    path = _find_material(name, roots)
    if not path:
        return {"name": name, "found": False, "sha256": None, "bytes": None}
    return {
        "name": name,
        "found": True,
        "sha256": _sha256(path),
        "bytes": os.path.getsize(path),
    }


def _turn_record(plan: dict, body: str | None) -> dict:
    return {
        "turn_id": plan.get("turn_id"),
        "status": plan.get("status"),
        "actions": plan.get("actions", []),
        "objects": plan.get("objects", []),
        "version": plan.get("version"),
        "scope": plan.get("scope"),
        "deliverables": plan.get("deliverables", []),
        "layout": plan.get("layout"),
        "body": body,
        "uncertainties": plan.get("uncertainties", []),
    }


def _overall_status(plans: list[dict], errors: list[dict]) -> str:
    if not plans:
        return "needs_clarification"
    if errors:
        return "partial"
    statuses = [plan.get("status") for plan in plans]
    if all(item == "ready" for item in statuses):
        return "ready"
    if all(item == "needs_clarification" for item in statuses):
        return "needs_clarification"
    return "partial"


def _evidence_names(plans: list[dict], contexts: list[dict]) -> list[str]:
    names: list[str] = []
    for context in contexts:
        for key in ("attachments", "current_attachments"):
            for name in context.get(key, []) or []:
                if name and name not in names:
                    names.append(name)
    for plan in plans:
        for obj in plan.get("objects", []):
            name = obj.get("name")
            if name and name not in names:
                names.append(name)
        for item in plan.get("deliverables", []):
            name = item.get("source")
            if name and name not in names:
                names.append(name)
    return names


def _uncertainties(plans: list[dict], errors: list[dict], missing: list[str]) -> list[str]:
    notes: list[str] = []
    if not plans:
        notes.append("未提供 input.json 或 --request，无法判定本轮动作与对象")
    for plan in plans:
        clarification = plan.get("clarification")
        if clarification:
            notes.append(str(clarification))
        for item in plan.get("uncertainties", []) or []:
            if str(item) not in notes:
                notes.append(str(item))
    for item in errors:
        for message in item.get("errors", []):
            text = "%s/%s: %s" % (item.get("case_id"), item.get("turn_id"), message)
            if text not in notes:
                notes.append(text)
    for name in missing:
        text = "材料未找到：%s" % name
        if text not in notes:
            notes.append(text)
    return notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write unified result.json")
    parser.add_argument("--case-dir", default="")
    parser.add_argument("--input", default="")
    parser.add_argument("--request", default="")
    parser.add_argument("--attachment", action="append", default=[])
    parser.add_argument("--case-id", default="")
    parser.add_argument("--turn-id", default="T1")
    parser.add_argument("--body", default="")
    parser.add_argument("--body-dir", default="")
    parser.add_argument("--bodies-json", default="")
    parser.add_argument("--body-turn", default="")
    parser.add_argument("--material-dir", default="")
    parser.add_argument("--out", default="result.json")
    args = parser.parse_args(argv)

    case_dir = args.case_dir
    input_path = args.input
    if case_dir and not input_path:
        candidate = os.path.join(case_dir, "input.json")
        if os.path.exists(candidate):
            input_path = candidate
    if case_dir and not args.material_dir:
        candidate = os.path.join(case_dir, "materials")
        if os.path.isdir(candidate):
            args.material_dir = candidate

    if case_dir and not args.body_dir:
        candidate = os.path.join(case_dir, "bodies")
        if os.path.isdir(candidate):
            args.body_dir = candidate

    contexts: list[dict] = []
    if input_path:
        contexts = _load_contexts(input_path)
        if not args.material_dir:
            candidate = os.path.join(os.path.dirname(os.path.abspath(input_path)), "materials")
            if os.path.isdir(candidate):
                args.material_dir = candidate
        case_id = args.case_id or (contexts[0].get("case_id") if contexts else "")
    elif args.request:
        contexts = [{
            "case_id": args.case_id or "adhoc",
            "turn_id": args.turn_id,
            "request": args.request,
            "attachments": args.attachment,
            "current_attachments": args.attachment,
        }]
        case_id = contexts[0]["case_id"]
    else:
        case_id = args.case_id or (os.path.basename(os.path.abspath(case_dir)) if case_dir else "adhoc")

    plans = [build_plan(context) for context in contexts]
    errors = [
        {"case_id": plan.get("case_id"), "turn_id": plan.get("turn_id"),
         "errors": validate_plan(plan, context)}
        for plan, context in zip(plans, contexts)
    ]
    errors = [item for item in errors if item["errors"]]

    body = ""
    if args.body:
        with open(args.body, encoding="utf-8") as handle:
            body = handle.read()
    body_turn = args.body_turn
    if body and not body_turn and plans:
        body_turn = plans[-1].get("turn_id")

    body_map: dict[str, str] = {}
    if args.body_dir and os.path.isdir(args.body_dir):
        for plan in plans:
            turn_id = plan.get("turn_id") or ""
            for suffix in (".md", ".txt"):
                path = os.path.join(args.body_dir, turn_id + suffix)
                if os.path.exists(path):
                    with open(path, encoding="utf-8") as handle:
                        body_map[turn_id] = handle.read()
                    break

    if args.bodies_json:
        if not os.path.exists(args.bodies_json):
            parser.error("--bodies-json 不存在：%s" % args.bodies_json)
        with open(args.bodies_json, encoding="utf-8") as handle:
            bodies = json.load(handle)
        if not isinstance(bodies, dict):
            parser.error("--bodies-json 必须是 {turn_id: body} 对象")
        for turn_id, text in bodies.items():
            if turn_id in body_map:
                continue
            if not isinstance(text, str):
                parser.error("--bodies-json 的 %s 不是字符串" % turn_id)
            body_map[str(turn_id)] = text

    records = []
    for plan in plans:
        turn_id = plan.get("turn_id") or ""
        turn_body = body_map.get(turn_id)
        if turn_body is None and body_turn and turn_id == body_turn:
            turn_body = body
        records.append(_turn_record(plan, turn_body))

    roots = [args.material_dir] if args.material_dir else []
    if case_dir:
        roots.append(case_dir)
    roots.append(os.getcwd())
    names = _evidence_names(plans, contexts)
    evidence = [_material_record(name, roots) for name in names]
    missing = [item["name"] for item in evidence if not item["found"]]

    payload = {
        "case_id": case_id,
        "result": records,
        "evidence": evidence,
        "status": _overall_status(plans, errors),
        "uncertainties": _uncertainties(plans, errors, missing),
    }

    folder = os.path.dirname(os.path.abspath(args.out))
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    print("WROTE %s" % args.out)
    print("fields=%s" % ",".join(FIELDS))
    print("status=%s turns=%s evidence=%s bodies=%s" % (
        payload["status"], len(records), len(evidence),
        sum(1 for item in records if item.get("body"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
