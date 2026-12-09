# -*- coding: utf-8 -*-
"""Extract numbered/highlighted paragraphs from a Word manuscript.

Only standard-library zipfile + ElementTree are used.  The output separates
editable targets (E01...E08) from read-only paragraphs; it never rewrites text.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
import zipfile
from typing import Any, Dict, List, Tuple
from xml.etree import ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import diagnose  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DEFAULT_TARGET_RE = r"(?m)^\s*([Ee]\d{1,2})(?=\s|[:：、.．,，;；]|$)"


def _is_highlight_run(run: ET.Element) -> bool:
    rpr = run.find(W + "rPr")
    if rpr is None:
        return False
    hl = rpr.find(W + "highlight")
    if hl is not None and (hl.get(W + "val") or "").lower() in ("yellow", "darkyellow"):
        return True
    shd = rpr.find(W + "shd")
    if shd is not None:
        fill = (shd.get(W + "fill") or "").upper()
        if fill in ("FFFF00", "FFF200", "FFCC00", "YELLOW"):
            return True
    return False


def _paragraph_runs(p: ET.Element) -> List[Dict[str, Any]]:
    runs: List[Dict[str, Any]] = []

    def walk(node: ET.Element) -> None:
        for child in node:
            if child.tag == W + "txbxContent":
                continue
            if child.tag == W + "r":
                chunks = []
                for sub in child:
                    tag = sub.tag
                    if tag == W + "t":
                        chunks.append(sub.text or "")
                    elif tag == W + "tab":
                        chunks.append("\t")
                    elif tag in (W + "br", W + "cr"):
                        chunks.append("\n")
                text = "".join(chunks)
                if text:
                    runs.append({"text": text, "highlight": _is_highlight_run(child)})
                continue
            walk(child)

    walk(p)
    return runs


def _paragraph_text(runs: List[Dict[str, Any]]) -> str:
    return "".join(r["text"] for r in runs)


def _body_paragraphs(root: ET.Element) -> List[ET.Element]:
    body = root.find(W + "body")
    if body is None:
        return []
    # Keep paragraphs inside tables and content controls, but skip text boxes:
    # a text-box paragraph is not part of the editable body target set.
    out: List[ET.Element] = []

    def walk(node: ET.Element) -> None:
        for child in node:
            if child.tag == W + "txbxContent":
                continue
            if child.tag == W + "p":
                out.append(child)
                continue
            walk(child)

    walk(body)
    return out


def parse_docx(path: str, target_pattern: str = DEFAULT_TARGET_RE,
               max_targets: int = 9, expected_targets: int = 8) -> Tuple[
        List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (paragraphs, targets, locked, uncertainties) with stable paragraph IDs."""
    target_re = re.compile(target_pattern)
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml")
    root = ET.fromstring(xml)
    raw = []
    for p in _body_paragraphs(root):
        runs = _paragraph_runs(p)
        text = _paragraph_text(runs).strip()
        if not text:
            continue
        raw.append((text, runs))
    paragraphs = []
    targets = []
    locked = []
    seen_targets: Dict[str, str] = {}
    multi_records: List[Dict[str, Any]] = []
    for i, (text, runs) in enumerate(raw, 1):
        pid = "P%04d" % i
        ids = []
        for m in target_re.findall(text):
            tid = m.upper() if isinstance(m, str) else m[0].upper()
            if tid not in ids:
                ids.append(tid)
        # The default target regex is anchored at paragraph start.  To catch
        # ``E05 E06 ...`` we also scan all label-looking tokens, but ignore
        # ranges such as ``E01—E08`` that are prose references, not targets.
        if "[Ee]" in target_pattern or "Ee" in target_pattern:
            scan_re = re.compile(r"(?<![A-Za-z0-9])([Ee]\d{1,2})(?=\s|[:：、.．,，;；]|$)")
            range_ids = set()
            for rm in re.finditer(r"([Ee]\d{1,2})\s*[—–-]\s*([Ee]\d{1,2})", text):
                range_ids.update({rm.group(1).upper(), rm.group(2).upper()})
            for m in scan_re.finditer(text):
                tid = m.group(1).upper()
                if tid not in range_ids and tid not in ids:
                    ids.append(tid)
        target_id = ids[0] if len(ids) == 1 else None
        highlighted = [r["text"] for r in runs if r["highlight"]]
        row = {
            "paragraph_id": pid,
            "text": text,
            "target_id": target_id,
            "highlighted": bool(highlighted),
            "highlighted_text": "".join(highlighted),
        }
        paragraphs.append(row)
        if len(ids) > 1:
            multi_records.append({"paragraph_id": pid, "target_ids": ids, "text": text})
        if target_id:
            if target_id in seen_targets:
                multi_records.append({"paragraph_id": pid, "target_ids": [target_id],
                                      "text": text, "duplicate_of": seen_targets[target_id]})
                target_id = None
                row["target_id"] = None
            else:
                seen_targets[target_id] = pid
                targets.append({
                    "target_id": target_id,
                    "paragraph_id": pid,
                    "original": text,
                    "highlighted": bool(highlighted),
                    "highlighted_text": "".join(highlighted),
                    "paragraph_index": i,
                })
        if not target_id:
            locked.append({
                "paragraph_id": pid,
                "text": text,
                "highlighted": bool(highlighted),
            })
    uncertainties = []
    try:
        expected_targets = int(expected_targets)
    except (TypeError, ValueError):
        expected_targets = 8
    if len(targets) < expected_targets:
        uncertainties.append({
            "code": "target_count_short",
            "item": "编号目标不足",
            "why": "只提取到 %d 个 E 编号目标（预期 %d 个）" % (len(targets), expected_targets),
            "next": "确认 docx 编号/高亮是否在本包支持的正文段落内",
            "blocking": True,
        })
    try:
        max_targets = int(max_targets)
    except (TypeError, ValueError):
        max_targets = 9
    if len(targets) > max_targets or (expected_targets and len(targets) > expected_targets):
        uncertainties.append({
            "code": "target_count_long",
            "item": "编号目标超过预期",
            "why": "提取到 %d 个 E 编号目标（预期 %d 个，max_targets=%d）" % (
                len(targets), expected_targets, max_targets),
            "next": "确认是否把非目标编号（如正文交叉引用）误识别为段落目标",
            "blocking": True,
        })
    for t in targets:
        if not t["highlighted"]:
            uncertainties.append({
                "code": "highlight_missing",
                "target_id": t["target_id"],
                "item": "编号目标缺少黄色高亮",
                "why": "该段有编号但未检测到 w:highlight 或黄色底纹",
                "next": "人工确认该段是否属于编辑范围；若属于，按编号处理并复核",
                "blocking": True,
            })
    for rec in multi_records:
        uncertainties.append({
            "code": "multi_target",
            "paragraph_id": rec["paragraph_id"],
            "target_ids": rec.get("target_ids", []),
            "item": "同一段出现多个编号",
            "why": "不自动拆分，避免把上下文误当目标",
            "next": "人工确认编号边界后，将该段拆成独立目标或明确保留原文",
            "blocking": True,
        })
    if any(p["highlighted"] and not p["target_id"] for p in paragraphs):
        uncertainties.append({
            "code": "highlighted_without_id",
            "item": "存在高亮但无编号的段落",
            "why": "该段不进入自动改写目标，以免越界修改",
            "next": "人工确认它是否只是上下文；若确为漏编号，补编号后重跑",
            "blocking": False,
        })
    return paragraphs, targets, locked, uncertainties


def write_extract(work: str, src: str, case: Dict[str, Any],
                  paragraphs: List[Dict[str, Any]], targets: List[Dict[str, Any]],
                  locked: List[Dict[str, Any]], uncertainties: List[Dict[str, Any]],
                  diagnosis: Dict[str, Any] = None, config: Dict[str, Any] = None,
                  expected_targets: int = 8) -> None:
    raw_id = str(case.get("case_id") or case.get("caseId") or case.get("id") or
                 case.get("case") or case.get("name") or
                 os.path.splitext(os.path.basename(src))[0] or "case")
    case_id = common.normalize_case_id(raw_id)
    try:
        expected_targets = int(expected_targets)
    except (TypeError, ValueError):
        expected_targets = 8
    source_name = os.path.basename(str(case.get("source") or "")) or common.rel_source(
        src, os.path.dirname(src))
    try:
        if (not case.get("source") and
                os.path.dirname(os.path.abspath(src)) == os.path.abspath(tempfile.gettempdir())):
            source_name = "decoded.docx"
    except Exception:
        pass
    common.write_json(os.path.join(work, "manuscript.json"), {
        "case_id": case_id,
        "source": source_name,
        "source_sha256": common.sha256_file(src),
        "expected_targets": expected_targets,
        "paragraphs": paragraphs,
    })
    common.write_json(os.path.join(work, "targets.json"), {
        "case_id": case_id,
        "source": source_name,
        "expected_targets": expected_targets,
        "targets": targets,
        "locked": locked,
        "uncertainties": uncertainties,
    })
    lines = [
        "# 改写计划（由 extract_docx.py 生成）",
        "",
        "配置：language=%s；genre=%s；作者要求=%s。" % (
            common.text((config or {}).get("language") or "auto"),
            common.text((config or {}).get("genre") or "research"),
            common.text((config or {}).get("tone_requirements") or "无"),
        ),
        "",
        "只改下列编号目标；未编号段落是只读上下文，不得改写、删段或改标题。",
        "每条 replacement 必须是完整可替换段落，并逐条填写 fidelity 五项。",
        "",
        "```json",
        "{",
        '  "case_id": "%s",' % case_id,
        '  "targets": [',
        '    {"target_id": "E01", "paragraph_id": "P0003",',
        '     "replacement": "完整替换段落", "reason": "改了什么/为什么",',
        '     "unchanged_justified": false,',
        '     "unchanged_reason_code": "",',
        '     "fidelity": {"facts": {"status": "kept", "note": "..."},',
        '                  "conditions": {"status": "kept", "note": "..."},',
        '                  "citations": {"status": "kept", "note": "..."},',
        '                  "evidence": {"status": "kept", "note": "..."},',
        '                  "claim_strength": {"status": "kept", "note": "..."}}}',
        "  ]",
        "}",
        "```",
        "",
    ]
    for t in targets:
        diag = common.as_dict((diagnosis or {}).get(t["target_id"]))
        lines += [
            "## %s（%s）" % (t["target_id"], t["paragraph_id"]),
            "",
            "原文：",
            "",
            "```text",
            t["original"],
            "```",
            "",
            "高亮片段：%s" % (t.get("highlighted_text") or "（未检测到黄色高亮；按编号处理）"),
            "",
        ]
        if diag:
            lines += [
                "命中的 AI 特征：%s" % ("、".join(diag.get("features", [])) or "未命中，按人工判断"),
                "",
                "诊断建议：%s" % diag.get("advice", ""),
                "",
            ]
        lines += [
            "保留：数字、样本量、条件、否定/限定、引文落点、证据关系、论断力度、方向极性、因果范围、普遍化边界、术语/缩写。",
            "",
        ]
    common.write_text(os.path.join(work, "rewrite-plan.md"), "\n".join(lines))


def _make_fixture(path: str) -> None:
    xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body>
<w:p><w:r><w:t>标题：合成测试稿</w:t></w:r></w:p>
<w:p><w:r><w:rPr><w:highlight w:val="yellow"/></w:rPr><w:t>E01 样本量为42例，p=0.16。</w:t></w:r></w:p>
<w:p><w:r><w:t>这是未编号的锁定上下文，不得改写。</w:t></w:r></w:p>
<w:p><w:r><w:t>正文中的文本框段落</w:t></w:r><w:r><w:drawing><w:txbxContent><w:p><w:r><w:rPr><w:highlight w:val="yellow"/></w:rPr><w:t>E03 文本框目标不得读取。</w:t></w:r></w:p></w:txbxContent></w:drawing></w:r></w:p>
<w:p><w:r><w:rPr><w:highlight w:val="yellow"/></w:rPr><w:t>E02 干预组由32.4降至24.1 pg/mL[1]。</w:t></w:r></w:p>
</w:body></w:document>"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        zf.writestr("word/document.xml", xml)


def _make_multi_fixture(path: str) -> None:
    xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body>
<w:p><w:r><w:t>标题：同段多编号测试</w:t></w:r></w:p>
<w:p><w:r><w:rPr><w:highlight w:val="yellow"/></w:rPr><w:t>E05 E06 同一段出现两个编号，不能静默拆分。</w:t></w:r></w:p>
<w:p><w:r><w:t>未编号锁定段。</w:t></w:r></w:p>
</w:body></w:document>"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        zf.writestr("word/document.xml", xml)


def selftest() -> int:
    tmp = tempfile.mkdtemp(prefix="ai194-docx-")
    docx = os.path.join(tmp, "sample.docx")
    _make_fixture(docx)
    paragraphs, targets, locked, uncertain = parse_docx(docx)
    _, _, _, uncertain3 = parse_docx(docx, expected_targets=3)
    multi_docx = os.path.join(tmp, "multi.docx")
    _make_multi_fixture(multi_docx)
    _, multi_targets, multi_locked, multi_unc = parse_docx(multi_docx)
    checks = [
        ("paragraphs", len(paragraphs) == 5),
        ("targets", len(targets) == 2),
        ("target_ids", [t["target_id"] for t in targets] == ["E01", "E02"]),
        ("locked", len(locked) == 3),
        ("locked_text", any("锁定上下文" in x["text"] for x in locked)),
        ("textbox_skipped", not any("文本框目标" in p["text"] for p in paragraphs)
         and not any(t["target_id"] == "E03" for t in targets)),
        ("highlight", bool(targets[0]["highlighted"])),
        ("numbers", "42" in str(common.numbers(targets[0]["original"]))),
        ("target_short", any(u.get("code") == "target_count_short" for u in uncertain)),
        ("target_short_expected", any(u.get("code") == "target_count_short" and "预期 3" in str(u.get("why")) for u in uncertain3)),
        ("case_id_norm", common.normalize_case_id("C01_固定案例.docx") == "C01"),
        ("multi_target", not any(t["target_id"] == "E05" for t in multi_targets)
         and any(u.get("code") == "multi_target" for u in multi_unc)
         and any("E05" in p["text"] and "E06" in p["text"] for p in multi_locked)),
    ]
    bad = [name for name, ok in checks if not ok]
    print("DOCX_SELFTEST pass=%d fail=%d" % (len(checks) - len(bad), len(bad)))
    for name, ok in checks:
        print("%s %s" % ("PASS" if ok else "FAIL", name))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--docx", default="")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        args.work = common.ensure_writable_dir(args.work)
    except Exception as exc:
        print("EXTRACT cannot_determine: work 目录不可写: %s" % exc)
        return 2
    cfg = common.load_config()
    case_path = common.find_case_file(args.input)
    case = common.as_dict(common.read_json(case_path, {})) if case_path else {}
    nested = common.as_dict(case.get("case"))
    if nested:
        for key, value in case.items():
            if key != "case":
                nested.setdefault(key, value)
        case = nested
    for name in ("input.json", "case.json"):
        other = os.path.join(args.input, name)
        if os.path.isfile(other) and (not case_path or
                                      os.path.abspath(other) != os.path.abspath(case_path)):
            doc = common.as_dict(common.read_json(other, {}))
            for key, value in common.as_dict(doc.get("case")).items():
                case.setdefault(key, value)
            for key, value in doc.items():
                case.setdefault(key, value)
    src = args.docx or common.find_docx(args.input, case)
    if not src or not os.path.isfile(src):
        common.write_json(os.path.join(args.work, "extract-error.json"), {
            "status": "cannot_determine",
            "reason": "没有找到可读的 .docx 原稿",
        })
        print("EXTRACT cannot_determine: no .docx")
        return 2
    try:
        expected_targets = int(case.get("expected_targets") or cfg.get("expected_targets") or 8)
    except (TypeError, ValueError):
        expected_targets = 8
    try:
        paragraphs, targets, locked, uncertain = parse_docx(
            src, str(cfg.get("target_pattern") or DEFAULT_TARGET_RE),
            int(cfg.get("max_targets") or 9), expected_targets)
    except Exception as exc:  # noqa: BLE001
        common.write_json(os.path.join(args.work, "extract-error.json"), {
            "status": "cannot_determine",
            "reason": "docx 解析失败: %s" % exc,
        })
        print("EXTRACT cannot_determine: %s" % exc)
        return 2
    try:
        diag = diagnose.diagnose_targets(targets)
        diagnose.write_diagnosis(args.work, diag)
        write_extract(args.work, src, case, paragraphs, targets, locked, uncertain,
                      diagnosis=diag, config=cfg, expected_targets=expected_targets)
    except Exception as exc:  # noqa: BLE001 - return a machine-readable failure, not a traceback
        try:
            common.write_json(os.path.join(args.work, "extract-error.json"), {
                "status": "cannot_determine",
                "reason": "写提取结果失败: %s" % exc,
            })
        except Exception:
            pass
        print("EXTRACT cannot_determine: 写提取结果失败: %s" % exc)
        return 2
    print("EXTRACT targets=%d locked=%d paragraphs=%d uncertainties=%d" %
          (len(targets), len(locked), len(paragraphs), len(uncertain)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
