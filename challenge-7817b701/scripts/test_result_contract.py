#!/usr/bin/env python3
"""Assert that write_result.py writes result.json with exactly five fields.

Runs two contracts:
  1. a full case directory (examples/C01, three turns)
  2. an empty directory (no input.json, no --request)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WRITER = os.path.join(HERE, "write_result.py")
FIELDS = {"case_id", "result", "evidence", "status", "uncertainties"}


def _run(case_dir: str, out: str) -> dict:
    command = [sys.executable, WRITER, "--case-dir", case_dir, "--out", out]
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    if result.returncode != 0:
        raise AssertionError("writer failed: %s\n%s" % (result.stdout, result.stderr))
    if not os.path.exists(out):
        raise AssertionError("result.json missing: %s" % out)
    with open(out, encoding="utf-8") as handle:
        payload = json.load(handle)
    if set(payload) != FIELDS:
        raise AssertionError("fields mismatch: %s" % sorted(payload))
    return payload


def main() -> int:
    full_case = os.path.join(ROOT, "examples", "C01")
    with tempfile.TemporaryDirectory() as temp:
        full_out = os.path.join(temp, "full", "result.json")
        full = _run(full_case, full_out)
        if not full["result"]:
            raise AssertionError("full case result is empty")
        if full["status"] != "ready":
            raise AssertionError("full case status=%s" % full["status"])
        print("full_case: exists=True fields=%d status=%s turns=%d bytes=%d" % (
            len(full), full["status"], len(full["result"]), os.path.getsize(full_out)))

        empty_dir = os.path.join(temp, "empty")
        os.makedirs(empty_dir, exist_ok=True)
        empty_out = os.path.join(temp, "empty", "result.json")
        empty = _run(empty_dir, empty_out)
        if empty["result"]:
            raise AssertionError("empty dir result is not empty")
        if empty["status"] != "needs_clarification":
            raise AssertionError("empty dir status=%s" % empty["status"])
        print("empty_dir: exists=True fields=%d status=%s turns=%d bytes=%d" % (
            len(empty), empty["status"], len(empty["result"]), os.path.getsize(empty_out)))

    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
