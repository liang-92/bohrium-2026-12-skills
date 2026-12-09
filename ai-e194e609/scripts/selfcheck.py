# -*- coding: utf-8 -*-
"""Strict, standard-library self-check for ai-e194e609 outputs."""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import sys
import tempfile
from typing import Any, Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assemble  # noqa: E402
import common  # noqa: E402

FIELDS = common.FIDELITY_KEYS
STATUS = common.STATUS
SELFTEST_PASS = 0


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _targets_from_doc(doc: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    obj = _dict(doc)
    return ([x for x in _list(obj.get("targets")) if isinstance(x, dict)],
            [x for x in _list(obj.get("locked")) if isinstance(x, dict)])


def check_result(result: Any, expected_doc: Any = None) -> List[Tuple[str, bool, str]]:
    rows: List[Tuple[str, bool, str]] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        rows.append((name, bool(ok), detail))

    add("result_is_object", isinstance(result, dict), "顶层不是对象")
    if not isinstance(result, dict):
        return rows
    add("status_valid", result.get("status") in STATUS, "status=%r" % result.get("status"))
    add("case_id", bool(common.text(result.get("case_id")).strip()), "case_id 为空")
    add("outer_fields", all(k in result for k in
                            ("case_id", "result", "evidence", "status", "uncertainties")),
        "缺统一外层字段")
    rs = _dict(result.get("result"))
    add("result_object", isinstance(result.get("result"), dict), "result 不是对象")
    replacements = [x for x in _list(rs.get("replacements")) if isinstance(x, dict)]
    checklist = [x for x in _list(result.get("checklist") or rs.get("checklist"))
                 if isinstance(x, dict)]
    expected, locked = _targets_from_doc(expected_doc) if expected_doc is not None else ([], [])
    if not expected:
        # Without an extraction file, still require non-empty, unique targets.
        expected = [{"target_id": r.get("target_id"), "paragraph_id": r.get("paragraph_id"),
                     "original": r.get("original")} for r in replacements]
    exp_ids = [common.text(x.get("target_id")).upper() for x in expected]
    got_ids = [common.text(x.get("target_id")).upper() for x in replacements]
    add("target_count", len(got_ids) == len(exp_ids),
        "expected=%d got=%d" % (len(exp_ids), len(got_ids)))
    add("target_ids", sorted(got_ids) == sorted(exp_ids) and len(got_ids) == len(set(got_ids)),
        "expected=%s got=%s" % (exp_ids, got_ids))
    add("checklist_count", len(checklist) == len(exp_ids),
        "expected=%d got=%d" % (len(exp_ids), len(checklist)))

    by_id = {common.text(r.get("target_id")).upper(): r for r in replacements}
    expected_by_id = {common.text(t.get("target_id")).upper(): t for t in expected}
    for tid in exp_ids:
        r = by_id.get(tid, {})
        t = expected_by_id.get(tid, {})
        original = common.text(r.get("original"))
        replacement = common.text(r.get("replacement"))
        add("replacement_%s" % tid, bool(replacement.strip()), "替换文本为空")
        add("label_%s" % tid,
            bool(re.match(r"^\s*" + re.escape(tid) + r"(?=\s|[:：、.．,，;；]|$)", replacement, re.I)),
            "替换稿未以目标编号开头")
        body = re.sub(r"^\s*" + re.escape(tid) + r"(?=\s|[:：、.．,，;；]|$)", "",
                      replacement, count=1, flags=re.I).strip(" \t:：、.．,，;；")
        add("body_%s" % tid, len(body) >= 2, "编号标签后的正文过短")
        add("original_%s" % tid,
            not t.get("original") or common.canon(original) == common.canon(t.get("original")),
            "改写记录的 original 与提取结果不符")
        add("paragraph_%s" % tid,
            not t.get("paragraph_id") or common.text(r.get("paragraph_id")) == common.text(t.get("paragraph_id")),
            "paragraph_id 不符")
        add("reason_%s" % tid,
            len(common.text(r.get("reason")).strip()) >= 4 and
            not common.is_generic_text(r.get("reason")),
            "改写理由为空/过短/过于笼统")
        missing_n = common.missing_multiset(common.numbers(original), common.numbers(replacement))
        missing_c = common.missing_multiset(common.citations(original), common.citations(replacement))
        missing_g = common.missing_multiset(common.negations(original), common.negations(replacement))
        add("numbers_%s" % tid, not missing_n, "数字丢失: %s" % missing_n)
        add("citations_%s" % tid, not missing_c, "引文丢失: %s" % missing_c)
        add("negations_%s" % tid, not missing_g, "否定/限定丢失: %s" % missing_g)
        missing_u = common.missing_multiset(common.measures(original), common.measures(replacement))
        added_u = common.added_multiset(common.measures(original), common.measures(replacement))
        add("units_%s" % tid, not missing_u and not added_u,
            "单位漂移: missing=%s added=%s" % (missing_u, added_u))
        plan_orig = common.plan_markers(original)
        plan_repl = common.plan_markers(replacement)
        lost_plan = plan_orig if plan_orig and not plan_repl else []
        added_plan = plan_repl if plan_repl and not plan_orig else []
        add("plan_%s" % tid, not lost_plan and not added_plan,
            "计划态丢失/新增: lost=%s added=%s" % (lost_plan, added_plan))
        added_done = sorted(set(common.done_markers(replacement)) - set(common.done_markers(original)))
        add("done_%s" % tid, not added_done, "完成态新增: %s" % added_done)
        add("status_drift_%s" % tid, not common.status_drift(original, replacement),
            "计划态被写成完成态: %s" % common.status_drift(original, replacement))
        add("strength_drift_%s" % tid, not common.strength_drift(original, replacement),
            "弱论断被升级为强论断: %s" % common.strength_drift(original, replacement))
        cit_ctx = common.citation_context_issues(original, replacement)
        add("citation_context_%s" % tid, not cit_ctx, "引文落点变化: %s" % cit_ctx)
        added_neg = sorted((set(common.negations(replacement)) - set(common.negations(original)))
                           & {"不", "未", "无", "没有", "不能", "无法", "并非"})
        add("negations_added_%s" % tid, not added_neg, "新增强否定: %s" % added_neg)
        d_orig = common.direction_markers(original)
        d_repl = common.direction_markers(replacement)
        direction_bad = []
        if d_orig["+"] and not d_repl["+"]:
            direction_bad.append("positive_lost")
        if d_orig["-"] and not d_repl["-"]:
            direction_bad.append("negative_lost")
        if d_repl["+"] and not d_orig["+"]:
            direction_bad.append("positive_added")
        if d_repl["-"] and not d_orig["-"]:
            direction_bad.append("negative_added")
        add("direction_%s" % tid, not direction_bad, "方向漂移: %s" % direction_bad)
        add("causal_added_%s" % tid,
            not (set(common.causal_markers(replacement)) - set(common.causal_markers(original))),
            "新增因果: %s" % sorted(set(common.causal_markers(replacement)) - set(common.causal_markers(original))))
        add("generalization_added_%s" % tid,
            not (set(common.generalization_markers(replacement)) - set(common.generalization_markers(original))),
            "新增普遍化: %s" % sorted(set(common.generalization_markers(replacement)) - set(common.generalization_markers(original))))
        add("design_%s" % tid, not common.design_terms_lost(original, replacement),
            "设计限定丢失: %s" % common.design_terms_lost(original, replacement))
        stage = common.stage_checks(original, replacement)
        add("stage_%s" % tid, not stage, "阶段/顺序漂移: %s" % stage)
        evid = common.evidence_identity_issues(original, replacement)
        add("evidence_identity_%s" % tid, not evid, "证据身份漂移: %s" % evid)
        term = common.terminology_issues(original, replacement)
        add("terminology_%s" % tid, not term, "术语/基准漂移: %s" % term)
        add("shallow_%s" % tid, not common.shallow_edit(original, replacement),
            "相似度过高但只做标点/同义词替换: %.3f" % common.similarity(original, replacement))
        if common.canon(original) == common.canon(replacement) and not r.get("unchanged_justified"):
            add("no_change_%s" % tid, False, "替换稿与原文相同但未声明 unchanged_justified")
        if r.get("unchanged_justified") and common.canon(original) != common.canon(replacement):
            add("unchanged_but_changed_%s" % tid, False,
                "声明 unchanged_justified 但替换稿与原文不同")
        fidelity = _dict(r.get("fidelity"))
        for key in FIELDS:
            item = _dict(fidelity.get(key))
            st = common.text(item.get("status")).lower()
            note = common.text(item.get("note")).strip()
            add("fidelity_%s_%s" % (tid, key),
                st in ("kept", "not_applicable", "na") and len(note) >= 4
                and not common.is_generic_text(note),
                "%s status=%r note=%r" % (key, st, note))

    # Locked paragraphs must be present and byte-identical after canonicalisation.
    para_map = {common.text(p.get("paragraph_id")): p
                for p in _list(rs.get("paragraphs")) if isinstance(p, dict)}
    for p in locked:
        pid = common.text(p.get("paragraph_id"))
        got = para_map.get(pid)
        add("locked_%s" % pid,
            isinstance(got, dict) and not got.get("edited")
            and common.canon(got.get("text")) == common.canon(p.get("text")),
            "锁定段缺失或被改")
    add("locked_flag", rs.get("locked_unchanged") is True, "locked_unchanged 非 true")

    unchanged = [r for r in replacements if r.get("unchanged_justified")]
    add("unchanged_count", len(unchanged) <= 1,
        "原样保留 %d 段；只允许 C01 E01 一段" % len(unchanged))
    unchanged_ids = [common.text(r.get("target_id")).upper() for r in unchanged]
    result_case = common.normalize_case_id(result.get("case_id"))
    add("unchanged_allowed",
        all(result_case == "C01" and tid == "E01" for tid in unchanged_ids),
        "原样保留只允许 C01 E01；实际 case=%s targets=%s" % (result_case, unchanged_ids))
    repeated = assemble._note_repeats(replacements)
    add("note_repeat", not repeated, "同一 note 在 ≥3 处复用: %s" % repeated[:3])

    # Success claims must not coexist with a non-empty issue list.
    issues = [x for x in _list(result.get("issues")) if isinstance(x, dict)]
    if result.get("status") == "success":
        add("success_no_issues", not issues,
            "success 但 issues=%s" % [x.get("code") for x in issues][:8])
        bad_rows = [r.get("target_id") for r in replacements if r.get("status") != "ok"]
        add("success_replacements", not bad_rows, "非 ok 替换: %s" % bad_rows)
        blocking = [u for u in _list(result.get("uncertainties"))
                    if common.uncertainty_level(u) == "blocking"]
        add("success_no_blocking_uncertainty", not blocking,
            "success 但有 blocking 不确定性: %s" % blocking[:3])
    add("evidence_count", len([x for x in _list(result.get("evidence"))
                               if isinstance(x, dict)]) >= len(exp_ids),
        "evidence 少")
    add("checklist_fields", all(all(k in row for k in FIELDS) for row in checklist),
        "核对表缺字段")
    return rows


def _fixture_dir(fixtures_dir: str = "") -> str:
    if fixtures_dir:
        return os.path.join(fixtures_dir, "C01")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "examples", "C01")


def _fixture_result(tmp: str, fixtures_dir: str = ""):
    src = _fixture_dir(fixtures_dir)
    needed = ("manuscript.json", "rewrites.json")
    if not all(os.path.isfile(os.path.join(src, name)) for name in needed):
        return None
    work = os.path.join(tmp, "work")
    out = os.path.join(tmp, "out")
    os.makedirs(work, exist_ok=True)
    for name in needed:
        shutil.copyfile(os.path.join(src, name), os.path.join(work, name))
    targets_src = os.path.join(src, "targets.json")
    if os.path.isfile(targets_src):
        shutil.copyfile(targets_src, os.path.join(work, "targets.json"))
    else:
        common.write_json(
            os.path.join(work, "targets.json"),
            common.targets_from_manuscript(common.read_json(os.path.join(src, "manuscript.json"), {})),
        )
    case = os.path.join(src, "case.json")
    result = assemble.build_result(work, out, case, src)
    return result, common.read_json(os.path.join(work, "targets.json"), {})


def _selftest(fixtures_dir: str = "") -> int:
    rows: List[Tuple[str, bool, str]] = []
    tmp = tempfile.mkdtemp(prefix="ai194-selfcheck-")
    fixture = _fixture_result(tmp, fixtures_dir)
    if fixture is None:
        print("SELFTEST skipped: no fixture answers; pass --fixtures <dir>")
        return 0
    baseline, targets = fixture
    baseline_rows = check_result(baseline, targets)
    failed = [r for r in baseline_rows if not r[1]]
    rows.append(("baseline", not failed,
                 "baseline failures=%s" % [r[0] for r in failed][:8]))
    if failed:
        for name, ok, detail in baseline_rows:
            if not ok:
                print("FAIL %-28s %s" % (name, detail))

    def mutate(name: str, callback) -> None:
        data = copy.deepcopy(baseline)
        callback(data)
        bad = [r for r in check_result(data, targets) if not r[1]]
        rows.append((name, bool(bad), "应失败但通过了" if not bad else "detected:%s" % bad[0][0]))

    mutate("missing_target", lambda d: d["result"]["replacements"].pop())
    mutate("extra_target", lambda d: d["result"]["replacements"].append(
        {"target_id": "E99", "paragraph_id": "P9999", "original": "x",
         "replacement": "y", "reason": "x", "fidelity": {}}))
    mutate("empty_replacement", lambda d: d["result"]["replacements"][0].update({"replacement": ""}))
    mutate("number_lost", lambda d: d["result"]["replacements"][1].update(
        {"replacement": d["result"]["replacements"][1]["replacement"].replace("42", "")}))
    mutate("citation_lost", lambda d: d["result"]["replacements"][3].update(
        {"replacement": d["result"]["replacements"][3]["replacement"].replace("[1]", "")}))
    mutate("fidelity_changed", lambda d: d["result"]["replacements"][0]["fidelity"]["facts"].update(
        {"status": "changed"}))
    mutate("locked_edited", lambda d: next(
        p for p in d["result"]["paragraphs"] if not p.get("edited")).update({"edited": True}))
    mutate("success_with_issue", lambda d: d.update({"status": "success", "issues": [
        {"target_id": "E01", "code": "number_missing"}]}))
    mutate("missing_checklist", lambda d: (d.update({"checklist": []}),
                                            d["result"].update({"checklist": []})))
    mutate("unit_lost", lambda d: d["result"]["replacements"][2].update(
        {"replacement": d["result"]["replacements"][2]["replacement"].replace("8 m/s", "8")}))
    mutate("plan_lost", lambda d: d["result"]["replacements"][7].update(
        {"replacement": d["result"]["replacements"][7]["replacement"].replace("尚需", "")}))
    mutate("done_added", lambda d: d["result"]["replacements"][4].update(
        {"replacement": d["result"]["replacements"][4]["replacement"] + " 已完成"}))
    mutate("citation_moved", lambda d: d["result"]["replacements"][3].update(
        {"replacement": "E04 该研究为单中心、非随机设计[1]，不能据此推断因果关系；既有研究报告了类似趋势。"}))
    mutate("unchanged_all", lambda d: d["result"]["replacements"][1].update(
        {"replacement": d["result"]["replacements"][1]["original"],
         "unchanged_justified": True, "unchanged_reason_code": "test"}))
    mutate("note_repeat", lambda d: [d["result"]["replacements"][i]["fidelity"]["facts"].update(
        {"note": "同一条泛化备注用于测试"}) for i in range(3)])
    mutate("blocking_unc", lambda d: d["uncertainties"].append(
        {"code": "multi_target", "blocking": True}))
    mutate("direction_added", lambda d: d["result"]["replacements"][6].update(
        {"replacement": d["result"]["replacements"][6]["replacement"] + " 降低"}))
    mutate("causal_added", lambda d: d["result"]["replacements"][6].update(
        {"replacement": d["result"]["replacements"][6]["replacement"] + " 导致"}))
    mutate("generalization_added", lambda d: d["result"]["replacements"][1].update(
        {"replacement": d["result"]["replacements"][1]["replacement"] + " 所有"}))

    print("SELFTEST pass=%d fail=%d" % (
        len([r for r in rows if r[1]]), len([r for r in rows if not r[1]])))
    for name, ok, detail in rows:
        print("%s %-24s %s" % ("PASS" if ok else "FAIL", name, detail))
    return 0 if all(r[1] for r in rows) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="")
    ap.add_argument("--targets", default="")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--fixtures", default="",
                    help="包外夹具目录；examples 不再携带预制答案时用于自测")
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest(args.fixtures)
    if not args.result or not os.path.isfile(args.result):
        print("FAIL result_not_found: %s" % args.result)
        return 1
    result = common.read_json(args.result, {})
    targets = common.read_json(args.targets, {}) if args.targets and os.path.isfile(args.targets) else None
    rows = check_result(result, targets)
    failed = [r for r in rows if not r[1]]
    print("SUMMARY pass=%d fail=%d" % (len(rows) - len(failed), len(failed)))
    for name, ok, detail in rows:
        if not ok:
            print("FAIL %-28s %s" % (name, detail))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
