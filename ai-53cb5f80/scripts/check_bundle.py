#!/usr/bin/env python3
"""Check that a playground ARM bundle belongs to this Skill's challenge.

This guards against the failure mode where a local bundle path is overwritten by
another challenge after submission.  It only reads the zip; it never uploads or
modifies anything.
"""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from pathlib import Path
from typing import Any


EXPECTED_CHALLENGE = "ai-53cb5f80"
EXPECTED_SKILL_NAME = "context-ai-feature-judge"


def _read_json(zf: zipfile.ZipFile, name: str) -> dict[str, Any]:
    try:
        with zf.open(name) as handle:
            data = json.loads(handle.read().decode("utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError):
        return {}


def _read_text(zf: zipfile.ZipFile, name: str) -> str:
    try:
        with zf.open(name) as handle:
            return handle.read().decode("utf-8-sig")
    except (KeyError, UnicodeDecodeError):
        return ""


def _norm(value: str) -> str:
    return re.sub(r"^challenge-", "", value.strip())


def check_bundle(bundle: Path, challenge: str = EXPECTED_CHALLENGE) -> list[str]:
    problems: list[str] = []
    if not bundle.is_file():
        return [f"bundle_not_found: {bundle}"]
    expected = _norm(challenge)
    try:
        with zipfile.ZipFile(bundle) as zf:
            names = set(zf.namelist())
            submission = _read_json(zf, "submission.json")
            manifest = _read_json(zf, "arm_manifest.json")
            skill = _read_text(zf, "outputs/SKILL.md")
    except zipfile.BadZipFile as exc:
        return [f"bad_zip: {exc}"]

    for key in ("task_id", "challenge_id"):
        value = str(submission.get(key, "")).strip()
        if value and _norm(value) != expected:
            problems.append(f"submission.{key}={value!r}，期望 {challenge!r}（可带 challenge- 前缀）")
        if not value:
            problems.append(f"submission.{key} 缺失")

    title = str((manifest.get("paper") or {}).get("title", "")).strip()
    if title and _norm(title) != expected:
        problems.append(f"arm_manifest.paper.title={title!r}，期望 {challenge!r}（可带 challenge- 前缀）")
    if not title:
        problems.append("arm_manifest.paper.title 缺失")

    match = re.search(r"(?m)^name:\s*(\S+)\s*$", skill)
    if not match:
        problems.append("outputs/SKILL.md 缺少 frontmatter name")
    elif match.group(1) != EXPECTED_SKILL_NAME:
        problems.append(f"outputs/SKILL.md name={match.group(1)!r}，期望 {EXPECTED_SKILL_NAME!r}")

    for required in ("outputs/SKILL.md", "outputs/scripts/run_all.py"):
        if required not in names:
            problems.append(f"缺少 {required}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify an ai-53 ARM bundle before submission.")
    parser.add_argument("--bundle", required=True, help="path to playground-arm.zip")
    parser.add_argument("--challenge", default=EXPECTED_CHALLENGE, help="expected challenge id")
    args = parser.parse_args(argv)
    problems = check_bundle(Path(args.bundle).expanduser(), args.challenge)
    if problems:
        print(f"bundle: {len(problems)} problem(s)")
        for problem in problems:
            print("  " + problem)
        return 1
    print(f"bundle: OK challenge={args.challenge} skill={EXPECTED_SKILL_NAME}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
