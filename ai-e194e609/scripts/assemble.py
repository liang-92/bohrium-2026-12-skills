# -*- coding: utf-8 -*-
"""Assemble per-passage rewrites into a drop-in result with fidelity checks."""
from __future__ import annotations

import argparse
import os
import re
import sys
from typing import Any, Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

FIELDS = common.FIDELITY_KEYS
OK_STATES = common.FIDELITY_OK
STATUS_OK = {"kept", "unchanged", "preserved", "retained", "ok"}
STATUS_BAD = {"changed", "uncertain", "unknown", "missing", "lost", "drift"}


def read_task(input_dir: str) -> str:
    for name in ("task.md", "instruction.md", "README.md"):
        path = os.path.join(input_dir, name)
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    return fh.read()
            except Exception:
                pass
    return ""


def _norm_status(value: Any) -> Tuple[str, str]:
    if isinstance(value, dict):
        status = str(value.get("status") or value.get("verdict") or "uncertain").strip().lower()
        note = common.text(value.get("note") or value.get("reason") or value.get("evidence"))
    else:
        status = common.text(value).strip().lower()
        note = ""
    if status in STATUS_OK:
        return "kept", note
    if status in ("not_applicable", "na", "n/a"):
        return "not_applicable", note
    if status in STATUS_BAD:
        return status, note
    return "uncertain", note


def _normalise_rewrites(raw: Any) -> Tuple[List[Dict[str, Any]], List[Any], str]:
    if isinstance(raw, list):
        rows, unc, explicit = raw, [], ""
    else:
        obj = common.as_dict(raw)
        rows = common.as_list(obj.get("targets") or obj.get("rewrites") or obj.get("passages"))
        unc = common.as_list(obj.get("uncertainties"))
        explicit = common.text(obj.get("status")).strip().lower()
    return [r for r in rows if isinstance(r, dict)], unc, explicit


def contract_fields(case: Dict[str, Any]) -> List[str]:
    found: List[str] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key in ("required_fields", "required", "fields", "properties"):
                value = obj.get(key)
                if isinstance(value, list):
                    found.extend(str(x) for x in value if isinstance(x, (str, int)))
                elif isinstance(value, dict):
                    found.extend(str(x) for x in value.keys())
            for key, value in obj.items():
                if key in ("required_fields", "required", "fields", "properties"):
                    continue
                walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    contract = case.get("output_contract")
    if isinstance(contract, dict):
        walk(contract)
    elif isinstance(contract, list):
        found.extend(str(x) for x in contract if isinstance(x, (str, int)))
    return list(dict.fromkeys(x for x in found if x))


def resolve(payload: Dict[str, Any], field: str) -> Any:
    aliases = {
        "case_id": "case_id", "status": "status", "status_reason": "status_reason",
        "result": "result", "evidence": "evidence", "uncertainties": "uncertainties",
        "checklist": "checklist", "manuscript_text": "manuscript_text",
        "text": "manuscript_text", "review": "checklist",
    }
    target = aliases.get(field, field)
    if target in payload:
        return payload[target]
    cur: Any = payload
    for part in target.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _note_repeats(replacements: List[Dict[str, Any]]) -> List[str]:
    seen: Dict[str, List[str]] = {}
    for row in replacements:
        for key, item in common.as_dict(row.get("fidelity")).items():
            note = common.canon(common.as_dict(item).get("note"))
            if len(note) >= 4:
                seen.setdefault(note, []).append("%s.%s" % (row.get("target_id"), key))
    return sorted(note for note, where in seen.items() if len(where) >= 3)


def _missing_rewrites_result(case_id: str, targets: List[Dict[str, Any]],
                             paragraphs: List[Dict[str, Any]], extraction: Dict[str, Any],
                             case: Dict[str, Any], task: str) -> Dict[str, Any]:
    """A complete, honest partial result when no rewrite was produced.

    It deliberately contains no replacement text: a near-copy of the source is
    worse than an explicit ``partial`` because it can be mistaken for a real
    rewrite.  Every target is still listed so the reviewer sees exactly what is
    missing.
    """
    replacements = []
    checklist = []
    evidence = []
    for target in targets:
        tid = common.text(target.get("target_id")).upper()
        pid = common.text(target.get("paragraph_id"))
        original = common.text(target.get("original"))
        fid = {key: {"status": "missing", "note": "同一次运行内没有生成替换稿"}
               for key in FIELDS}
        replacements.append({
            "target_id": tid,
            "paragraph_id": pid,
            "original": original,
            "replacement": "",
            "reason": "同一次运行内没有 rewrites.json，未生成替换稿",
            "unchanged_justified": False,
            "fidelity": fid,
            "status": "review",
            "guard": {"rewrites_missing": True},
        })
        checklist.append({
            "target_id": tid, "paragraph_id": pid,
            "original": original, "replacement": "",
            "facts": fid["facts"], "conditions": fid["conditions"],
            "citations": fid["citations"], "evidence": fid["evidence"],
            "claim_strength": fid["claim_strength"], "status": "review",
        })
        evidence.append({
            "kind": "missing_rewrites",
            "target_id": tid,
            "paragraph_id": pid,
            "original_quote": common.truncate(original, 500),
            "replacement_quote": "",
            "checks": {"rewrites_present": False},
            "sentence_ledger": [],
        })
    issues = [{
        "target_id": None,
        "code": "rewrites_missing",
        "detail": "本次运行没有 work/rewrites.json；未用近似复制冒充改写",
    }]
    uncertainties = common.as_list(extraction.get("uncertainties")) + [{
        "code": "rewrites_missing",
        "item": "逐段改写稿缺失",
        "why": "同一次运行内没有写入 work/rewrites.json，无法装配真实替换稿",
        "next": "按 work/rewrite-plan.md 写入 rewrites.json 后重跑入口",
        "blocking": True,
    }]
    result = {
        "case_id": case_id,
        "status": "partial",
        "status_reason": "work/rewrites.json 缺失；未生成替换稿，不提交近似复制",
        "task": task,
        "result": {
            "case_id": case_id,
            "paragraphs": paragraphs,
            "replacements": replacements,
            "checklist": checklist,
            "locked_unchanged": True,
        },
        "evidence": evidence,
        "uncertainties": uncertainties,
        "issues": issues,
        "warnings": [],
        "checklist": checklist,
        "manuscript_text": "",
    }
    fields = contract_fields(case)
    mapped = {f: resolve(result, f) for f in fields}
    missing = [f for f, v in mapped.items() if v is None]
    result["output_contract"] = mapped
    result["contract_coverage"] = {"declared": fields, "mapped": mapped, "missing": missing}
    return result


def write_evidence_outputs(out: str, result: Dict[str, Any]) -> None:
    """Write the sentence-level ledger under ``out/evidence`` and in result."""
    rows: List[Dict[str, Any]] = []
    for item in common.as_list(result.get("evidence")):
        for row in common.as_list(item.get("sentence_ledger")):
            rows.append(row)
    ledger = {
        "case_id": result.get("case_id", "unknown"),
        "count": len(rows),
        "sentences": rows,
        "note": ("每行给出原句、新句、改了什么、保留了什么；目标段额外保留在 result.evidence 中"
                 if rows else "没有生成真实替换稿，逐句账本为空"),
    }
    ev_dir = os.path.join(out, "evidence")
    common.ensure_writable_dir(ev_dir)
    common.write_json(os.path.join(ev_dir, "ledger.json"), ledger)
    lines = ["# 逐句保真账本", "",
             "| 目标 | 句 | 原句 | 新句 | 改了什么 | 保留了什么 | 相似度 | 状态 |",
             "|---|---|---|---|---|---|---|---|"]
    for row in rows:
        vals = [
            common.text(row.get("target_id")),
            common.text(row.get("sentence_index")),
            common.text(row.get("source"))[:240].replace("|", "/").replace("\n", " "),
            common.text(row.get("rewrite"))[:240].replace("|", "/").replace("\n", " "),
            common.text(row.get("change")).replace("|", "/"),
            "；".join(common.text(x) for x in common.as_list(row.get("kept"))).replace("|", "/"),
            str(row.get("similarity", "")),
            common.text(row.get("status")),
        ]
        lines.append("| %s |" % " | ".join(vals))
    if not rows:
        lines += ["", "没有生成真实替换稿；见 result.json 的 `uncertainties`。"]
    common.write_text(os.path.join(ev_dir, "ledger.md"), "\n".join(lines))


def build_result(work: str, out: str, case_path: str = "", input_dir: str = "") -> Dict[str, Any]:
    # A regular file at --work or --out is an invalid contract path.  Repair it
    # by moving the file aside, rather than failing in common.write_json later.
    work = common.ensure_writable_dir(work)
    out = common.ensure_output_dir(out)
    cfg = common.load_config(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    task = read_task(input_dir) if input_dir else ""
    manuscript = common.as_dict(common.read_json(os.path.join(work, "manuscript.json"), {}))
    extraction = common.as_dict(common.read_json(os.path.join(work, "targets.json"), {}))
    raw_rewrites = common.read_json(os.path.join(work, "rewrites.json"), None)
    case = common.as_dict(common.read_json(case_path, {})) if case_path and os.path.isfile(case_path) else {}
    nested = common.as_dict(case.get("case"))
    if nested:
        for key, value in case.items():
            if key != "case":
                nested.setdefault(key, value)
        case = nested
    case_dir = (os.path.dirname(case_path) or input_dir) if case_path else input_dir
    if case_dir:
        for name in ("input.json", "case.json"):
            other = os.path.join(case_dir, name)
            if os.path.isfile(other) and (not case_path or
                                          os.path.abspath(other) != os.path.abspath(case_path)):
                doc = common.as_dict(common.read_json(other, {}))
                for key, value in common.as_dict(doc.get("case")).items():
                    case.setdefault(key, value)
                for key, value in doc.items():
                    if key != "case":
                        case.setdefault(key, value)
    raw_case_id = common.text(extraction.get("case_id") or manuscript.get("case_id") or
                              case.get("case_id") or case.get("id") or "unknown")
    case_id = common.normalize_case_id(raw_case_id)
    targets = [t for t in common.as_list(extraction.get("targets")) if isinstance(t, dict)]
    paragraphs = [p for p in common.as_list(manuscript.get("paragraphs")) if isinstance(p, dict)]
    fields = contract_fields(case)
    empty = {
        "case_id": case_id,
        "status": "cannot_determine",
        "status_reason": "没有可用的编号目标或改写结果",
        "task": task,
        "result": {"case_id": case_id, "paragraphs": paragraphs,
                   "replacements": [], "checklist": []},
        "evidence": [],
        "uncertainties": common.as_list(extraction.get("uncertainties")),
        "checklist": [],
        "manuscript_text": "",
        "issues": [],
        "warnings": [],
        "output_contract": {f: None for f in fields},
        "contract_coverage": {"declared": fields, "mapped": {}, "missing": fields},
    }
    if not targets:
        common.write_json(os.path.join(out, "result.json"), empty)
        common.write_text(os.path.join(out, "replacements.md"), "# 无可替换目标\n")
        common.write_text(os.path.join(out, "fidelity-checklist.md"), "# 无可核对目标\n")
        write_rewritten(out, empty)
        return empty
    if raw_rewrites is None:
        result = _missing_rewrites_result(case_id, targets, paragraphs, extraction, case, task)
        common.write_json(os.path.join(out, "result.json"), result)
        write_human_outputs(out, result)
        return result
    rows, user_unc, explicit = _normalise_rewrites(raw_rewrites)
    by_id: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        tid = common.text(row.get("target_id") or row.get("id")).strip().upper()
        if tid and tid not in by_id:
            by_id[tid] = row
    uncertainties = common.as_list(extraction.get("uncertainties")) + list(user_unc)
    issues: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    replacements = []
    checklist = []
    evidence = []
    target_ids = [common.text(t.get("target_id")).upper() for t in targets]
    try:
        expected_targets = int(extraction.get("expected_targets") or cfg.get("expected_targets") or 8)
    except (TypeError, ValueError):
        expected_targets = 8
    if len(target_ids) < expected_targets:
        issues.append({"target_id": None, "code": "target_count_short",
                       "detail": "提取到 %d 个编号目标；预期 %d 个" % (len(target_ids), expected_targets)})
    if len(target_ids) > expected_targets or len(target_ids) > int(cfg.get("max_targets", 9)):
        issues.append({"target_id": None, "code": "target_count_over",
                       "detail": "提取到 %d 个编号目标；预期 %d 个，上限 %s" % (
                           len(target_ids), expected_targets, cfg.get("max_targets", 9))})

    raw_rewrite_case_id = common.text(common.as_dict(raw_rewrites).get("case_id")).strip()
    if raw_rewrite_case_id and case_id:
        if common.normalize_case_id(raw_rewrite_case_id) != case_id:
            issues.append({"target_id": None, "code": "case_id_mismatch",
                           "detail": "改写 case_id=%s，提取 case_id=%s" % (raw_rewrite_case_id, case_id)})
        elif raw_rewrite_case_id != case_id:
            warnings.append({"code": "case_id_normalized",
                             "detail": "改写 case_id=%s，已归一为 %s" % (raw_rewrite_case_id, case_id)})
        elif raw_case_id != case_id:
            warnings.append({"code": "case_id_normalized",
                             "detail": "提取 case_id=%s，已归一为 %s" % (raw_case_id, case_id)})

    for tid in target_ids:
        if tid not in by_id:
            issues.append({"target_id": tid, "code": "target_missing",
                           "detail": "该编号没有对应改写"})
    for row in rows:
        tid = common.text(row.get("target_id") or row.get("id")).strip().upper()
        if tid and tid not in target_ids:
            issues.append({"target_id": tid, "code": "target_extra",
                           "detail": "改写了不在提取目标中的编号"})

    replacements_by_pid: Dict[str, str] = {}
    unchanged_used = 0
    for target in targets:
        tid = common.text(target.get("target_id")).upper()
        pid = common.text(target.get("paragraph_id"))
        original = common.text(target.get("original"))
        row = by_id.get(tid, {})
        replacement = common.text(row.get("replacement") if row else "")
        reason = common.text(row.get("reason") if row else "")
        unchanged = bool(row.get("unchanged_justified")) if row else False
        if not replacement and unchanged:
            replacement = original
        if not replacement.strip():
            issues.append({"target_id": tid, "code": "replacement_empty",
                           "detail": "替换文本为空"})
        label_ok = bool(re.match(r"^\s*" + re.escape(tid) + r"(?=\s|[:：、.．,，;；]|$)",
                                 replacement, re.I)) if replacement.strip() else False
        if replacement.strip() and not label_ok:
            issues.append({"target_id": tid, "code": "label_missing",
                           "detail": "替换稿必须以目标编号 %s 开头" % tid})
        body = re.sub(r"^\s*" + re.escape(tid) + r"(?=\s|[:：、.．,，;；]|$)", "",
                      replacement, count=1, flags=re.I).strip(" \t:：、.．,，;；")
        if replacement.strip() and len(body) < 2:
            issues.append({"target_id": tid, "code": "replacement_body_short",
                           "detail": "编号标签后的正文过短，不能只交编号"})
        if row and row.get("paragraph_id") and common.text(row.get("paragraph_id")) != pid:
            issues.append({"target_id": tid, "code": "paragraph_id_mismatch",
                           "detail": "改写记录的 paragraph_id 与提取结果不符"})
        if row and common.canon(row.get("original")) and common.canon(row.get("original")) != common.canon(original):
            issues.append({"target_id": tid, "code": "original_mismatch",
                           "detail": "改写记录的 original 与 docx 提取文本不符"})
        if row and not common.canon(row.get("original")):
            issues.append({"target_id": tid, "code": "original_missing",
                           "detail": "改写记录缺少 original"})
        if row and len(reason.strip()) < 4:
            issues.append({"target_id": tid, "code": "reason_short",
                           "detail": "改写记录缺少可复核的 reason"})
        if row and common.is_generic_text(reason):
            issues.append({"target_id": tid, "code": "reason_generic",
                           "detail": "改写理由过于笼统，需写命中特征和句法操作"})
        if not reason.strip():
            issues.append({"target_id": tid, "code": "reason_missing",
                           "detail": "缺少改写理由"})
        if unchanged:
            unchanged_used += 1
            if common.canon(replacement) != common.canon(original):
                issues.append({"target_id": tid, "code": "unchanged_but_changed",
                               "detail": "声明 unchanged_justified 但替换稿与原文不同"})
            if not common.text(row.get("unchanged_reason_code")).strip():
                issues.append({"target_id": tid, "code": "unchanged_reason_missing",
                               "detail": "unchanged_justified 必须写 unchanged_reason_code"})
            if not (case_id == "C01" and tid == "E01"):
                issues.append({"target_id": tid, "code": "unchanged_not_allowed",
                               "detail": "只有 C01 E01 可原样保留；当前 %s %s" % (case_id, tid)})
            if unchanged_used > int(cfg.get("allow_unchanged_max", 1)):
                issues.append({"target_id": tid, "code": "unchanged_overuse",
                               "detail": "原样保留超过 %s 段；只有 C01 E01 可原样保留" % cfg.get("allow_unchanged_max")})
        elif row and common.canon(replacement) == common.canon(original):
            issues.append({"target_id": tid, "code": "no_change_without_justification",
                           "detail": "替换稿与原文相同但未声明 unchanged_justified"})
        elif row and common.shallow_edit(original, replacement):
            issues.append({"target_id": tid, "code": "shallow_edit",
                           "detail": "相似度≥0.97，或≥%.2f 且句数/连接词未变、只换同义词；信息未重组" % common.SHALLOW_SIMILARITY})
        fid = common.as_dict(row.get("fidelity")) if row else {}
        fid_row = {}
        for key in FIELDS:
            status, note = _norm_status(fid.get(key) if key in fid else None)
            if key not in fid:
                issues.append({"target_id": tid, "code": "fidelity_missing",
                               "detail": "缺保真字段 %s" % key})
            elif status not in ("kept", "not_applicable"):
                issues.append({"target_id": tid, "code": "fidelity_" + status,
                               "detail": "%s=%s" % (key, status)})
            elif len(note.strip()) < 4 or common.is_generic_text(note):
                issues.append({"target_id": tid, "code": "fidelity_note",
                               "detail": "%s 的 note 太泛：%r" % (key, note)})
            fid_row[key] = {"status": status, "note": note}
        plan_orig = common.plan_markers(original)
        plan_repl = common.plan_markers(replacement)
        guard = {
            "numbers_missing": common.missing_multiset(common.numbers(original), common.numbers(replacement)),
            "numbers_added": common.added_multiset(common.numbers(original), common.numbers(replacement)),
            "units_missing": common.missing_multiset(common.measures(original), common.measures(replacement)),
            "units_added": common.added_multiset(common.measures(original), common.measures(replacement)),
            "citations_missing": common.missing_multiset(common.citations(original), common.citations(replacement)),
            "citations_added": common.added_multiset(common.citations(original), common.citations(replacement)),
            "negations_missing": common.missing_multiset(common.negations(original), common.negations(replacement)),
            "negations_added": sorted(set(common.negations(replacement)) - set(common.negations(original))),
            "plan_markers_lost": plan_orig if plan_orig and not plan_repl else [],
            "plan_markers_added": plan_repl if plan_repl and not plan_orig else [],
            "done_markers_added": sorted(set(common.done_markers(replacement)) - set(common.done_markers(original))),
            "STATUS_DRIFT": common.status_drift(original, replacement),
            "STRENGTH_DRIFT": common.strength_drift(original, replacement),
            "direction_lost": [],
            "direction_added": [],
            "causal_added": sorted(set(common.causal_markers(replacement)) - set(common.causal_markers(original))),
            "generalization_added": sorted(set(common.generalization_markers(replacement)) - set(common.generalization_markers(original))),
            "design_terms_lost": common.design_terms_lost(original, replacement),
            "evidence_identity": common.evidence_identity_issues(original, replacement),
        }
        for code, value in common.stage_checks(original, replacement).items():
            guard[code] = value
        for code, value in common.terminology_issues(original, replacement).items():
            guard[code] = value
        d_orig = common.direction_markers(original)
        d_repl = common.direction_markers(replacement)
        if d_orig["+"] and not d_repl["+"]:
            guard["direction_lost"].append("+")
        if d_orig["-"] and not d_repl["-"]:
            guard["direction_lost"].append("-")
        if d_repl["+"] and not d_orig["+"]:
            guard["direction_added"].append("+")
        if d_repl["-"] and not d_orig["-"]:
            guard["direction_added"].append("-")
        if not cfg.get("strict_units", True):
            guard["units_missing"] = []
            guard["units_added"] = []
        for code, values in guard.items():
            if values:
                issues.append({"target_id": tid, "code": code, "detail": values})
        if cfg.get("require_citation_anchor", True):
            for problem in common.citation_context_issues(original, replacement):
                issues.append({"target_id": tid, "code": "citation_anchor",
                               "detail": problem})
        row_ok = not any(i.get("target_id") == tid for i in issues)
        replacement_record = {
            "target_id": tid,
            "paragraph_id": pid,
            "original": original,
            "replacement": replacement,
            "reason": reason,
            "unchanged_justified": unchanged,
            "fidelity": fid_row,
            "status": "ok" if row_ok else "review",
            "guard": guard,
        }
        replacements.append(replacement_record)
        replacements_by_pid[pid] = replacement
        checklist.append({
            "target_id": tid,
            "paragraph_id": pid,
            "original": original,
            "replacement": replacement,
            "facts": fid_row["facts"],
            "conditions": fid_row["conditions"],
            "citations": fid_row["citations"],
            "evidence": fid_row["evidence"],
            "claim_strength": fid_row["claim_strength"],
            "status": "kept" if row_ok else "review",
        })
        evidence.append({
            "kind": "target",
            "target_id": tid,
            "paragraph_id": pid,
            "original_quote": common.truncate(original, 500),
            "replacement_quote": common.truncate(replacement, 500),
            "sentence_ledger": common.sentence_ledger(original, replacement, reason, tid),
            "checks": {
                "label_preserved": label_ok,
                "body_present": len(body) >= 2,
                "numbers_preserved": not guard["numbers_missing"] and not guard["numbers_added"],
                "units_preserved": not guard["units_missing"] and not guard["units_added"],
                "citations_preserved": not guard["citations_missing"] and not guard["citations_added"],
                "negations_preserved": not guard["negations_missing"] and not guard["negations_added"],
                "plan_status_preserved": not guard["plan_markers_lost"] and not guard["plan_markers_added"] and not guard["done_markers_added"],
                "status_drift": not guard["STATUS_DRIFT"],
                "strength_drift": not guard["STRENGTH_DRIFT"],
                "direction_preserved": not guard["direction_lost"] and not guard["direction_added"],
                "causal_scope_preserved": not guard["causal_added"],
                "generalization_preserved": not guard["generalization_added"],
                "design_terms_preserved": not guard["design_terms_lost"],
                "stage_sequence_preserved": not any(k.startswith("stage_") for k in guard),
                "evidence_identity_preserved": not guard["evidence_identity"],
                "terminology_preserved": not any(k.startswith("terminology_") for k in guard),
                "not_shallow_edit": not common.shallow_edit(original, replacement),
                "fidelity_required": all(fid_row[k]["status"] in ("kept", "not_applicable") for k in FIELDS),
                "reason_present": bool(reason.strip()),
            },
        })

    # Build the full manuscript with targets substituted and every locked
    # paragraph kept byte-for-byte after whitespace canonicalisation.
    locked_map = {common.text(x.get("paragraph_id")): common.text(x.get("text"))
                  for x in common.as_list(extraction.get("locked")) if isinstance(x, dict)}
    locked_ids = set(locked_map)
    locked_bad = sorted(pid for pid in locked_ids if pid in replacements_by_pid)
    revised_paragraphs = []
    for para in paragraphs:
        pid = common.text(para.get("paragraph_id"))
        txt = common.text(para.get("text"))
        if pid in replacements_by_pid:
            new_text = replacements_by_pid[pid]
            revised_paragraphs.append({"paragraph_id": pid, "target_id": para.get("target_id"),
                                       "text": new_text, "edited": True})
        else:
            revised_paragraphs.append({"paragraph_id": pid, "target_id": None,
                                       "text": txt, "edited": False})
            if pid in locked_map and common.canon(txt) != common.canon(locked_map[pid]):
                locked_bad.append(pid)
    locked_ok = not locked_bad
    if not locked_ok:
        issues.append({"target_id": None, "code": "locked_changed",
                       "detail": "锁定段被写入替换或文本不一致：%s" % sorted(set(locked_bad))})

    repeated = _note_repeats(replacements)
    if repeated:
        warnings.append({"code": "note_repeated",
                         "detail": "同一 fidelity note 在 ≥3 处复用：%s" % repeated[:3]})

    blocking_unc = [u for u in uncertainties if common.uncertainty_level(u) == "blocking"]
    if blocking_unc:
        issues.append({"target_id": None, "code": "blocking_uncertainty",
                       "detail": "存在 %d 条 blocking 不确定性" % len(blocking_unc)})

    # Any unresolved issue blocks success; explain rather than pretending.
    critical = list(issues)
    if explicit in ("refused", "cannot_determine", "failed"):
        status = explicit
        reason = common.text(common.as_dict(raw_rewrites).get("status_reason")) or "调用方声明状态"
    elif critical:
        status = "partial"
        reason = "存在 %d 个需复核项：%s" % (
            len(critical), "、".join(sorted({str(i.get("code")) for i in critical})))
    else:
        status = "success"
        reason = "全部编号目标已覆盖，锁定段未改，保真核对表完整"
    manuscript_text = "\n\n".join(p["text"] for p in revised_paragraphs)
    result = {
        "case_id": case_id,
        "status": status,
        "status_reason": reason,
        "task": task,
        "result": {
            "case_id": case_id,
            "source": manuscript.get("source", ""),
            "source_sha256": manuscript.get("source_sha256", ""),
            "paragraphs": revised_paragraphs,
            "replacements": replacements,
            "checklist": checklist,
            "locked_unchanged": locked_ok,
        },
        "evidence": evidence,
        "uncertainties": uncertainties,
        "issues": issues,
        "warnings": warnings,
        "checklist": checklist,
        "manuscript_text": manuscript_text,
    }
    # Mirror declared output_contract fields if a case provides one.  Unknown
    # fields are null and reported, never silently invented.
    declared = contract_fields(case)
    mapped = {}
    for f in declared:
        mapped[f] = resolve(result, f)
    missing = [f for f, v in mapped.items() if v is None]
    result["output_contract"] = mapped
    result["contract_coverage"] = {"declared": declared, "mapped": mapped, "missing": missing}
    if missing:
        result["status"] = "partial"
        result["status_reason"] += "；契约字段未映射：%s" % missing
    common.write_json(os.path.join(out, "result.json"), result)
    write_human_outputs(out, result)
    return result


def write_rewritten(out: str, result: Dict[str, Any]) -> None:
    """Write the complete manuscript, not just per-target diffs.

    The body is deliberately plain Markdown with no code fence: a reviewer can
    copy everything after the short note into the Word document without
    reassembling paragraphs from result.json.
    """
    body = common.text(result.get("manuscript_text"))
    header = ("# 完整替换稿\n\n"
              "> 只替换带 E 编号的目标段；未编号段、标题和锁定段保持原样。"
              "以下正文可直接复制替换。\n\n")
    if not body:
        body = "（没有可交付正文：%s）\n" % (result.get("status_reason") or "无可用输入")
    common.write_text(os.path.join(out, "rewritten.md"), header + body)


def write_human_outputs(out: str, result: Dict[str, Any]) -> None:
    replacements = result["result"]["replacements"]
    write_rewritten(out, result)
    lines = ["# 逐段替换稿", "", "只包含编号目标；可直接替换原稿对应段。", ""]
    for row in replacements:
        lines += ["## %s（%s）" % (row["target_id"], row["paragraph_id"]), "",
                  "```text", row["replacement"], "```", "",
                  "理由：%s" % row["reason"], ""]
    common.write_text(os.path.join(out, "replacements.md"), "\n".join(lines))

    lines = ["# 保真核对表", "",
             "| 目标 | 事实 | 条件 | 引文 | 证据关系 | 论断力度 | 状态 |",
             "|---|---|---|---|---|---|---|"]
    for row in result["checklist"]:
        def cell(key: str) -> str:
            v = row.get(key) or {}
            return "%s：%s" % (v.get("status", ""), str(v.get("note", "")).replace("|", "/"))
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            row["target_id"], cell("facts"), cell("conditions"), cell("citations"),
            cell("evidence"), cell("claim_strength"), row["status"]))
    common.write_text(os.path.join(out, "fidelity-checklist.md"), "\n".join(lines))
    write_evidence_outputs(out, result)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--case", default="")
    ap.add_argument("--input", default="/input")
    args = ap.parse_args(argv)
    try:
        result = build_result(args.work, args.out, args.case, args.input)
    except Exception as exc:  # noqa: BLE001 - platform entry must not emit a traceback
        print("ASSEMBLE cannot_determine: %s" % exc)
        try:
            common.ensure_output_dir(args.out)
            payload = {
                "case_id": "unknown",
                "status": "cannot_determine",
                "status_reason": "assemble 运行时异常: %s" % exc,
                "result": {"case_id": "unknown", "paragraphs": [],
                           "replacements": [], "checklist": []},
                "evidence": [],
                "uncertainties": [{"code": "assemble_error", "item": "装配异常",
                                   "why": str(exc), "blocking": True,
                                   "next": "查看 run.log"}],
                "issues": [{"code": "assemble_error", "detail": str(exc)}],
            }
            common.write_json(os.path.join(args.out, "result.json"), payload)
            return 0
        except Exception:
            return 1
    print("ASSEMBLE %s | targets=%d issues=%d warnings=%d" % (
        result.get("status"), len(result.get("result", {}).get("replacements", [])),
        len(result.get("issues", [])), len(result.get("warnings", []))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
