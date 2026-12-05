"""Regression suite for the discussion-drafting skill.

Runs the three synthetic fixtures twice, compares their deterministic digest,
then mutates a good draft in sixteen ways to prove the verification gate is not a
rubber stamp. Exits non-zero on the first failed expectation.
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
from common import digest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXAMPLES = os.path.join(ROOT, "examples")

FIXTURES = [
    ("case-01-basic", "success"),
    ("case-02-advanced", "success"),
    ("case-03-challenge", "success"),
]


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

            case = parse_case.load_case(os.path.join(EXAMPLES, name))
            problems, warnings, _counts = selfcheck.check(first, case)
            if problems:
                failures.append("%s: selfcheck problems: %s" % (name, problems[:3]))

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
            ("open_as_defect", good.replace("长期心血管结局是否改善。", "长期心血管结局是否改善，这是本研究的主要缺陷。"), "open_question_as_defect"),
            ("separate_defect", good + "\n\n本研究存在未控制混杂因素的缺陷。", "open_question_as_defect"),
            ("finding_value", good.replace("−0.31%", "−0.32%"), "finding_missing"),
            ("finding_ci", good.replace("−0.52", "−0.53"), "finding_missing"),
            ("finding_direction", good.replace("较对照降低", "较对照升高"), "finding_missing"),
            ("negative_p", good.replace("p=0.42", "p=0.43"), "negative_missing"),
            ("negative_null", good.replace("未见显著差异", "有改善趋势").replace("未见差异", "有改善趋势"), "negative_missing"),
            ("table", good + "\n\n| 项目 | 值 |\n| --- | --- |", "table_out_of_scope"),
            ("heading", "## 讨论\n\n" + good, "section_out_of_scope"),
            ("heading_part", "## 方法部分\n\n" + good, "section_out_of_scope"),
            ("concession", good + "\n\n我们深感抱歉，本研究存在严重不足。", "unsupported_concession"),
            ("number", good + "\n\n样本量999例。", "number_not_in_source"),
            ("over", good + "\n\n" + "补充说明。" * 400, "word_count_over"),
        ]
        for label, text, expected_code in mutations:
            result = verify.verify(text, plan)
            if not _has(result["problems"], expected_code):
                failures.append("mutation %s was not caught as %s: %s" % (label, expected_code, result["problems"][:3]))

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
        if material_code != 0 or material.get("status") != "success":
            failures.append("material-file case failed: code=%s status=%s" % (material_code, material.get("status")))
        if material.get("main_result", {}).get("word_range") != {"min": 350, "max": 500}:
            failures.append("material-file case word range not parsed from task: %s" % material.get("main_result", {}).get("word_range"))
        if material.get("main_result", {}).get("coverage", {}).get("findings", 0) < 1:
            failures.append("material-file case did not read evidence.json findings")

        # Outline-only input must not be padded into a fake discussion.
        outline_dir = os.path.join(tmp, "outline-only")
        os.makedirs(outline_dir, exist_ok=True)
        with open(os.path.join(outline_dir, "input.json"), "w", encoding="utf-8") as handle:
            json.dump({
                "case_id": "OUTLINE",
                "task": "起草350—500字中文讨论。",
                "outline": [{"text": "长期结局是否改善", "source_status": "to_verify", "question": "长期结局是否改善"}],
            }, handle, ensure_ascii=False)
        outline_out = os.path.join(tmp, "outline-out")
        outline_code = run_all.run(outline_dir, os.path.join(tmp, "outline-work"), outline_out, None)
        with open(os.path.join(outline_out, "result.json"), "r", encoding="utf-8") as handle:
            outline = json.load(handle)
        if outline_code != 1 or outline.get("status") != "unable" or outline.get("status_code") != "no_findings":
            failures.append("outline-only input was not refused: code=%s status=%s/%s" % (
                outline_code, outline.get("status"), outline.get("status_code")))
        if outline.get("main_result", {}).get("word_count") != 0 or outline.get("discussion"):
            failures.append("outline-only input still produced a body")
        if outline.get("main_result", {}).get("checks", {}).get("problems"):
            failures.append("outline-only result carries spurious check problems")
        outline_problems, _outline_warnings, _outline_counts = selfcheck.check(
            outline, parse_case.load_case(outline_dir))
        if outline_problems:
            failures.append("outline-only selfcheck failed: %s" % [p.get("code") for p in outline_problems])

        # Empty input must degrade honestly rather than inventing a draft.
        empty_dir = os.path.join(tmp, "empty")
        os.makedirs(empty_dir, exist_ok=True)
        with open(os.path.join(empty_dir, "input.json"), "w", encoding="utf-8") as handle:
            json.dump({"case_id": "EMPTY"}, handle)
        empty_out = os.path.join(tmp, "empty-out")
        run_all.run(empty_dir, os.path.join(tmp, "empty-work"), empty_out, None)
        with open(os.path.join(empty_out, "result.json"), "r", encoding="utf-8") as handle:
            empty = json.load(handle)
        if empty.get("status") != "unable":
            failures.append("empty input status %s, expected unable" % empty.get("status"))

        # Bad JSON must be reported as unreadable, not silently repaired.
        bad_dir = os.path.join(tmp, "bad-json")
        os.makedirs(bad_dir, exist_ok=True)
        with open(os.path.join(bad_dir, "input.json"), "w", encoding="utf-8") as handle:
            handle.write("{not valid json")
        bad_out = os.path.join(tmp, "bad-out")
        bad_code = run_all.run(bad_dir, os.path.join(tmp, "bad-work"), bad_out, None)
        with open(os.path.join(bad_out, "result.json"), "r", encoding="utf-8") as handle:
            bad = json.load(handle)
        if bad_code != 2 or bad.get("status_code") != "input_unreadable":
            failures.append("bad JSON was not reported as unreadable: code=%s status=%s" % (bad_code, bad.get("status_code")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print("SELFTEST: FAIL")
        for line in failures:
            print(" - " + line)
        return 1
    print("SELFTEST: PASS (%d fixtures, 2 runs each, selfcheck clean, %d mutation gates, empty-input, outline-only and bad-JSON gates)" % (len(FIXTURES), len(mutations) + 2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
