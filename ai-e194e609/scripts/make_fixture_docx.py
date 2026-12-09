# -*- coding: utf-8 -*-
"""Build a runtime .docx fixture from examples/C01 etc.

The .docx is written to a temp/work directory only; it is never part of the
submission bundle.  This exists so the extractor can be exercised end-to-end
without shipping a binary file.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import zipfile
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import extract_docx  # noqa: E402

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run(text: str, highlight: bool) -> str:
    rpr = '<w:rPr><w:highlight w:val="yellow"/></w:rPr>' if highlight else ""
    return '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (rpr, escape(text))


def _para(text: str, highlight: bool = False) -> str:
    return "<w:p>%s</w:p>" % _run(text, highlight)


def _write_member(zf: zipfile.ZipFile, name: str, data: str) -> None:
    """Write a ZIP member with a fixed timestamp so two runs hash identically."""
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o600 << 16
    zf.writestr(info, data)


def build_docx(case_dir: str, out: str, strip_highlight: bool = False,
               multi: bool = False, table: bool = False) -> str:
    manuscript = common.as_dict(common.read_json(os.path.join(case_dir, "manuscript.json"), {}))
    paragraphs = [p for p in common.as_list(manuscript.get("paragraphs")) if isinstance(p, dict)]
    body = []
    for i, p in enumerate(paragraphs):
        text = common.text(p.get("text"))
        is_target = bool(p.get("target_id"))
        highlight = is_target and not strip_highlight
        if multi and is_target and not any(x.get("_multi_done") for x in paragraphs):
            text = text + "（参见 E99）"
            p["_multi_done"] = True
        node = _para(text, highlight)
        if table and i == 2:
            node = ("<w:tbl><w:tr><w:tc>%s</w:tc></w:tr></w:tbl>" % node)
        body.append(node)
    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           "<w:body>%s</w:body></w:document>" % "".join(body))
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        _write_member(zf, "[Content_Types].xml",
                      '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                      '<Default Extension="xml" ContentType="application/xml"/></Types>')
        _write_member(zf, "word/document.xml", xml)
    return out


def selftest() -> int:
    tmp = tempfile.mkdtemp(prefix="ai194-make-")
    src = os.path.join(SKILL, "examples", "C01")
    docx = build_docx(src, os.path.join(tmp, "C01.docx"))
    paragraphs, targets, locked, uncertain = extract_docx.parse_docx(docx)
    checks = [
        ("paragraphs", len(paragraphs) == 11),
        ("targets", len(targets) == 8),
        ("locked", len(locked) == 3),
        ("first_target", targets[0]["target_id"] == "E01"),
        ("last_target", targets[-1]["target_id"] == "E08"),
        ("highlight", all(t["highlighted"] for t in targets)),
        ("uncertainties_empty", not uncertain),
    ]
    bad = [name for name, ok in checks if not ok]
    print("FIXTURE_SELFTEST pass=%d fail=%d" % (len(checks) - len(bad), len(bad)))
    for name, ok in checks:
        print("%s %s" % ("PASS" if ok else "FAIL", name))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="C01")
    ap.add_argument("--out", default="")
    ap.add_argument("--strip-highlight", action="store_true")
    ap.add_argument("--multi", action="store_true")
    ap.add_argument("--table", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    case_dir = os.path.join(SKILL, "examples", args.case)
    if not os.path.isdir(case_dir):
        print("FIXTURE cannot_determine: no case dir %s" % args.case)
        return 2
    out = args.out or os.path.join(tempfile.mkdtemp(prefix="ai194-fixture-"),
                                   "%s.docx" % args.case)
    path = build_docx(case_dir, out, args.strip_highlight, args.multi, args.table)
    print("FIXTURE wrote %s" % os.path.basename(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
