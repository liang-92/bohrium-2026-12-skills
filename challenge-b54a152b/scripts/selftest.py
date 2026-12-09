"""Regression suite for the discussion-drafting skill.

Runs the three synthetic fixtures twice, compares their deterministic digest,
then applies seventeen verification gates, including the negative-result
direction gate and the locked-text gate. Exits non-zero on the first failed
expectation.
"""

import json
import os
import shutil
import sys
import tempfile

import parse_case
import plan as planner
import render
import run_all
import selfcheck
import verify
import hedges
from common import digest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXAMPLES = os.path.join(ROOT, "examples")

FIXTURES = [
    ("case-01-basic", "partial"),
    ("case-02-advanced", "partial"),
    ("case-03-challenge", "partial"),
]

# Keep the documented count and the executable count locked together. 15
# mutations plus the two special gates (causal upgrade, locked text) = 17.
GATE_TOTAL = 17


def _run(name, tmp, suffix=""):
    out = os.path.join(tmp, name + suffix, "out")
    work = os.path.join(tmp, name + suffix, "work")
    code = run_all.run(os.path.join(EXAMPLES, name), work, out, None)
    path = os.path.join(out, "result.json")
    if code not in (0, 1) or not os.path.exists(path):
        raise AssertionError("%s: runner failed with code %s" % (name, code))
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle), path


def _has(problems, code):
    return any(problem.get("code") == code for problem in problems)


def _ledger_failures(name, result, out_dir):
    """The hedge ledger must be complete, traceable and consistent with the body."""
    failures = []
    ledger = result.get("hedge_ledger") or []
    body = (result.get("main_result") or {}).get("discussion", "")
    if not ledger:
        failures.append("%s: hedge_ledger is empty" % name)
        return failures
    required = ("id", "sentence_id", "section", "original", "verdict",
                "decision", "root_cause", "protected_fact", "limit_object",
                "strength", "claim_strength", "strength_basis", "claim", "basis")
    for entry in ledger:
        for key in required:
            if key not in entry:
                failures.append("%s: ledger entry %s missing %s" % (name, entry.get("id"), key))
                break
        if entry.get("verdict") not in ("keep", "merge", "delete"):
            failures.append("%s: ledger entry %s has bad verdict %s" % (
                name, entry.get("id"), entry.get("verdict")))
        if entry.get("decision") not in ("保留", "合并", "删除"):
            failures.append("%s: ledger entry %s has bad decision %s" % (
                name, entry.get("id"), entry.get("decision")))
        if entry.get("strength") not in ("必要", "重复", "无"):
            failures.append("%s: ledger entry %s has bad strength %s" % (
                name, entry.get("id"), entry.get("strength")))
        if entry.get("claim_strength") not in ("boundary_scope", "association_only", "descriptive_cautious", "duplicate", "none"):
            failures.append("%s: ledger entry %s has bad claim_strength %s" % (
                name, entry.get("id"), entry.get("claim_strength")))
        if not entry.get("limit_object") and entry.get("verdict") != "delete":
            failures.append("%s: ledger entry %s has no limit_object" % (name, entry.get("id")))
        if entry.get("verdict") in ("keep", "merge") and not entry.get("claim"):
            failures.append("%s: ledger entry %s has no corresponding claim" % (name, entry.get("id")))
        if entry.get("verdict") == "delete" and entry.get("claim"):
            failures.append("%s: deleted hedge %s has a protected claim" % (name, entry.get("id")))
        if entry.get("verdict") in ("merge", "delete") and entry.get("original") in body:
            failures.append("%s: removed hedge still in body: %s" % (name, entry.get("original")[:40]))
    keep_roots = [entry.get("root_cause") for entry in ledger
                  if entry.get("verdict") == "keep" and entry.get("root_cause")]
    if len(keep_roots) != len(set(keep_roots)):
        failures.append("%s: duplicate kept root causes: %s" % (name, keep_roots))
    for filename in ("hedge_ledger.json", "hedge_ledger.md"):
        if not os.path.exists(os.path.join(out_dir, filename)):
            failures.append("%s: %s not written" % (name, filename))
    md_path = os.path.join(out_dir, "hedge_ledger.md")
    if os.path.exists(md_path):
        with open(md_path, "r", encoding="utf-8") as handle:
            markdown = handle.read()
        for column in ("位置", "原句", "限定对象", "强度", "论断强度", "依据", "处理", "对应主张"):
            if column not in markdown:
                failures.append("%s: hedge ledger markdown missing column %s" % (name, column))
    if name == "case-01-basic":
        sample_keeps = [entry for entry in ledger
                        if entry.get("root_cause") == "sample_size" and entry.get("verdict") == "keep"]
        if len(sample_keeps) != 1:
            failures.append("case-01-basic: sample-size hedge was not kept exactly once")
        if "样本量84例" not in body:
            failures.append("case-01-basic: sample-size limitation missing from body")
    return failures


def main():
    failures = []
    tmp = tempfile.mkdtemp(prefix="discussion-drafting-selftest-")
    try:
        for name, expected_status in FIXTURES:
            first, path = _run(name, tmp)
            second, _ = _run(name, tmp, "-second")
            if digest(first.get("main_result", {}).get("discussion")) != digest(second.get("main_result", {}).get("discussion")):
                failures.append("%s: two runs are not identical" % name)
            if first.get("status") != expected_status:
                failures.append("%s: status %s, expected %s" % (name, first.get("status"), expected_status))
            if first.get("status_code") != "draft_missing":
                failures.append("%s: no-draft status_code %s, expected draft_missing" % (
                    name, first.get("status_code")))
            for field in ("case_id", "result", "evidence", "status", "uncertainties"):
                if field not in first:
                    failures.append("%s: top-level contract field missing: %s" % (name, field))
            if first.get("result") != (first.get("main_result") or {}).get("discussion"):
                failures.append("%s: top-level result is not discussion" % name)
            if first.get("uncertainties") != first.get("uncertainty"):
                failures.append("%s: top-level uncertainties is not uncertainty" % name)

            case = parse_case.load_case(os.path.join(EXAMPLES, name))
            problems, warnings, _counts = selfcheck.check(first, case)
            if problems:
                failures.append("%s: selfcheck problems: %s" % (name, problems[:3]))
            failures.extend(_ledger_failures(name, first, os.path.dirname(path)))

        # The synthetic fixtures use wider ranges to exercise the renderer.
        # The official task ranges are tighter, especially C02 (350-500).
        # Re-run each case under the official range so a max-overflow cannot
        # hide behind the synthetic 950-word ceiling.
        official_ranges = [
            ("case-01-basic", 350, 500),
            ("case-02-advanced", 350, 500),
            ("case-03-challenge", 500, 700),
        ]
        for name, low, high in official_ranges:
            case_dir = os.path.join(tmp, "official-range-" + name)
            os.makedirs(case_dir, exist_ok=True)
            with open(os.path.join(EXAMPLES, name, "input.json"), "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            payload.setdefault("style", {})["word_min"] = low
            payload["style"]["word_max"] = high
            with open(os.path.join(case_dir, "input.json"), "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
            out = os.path.join(tmp, "official-range-out-" + name)
            code = run_all.run(case_dir, os.path.join(tmp, "official-range-work-" + name), out, None)
            with open(os.path.join(out, "result.json"), "r", encoding="utf-8") as handle:
                result = json.load(handle)
            words = (result.get("main_result") or {}).get("word_count")
            if code != 0 or result.get("status") != "partial" or not (low <= words <= high):
                failures.append("%s: official range %s-%s not met: code=%s status=%s words=%s problems=%s" % (
                    name, low, high, code, result.get("status"), words,
                    [problem.get("code") for problem in (result.get("main_result") or {}).get("checks", {}).get("problems", [])][:3]))

        # Mutation gates: each mutation must be caught by verify.py.
        case = parse_case.load_case(os.path.join(EXAMPLES, "case-01-basic"))
        plan = planner.build(case)
        plan["case_path"] = case.get("case_path", "")
        good = render.render(plan)["text"]
        base = verify.verify(good, plan)
        if not base["ok"]:
            failures.append("baseline draft did not verify: %s" % base["problems"][:2])

        mutations = [
            ("limitation_missing", good.replace("单中心设计", ""), "limitation_missing"),
            ("open_as_defect", good.replace("长期心血管结局是否改善", "长期心血管结局是否改善？这是本研究的主要缺陷"), "open_question_as_defect"),
            ("separate_defect", good + "\n\n本研究存在未控制混杂因素的缺陷。", "open_question_as_defect"),
            ("finding_value", good.replace("−0.31%", "−0.32%"), "finding_missing"),
            ("finding_ci", good.replace("−0.52", "−0.53"), "finding_missing"),
            ("finding_direction", good.replace("较对照降低", "较对照升高"), "finding_missing"),
            ("negative_p", good.replace("p=0.42", "p=0.43"), "negative_missing"),
            ("negative_null", good.replace("未见显著差异", "有改善趋势").replace("未见差异", "有改善趋势"), "negative_missing"),
            # The exact failure mode: the negative sentence is inverted, but a
            # second "no difference" phrase remains elsewhere in the body.
            ("negative_contradiction", good.replace("未见显著差异", "显著改善", 1), "negative_contradiction"),
            ("table", good + "\n\n| 项目 | 值 |\n| --- | --- |", "table_out_of_scope"),
            ("heading", "## 讨论\n\n" + good, "section_out_of_scope"),
            ("heading_part", "## 方法部分\n\n" + good, "section_out_of_scope"),
            ("concession", good + "\n\n我们深感抱歉，本研究存在严重不足。", "unsupported_concession"),
            ("number", good + "\n\n样本量999例。", "number_not_in_source"),
            ("over", good + "\n\n" + "补充说明。" * 400, "word_count_over"),
        ]
        if len(mutations) + 2 != GATE_TOTAL:
            failures.append("gate count drifted: %d mutations + 2 special = %d, documented %d" % (
                len(mutations), len(mutations) + 2, GATE_TOTAL))
        for label, text, expected_code in mutations:
            result = verify.verify(text, plan)
            if not _has(result["problems"], expected_code):
                failures.append("mutation %s was not caught as %s: %s" % (label, expected_code, result["problems"][:3]))

        # Direction-only inversion: no "significant" word, but a null result is
        # rewritten as "lower than control (p=0.42)". This is the exact leak the
        # old negative gate missed; it is checked inside the same gate.
        direction_bad = good.replace("空腹血糖在两组间未见显著差异", "空腹血糖较对照降低", 1)
        direction_result = verify.verify(direction_bad, plan)
        if not _has(direction_result["problems"], "negative_contradiction"):
            failures.append("direction-only negative inversion was not caught as negative_contradiction: %s" % (
                direction_result["problems"][:3]))
        direction_raise = good.replace("空腹血糖在两组间未见显著差异", "空腹血糖较对照升高", 1)
        direction_raise_result = verify.verify(direction_raise, plan)
        if not _has(direction_raise_result["problems"], "negative_contradiction"):
            failures.append("direction-only raised inversion was not caught as negative_contradiction: %s" % (
                direction_raise_result["problems"][:3]))

        # A generic hedge with no record anchor must be classified as delete,
        # while a scope clause must be a population-scope qualifier.
        generic = hedges.build_ledger("本研究结论需谨慎解读。", plan, sections=[])
        if not generic or generic[0].get("verdict") != "delete":
            failures.append("generic hedge was not classified as delete: %s" % (generic and generic[0]))
        if generic and generic[0].get("protected_fact", {}).get("text"):
            failures.append("generic hedge was given a protected fact: %s" % generic[0].get("protected_fact"))
        if hedges.primary_root("结论适用于84名成年2型糖尿病患者。") != "population_scope":
            failures.append("conclusion scope clause was not classified as population_scope")

        # End-to-end --draft gate: an inverted negative result must be rejected,
        # fall back to the deterministic body, and say so in result.json.
        bad_marker = "空腹血糖较对照降低"
        bad_draft = good.replace("空腹血糖在两组间未见显著差异", bad_marker, 1)
        bad_draft_path = os.path.join(tmp, "bad-draft.md")
        with open(bad_draft_path, "w", encoding="utf-8") as handle:
            handle.write(bad_draft + "\n")
        reject_work = os.path.join(tmp, "reject-work")
        reject_out = os.path.join(tmp, "reject-out")
        reject_code = run_all.run(os.path.join(EXAMPLES, "case-01-basic"),
                                  reject_work, reject_out, bad_draft_path)
        with open(os.path.join(reject_out, "result.json"), "r", encoding="utf-8") as handle:
            rejected = json.load(handle)
        if reject_code != 0:
            failures.append("rejected-draft run returned %s, expected 0 with a successful deterministic body" % reject_code)
        if rejected.get("status") != "success" or rejected.get("status_code") != "complete_with_notes":
            failures.append("rejected draft did not produce a usable body: %s/%s" % (
                rejected.get("status"), rejected.get("status_code")))
        if rejected.get("draft_gate", {}).get("marker") != "rejected_draft":
            failures.append("rejected draft has no rejected_draft marker: %s" % rejected.get("draft_gate"))
        if not _has(rejected.get("draft_gate", {}).get("problems", []), "negative_contradiction"):
            failures.append("rejected draft does not report negative_contradiction: %s" % (
                rejected.get("draft_gate", {}).get("problems", [])[:2]))
        rejected_checks_path = os.path.join(reject_work, "rejected_checks.json")
        if not os.path.exists(os.path.join(reject_work, "rejected_draft.md")) or not os.path.exists(rejected_checks_path):
            failures.append("rejected draft was not archived in work")
        if bad_marker in (rejected.get("main_result") or {}).get("discussion", ""):
            failures.append("rejected draft text leaked into the final discussion")

        raise_marker = "空腹血糖较对照升高"
        raise_draft = good.replace("空腹血糖在两组间未见显著差异", raise_marker, 1)
        raise_draft_path = os.path.join(tmp, "raise-draft.md")
        with open(raise_draft_path, "w", encoding="utf-8") as handle:
            handle.write(raise_draft + "\n")
        raise_work = os.path.join(tmp, "raise-work")
        raise_out = os.path.join(tmp, "raise-out")
        raise_code = run_all.run(os.path.join(EXAMPLES, "case-01-basic"),
                                 raise_work, raise_out, raise_draft_path)
        with open(os.path.join(raise_out, "result.json"), "r", encoding="utf-8") as handle:
            raised = json.load(handle)
        if raise_code != 0 or (raised.get("status"), raised.get("status_code")) != ("success", "complete_with_notes"):
            failures.append("raised direction draft did not produce a usable body: code=%s status=%s/%s" % (
                raise_code, raised.get("status"), raised.get("status_code")))
        if not _has(raised.get("draft_gate", {}).get("problems", []), "negative_contradiction"):
            failures.append("raised direction draft does not report negative_contradiction: %s" % (
                raised.get("draft_gate", {}).get("problems", [])[:2]))
        if raise_marker in (raised.get("main_result") or {}).get("discussion", ""):
            failures.append("raised draft text leaked into the final discussion")

        for extra_case in ("case-02-advanced", "case-03-challenge"):
            extra = parse_case.load_case(os.path.join(EXAMPLES, extra_case))
            extra_plan = planner.build(extra)
            extra_plan["case_path"] = extra.get("case_path", "")
            extra_good = render.render(extra_plan)["text"]
            extra_bad = extra_good.replace("未见显著差异", "较对照降低", 1)
            extra_draft = os.path.join(tmp, extra_case + "-bad-draft.md")
            with open(extra_draft, "w", encoding="utf-8") as handle:
                handle.write(extra_bad + "\n")
            extra_out = os.path.join(tmp, extra_case + "-reject-out")
            extra_work = os.path.join(tmp, extra_case + "-reject-work")
            run_all.run(os.path.join(EXAMPLES, extra_case), extra_work, extra_out, extra_draft)
            with open(os.path.join(extra_out, "result.json"), "r", encoding="utf-8") as handle:
                extra_result = json.load(handle)
            if (extra_result.get("status"), extra_result.get("status_code")) != ("success", "complete_with_notes"):
                failures.append("%s: inverted negative result did not produce a usable body: %s/%s" % (
                    extra_case, extra_result.get("status"), extra_result.get("status_code")))
            if not _has(extra_result.get("draft_gate", {}).get("problems", []), "negative_contradiction"):
                failures.append("%s: inverted negative result was not tagged negative_contradiction" % extra_case)

        # Endpoint labels must follow the record: a primary negative result
        # must not be relabelled as a secondary endpoint.
        primary = render._endpoint_label({"outcomes": "主要终点为症状评分"}, "症状评分")
        secondary = render._endpoint_label({"outcomes": "主要终点为症状评分，次要终点为睡眠质量"}, "睡眠质量")
        if primary != "症状评分" or secondary != "次要终点睡眠质量":
            failures.append("endpoint label mismatch: primary=%r secondary=%r" % (primary, secondary))

        # Causal upgrade is checked on the cross-sectional case; an RCT may
        # legitimately use causal language about the intervention effect.
        case3 = parse_case.load_case(os.path.join(EXAMPLES, "case-03-challenge"))
        plan3 = planner.build(case3)
        plan3["case_path"] = case3.get("case_path", "")
        good3 = render.render(plan3)["text"]
        result3 = verify.verify(good3 + "\n\n维生素D导致抑郁。", plan3)
        if not _has(result3["problems"], "causal_upgrade"):
            failures.append("causal mutation was not caught: %s" % result3["problems"][:3])

        # Locked-text mutation uses C02.
        case2 = parse_case.load_case(os.path.join(EXAMPLES, "case-02-advanced"))
        plan2 = planner.build(case2)
        plan2["case_path"] = case2.get("case_path", "")
        good2 = render.render(plan2)["text"]
        locked = case2["locked"][0]["text"]
        result2 = verify.verify(good2.replace(locked, "伦理审批信息略。"), plan2)
        if not _has(result2["problems"], "locked_text_changed"):
            failures.append("locked-text mutation was not caught: %s" % result2["problems"][:3])

        # Official-style input: task text plus relative material files.
        material_dir = os.path.join(tmp, "material-case")
        material_files = os.path.join(material_dir, "materials")
        os.makedirs(material_files, exist_ok=True)
        with open(os.path.join(material_dir, "input.json"), "w", encoding="utf-8") as handle:
            json.dump({
                "case_id": "MAT",
                "task": "根据研究记录起草350—500字中文讨论，只输出完整正文。",
                "materials": ["materials/evidence.json", "materials/outline.md"],
            }, handle, ensure_ascii=False)
        with open(os.path.join(material_files, "evidence.json"), "w", encoding="utf-8") as handle:
            json.dump({
                "research_record": {
                    "research_question": "干预是否改善主要终点",
                    "design": "randomized controlled trial",
                    "population": "成人患者",
                    "sample_size": 84,
                    "findings": [
                        {"outcome": "主要指标", "direction": "decrease", "value": "-0.31%", "p_value": "0.004"},
                        {"outcome": "体重", "direction": "decrease", "value": "-2.1 vs -0.6 kg", "p_value": "0.010"},
                    ],
                    "negative_findings": [
                        {"outcome": "空腹血糖", "p_value": "0.42", "text": "空腹血糖未见显著差异"},
                    ],
                    "limitations": ["单中心设计", "样本量 84 例", "随访 12 周", "未校正基线差异"],
                },
            }, handle, ensure_ascii=False)
        with open(os.path.join(material_files, "outline.md"), "w", encoding="utf-8") as handle:
            handle.write("## 待核实\n- 长期心血管结局是否改善\n")
        material_out = os.path.join(tmp, "material-out")
        material_code = run_all.run(material_dir, os.path.join(tmp, "material-work"), material_out, None)
        with open(os.path.join(material_out, "result.json"), "r", encoding="utf-8") as handle:
            material = json.load(handle)
        if material_code == 2 or material.get("status") == "unable":
            failures.append("material-file case failed: code=%s status=%s/%s" % (
                material_code, material.get("status"), material.get("status_code")))
        if material.get("main_result", {}).get("word_range") != {"min": 350, "max": 500}:
            failures.append("material-file case word range not parsed from task: %s" % material.get("main_result", {}).get("word_range"))
        if material.get("main_result", {}).get("coverage", {}).get("findings", 0) < 1:
            failures.append("material-file case did not read evidence.json findings")

        # Inline materials: the public harness may embed the same record and
        # outline directly under input.json instead of writing a materials/
        # directory. Exercise dict, list[dict], and JSON-string shapes so a
        # missing branch cannot silently become an unable case.
        inline_record = {
            "research_question": "干预是否改善主要终点",
            "design": "randomized controlled trial",
            "population": "成人患者",
            "sample_size": 84,
            "findings": [
                {"outcome": "主要指标", "direction": "decrease", "value": "-0.31%", "p_value": "0.004"},
                {"outcome": "体重", "direction": "decrease", "value": "-2.1 vs -0.6 kg", "p_value": "0.010"},
            ],
            "negative_findings": [
                {"outcome": "空腹血糖", "p_value": "0.42", "text": "空腹血糖未见显著差异"},
            ],
            "limitations": ["单中心设计", "样本量 84 例", "随访 12 周", "未校正基线差异"],
        }
        inline_outline = "## 待核实\n- 长期心血管结局是否改善\n"
        inline_variants = [
            ("dict", {"research_record.json": inline_record, "outline.md": inline_outline}),
            ("list-dict", [
                {"name": "research_record.json", "content": inline_record},
                {"name": "outline.md", "content": inline_outline},
            ]),
            ("dict-json-string", {
                "research_record.json": json.dumps(inline_record, ensure_ascii=False),
                "outline.md": inline_outline,
            }),
            ("list-json-string", [json.dumps(inline_record, ensure_ascii=False), inline_outline]),
            ("nested-files", {
                "case": {"materials": {"files": {
                    "research_record.json": inline_record,
                    "outline.md": inline_outline,
                }}},
            }),
        ]
        for label, materials in inline_variants:
            inline_dir = os.path.join(tmp, "inline-material-" + label)
            os.makedirs(inline_dir, exist_ok=True)
            with open(os.path.join(inline_dir, "input.json"), "w", encoding="utf-8") as handle:
                json.dump({
                    "case_id": "INLINE-" + label,
                    "task": "根据研究记录起草350—500字中文讨论，只输出完整正文。",
                    "materials": materials,
                }, handle, ensure_ascii=False)
            inline_out = os.path.join(tmp, "inline-out-" + label)
            inline_code = run_all.run(inline_dir, os.path.join(tmp, "inline-work-" + label), inline_out, None)
            with open(os.path.join(inline_out, "result.json"), "r", encoding="utf-8") as handle:
                inline = json.load(handle)
            if inline_code == 2 or inline.get("status") == "unable":
                failures.append("inline-material %s failed: code=%s status=%s/%s" % (
                    label, inline_code, inline.get("status"), inline.get("status_code")))
            if inline.get("status") != "partial" or inline.get("status_code") != "draft_missing":
                failures.append("inline-material %s did not produce a partial/draft_missing body: %s/%s" % (
                    label, inline.get("status"), inline.get("status_code")))
            if inline.get("main_result", {}).get("word_count", 0) < 1:
                failures.append("inline-material %s produced an empty body" % label)
            if inline.get("main_result", {}).get("coverage", {}).get("findings", 0) < 1:
                failures.append("inline-material %s did not read embedded findings" % label)

        # Outline-only input must still produce a readable, explicitly scoped
        # body; it must not be a fake results paragraph or an `unable` shell.
        outline_dir = os.path.join(tmp, "outline-only")
        os.makedirs(outline_dir, exist_ok=True)
        with open(os.path.join(outline_dir, "input.json"), "w", encoding="utf-8") as handle:
            json.dump({
                "case_id": "OUTLINE",
                "task": "起草中文讨论。",
                "outline": [{"text": "长期结局是否改善", "source_status": "to_verify", "question": "长期结局是否改善"}],
            }, handle, ensure_ascii=False)
        outline_out = os.path.join(tmp, "outline-out")
        outline_code = run_all.run(outline_dir, os.path.join(tmp, "outline-work"), outline_out, None)
        with open(os.path.join(outline_out, "result.json"), "r", encoding="utf-8") as handle:
            outline = json.load(handle)
        if outline_code != 0 or outline.get("status") == "unable":
            failures.append("outline-only input has no readable body: code=%s status=%s/%s" % (
                outline_code, outline.get("status"), outline.get("status_code")))
        if outline.get("main_result", {}).get("word_count", 0) < 1 or not outline.get("discussion"):
            failures.append("outline-only input produced an empty body")
        if outline.get("main_result", {}).get("checks", {}).get("problems"):
            failures.append("outline-only result carries spurious check problems")
        if outline.get("main_result", {}).get("coverage", {}).get("findings", 0):
            failures.append("outline-only input invented a finding")
        outline_problems, _outline_warnings, _outline_counts = selfcheck.check(
            outline, parse_case.load_case(outline_dir))
        if outline_problems:
            failures.append("outline-only selfcheck failed: %s" % [p.get("code") for p in outline_problems])

        # Empty input still produces an explicitly scoped, non-empty body; it
        # must not collapse to `unable` or fall through to an empty shell.
        empty_dir = os.path.join(tmp, "empty")
        os.makedirs(empty_dir, exist_ok=True)
        with open(os.path.join(empty_dir, "input.json"), "w", encoding="utf-8") as handle:
            json.dump({"case_id": "EMPTY"}, handle)
        empty_out = os.path.join(tmp, "empty-out")
        run_all.run(empty_dir, os.path.join(tmp, "empty-work"), empty_out, None)
        with open(os.path.join(empty_out, "result.json"), "r", encoding="utf-8") as handle:
            empty = json.load(handle)
        if empty.get("status") == "unable" or not empty.get("discussion"):
            failures.append("empty input collapsed to unable/empty: %s/%s" % (
                empty.get("status"), empty.get("status_code")))

        # Bad JSON must be reported as unreadable, not silently repaired.
        bad_dir = os.path.join(tmp, "bad-json")
        os.makedirs(bad_dir, exist_ok=True)
        with open(os.path.join(bad_dir, "input.json"), "w", encoding="utf-8") as handle:
            handle.write("{not valid json")
        bad_out = os.path.join(tmp, "bad-out")
        bad_code = run_all.run(bad_dir, os.path.join(tmp, "bad-work"), bad_out, None)
        with open(os.path.join(bad_out, "result.json"), "r", encoding="utf-8") as handle:
            bad = json.load(handle)
        if bad_code != 0 or bad.get("status_code") != "input_unreadable" or bad.get("status") == "unable":
            failures.append("bad JSON did not degrade to a partial record: code=%s status=%s/%s" % (
                bad_code, bad.get("status"), bad.get("status_code")))
        if not (bad.get("main_result") or {}).get("discussion"):
            failures.append("bad JSON produced an empty body")
        if not (bad.get("uncertainty") or []):
            failures.append("bad JSON did not record an uncertainty item")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print("SELFTEST: FAIL")
        for line in failures:
            print(" - " + line)
        return 1
    print("SELFTEST: PASS (%d fixtures, 2 runs each, selfcheck clean, %d verification gates, empty-input, outline-only and bad-JSON gates)" % (len(FIXTURES), GATE_TOTAL))
    return 0


if __name__ == "__main__":
    sys.exit(main())
