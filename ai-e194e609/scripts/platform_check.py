# -*- coding: utf-8 -*-
"""Simulate the platform's clean-directory entry and report every check.

Usage:
    python3 scripts/platform_check.py --out /tmp/platform-check

The check never edits the submission.  It copies the package into a temporary
``app/submission`` directory, runs the same entry point from a different
working directory, and verifies that the structured outputs are readable.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
CHECKS = []


def add(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail})
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, (" " + detail) if detail else ""))


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def frontmatter(text: str) -> dict:
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---\n", 4)
    if end < 0:
        return {}
    body = text[4:end]
    out = {}
    for line in body.splitlines():
        if ":" in line and not line.startswith((" ", "\t", "#")):
            key, value = line.split(":", 1)
            out[key.strip()] = value.strip()
    return out


def run(cmd, cwd, log_path):
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env)
    with open(log_path, "a", encoding="utf-8", errors="replace") as fh:
        fh.write("\n$ %s\n" % " ".join(str(x) for x in cmd))
        fh.write(proc.stdout or "")
        fh.write(proc.stderr or "")
    return proc


def text_files(root: Path):
    for path in sorted(root.rglob("*")):
        if path.is_dir() or path.is_symlink():
            continue
        rel = path.relative_to(root)
        if "__pycache__" in rel.parts or path.suffix.lower() == ".pyc":
            continue
        yield path


def result_status(path: Path) -> str:
    if not path.is_file():
        return "missing"
    try:
        return str(json.loads(read_text(path)).get("status", ""))
    except ValueError:
        return "invalid-json"


def five_fields(path: Path):
    if not path.is_file():
        return False, "missing"
    try:
        payload = json.loads(read_text(path))
    except ValueError:
        return False, "invalid-json"
    fields = ("case_id", "result", "evidence", "status", "uncertainties")
    missing = [key for key in fields if key not in payload]
    return not missing, "missing=" + (",".join(missing) if missing else "none")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--rewrites", default="",
                    help="包外夹具目录（<dir>/<case>/rewrites.json），用于三案成功路径")
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args(argv)
    root = Path(tempfile.mkdtemp(prefix="fidelity-platform-check-"))
    report_dir = Path(args.out).resolve() if args.out else root / "report"
    report_dir.mkdir(parents=True, exist_ok=True)
    log_path = report_dir / "platform-check.log"
    fixtures = Path(args.rewrites).resolve() if args.rewrites else None
    have_explicit = bool(fixtures) and fixtures.is_dir() and all(
        (fixtures / case / "rewrites.json").is_file() for case in ("C01", "C02", "C03"))

    files = list(text_files(SKILL))
    add("file_count", len(files) <= 50, "%d files" % len(files))
    total = sum(p.stat().st_size for p in files)
    add("total_bytes", total <= 2 * 1024 * 1024, "%d bytes" % total)

    bad_text = []
    bad_size = []
    for path in files:
        rel = path.relative_to(SKILL)
        if path.stat().st_size > 500 * 1024:
            bad_size.append(str(rel))
        if path.suffix.lower() in (".md", ".py", ".json", ".txt", ".yaml", ".yml", ".csv"):
            try:
                read_text(path)
            except UnicodeDecodeError as exc:
                bad_text.append("%s: %s" % (rel, exc))
    add("per_file_limit", not bad_size, ", ".join(bad_size))
    add("utf8_text", not bad_text, ", ".join(bad_text))

    skill_md = SKILL / "SKILL.md"
    text = read_text(skill_md) if skill_md.is_file() else ""
    meta = frontmatter(text)
    add("skill_entry", skill_md.is_file() and bool(meta.get("name")) and bool(meta.get("description")),
        "name=%s" % meta.get("name", ""))

    local_paths = []
    pattern = re.compile(r"(?:C:[\\/]Users[\\/]|/Users/|/home/)", re.I)
    for path in files:
        if path.name == "platform_check.py":
            continue
        if path.suffix.lower() in (".md", ".py", ".json", ".txt", ".yaml", ".yml", ".csv"):
            for i, line in enumerate(read_text(path).splitlines(), 1):
                if pattern.search(line):
                    local_paths.append("%s:%d" % (path.relative_to(SKILL), i))
    add("no_local_absolute_paths", not local_paths, ", ".join(local_paths[:5]))

    example_rewrites = SKILL / "examples" / "C01" / "rewrites.json"
    example_marked = False
    if example_rewrites.is_file():
        try:
            payload = json.loads(read_text(example_rewrites))
            example_marked = bool(payload.get("example")) and "EXAMPLE" in read_text(example_rewrites)
        except ValueError:
            example_marked = False
    premade = [str(p.relative_to(SKILL)) for p in (SKILL / "examples").rglob("*")
               if p.is_file() and p.name in ("targets.json", "rewrites.json")
               and not (p == example_rewrites and example_marked)]
    add("no_premade_answers", not premade, ", ".join(premade))

    # Build a smoke fixture from the package's synthetic examples.  Without
    # rewrites the entry must emit status=partial, not a near-copy and not an
    # empty output directory.  Real success is checked only with external
    # rewrites supplied via --rewrites.
    check_work = root / "check-work"
    check_out = root / "check-out"
    check_proc = run([sys.executable, "-B", str(HERE / "run.py"), "--all-examples",
                      "--work", str(check_work), "--out", str(check_out)], root, log_path)
    check_statuses = [result_status(check_out / case / "result.json")
                      for case in ("C01", "C02", "C03")]
    ok_fields = all(five_fields(check_out / case / "result.json")[0]
                    for case in ("C01", "C02", "C03"))
    add("examples_missing_rewrites_partial",
        check_proc.returncode == 0 and check_statuses == ["partial"] * 3 and ok_fields,
        "rc=%d status=%s fields=%s" % (check_proc.returncode, ",".join(check_statuses),
                                       ",".join(str(five_fields(check_out / case / "result.json")[1])
                                                for case in ("C01", "C02", "C03"))))

    if have_explicit:
        fixtures = fixtures
    else:
        fixtures = None
    have_fixtures = bool(fixtures) and fixtures.is_dir() and all(
        (fixtures / case / "rewrites.json").is_file() for case in ("C01", "C02", "C03"))

    for name in ("selfcheck.py", "verify.py"):
        cmd = [sys.executable, "-B", str(HERE / name), "--selftest"]
        if have_fixtures:
            cmd += ["--fixtures", str(fixtures)]
        proc = run(cmd, root, log_path)
        skipped = "SELFTEST skipped" in (proc.stdout or "")
        add(name + "_selftest", proc.returncode == 0 and not skipped,
            "rc=%d%s" % (proc.returncode, " skipped" if skipped else ""))

    proc = run([sys.executable, "-B", str(HERE / "make_fixture_docx.py"), "--selftest"],
               root, log_path)
    add("fixture_selftest", proc.returncode == 0, "rc=%d" % proc.returncode)

    staged = root / "app" / "submission"
    shutil.copytree(SKILL, staged, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    staged_out = root / "app" / "output"
    staged_work = root / "app" / "work"
    proc = run([sys.executable, "-B", str(staged / "scripts" / "run.py"), "--all-examples",
                "--work", str(staged_work), "--out", str(staged_out)],
               root, log_path)
    add("staged_entry_rc", proc.returncode == 0, "rc=%d" % proc.returncode)
    staged_statuses = [result_status(staged_out / case / "result.json")
                       for case in ("C01", "C02", "C03")]
    staged_fields = [five_fields(staged_out / case / "result.json")[0]
                     for case in ("C01", "C02", "C03")]
    add("staged_contract", staged_statuses == ["partial"] * 3 and all(staged_fields),
        "status=%s fields=%s" % (",".join(staged_statuses), staged_fields))

    fixture_out = root / "fixtures-out"
    fixture_work = root / "fixtures-work"
    if have_fixtures:
        proc = run([sys.executable, "-B", str(HERE / "run.py"), "--all-examples",
                    "--rewrites", str(fixtures), "--work", str(fixture_work),
                    "--out", str(fixture_out)], root, log_path)
        fstatus = [result_status(fixture_out / case / "result.json")
                   for case in ("C01", "C02", "C03")]
        ffields = [five_fields(fixture_out / case / "result.json")[0]
                   for case in ("C01", "C02", "C03")]
        add("fixture_success", proc.returncode == 0 and fstatus == ["success"] * 3 and all(ffields),
            "rc=%d status=%s fields=%s" % (proc.returncode, ",".join(fstatus), ffields))
    elif example_marked:
        proc = run([sys.executable, "-B", str(HERE / "run.py"), "--example", "C01",
                    "--rewrites", str(example_rewrites), "--work", str(fixture_work),
                    "--out", str(fixture_out)], root, log_path)
        fstatus = result_status(fixture_out / "result.json")
        add("fixture_success", proc.returncode == 0 and fstatus == "success"
            and five_fields(fixture_out / "result.json")[0],
            "rc=%d status=%s fields=%s source=EXAMPLE/C01" %
            (proc.returncode, fstatus, five_fields(fixture_out / "result.json")[1]))
    else:
        add("fixture_success", False,
            "no EXAMPLE/C01 rewrites and no external rewrites supplied")

    missing_out = root / "missing-out"
    proc = run([sys.executable, "-B", str(staged / "scripts" / "run.py"),
                "--input", str(root / "missing-input"), "--work", str(root / "missing-work"),
                "--out", str(missing_out)], root, log_path)
    missing_result = missing_out / "result.json"
    missing_status = ""
    if missing_result.is_file():
        try:
            missing_status = str(json.loads(read_text(missing_result)).get("status", ""))
        except ValueError:
            missing_status = "invalid-json"
    add("missing_input_structured", proc.returncode == 0 and missing_status == "cannot_determine",
        "rc=%d status=%s" % (proc.returncode, missing_status))

    report = {"checks": CHECKS, "pass": sum(1 for x in CHECKS if x["ok"]),
              "fail": sum(1 for x in CHECKS if not x["ok"]),
              "log": str(log_path), "staged": str(staged), "root": str(root)}
    with open(report_dir / "platform-check.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("PLATFORM_CHECK pass=%d fail=%d" % (report["pass"], report["fail"]))
    print("REPORT %s" % (report_dir / "platform-check.json"))
    keep_root = report_dir.resolve() == root.resolve() or root.resolve() in report_dir.resolve().parents
    if not args.keep and not keep_root:
        shutil.rmtree(root, ignore_errors=True)
    return 0 if report["fail"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
