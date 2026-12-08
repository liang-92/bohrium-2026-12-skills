"""Replay the documented platform entry in a clean, isolated directory.

The real evaluator installs the Skill under /skills/weekly-skill, mounts the
case at /input/case.json, and runs:

    python3 scripts/run_all.py --input /input --work /app/work --out /app/output

This script recreates that layout under a temporary root (or --root), copies the
package, runs the entry exactly once, then checks result.json, selfcheck and
judge_packet.json. It does not call the platform and does not submit anything.

Usage:
    python3 scripts/replay_platform.py
    python3 scripts/replay_platform.py --fixture case-02-messy --root /tmp/replay15
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXAMPLES = os.path.join(ROOT, "examples")
FIXTURES = ("case-01-clean", "case-02-messy", "case-03-empty", "case-04-keyed", "case-06-tie-ladder")
COPY_ITEMS = ("SKILL.md", "README.md", "NOTES.md", "SUBMISSION.md", "scripts", "references", "examples")


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_skill(destination):
    os.makedirs(destination, exist_ok=True)
    for name in COPY_ITEMS:
        source = os.path.join(ROOT, name)
        if not os.path.exists(source):
            continue
        target = os.path.join(destination, name)
        if os.path.isdir(source):
            shutil.copytree(source, target, dirs_exist_ok=True)
        else:
            shutil.copy2(source, target)


def _strict_load(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))


def _scrub(text, root):
    """Keep replay evidence portable: never write the host's absolute root."""
    if not text:
        return text
    variants = (
        root,
        root.replace("\\", "/"),
        root.replace("\\", "\\\\"),
        root.replace("\\", "/").replace("/", "\\/"),
    )
    for variant in variants:
        text = text.replace(variant, "<replay-root>")
    return text


def replay_one(fixture, root):
    fixture_dir = os.path.join(EXAMPLES, fixture)
    case_path = os.path.join(fixture_dir, "case.json")
    if not os.path.exists(case_path):
        raise FileNotFoundError(case_path)

    layout = {
        "input": os.path.join(root, "input"),
        "work": os.path.join(root, "app", "work"),
        "output": os.path.join(root, "app", "output"),
        "skill": os.path.join(root, "skills", "weekly-skill"),
    }
    if os.path.exists(root):
        shutil.rmtree(root)
    for path in layout.values():
        os.makedirs(path, exist_ok=True)
    shutil.copy2(case_path, os.path.join(layout["input"], "case.json"))
    with open(os.path.join(layout["input"], "task.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("# Replay input\n\nRun the installed Skill on case.json.\n")
    _copy_skill(layout["skill"])

    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    started = time.time()
    run = subprocess.run(
        [sys.executable, "scripts/run_all.py",
         "--input", layout["input"], "--work", layout["work"], "--out", layout["output"]],
        cwd=layout["skill"], env=env, capture_output=True, text=True, encoding="utf-8", timeout=300,
    )
    run_seconds = round(time.time() - started, 3)
    result_path = os.path.join(layout["output"], "result.json")
    packet_path = os.path.join(layout["output"], "judge_packet.json")

    result = _strict_load(result_path) if os.path.exists(result_path) else None
    packet = _strict_load(packet_path) if os.path.exists(packet_path) else None

    check = subprocess.run(
        [sys.executable, "scripts/selfcheck.py", "--result", result_path, "--case",
         os.path.join(layout["input"], "case.json")],
        cwd=layout["skill"], env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    try:
        check_json = json.loads(check.stdout)
    except json.JSONDecodeError:
        check_json = {"ok": False, "problems": ["selfcheck stdout is not JSON"], "raw": check.stdout[:400]}

    return {
        "fixture": fixture,
        "entry": "python3 scripts/run_all.py --input /input --work /app/work --out /app/output",
        "exit_code": run.returncode,
        "run_seconds": run_seconds,
        "stdout_tail": [_scrub(line, root) for line in run.stdout.strip().splitlines()[-2:]],
        "stderr_tail": [_scrub(line, root) for line in run.stderr.strip().splitlines()[-3:]],
        "result_exists": result is not None,
        "result_bytes": os.path.getsize(result_path) if os.path.exists(result_path) else 0,
        "result_sha256": _sha256(result_path) if os.path.exists(result_path) else None,
        "packet_exists": packet is not None,
        "packet_bytes": os.path.getsize(packet_path) if os.path.exists(packet_path) else 0,
        "packet_sha256": _sha256(packet_path) if os.path.exists(packet_path) else None,
        "status": (result or {}).get("status"),
        "status_code": (result or {}).get("status_code"),
        "candidates": len((result or {}).get("candidates") or []),
        "selfcheck_exit": check.returncode,
        "selfcheck": check_json,
        "ok": bool(
            run.returncode == 0 and result is not None and packet is not None
            and check.returncode == 0 and check_json.get("ok")
        ),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Replay the platform entry in a clean layout")
    parser.add_argument("--fixtures", nargs="*", default=list(FIXTURES))
    parser.add_argument("--base-root", default=None, help="parent directory for isolated replay roots")
    parser.add_argument("--report", default=os.path.join(ROOT, "replay-20261205", "replay-report.json"))
    args = parser.parse_args(argv)

    base_root = args.base_root or tempfile.mkdtemp(prefix="lit-platform-replay-")
    report = {"schema": "literature-screening/platform-replay", "fixtures": [], "isolated_root": True}
    try:
        for fixture in args.fixtures:
            root = os.path.join(base_root, fixture)
            report["fixtures"].append(replay_one(fixture, root))
    finally:
        if not args.base_root:
            shutil.rmtree(base_root, ignore_errors=True)
    report["ok"] = all(item["ok"] for item in report["fixtures"])
    report["summary"] = {
        "fixtures": len(report["fixtures"]),
        "passed": sum(1 for item in report["fixtures"] if item["ok"]),
        "max_seconds": max((item["run_seconds"] for item in report["fixtures"]), default=None),
        "max_packet_bytes": max((item["packet_bytes"] for item in report["fixtures"]), default=None),
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
    with open(args.report, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(json.dumps({"event": "platform_replay", **report["summary"], "ok": report["ok"]},
                     ensure_ascii=False, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
