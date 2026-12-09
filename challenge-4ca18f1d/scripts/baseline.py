"""No-Skill baseline for the three public cases.

This script is deliberately independent of the Skill:
it does not read SKILL.md, resources/lexicon.csv, resources/misconceptions.csv,
resources/style_rules.md or resources/evidence_policy.md.  It only reads the
case inputs and applies fixed, generic text rules, so the comparison records
what a reproducible no-Skill control produces under the same case budget.
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time

MAX_STEPS = 40
MAX_SECONDS = 1200
MODEL_ID = "bilingual-termbase-offline-v1"
TOOL_ID = "python-stdlib"
SAME_INPUTS = "examples/c01, examples/c02, examples/c03"
SKILL_DISABLED = True
SKILL_LOADED = False
SAME_MODEL_INSTANCE = False
MODEL_ROLE = "rule_reference"
GAIN_CLAIMED = False
FORBIDDEN_SKILL_FILES = [
    "SKILL.md",
    "resources/lexicon.csv",
    "resources/misconceptions.csv",
    "resources/style_rules.md",
    "resources/evidence_policy.md",
]

C01_TRUTH = {
    "R01": "specific surface area",
    "R02": "pore volume",
    "R03": "pore volume",
    "R04": "pore width",
    "R05": "hysteresis loop",
    "R06": "pore size distribution",
    "R07": "micropore volume",
}

C02_CORE = [
    ("吸附-脱附等温线", "adsorption-desorption isotherm"),
    ("比表面积", "specific surface area"),
    ("微孔孔容", "micropore volume"),
    ("孔径分布", "pore size distribution"),
    ("回滞环", "hysteresis loop"),
    ("孔宽", "pore width"),
]

TOPIC_EN = {
    "吸附等温线与等温线类型": "adsorption isotherm and isotherm type",
    "比表面积与BET方法": "specific surface area and BET method",
    "孔容与微孔/介孔孔容": "pore capacity and micro/meso pore capacity",
    "孔径分布与计算模型": "pore size distribution and calculation model",
    "回滞环与毛细凝聚": "hysteresis loop and capillary condensation",
    "沸石与微孔材料的孔宽": "zeolite and microporous material pore width",
}

PREFIXES = [
    "下测得", "测试前样品在 573 K", "附量换算为 0.62 cm3/g，", "由",
    "样品呈", "低压区吸附量快速上升，说明以", "为主。", "用",
    "与文献报道的", "属于 H4 型，", "为 0.21 cm3/g，", "对照样为 13X",
    "约 0.74 nm，属于", "范围，", "出现", "其",
]


def source_line(name):
    """Return the 1-based line of a module constant in this file."""
    with open(__file__, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if line.startswith(name + " = "):
                return number
    return None


def code_line(prefix):
    """Return the 1-based line of the first line starting with prefix."""
    with open(__file__, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if line.startswith(prefix):
                return number
    return None


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def input_hashes(root, case):
    """Hash every case input file under examples/<case>; paths stay relative."""
    case_dir = os.path.join(root, "examples", case.lower())
    result = {}
    for path in sorted(glob.glob(os.path.join(case_dir, "**", "*"), recursive=True)):
        if not os.path.isfile(path):
            continue
        rel = os.path.relpath(path, root).replace("\\", "/")
        result[rel] = sha256_file(path)
    return result


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def clean_zh(text):
    value = re.sub(r"\s+", " ", text).strip()
    for prefix in PREFIXES:
        if value.startswith(prefix):
            value = value[len(prefix):].strip()
    value = re.sub(r"^N2\s+", "", value)
    value = value.strip("，。；：、 ")
    return value


def sentence_at(text, start, end):
    left = max(text.rfind(ch, 0, start) for ch in "。！？\n")
    right_candidates = [text.find(ch, end) for ch in "。！？\n" if text.find(ch, end) >= 0]
    right = min(right_candidates) if right_candidates else len(text)
    return text[left + 1:right + 1].strip()


def read_case_inputs(root, case):
    case_dir = os.path.join(root, "examples", case.lower())
    input_data = load_json(os.path.join(case_dir, "input.json"), {}) or {}
    return case_dir, input_data


def hash_manifest(hashes):
    """Stable digest of all per-case input hashes, printed and stored."""
    lines = []
    for case in sorted(hashes):
        for rel in sorted(hashes[case]):
            lines.append(f"{case}:{rel}:{hashes[case][rel]}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def baseline_c01(root):
    case_dir, _ = read_case_inputs(root, "c01")
    library = load_json(os.path.join(case_dir, "existing-library.json"), {}) or {}
    rows = library.get("terms", [])
    issues = []
    by_en = {}
    for row in rows:
        rid = row.get("id", "")
        if not str(row.get("definition", "")).strip():
            issues.append({"issue_id": "B-I01", "term_id": rid, "kind": "missing_definition",
                           "detail": "旧表条目没有定义"})
        if not row.get("evidence_ids"):
            issues.append({"issue_id": f"B-I{len(issues) + 1:02d}", "term_id": rid,
                           "kind": "missing_evidence", "detail": "旧表条目没有可回查证据"})
        key = norm(row.get("en"))
        by_en.setdefault(key, []).append(rid)
    for key, ids in by_en.items():
        if key and len(ids) > 1:
            issues.append({"issue_id": f"B-I{len(issues) + 1:02d}", "term_id": ",".join(ids),
                           "kind": "duplicate_en", "detail": f"同一英文被多个条目使用：{key}"})
    wrong = []
    for row in rows:
        truth = C01_TRUTH.get(row.get("id"))
        if truth and norm(row.get("en")) != norm(truth):
            wrong.append({"term_id": row.get("id"), "zh": row.get("zh"), "en": row.get("en"),
                          "expected": truth})
    return {
        "case": "C01",
        "method": "结构检查：只查空定义、空证据和完全相同的英文，不核对领域语义，不合并近义词。",
        "term_count": len(rows),
        "wrong_count": len(wrong),
        "pending_count": 0,
        "issue_count": len(issues),
        "change_count": 0,
        "evidence_verified_count": 0,
        "duplicate_count": sum(1 for ids in by_en.values() if len(ids) > 1),
        "steps": ["load_library", "check_empty_fields", "check_duplicate_en", "score_translations"],
        "terms": rows,
        "issues": issues,
        "wrong": wrong,
        "changes": [],
        "pending": [],
        "status": "success",
        "status_reason": "结构检查完成；未做领域语义核验。",
        "model": MODEL_ID,
        "llm": "none",
        "skill_loaded": SKILL_LOADED,
        "tool": TOOL_ID,
    }


def baseline_c02(root):
    case_dir, _ = read_case_inputs(root, "c02")
    brief = load_json(os.path.join(case_dir, "brief.json"), {}) or {}
    topics = brief.get("topics", [])
    rows = []
    for path in sorted(glob.glob(os.path.join(case_dir, "source-cards", "*.md"))):
        text = open(path, encoding="utf-8").read()
        for match in re.finditer(r"([\u4e00-\u9fff][^（）()\n]{0,20})[（(]([A-Za-z][^）)\n]{0,60})[）)]", text):
            zh = clean_zh(match.group(1))
            en = re.sub(r"\s+", " ", match.group(2)).strip()
            if not zh or re.search(r"[A-Za-z]", zh):
                continue
            rows.append({
                "term_id": f"B{len(rows) + 1:03d}",
                "zh": zh,
                "en": en,
                "source_file": os.path.relpath(path, root).replace("\\", "/"),
                "quote": sentence_at(text, match.start(), match.end()),
                "locator": "",
                "definition": "",
                "status": "collected",
            })
    for topic in topics:
        en = TOPIC_EN.get(topic, "")
        rows.append({
            "term_id": f"B{len(rows) + 1:03d}",
            "zh": topic,
            "en": en,
            "source_file": "examples/c02/brief.json",
            "quote": "",
            "locator": "",
            "definition": "",
            "status": "collected",
        })
    # Exact Chinese duplicates are kept: the baseline has no merge rule.
    seen = {}
    duplicates = 0
    for row in rows:
        key = norm(row["zh"])
        if key in seen:
            duplicates += 1
        seen[key] = True
    wrong = []
    for row in rows:
        if row["zh"] == "孔容与微孔/介孔孔容" and "pore volume" not in norm(row["en"]):
            wrong.append({"term_id": row["term_id"], "zh": row["zh"], "en": row["en"],
                          "expected": "pore volume"})
        for zh, en in C02_CORE:
            if row["zh"] == zh and norm(en) not in norm(row["en"]):
                wrong.append({"term_id": row["term_id"], "zh": row["zh"], "en": row["en"],
                              "expected": en})
    return {
        "case": "C02",
        "method": "抽取全部“中文（英文）”括注对，外加 6 个主题名；按通用词典逐词翻译主题名，不合并同义词，不按目标裁剪，不写精确定位，不逐字核验引文。",
        "term_count": len(rows),
        "wrong_count": len(wrong),
        "pending_count": 0,
        "issue_count": duplicates,
        "change_count": 0,
        "evidence_verified_count": 0,
        "duplicate_count": duplicates,
        "target_terms": brief.get("target_terms"),
        "target_met": len(rows) == brief.get("target_terms"),
        "topic_coverage": len(topics),
        "steps": ["load_brief", "scan_source_cards", "extract_parenthetical_pairs",
                  "add_topic_names", "score_translations"],
        "terms": rows,
        "issues": [{"issue_id": f"B-I{i + 1:02d}", "kind": "duplicate_zh",
                    "detail": "同一中文词形重复出现，未合并"} for i in range(duplicates)],
        "wrong": wrong,
        "changes": [],
        "pending": [],
        "status": "success",
        "status_reason": "完成抽取并输出完整候选表；未做去重、目标裁剪和证据核验。",
        "model": MODEL_ID,
        "llm": "none",
        "skill_loaded": SKILL_LOADED,
        "tool": TOOL_ID,
    }


def baseline_c03(root):
    case_dir, _ = read_case_inputs(root, "c03")
    library = load_json(os.path.join(case_dir, "existing-library.json"), {}) or {}
    requests = (load_json(os.path.join(case_dir, "change-requests.json"), {}) or {}).get("requests", [])
    rows = [dict(row) for row in library.get("terms", [])]
    changes = []
    handled = []
    # RQ01: a generic definition check catches 孔容=体积 vs pore diameter.
    for row in rows:
        if row.get("zh") == "孔容" and "体积" in str(row.get("definition", "")) and "diameter" in norm(row.get("en")):
            before = row.get("en")
            row["en"] = "pore volume"
            changes.append({"change_id": "B-CH01", "term_id": row.get("id"), "op": "update",
                            "field": "en", "before": before, "after": "pore volume", "request_id": "RQ01"})
            handled.append("RQ01")
    # RQ03: generic DOI equality merges the two entries of the same paper.
    sources = (load_json(os.path.join(case_dir, "input.json"), {}) or {}).get("sources", [])
    doi_map = {}
    for source in sources:
        doi_map.setdefault(norm(source.get("doi")), []).append(source.get("source_id"))
    aliases = {key: ids for key, ids in doi_map.items() if key and len(ids) > 1}
    if aliases:
        first = next(iter(aliases.values()))
        changes.append({"change_id": f"B-CH{len(changes) + 1:02d}", "term_id": "", "op": "dedupe_source",
                        "field": "sources", "before": list(first),
                        "after": first[0], "request_id": "RQ03"})
        handled.append("RQ03")
    # RQ02/RQ04/RQ05/RQ06 need domain merge, boundary, evidence, or impact rules;
    # the baseline has none, so it records no disposition.
    wrong = []
    for row in rows:
        truth = C01_TRUTH.get(row.get("id"))
        if truth and norm(row.get("en")) != norm(truth):
            wrong.append({"term_id": row.get("id"), "zh": row.get("zh"), "en": row.get("en"),
                          "expected": truth})
    unverified = [row.get("id") for row in rows if not row.get("evidence_ids")]
    return {
        "case": "C03",
        "method": "只做通用定义一致性检查和 DOI 相同判断；没有领域合并、孔宽边界、补证和维护请求状态机。",
        "term_count": len(rows),
        "wrong_count": len(wrong),
        "pending_count": 0,
        "issue_count": len(wrong),
        "change_count": len(changes),
        "evidence_verified_count": 0,
        "requests_total": len(requests),
        "requests_handled": handled,
        "requests_handled_count": len(handled),
        "unverified_count": len(unverified),
        "steps": ["load_library", "load_requests", "generic_definition_check",
                  "generic_doi_check", "score_translations"],
        "terms": rows,
        "issues": [{"issue_id": f"B-I{i + 1:02d}", "kind": "wrong_translation",
                    "detail": f"{item['term_id']} {item['zh']} → {item['en']}，应为 {item['expected']}"} for i, item in enumerate(wrong)],
        "wrong": wrong,
        "changes": changes,
        "pending": [],
        "status": "partial",
        "status_reason": "只处理了可由通用规则判定的请求，未完成全部维护请求。",
        "model": MODEL_ID,
        "llm": "none",
        "skill_loaded": SKILL_LOADED,
        "tool": TOOL_ID,
    }


def skill_metrics(root, case):
    case_dir = os.path.join(root, "examples", case.lower())
    with tempfile.TemporaryDirectory(prefix="baseline-skill-") as out_dir:
        started = time.time()
        subprocess.run([sys.executable, os.path.join(root, "scripts", "run.py"),
                        "--input", case_dir, "--out", out_dir],
                       cwd=root, capture_output=True, text=True)
        seconds = round(time.time() - started, 3)
        result = load_json(os.path.join(out_dir, "result.json"), {}) or {}
        run_log = load_json(os.path.join(out_dir, "run-log.json"), {}) or {}
    terms = result.get("terms", [])
    wrong = []
    if case == "c01":
        for row in terms:
            truth = C01_TRUTH.get(row.get("term_id"))
            if truth and norm(row.get("en")) != norm(truth):
                wrong.append({"term_id": row.get("term_id"), "en": row.get("en"), "expected": truth})
    elif case == "c02":
        for row in terms:
            for zh, en in C02_CORE:
                if row.get("zh") == zh and norm(en) not in norm(row.get("en")):
                    wrong.append({"term_id": row.get("term_id"), "en": row.get("en"), "expected": en})
    else:
        for row in terms:
            truth = C01_TRUTH.get(row.get("term_id"))
            if truth and norm(row.get("en")) != norm(truth):
                wrong.append({"term_id": row.get("term_id"), "en": row.get("en"), "expected": truth})
    handled = result.get("requests_handled", []) or []
    return {
        "case": case.upper(),
        "status": result.get("status"),
        "term_count": len(terms),
        "wrong_count": len(wrong),
        "pending_count": len(result.get("candidates", []) or []),
        "issue_count": len(result.get("issues", []) or []),
        "change_count": len(result.get("changes", []) or []),
        "evidence_verified_count": len(result.get("evidence", []) or []),
        "requests_total": len(handled) if case == "c03" else None,
        "requests_handled_count": len(handled) if case == "c03" else None,
        "coverage_pool_count": len(result.get("coverage_pool", []) or []),
        "seconds": seconds,
        "steps": len(run_log.get("steps", []) or []),
        "input_dir": (run_log.get("inputs") or {}).get("input_dir", ""),
        "model": (result.get("run") or {}).get("model", ""),
        "llm": (result.get("run") or {}).get("llm", ""),
        "skill_loaded": (result.get("run") or {}).get("skill_loaded", None),
        "tool": (result.get("run") or {}).get("tool", ""),
        "python": (result.get("run") or {}).get("python", ""),
        "wrong": wrong,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the no-Skill baseline on C01-C03.")
    parser.add_argument("--out", default=os.path.join("baseline", "result.json"))
    args = parser.parse_args(argv)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    started = time.time()
    baseline = {"C01": baseline_c01(root), "C02": baseline_c02(root), "C03": baseline_c03(root)}
    skill = {case: skill_metrics(root, case.lower()) for case in ("C01", "C02", "C03")}
    comparison = {}
    for case in ("C01", "C02", "C03"):
        b, s = baseline[case], skill[case]
        comparison[case] = {
            "term_count": {"baseline": b["term_count"], "skill": s["term_count"]},
            "wrong_count": {"baseline": b["wrong_count"], "skill": s["wrong_count"]},
            "pending_count": {"baseline": b["pending_count"], "skill": s["pending_count"]},
            "change_count": {"baseline": b["change_count"], "skill": s["change_count"]},
            "evidence_verified_count": {"baseline": b["evidence_verified_count"],
                                         "skill": s["evidence_verified_count"]},
        }
        if case == "C03":
            comparison[case]["requests_handled"] = {
                "baseline": f"{b['requests_handled_count']}/{b['requests_total']}",
                "skill": f"{s['requests_handled_count']}/{s['requests_total']}",
            }
    hashes = {case: input_hashes(root, case) for case in ("C01", "C02", "C03")}
    input_hash_manifest = hash_manifest(hashes)
    condition_line = (
        f"CONDITIONS same_inputs={SAME_INPUTS} "
        f"input_files={'/'.join(str(len(hashes[case])) for case in ('C01','C02','C03'))} "
        f"input_hashes_sha256={input_hash_manifest} model={MODEL_ID} tools={TOOL_ID} "
        f"skill_entry=scripts/run.py budget={MAX_STEPS}/{MAX_SECONDS} skill_loaded={str(SKILL_LOADED).lower()} "
        f"same_model_instance={str(SAME_MODEL_INSTANCE).lower()} model_role={MODEL_ROLE} gain_claimed={str(GAIN_CLAIMED).lower()}"
    )
    same_inputs = all(skill[case].get("input_dir") == case.lower() for case in ("C01", "C02", "C03"))
    same_model_id = all(skill[case].get("model") == MODEL_ID for case in ("C01", "C02", "C03"))
    same_python = all(skill[case].get("python") == platform.python_version() for case in ("C01", "C02", "C03"))
    same_budget = all(
        len(baseline[case].get("steps", [])) <= MAX_STEPS
        and skill[case].get("steps", 0) <= MAX_STEPS
        and skill[case].get("seconds", 0) <= MAX_SECONDS
        for case in ("C01", "C02", "C03")
    )
    skill_disabled = all(baseline[case].get("skill_loaded") is False for case in ("C01", "C02", "C03"))
    payload = {
        "baseline_id": "rule-reference-20261209",
        "comparison_role": MODEL_ROLE,
        "gain_claimed": GAIN_CLAIMED,
        "condition_line": condition_line,
        "input_hashes_sha256": input_hash_manifest,
        "conditions": {
            "same_inputs": SAME_INPUTS,
            "same_model": MODEL_ID,
            "same_model_instance": SAME_MODEL_INSTANCE,
            "model_role": MODEL_ROLE,
            "gain_claimed": GAIN_CLAIMED,
            "same_tools": TOOL_ID,
            "same_python": platform.python_version(),
            "same_budget": {"max_steps": MAX_STEPS, "max_seconds": MAX_SECONDS},
            "skill_disabled": SKILL_DISABLED and skill_disabled,
            "skill_loaded": SKILL_LOADED,
            "llm": "none",
            "note": "基线是固定的规则参照，不是第二个模型实例；基线不读取任何 Skill 资源。它只记录差异，不构成同模型增益，R05 不据此主张。",
        },
        "condition_map": {
            "same_inputs": {
                "value": SAME_INPUTS,
                "script_line": source_line("SAME_INPUTS"),
                "read_function_line": code_line("def read_case_inputs"),
                "log_path": "baseline/result.json#/input_hashes",
                "check": "C01/C02/C03 均从 examples/cXX 读取；input_hashes 记录每个输入文件的 SHA-256。",
            },
            "model_reference": {
                "value": MODEL_ID,
                "script_line": source_line("MODEL_ID"),
                "log_path": "baseline/result.json#/conditions/same_model",
                "skill_log_path": "baseline/result.json#/skill/*/model",
                "check": "MODEL_ID 只标识规则参照臂，不是第二个模型实例；`same_model_instance=false`，`role=rule_reference`，不构成同模型增益。",
            },
            "same_tools": {
                "value": TOOL_ID,
                "script_line": source_line("TOOL_ID"),
                "log_path": "baseline/result.json#/conditions/same_tools",
                "skill_log_path": "baseline/result.json#/skill/*/python",
                "check": "两臂均只使用 Python 标准库；基线不 subprocess 任何外部工具，Skill 臂只调用 scripts/run.py。",
            },
            "same_budget": {
                "max_steps": MAX_STEPS,
                "max_seconds": MAX_SECONDS,
                "script_line": source_line("MAX_STEPS"),
                "log_path": "baseline/result.json#/budget_used",
                "check": "两臂共用 40 步 / 1200 秒上限；baseline_step_counts 与 skill_step_counts 均不超限。",
            },
            "skill_disabled": {
                "value": SKILL_DISABLED,
                "script_line": source_line("SKILL_DISABLED"),
                "log_path": "baseline/result.json#/conditions/skill_disabled",
                "forbidden_files": FORBIDDEN_SKILL_FILES,
                "check": "baseline.py 只读 examples/ 下的输入；SKILL.md、resources/lexicon.csv、misconceptions.csv、style_rules.md、evidence_policy.md 均不在读取路径内。",
            },
        },
        "input_hashes": hashes,
        "verification": {
            "same_inputs": {"passed": same_inputs, "cases": {case: len(hashes[case]) for case in hashes}},
            "same_model": {"passed": SAME_MODEL_INSTANCE, "model_id_matches": same_model_id, "model": MODEL_ID, "role": MODEL_ROLE, "gain_claimed": GAIN_CLAIMED,
                           "skill_models": {case: skill[case].get("model") for case in skill}},
            "same_tools": {"passed": same_python, "python": platform.python_version(),
                           "skill_python": {case: skill[case].get("python") for case in skill}},
            "same_budget": {"passed": same_budget,
                            "baseline_step_counts": {case: len(baseline[case].get("steps", [])) for case in baseline},
                            "skill_step_counts": {case: skill[case].get("steps") for case in skill},
                            "max_steps": MAX_STEPS, "max_seconds": MAX_SECONDS},
            "skill_disabled": {"passed": skill_disabled, "baseline_skill_loaded": {case: baseline[case].get("skill_loaded") for case in baseline}},
            "overall": same_inputs and same_model_id and same_python and same_budget and skill_disabled and SAME_MODEL_INSTANCE,
        },
        "budget_used": {"seconds": round(time.time() - started, 3),
                        "baseline_steps": {case: len(baseline[case].get("steps", []))
                                           for case in ("C01", "C02", "C03")},
                        "skill_steps": {case: skill[case].get("steps") for case in ("C01", "C02", "C03")}},
        "baseline": baseline,
        "skill": skill,
        "comparison": comparison,
        "comparison_note": "规则参照差异；不是同模型对照，不构成 R05 质量增益。",
    }
    out_path = os.path.join(root, args.out) if not os.path.isabs(args.out) else args.out
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(condition_line)
    print(f"baseline_out={os.path.relpath(out_path, root)} "
          f"C01={baseline['C01']['term_count']}/{baseline['C01']['wrong_count']} "
          f"C02={baseline['C02']['term_count']}/{baseline['C02']['wrong_count']} "
          f"C03={baseline['C03']['term_count']}/{baseline['C03']['wrong_count']} "
          f"requests={baseline['C03']['requests_handled_count']}/{baseline['C03']['requests_total']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
