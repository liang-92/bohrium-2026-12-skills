# -*- coding: utf-8 -*-
"""Independent verification gate for a fidelity-rewrite result.

The gate is intentionally small and deterministic.  It is not a second
assembler: it reads the produced result and checks the invariants that matter
for delivery, including the two state gates that are easy to miss:

* ``STATUS_DRIFT``: a plan/uncertain statement was turned into a completed one
  (拟/将/待 -> 已/已完成/已实施);
* ``STRENGTH_DRIFT``: a weak claim was upgraded (较明显/倾向/可能 -> 显著/明显/证实).

Twenty aggregate checks are reported, followed by six mutation controls.  The
mutation controls mutate a known-good result in memory, so a green run proves
the gate fails when it should, not merely that the example is clean.
"""
from __future__ import annotations

import argparse
import copy
import os
import re
import shutil
import sys
import tempfile
from typing import Any, Callable, Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assemble  # noqa: E402
import common  # noqa: E402

CHECK_NAMES = [
    "result_is_object",
    "status_valid",
    "case_id_present",
    "outer_fields",
    "result_payload",
    "target_count",
    "target_ids_unique",
    "checklist_count",
    "replacement_nonempty",
    "replacement_label",
    "original_matches",
    "paragraph_ids",
    "reason_present",
    "fidelity_complete",
    "numbers_units",
    "citations_negations",
    "status_drift",
    "strength_drift",
    "direction_causal",
    "locked_unchanged",
]

MUTATIONS = [
    "MUT-number",
    "MUT-citation",
    "MUT-direction",
    "MUT-plan",
    "MUT-strength",
    "MUT-causal",
]

MUTATION_CHECK = {
    "MUT-number": "numbers_units",
    "MUT-citation": "citations_negations",
    "MUT-direction": "direction_causal",
    "MUT-plan": "status_drift",
    "MUT-strength": "strength_drift",
    "MUT-causal": "direction_causal",
}


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _targets(doc: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    obj = _dict(doc)
    return ([x for x in _list(obj.get("targets")) if isinstance(x, dict)],
            [x for x in _list(obj.get("locked")) if isinstance(x, dict)])


def _replacement_rows(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [x for x in _list(_dict(result.get("result")).get("replacements"))
            if isinstance(x, dict)]


def _checklist_rows(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = _list(result.get("checklist"))
    if not rows:
        rows = _list(_dict(result.get("result")).get("checklist"))
    return [x for x in rows if isinstance(x, dict)]


def _failed(rows: List[Tuple[str, bool, str]], names: List[str]) -> List[str]:
    return [name for name, ok, _ in rows if name in names and not ok]


def _add(rows: List[Tuple[str, bool, str]], name: str, ok: bool, detail: str = "") -> None:
    rows.append((name, bool(ok), detail))


def check_result(result: Any, expected_doc: Any = None) -> List[Tuple[str, bool, str]]:
    """Run exactly the twenty aggregate checks in ``CHECK_NAMES``."""
    rows: List[Tuple[str, bool, str]] = []
    if not isinstance(result, dict):
        _add(rows, "result_is_object", False, "顶层不是对象")
        for name in CHECK_NAMES[1:]:
            _add(rows, name, False, "顶层不是对象，无法检查")
        return rows
    _add(rows, "result_is_object", True)
    _add(rows, "status_valid", result.get("status") in common.STATUS,
         "status=%r" % result.get("status"))
    _add(rows, "case_id_present", bool(common.text(result.get("case_id")).strip()),
         "case_id 为空")
    _add(rows, "outer_fields",
         all(k in result for k in ("case_id", "result", "evidence", "status", "uncertainties")),
         "缺统一外层字段")
    payload = result.get("result")
    _add(rows, "result_payload", isinstance(payload, dict), "result 不是对象")

    replacements = _replacement_rows(result)
    checklist = _checklist_rows(result)
    expected, locked = _targets(expected_doc) if expected_doc is not None else ([], [])
    expected_ids = [common.text(x.get("target_id")).upper() for x in expected]
    got_ids = [common.text(x.get("target_id")).upper() for x in replacements]
    if not expected:
        expected_ids = list(got_ids)
    _add(rows, "target_count",
         bool(expected_ids) and len(got_ids) == len(expected_ids),
         "expected=%d got=%d" % (len(expected_ids), len(got_ids)))
    _add(rows, "target_ids_unique",
         bool(got_ids) and len(got_ids) == len(set(got_ids)) and
         (not expected_ids or sorted(got_ids) == sorted(expected_ids)),
         "expected=%s got=%s" % (expected_ids, got_ids))
    _add(rows, "checklist_count", len(checklist) == len(expected_ids),
         "expected=%d got=%d" % (len(expected_ids), len(checklist)))

    _add(rows, "replacement_nonempty",
         bool(replacements) and all(common.text(r.get("replacement")).strip() for r in replacements),
         "存在空替换稿")
    labels_ok, reasons_ok, fidelity_ok = True, True, True
    original_ok, paragraph_ok = True, True
    number_ok, citation_ok = True, True
    status_ok, strength_ok, direction_ok = True, True, True

    target_by_id = {common.text(t.get("target_id")).upper(): t for t in expected}
    for row in replacements:
        tid = common.text(row.get("target_id")).upper()
        original = common.text(row.get("original"))
        replacement = common.text(row.get("replacement"))
        target = target_by_id.get(tid, {})
        label = bool(re.match(r"^\s*" + re.escape(tid) + r"(?=\s|[:：、.．,，;；]|$)",
                              replacement, re.I)) if tid else False
        body = re.sub(r"^\s*" + re.escape(tid) + r"(?=\s|[:：、.．,，;；]|$)", "",
                      replacement, count=1, flags=re.I).strip(" \t:：、.．,，;；") if tid else ""
        if not label or len(body) < 2:
            labels_ok = False
        if len(common.text(row.get("reason")).strip()) < 4 or \
                common.is_generic_text(row.get("reason")):
            reasons_ok = False
        if target.get("original") and common.canon(original) != common.canon(target.get("original")):
            original_ok = False
        if target.get("paragraph_id") and common.text(row.get("paragraph_id")) != \
                common.text(target.get("paragraph_id")):
            paragraph_ok = False
        fidelity = _dict(row.get("fidelity"))
        for key in common.FIDELITY_KEYS:
            item = _dict(fidelity.get(key))
            status = common.text(item.get("status")).lower()
            note = common.text(item.get("note")).strip()
            if status not in ("kept", "not_applicable", "na", "unchanged") or \
                    len(note) < 4 or common.is_generic_text(note):
                fidelity_ok = False
                break
        if common.missing_multiset(common.numbers(original), common.numbers(replacement)) or \
                common.added_multiset(common.numbers(original), common.numbers(replacement)) or \
                common.missing_multiset(common.measures(original), common.measures(replacement)) or \
                common.added_multiset(common.measures(original), common.measures(replacement)):
            number_ok = False
        if common.missing_multiset(common.citations(original), common.citations(replacement)) or \
                common.added_multiset(common.citations(original), common.citations(replacement)) or \
                common.missing_multiset(common.negations(original), common.negations(replacement)):
            citation_ok = False
        if common.status_drift(original, replacement):
            status_ok = False
        if common.strength_drift(original, replacement):
            strength_ok = False
        d_orig = common.direction_markers(original)
        d_repl = common.direction_markers(replacement)
        if (d_orig["+"] and not d_repl["+"]) or (d_orig["-"] and not d_repl["-"]) or \
                (d_repl["+"] and not d_orig["+"]) or (d_repl["-"] and not d_orig["-"]):
            direction_ok = False
        if set(common.causal_markers(replacement)) - set(common.causal_markers(original)):
            direction_ok = False
        if set(common.generalization_markers(replacement)) - set(common.generalization_markers(original)):
            direction_ok = False
        if common.design_terms_lost(original, replacement) or common.stage_checks(original, replacement) or \
                common.evidence_identity_issues(original, replacement) or \
                common.terminology_issues(original, replacement):
            direction_ok = False

    _add(rows, "replacement_label", labels_ok and bool(replacements), "编号标签或正文长度不合格")
    _add(rows, "original_matches", original_ok, "original 与提取目标不一致")
    _add(rows, "paragraph_ids", paragraph_ok, "paragraph_id 与提取目标不一致")
    _add(rows, "reason_present", reasons_ok and bool(replacements), "reason 为空/过短/过于笼统")
    _add(rows, "fidelity_complete", fidelity_ok and bool(replacements), "五项 fidelity 不完整")
    _add(rows, "numbers_units", number_ok and bool(replacements), "数字或单位漂移")
    _add(rows, "citations_negations", citation_ok and bool(replacements), "引文或否定漂移")
    _add(rows, "status_drift", status_ok and bool(replacements), "计划态被写成完成态")
    _add(rows, "strength_drift", strength_ok and bool(replacements), "弱论断被升级为强论断")
    _add(rows, "direction_causal", direction_ok and bool(replacements), "方向、因果、设计或术语边界漂移")

    paragraph_map = {common.text(p.get("paragraph_id")): p
                     for p in _list(_dict(payload).get("paragraphs")) if isinstance(p, dict)}
    locked_ok = _dict(payload).get("locked_unchanged") is True
    for item in locked:
        pid = common.text(item.get("paragraph_id"))
        got = paragraph_map.get(pid)
        if not isinstance(got, dict) or got.get("edited") or \
                common.canon(got.get("text")) != common.canon(item.get("text")):
            locked_ok = False
            break
    _add(rows, "locked_unchanged", locked_ok, "锁定段缺失、被标 edited 或文本改变")
    return rows


def _number_mutation(result: Dict[str, Any]) -> str:
    for row in _replacement_rows(result):
        original = common.text(row.get("original"))
        replacement = common.text(row.get("replacement"))
        orig_numbers = set(common.numbers(original))
        for match in common.NUM_RE.finditer(replacement):
            if match.group(0) in orig_numbers:
                row["replacement"] = replacement[:match.start()] + "999" + replacement[match.end():]
                return common.text(row.get("target_id"))
    raise AssertionError("没有可变的数字")


def _citation_mutation(result: Dict[str, Any]) -> str:
    for row in _replacement_rows(result):
        replacement = common.text(row.get("replacement"))
        original = common.text(row.get("original"))
        for match in common.CITATION_RE.finditer(replacement):
            if match.group(0) in original:
                row["replacement"] = replacement[:match.start()] + replacement[match.end():]
                return common.text(row.get("target_id"))
    raise AssertionError("没有可变的引文")


def _direction_mutation(result: Dict[str, Any]) -> str:
    opposites = {
        "提高": "降低", "提升": "降低", "增加": "减少", "上升": "下降", "升高": "降低",
        "正相关": "负相关", "正向": "负向", "增强": "减弱", "促进": "抑制",
        "降低": "提高", "减少": "增加", "下降": "上升", "负相关": "正相关",
        "负向": "正向", "减弱": "增强", "抑制": "促进",
    }
    for row in _replacement_rows(result):
        replacement = common.text(row.get("replacement"))
        original = common.text(row.get("original"))
        for token in common.DIRECTION_RE.findall(replacement):
            if token in original and token in opposites:
                row["replacement"] = replacement.replace(token, opposites[token], 1)
                return common.text(row.get("target_id"))
    raise AssertionError("没有可变的方向词")


def _plan_mutation(result: Dict[str, Any]) -> str:
    for row in _replacement_rows(result):
        replacement = common.text(row.get("replacement"))
        if "拟" in replacement:
            candidate = replacement.replace("拟", "已完成", 1)
            if common.status_drift(row.get("original"), candidate):
                row["replacement"] = candidate
                return common.text(row.get("target_id"))
        for marker in common.plan_markers(row.get("original")):
            if marker and marker in replacement:
                candidate = replacement.replace(marker, "已完成", 1)
                if common.status_drift(row.get("original"), candidate):
                    row["replacement"] = candidate
                    return common.text(row.get("target_id"))
    raise AssertionError("没有可变的计划态")


def _strength_mutation(result: Dict[str, Any]) -> str:
    for row in _replacement_rows(result):
        replacement = common.text(row.get("replacement"))
        for weak in common._strength_hits(replacement, common.WEAK_STRENGTH_RE):
            candidate = replacement.replace(weak, "显著", 1)
            if common.strength_drift(row.get("original"), candidate):
                row["replacement"] = candidate
                return common.text(row.get("target_id"))
    raise AssertionError("没有可变的力度词")


def _causal_mutation(result: Dict[str, Any]) -> str:
    for row in _replacement_rows(result):
        replacement = common.text(row.get("replacement"))
        original = common.text(row.get("original"))
        if not common.causal_markers(replacement):
            row["replacement"] = replacement.rstrip() + " 导致该差异。"
            return common.text(row.get("target_id"))
    raise AssertionError("没有可新增因果的行")


def _mutate(result: Dict[str, Any], name: str) -> str:
    funcs: Dict[str, Callable[[Dict[str, Any]], str]] = {
        "MUT-number": _number_mutation,
        "MUT-citation": _citation_mutation,
        "MUT-direction": _direction_mutation,
        "MUT-plan": _plan_mutation,
        "MUT-strength": _strength_mutation,
        "MUT-causal": _causal_mutation,
    }
    return funcs[name](result)


def run_mutations(result: Dict[str, Any], expected_doc: Any = None) -> List[Tuple[str, bool, str]]:
    rows: List[Tuple[str, bool, str]] = []
    for name in MUTATIONS:
        data = copy.deepcopy(result)
        try:
            tid = _mutate(data, name)
            checks = check_result(data, expected_doc)
            failed = _failed(checks, [MUTATION_CHECK[name]])
            rows.append((name, bool(failed),
                         "target=%s detect=%s" % (tid, ",".join(failed) or "NONE")))
        except Exception as exc:  # noqa: BLE001 - report the mutation harness failure
            rows.append((name, False, "mutation error: %s" % exc))
    return rows


def _fixture_result(case: str = "C01", fixtures_dir: str = ""):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = os.path.join(fixtures_dir, case) if fixtures_dir else \
        os.path.join(root, "examples", case)
    needed = ("manuscript.json", "rewrites.json")
    if not all(os.path.isfile(os.path.join(src, name)) for name in needed):
        return None
    tmp = tempfile.mkdtemp(prefix="ai194-verify-")
    work = os.path.join(tmp, "work")
    out = os.path.join(tmp, "out")
    os.makedirs(work, exist_ok=True)
    for filename in needed:
        shutil.copyfile(os.path.join(src, filename), os.path.join(work, filename))
    targets_src = os.path.join(src, "targets.json")
    if os.path.isfile(targets_src):
        shutil.copyfile(targets_src, os.path.join(work, "targets.json"))
    else:
        common.write_json(
            os.path.join(work, "targets.json"),
            common.targets_from_manuscript(common.read_json(os.path.join(src, "manuscript.json"), {})),
        )
    case_file = os.path.join(src, "case.json")
    result = assemble.build_result(work, out, case_file, src)
    targets = common.read_json(os.path.join(work, "targets.json"), {})
    return result, targets, tmp


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", default="")
    parser.add_argument("--targets", default="")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--fixtures", default="",
                        help="包外夹具目录；examples 不再携带预制答案时用于自测")
    args = parser.parse_args(argv)

    if args.selftest:
        fixture = _fixture_result("C01", args.fixtures)
        if fixture is None:
            print("CHECKS skipped")
            print("MUTATIONS skipped")
            print("SELFTEST skipped: no fixture answers; pass --fixtures <dir>")
            return 0
        result, targets, tmp = fixture
        try:
            checks = check_result(result, targets)
            failed = [row for row in checks if not row[1]]
            print("CHECKS pass=%d fail=%d" % (len(checks) - len(failed), len(failed)))
            for name, ok, detail in checks:
                if not ok:
                    print("FAIL %-24s %s" % (name, detail))
            mutations = run_mutations(result, targets)
            bad_mut = [row for row in mutations if not row[1]]
            print("MUTATIONS pass=%d fail=%d" % (len(mutations) - len(bad_mut), len(bad_mut)))
            for name, ok, detail in mutations:
                print("%s %-16s %s" % ("PASS" if ok else "FAIL", name, detail))
            return 0 if not failed and not bad_mut else 1
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    if not args.result or not os.path.isfile(args.result):
        print("FAIL result_not_found: %s" % args.result)
        return 1
    result = common.read_json(args.result, {})
    targets = common.read_json(args.targets, {}) if args.targets and os.path.isfile(args.targets) else None
    checks = check_result(result, targets)
    failed = [row for row in checks if not row[1]]
    print("VERIFY pass=%d fail=%d status=%s" % (
        len(checks) - len(failed), len(failed), common.text(result.get("status")) if isinstance(result, dict) else "invalid"))
    for name, ok, detail in checks:
        if not ok:
            print("FAIL %-24s %s" % (name, detail))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
