#!/usr/bin/env python3
"""Read one runtime material as plain text, without third-party packages.

Case materials may arrive as .docx even though the submission package itself
must stay text-only. This reader opens the docx zip, takes word/document.xml,
keeps paragraph breaks, and drops formatting. Text formats are read as UTF-8
(with a GB18030 fallback for legacy Chinese files).

CLI
  python3 scripts/read_material.py <path> [--json]
Exit 2 on an unsupported or unreadable file; never guesses content.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import zipfile
from html import unescape

TEXT_EXT = {".txt", ".md", ".json", ".csv", ".yaml", ".yml", ".tex", ".html", ".xml"}


def read_text(path: str) -> str:
    with open(path, "rb") as handle:
        raw = handle.read()
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法按 UTF-8/GB18030 解码：%s" % os.path.basename(path))


def read_docx(path: str) -> str:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if "word/document.xml" not in names:
            raise ValueError("docx 缺少 word/document.xml：%s" % os.path.basename(path))
        xml = archive.read("word/document.xml").decode("utf-8", "replace")
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    xml = re.sub(r"<w:br[^>]*/>", "\n", xml)
    xml = xml.replace("</w:p>", "\n")
    text = unescape(re.sub(r"<[^>]+>", "", xml))
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def extract(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        return read_docx(path)
    if ext in TEXT_EXT:
        return read_text(path)
    if ext == ".pdf":
        raise ValueError("pdf 运行时材料请先转成文本；提交包内不允许携带 pdf")
    raise ValueError("不支持的材料类型：%s" % (ext or "(none)"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read a case material as text")
    parser.add_argument("path")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)
    try:
        text = extract(args.path)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print("错误：%s" % error, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"path": os.path.basename(args.path), "chars": len(text),
                          "text": text}, ensure_ascii=False, indent=2))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
