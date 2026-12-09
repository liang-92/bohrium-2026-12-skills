"""Assemble result.json from a packet and per-candidate decisions."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

import common

REQUIRED_RESULT_FIELDS = (
    "candidate_id",
    "observed_feature",
    "decision",
    "context_function",
    "basis",
    "action",
)


def _normalize_decision(value: Any) -> str:
    raw = str(value or "").strip().lower()
    mapping = {
        "revise": "revise",
        "修改": "revise",
        "应修改": "revise",
        "keep": "keep",
        "保留": "keep",
        "应保留": "keep",
        "no_change": "keep",
        "pass": "keep",
    }
    return mapping.get(raw, "")


def _id_key(cid: str) -> str:
    """Fold minor id spelling differences for lookup only, never for output."""
    value = str(cid or "").strip().lower().replace("－", "-").replace("—", "-")
    match = re.fullmatch(r"(.+?)[-_ ]0*(\d+)", value)
    if match:
        return f"{match.group(1).strip('-_ ')}#{int(match.group(2))}"
    return value


def _fill_map(fill: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = fill.get("decisions")
    if raw is None:
        raw = fill.get("result")
    if raw is None:
        raw = fill.get("candidates")
    if isinstance(raw, dict):
        items: list[dict[str, Any]] = []
        for key, value in raw.items():
            if isinstance(value, dict):
                item = dict(value)
                item.setdefault("candidate_id", key)
                items.append(item)
            else:
                items.append({"candidate_id": key, "decision": value})
        raw = items
    result: dict[str, dict[str, Any]] = {}
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            cid = str(item.get("candidate_id") or item.get("id") or "").strip()
            if cid and cid not in result:
                result[cid] = item
    return result


def _anchor_from_candidate(candidate: dict[str, Any], source: str) -> dict[str, Any]:
    start = int(candidate.get("char_start") or 0)
    end = int(candidate.get("char_end") or 0)
    occurrence = int(candidate.get("occurrence") or 1)
    occurrence_total = int(candidate.get("occurrence_total") or 1)
    locator = f"{candidate.get('paragraph_id', 'P000')} 字符 {start}-{end}"
    if occurrence_total > 1:
        locator += f"（第 {occurrence} 次出现，共 {occurrence_total} 次）"
    return {
        "source": source,
        "paragraph_id": candidate.get("paragraph_id", ""),
        "char_start": start,
        "char_end": end,
        "occurrence": occurrence,
        "occurrence_total": occurrence_total,
        "locator": locator,
        "quote": candidate.get("text", ""),
        "context_quote": candidate.get("sentence", ""),
    }


def _basis_text(item: dict[str, Any], candidate: dict[str, Any], anchor: dict[str, Any]) -> str:
    raw = item.get("basis")
    if isinstance(raw, dict):
        quote = str(raw.get("quote") or anchor.get("quote") or "")
        context = str(raw.get("context_quote") or anchor.get("context_quote") or "")
        locator = str(raw.get("locator") or anchor.get("locator") or "")
        if context and context != quote:
            return f"{locator}：候选“{quote}”；所在句“{common.clip(context, 900)}”"
        return f"{locator}：“{quote}”"
    if isinstance(raw, list):
        raw = "；".join(str(x) for x in raw if str(x).strip())
    raw = str(raw or "").strip()
    if raw:
        locator = str(anchor.get("locator") or "")
        if locator and locator not in raw:
            return f"{raw}；定位：{locator}"
        return raw
    quote = str(anchor.get("quote") or candidate.get("text") or "")
    context = str(anchor.get("context_quote") or candidate.get("sentence") or "")
    locator = str(anchor.get("locator") or candidate.get("paragraph_id") or "")
    if context and context != quote:
        return f'{locator}：候选“{quote}”；所在句“{common.clip(context, 900)}”'
    return f'{locator}：“{quote}”'


def assemble(
    packet: dict[str, Any],
    fill: dict[str, Any],
    *,
    example: bool = False,
    mode: str = "agent",
) -> dict[str, Any]:
    candidates = packet.get("candidates", [])
    source = packet.get("source", {}).get("docx") or packet.get("source", {}).get("input") or ""
    if isinstance(fill, list):
        fill = {"decisions": fill}
    decisions = _fill_map(fill)
    decision_keys: dict[str, dict[str, Any]] = {}
    for key, value in decisions.items():
        decision_keys.setdefault(_id_key(key), value)
    uncertain: list[str] = []
    raw_uncertainties = fill.get("uncertainties")
    if isinstance(raw_uncertainties, str):
        raw_uncertainties = [raw_uncertainties] if raw_uncertainties.strip() else []
    for item in raw_uncertainties or []:
        if isinstance(item, str) and item.strip():
            uncertain.append(item.strip())
        elif isinstance(item, dict):
            uncertain.append(str(item.get("note") or item.get("why") or item))
    raw_warnings = packet.get("warnings")
    if isinstance(raw_warnings, str):
        raw_warnings = [raw_warnings] if raw_warnings.strip() else []
    for warning in raw_warnings or []:
        if warning not in uncertain:
            uncertain.append(str(warning))

    result: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    for candidate in candidates:
        cid = str(candidate.get("candidate_id", ""))
        item = decisions.get(cid) or decision_keys.get(_id_key(cid)) or {}
        had_item = bool(item)
        if cid in used_ids:
            uncertain.append(f"{cid}：候选清单自身存在重复 ID")
            continue
        used_ids.add(cid)
        if not item:
            uncertain.append(f"{cid}：未收到模型判断，按保守保留处理")
        decision = _normalize_decision(item.get("decision") or item.get("verdict") or item.get("decision_zh"))
        if not decision:
            decision = "keep"
            uncertain.append(f"{cid}：判断缺失或不是有效二元值，按保守保留处理")
        anchor = item.get("anchor") if isinstance(item.get("anchor"), dict) else {}
        default_anchor = _anchor_from_candidate(candidate, source)
        anchor = {**default_anchor, **anchor}
        if "quote" not in anchor or not anchor.get("quote"):
            anchor["quote"] = candidate.get("text", "")
        if "context_quote" not in anchor or not anchor.get("context_quote"):
            anchor["context_quote"] = candidate.get("sentence", "")
        if candidate.get("anchor_status") != "matched":
            anchor["status"] = "unmatched"
            uncertain.append(f"{cid}：候选未能在原稿中定位，引句不可回查")
        observed = str(item.get("observed_feature") or "").strip()
        function = str(item.get("context_function") or "").strip()
        action = str(item.get("action") or "").strip()
        if not observed:
            observed = "候选存在形式触发，但未提供独立的特征说明"
            if had_item:
                uncertain.append(f"{cid}：observed_feature 缺失")
        if not function:
            function = "未提供语境功能说明"
            if had_item:
                uncertain.append(f"{cid}：context_function 缺失")
        if not action:
            if decision == "revise":
                action = "说明可清理的空泛或越界表述，保留同句的事实、条件、范围和引用；不输出改写稿。"
            else:
                action = "保留原句及其定义、条件、顺序、数值和引用；如确需润色，只调整不影响命题的虚词。"
            if had_item:
                uncertain.append(f"{cid}：action 缺失，已按判断补保守处理方向")
        confidence = str(item.get("confidence") or "medium").lower()
        if confidence not in {"high", "medium", "low"}:
            confidence = "medium"
        if confidence == "low":
            uncertain.append(f"{cid}：置信度低，需人工复核")
        basis_text = _basis_text(item, candidate, anchor)
        anchor_quote = str(anchor.get("quote") or candidate.get("text") or "")
        if candidate.get("anchor_status") == "matched" and anchor_quote and not common.quote_in_text(basis_text, anchor_quote):
            uncertain.append(f"{cid}：basis 未包含候选逐字引句，需补回可回查依据")
        result.append(
            {
                "candidate_id": cid,
                "observed_feature": observed,
                "decision": decision,
                "decision_zh": "应修改" if decision == "revise" else "应保留",
                "context_function": function,
                "basis": basis_text,
                "action": action,
                "protected_function": str(item.get("protected_function") or ""),
                "function_anchor": str(item.get("function_anchor") or ""),
                "loss_if_deleted": str(item.get("loss_if_deleted") or ""),
                "anchor": anchor,
                "confidence": confidence,
                "anchor_status": candidate.get("anchor_status", "matched"),
            }
        )
        quote = str(anchor.get("quote") or candidate.get("text") or "")
        context_quote = str(anchor.get("context_quote") or candidate.get("sentence") or "")
        ev = {
            "candidate_id": cid,
            "source": source,
            "locator": anchor.get("locator") or default_anchor["locator"],
            "quote": quote,
            "context_quote": context_quote,
            "relation": "candidate_quote",
        }
        if candidate.get("anchor_status") != "matched":
            ev["note"] = "候选文本未能在原稿中定位；未伪造引句"
            ev["relation"] = "anchor_unmatched"
        evidence.append(ev)

    # Duplicate or extra ids in the fill are recorded, never silently added.
    expected = {str(c.get("candidate_id", "")) for c in candidates}
    expected_keys = {_id_key(cid) for cid in expected}
    extras = sorted(cid for cid in decisions if _id_key(cid) not in expected_keys)
    for cid in extras:
        uncertain.append(f"{cid}：fill 中出现候选清单之外的 ID，已忽略")

    if packet.get("status") == "partial" and not uncertain:
        uncertain.append("packet.status=partial：输入存在未展开的锚点或材料缺口")

    if packet.get("status") == "cannot_determine" or not candidates:
        status = "cannot_determine"
        reason = "没有可读段落或候选清单，无法开始语境判断"
    elif fill.get("refused") or fill.get("status") == "refused":
        status = "refused"
        reason = "输入要求改写原文或编造依据，已拒绝"
    elif packet.get("status") == "partial" or uncertain:
        status = "partial"
        reason = f"已覆盖 {len(result)}/{len(candidates)} 个候选，但存在锚点、字段或置信度缺口"
    else:
        status = "success"
        reason = f"全部 {len(result)} 个候选均有二分判断、语境功能、可回查依据和处理方向"

    counts = {"revise": 0, "keep": 0}
    for item in result:
        counts[item["decision"]] = counts.get(item["decision"], 0) + 1
    # Keep the formal result to the five fields named by the task contract.
    # Diagnostics (mode, timings, counts, reasons) stay in work/run-log.json.
    if status in {"cannot_determine", "refused"} and not uncertain:
        uncertain.append(reason)
    output = {
        "case_id": packet.get("case_id", ""),
        "result": result,
        "evidence": evidence,
        "status": status,
        "uncertainties": uncertain,
    }
    # Example/demo runs keep an explicit marker; formal platform runs do not
    # carry this field, so their top level stays at the five contract fields.
    if example or fill.get("EXAMPLE") or packet.get("EXAMPLE"):
        output["EXAMPLE"] = True
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assemble result.json from packet + fill.")
    parser.add_argument("--packet", required=True)
    parser.add_argument("--fill", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--example", action="store_true")
    parser.add_argument("--mode", default="agent")
    args = parser.parse_args(argv)
    packet = common.load_json(args.packet, default={})
    fill = common.load_json(args.fill, default={})
    result = assemble(packet, fill, example=args.example, mode=args.mode)
    common.write_json(args.out, result)
    counts = {"revise": 0, "keep": 0}
    for item in result["result"]:
        counts[item["decision"]] = counts.get(item["decision"], 0) + 1
    print(
        f"assemble: case={result['case_id']} status={result['status']} "
        f"candidates={len(result['result'])} revise={counts.get('revise', 0)} "
        f"keep={counts.get('keep', 0)} out={Path(args.out).name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
