"""Fail if any result.json under a directory still claims status=success."""

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Assert no result.json has status=success")
    parser.add_argument("--dir", required=True, help="directory containing result.json files")
    args = parser.parse_args(argv)
    files = sorted(Path(args.dir).expanduser().resolve().rglob("result.json"))
    success = []
    checked = 0
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"assert_no_success: unreadable {path}: {type(exc).__name__}: {exc}")
            return 2
        checked += 1
        if data.get("status") == "success":
            success.append(str(path))
    print(f"assert_no_success: checked={checked} success={len(success)}")
    if not files:
        print("assert_no_success: no result.json found")
        return 1
    if success:
        for path in success:
            print(f"  success: {path}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
