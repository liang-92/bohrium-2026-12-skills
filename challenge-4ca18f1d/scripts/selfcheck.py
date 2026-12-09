"""Contract and integrity checks for a terminology run.

Exit code 0 means every check passed. ``--selftest`` proves that the checks
reject broken outputs instead of passing everything.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import subprocess
import sys

from common import STATUSES, norm_match, read_text
from corpus import build_corpus, quote_verified
from locate import load_case

REQUIRED_TOP = ["status", "case_id", "summary", "terms", "candidates", "style_rules", "evidence", "uncertainty", "change_log", "result", "uncertainties"]
TERM_REQUIRED = ["term_id", "zh", "en", "domain", "definition", "source", "evidence_ids", "confidence", "status"]
ISSUE_REQUIRED = ["issue_id", "type", "severity", "location", "problem", "fix", "basis"]
CSV_BASE_FIELDS = [
    "term_id", "zh", "en", "abbr", "domain", "definition", "definition_basis",
    "boundary", "variants", "wrong", "wrong_reason", "evidence_ids", "source",
    "confidence", "mapping_basis", "review_status", "status", "note",
]
CSV_COVERAGE_FIELD = "covered_by"
_WIN_ABS = "(?<![A-Za-z])[A-Za-z]:[\\\\/]"
_USERS = "/" + "Users/"
_HOME = "/" + "home/"
ABS_PATH_RE = re.compile("|".join([_WIN_ABS, _USERS, _HOME]))


def _fail(problems, name, detail):
    problems.append((name, detail))


def check_terms(result, problems):
    terms = result.get("terms")
    if not isinstance(terms, list):
        _fail(problems, "terms_is_list", "terms 不是数组")
        return {}
    ids = {}
    pairs = set()
    for index, term in enumerate(terms):
        if not isinstance(term, dict):
            _fail(problems, "term_object", f"terms[{index}] 不是对象")
            continue
        missing = [field for field in TERM_REQUIRED if field not in term]
        if missing:
            _fail(problems, "term_fields", f"{term.get('term_id', index)} 缺字段 {missing}")
        for field in ("zh", "en"):
            if not str(term.get(field, "")).strip():
                _fail(problems, "term_empty", f"{term.get('term_id', index)} 的 {field} 为空")
        if term.get("confidence") not in ("high", "medium", "low"):
            _fail(problems, "term_confidence", f"{term.get('term_id', index)} confidence={term.get('confidence')}")
        if term.get("status") not in ("collected", "pending", "deferred"):
            _fail(problems, "term_status", f"{term.get('term_id', index)} status={term.get('status')}")
        tid = term.get("term_id")
        if tid in ids:
            _fail(problems, "term_id_duplicate", f"重复 term_id {tid}")
        ids[tid] = term
        pair = (norm_match(term.get("zh", "")), norm_match(term.get("en", "")))
        if pair in pairs:
            _fail(problems, "term_pair_duplicate", f"重复中英配对 {pair}")
        pairs.add(pair)
        if not term.get("source"):
            _fail(problems, "term_source", f"{tid} 没有来源")
        if not term.get("evidence_ids"):
            _fail(problems, "term_evidence", f"{tid} 没有证据 ID")
        variants = set(term.get("variants") or [])
        wrong = set(term.get("wrong") or [])
        overlap = variants & wrong
        if overlap:
            _fail(problems, "variant_wrong_overlap", f"{tid} 同时出现在 variants 与 wrong：{overlap}")
        if term.get("definition") and len(term["definition"]) > 120:
            _fail(problems, "definition_too_long", f"{tid} 定义过长")
    return ids


def check_evidence(result, term_ids, corpus, problems):
    evidence = result.get("evidence")
    if not isinstance(evidence, list):
        _fail(problems, "evidence_is_list", "evidence 不是数组")
        return {}
    known_ids = set(term_ids)
    pool = result.get("coverage_pool")
    if isinstance(pool, list):
        for item in pool:
            if isinstance(item, dict) and item.get("term_id"):
                known_ids.add(str(item["term_id"]))
    index = {}
    for item in evidence:
        eid = item.get("evidence_id")
        if not eid:
            _fail(problems, "evidence_id", "证据缺 evidence_id")
            continue
        if eid in index:
            _fail(problems, "evidence_duplicate", f"重复证据 ID {eid}")
        index[eid] = item
        for tid in item.get("term_ids", []):
            if tid not in known_ids:
                _fail(problems, "evidence_term_ref", f"{eid} 指向不存在的 term {tid}")
        if not item.get("quote"):
            _fail(problems, "evidence_quote", f"{eid} 没有原文引句")
        if not item.get("locator"):
            _fail(problems, "evidence_locator", f"{eid} 没有位置")
        if corpus and item.get("quote") and not quote_verified(corpus, item["quote"]):
            _fail(problems, "quote_not_found", f"{eid} 引句在来源材料中找不到：{item['quote'][:50]}")
    for tid, term in term_ids.items():
        for eid in term.get("evidence_ids", []):
            if eid not in index:
                _fail(problems, "dangling_evidence", f"{tid} 引用不存在的证据 {eid}")
    return index


def check_candidates(result, problems):
    for index, item in enumerate(result.get("candidates") or []):
        if not isinstance(item, dict):
            _fail(problems, "candidate_object", f"candidates[{index}] 不是对象")
            continue
        if not item.get("reason"):
            _fail(problems, "candidate_reason", f"{item.get('candidate_id', index)} 待补证原因缺失")
        if not (item.get("zh") or item.get("en")):
            _fail(problems, "candidate_empty", f"{item.get('candidate_id', index)} 中英文都为空")


def check_issues(result, problems):
    for index, issue in enumerate(result.get("issues") or []):
        missing = [field for field in ISSUE_REQUIRED if field not in issue]
        if missing:
            _fail(problems, "issue_fields", f"issues[{index}] 缺字段 {missing}")
        if issue.get("severity") not in ("critical", "major", "minor", "info"):
            _fail(problems, "issue_severity", f"{issue.get('issue_id')} severity 非法")


def _csv_cell(value):
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    if value is None:
        return ""
    return str(value)


def check_csv(result_path, result, problems):
    terms = result.get("terms") if isinstance(result.get("terms"), list) else []
    base = os.path.dirname(result_path)
    csv_path = os.path.join(base, "terms.csv")
    if not os.path.isfile(csv_path):
        csv_path = os.path.join(base, "example_terms.csv")
    if not os.path.isfile(csv_path):
        _fail(problems, "terms_csv_missing", "terms.csv 不存在")
        return
    try:
        with open(csv_path, "r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            rows = list(reader)
            header = list(reader.fieldnames or [])
    except (UnicodeDecodeError, csv.Error) as exc:
        _fail(problems, "terms_csv_read", f"terms.csv 读取失败：{exc}")
        return
    required = list(CSV_BASE_FIELDS)
    if result.get("case_type") == "c02_build" and result.get("topics"):
        required.append(CSV_COVERAGE_FIELD)
    missing = [field for field in required if field not in header]
    if missing:
        _fail(problems, "terms_csv_header", f"terms.csv 缺列：{missing}")
    if len(rows) != len(terms):
        _fail(problems, "terms_csv_count", f"terms.csv {len(rows)} 行，terms.json {len(terms)} 条")
    by_id = {str(term.get("term_id", "")): term for term in terms if isinstance(term, dict)}
    csv_ids = {row.get("term_id") for row in rows}
    json_ids = set(by_id)
    if csv_ids != json_ids:
        _fail(problems, "terms_csv_ids", "terms.csv 与 terms.json 的 ID 不一致")
    for row in rows:
        tid = row.get("term_id", "")
        term = by_id.get(tid)
        if term is None:
            continue
        for field in header:
            if field not in term:
                continue
            actual = row.get(field, "")
            expected = _csv_cell(term.get(field, ""))
            if actual != expected:
                _fail(
                    problems,
                    "terms_csv_value",
                    f"{tid}.{field} CSV={actual!r} JSON={expected!r}",
                )


def check_style(result_path, result, problems):
    target = result.get("style_rules") or "style_rules.md"
    if os.path.isabs(target):
        _fail(problems, "style_rules_abs", "style_rules 使用了绝对路径")
        return
    candidate = os.path.join(os.path.dirname(result_path), target)
    if not os.path.isfile(candidate):
        candidate = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resources", os.path.basename(target))
    if not os.path.isfile(candidate):
        _fail(problems, "style_rules_missing", "style_rules.md 不存在")


def check_paths(root, problems):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".git", "output", "outputs", "results") and not re.fullmatch(r"out(?:[-_].*)?", d.lower())]
        if "/.git" in dirpath.replace("\\", "/"):
            continue
        for name in filenames:
            if not name.lower().endswith((".md", ".json", ".csv", ".py", ".txt", ".yaml", ".yml")):
                continue
            path = os.path.join(dirpath, name)
            try:
                text = read_text(path)
            except OSError:
                continue
            if ABS_PATH_RE.search(text):
                _fail(problems, "absolute_path", f"{os.path.relpath(path, root)} 含本机绝对路径")


def check_limits(root, problems):
    count = 0
    total = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".git", "output", "outputs", "results") and not re.fullmatch(r"out(?:[-_].*)?", d.lower())]
        if "/.git" in dirpath.replace("\\", "/"):
            continue
        for name in filenames:
            path = os.path.join(dirpath, name)
            size = os.path.getsize(path)
            count += 1
            total += size
            if size > 500 * 1024:
                _fail(problems, "file_too_large", f"{os.path.relpath(path, root)} {size} bytes")
    if count > 50:
        _fail(problems, "too_many_files", f"{count} files")
    if total > 2 * 1024 * 1024:
        _fail(problems, "package_too_large", f"{total} bytes")


def _brief_coverage(corpus_root):
    if not corpus_root:
        return {}
    path = os.path.join(corpus_root, "brief.json")
    if not os.path.isfile(path):
        return {}
    try:
        data = json.loads(read_text(path))
    except (OSError, ValueError):
        return {}
    coverage = data.get("coverage") or data.get("coverage_map") or []
    mapping = {}
    if isinstance(coverage, list):
        for item in coverage:
            if not isinstance(item, dict):
                continue
            topic = str(item.get("topic") or item.get("name") or "").strip()
            ids = item.get("term_ids") or item.get("ids") or []
            if isinstance(ids, str):
                ids = [ids]
            for tid in ids if isinstance(ids, list) else []:
                if topic:
                    mapping[str(tid)] = topic
    return mapping


def check_coverage(result, term_ids, problems, corpus_root=None):
    """Require every C02 term to name exactly one covered topic."""
    if result.get("case_type") != "c02_build":
        return
    topics = result.get("topics")
    if not isinstance(topics, list) or not topics:
        if term_ids:
            _fail(problems, "coverage_topics", "C02 有术语但 topics 为空")
        return
    allowed = []
    assigned = {}
    for index, item in enumerate(topics):
        if not isinstance(item, dict):
            _fail(problems, "coverage_topic_object", f"topics[{index}] 不是对象")
            continue
        topic = str(item.get("topic", "")).strip()
        if not topic:
            _fail(problems, "coverage_topic_empty", f"topics[{index}] 主题为空")
            continue
        if topic in allowed:
            _fail(problems, "coverage_topic_duplicate", f"重复主题 {topic}")
        allowed.append(topic)
        ids = item.get("term_ids")
        if not isinstance(ids, list):
            _fail(problems, "coverage_term_ids", f"{topic} 的 term_ids 不是数组")
            continue
        if not ids and item.get("covered") and result.get("status") == "success":
            _fail(problems, "coverage_topic_empty", f"{topic} 标为已覆盖但没有条目")
        if ids and not item.get("covered"):
            _fail(problems, "coverage_topic_flag", f"{topic} 有条目但 covered=false")
        for tid in ids:
            tid = str(tid)
            if tid not in term_ids:
                _fail(problems, "coverage_term_ref", f"{topic} 指向不存在的 term {tid}")
            if tid in assigned:
                _fail(problems, "coverage_term_duplicate", f"{tid} 同时属于 {assigned[tid]} 与 {topic}")
            assigned[tid] = topic
    for tid, term in term_ids.items():
        covered_by = str(term.get("covered_by", "")).strip()
        if not covered_by:
            _fail(problems, "coverage_missing", f"{tid} 缺 covered_by")
        elif covered_by not in allowed:
            _fail(problems, "coverage_bad_topic", f"{tid} 的 covered_by={covered_by!r} 不在 topics")
        elif assigned.get(tid) != covered_by:
            _fail(problems, "coverage_mismatch", f"{tid} covered_by={covered_by!r} 与 topics 归属 {assigned.get(tid)!r} 不一致")
    missing = set(term_ids) - set(assigned)
    extra = set(assigned) - set(term_ids)
    if missing:
        _fail(problems, "coverage_unmapped", f"未被主题覆盖的条目：{sorted(missing)}")
    if extra:
        _fail(problems, "coverage_extra", f"主题覆盖了不存在的条目：{sorted(extra)}")
    target = result.get("quantity_target")
    if target and result.get("status") == "success":
        covered_topics = [item for item in topics if item.get("term_ids")]
        if len(covered_topics) < int(target):
            _fail(problems, "coverage_target", f"目标 {target} 个主题，只覆盖 {len(covered_topics)} 个")
        if len(term_ids) != int(target):
            _fail(problems, "coverage_main_count", f"目标 {target} 条，主表 {len(term_ids)} 条")
        core = result.get("core_terms")
        if not isinstance(core, list) or set(map(str, core)) != set(term_ids):
            _fail(problems, "coverage_core_terms", "core_terms 与主表 ID 不一致")
        for item in topics:
            if item.get("term_ids") and len(item.get("term_ids") or []) != 1:
                _fail(problems, "coverage_topic_cardinality", f"{item.get('topic')} 主表条目不是 1 条")

    expected_map = _brief_coverage(corpus_root)
    pool = result.get("coverage_pool")
    if pool is not None:
        if not isinstance(pool, list):
            _fail(problems, "coverage_pool_type", "coverage_pool 不是数组")
            return
        pool_ids = []
        pool_main = set()
        for index, item in enumerate(pool):
            if not isinstance(item, dict):
                _fail(problems, "coverage_pool_object", f"coverage_pool[{index}] 不是对象")
                continue
            tid = str(item.get("term_id", ""))
            if not tid:
                _fail(problems, "coverage_pool_id", f"coverage_pool[{index}] 缺 term_id")
                continue
            if tid in pool_ids:
                _fail(problems, "coverage_pool_duplicate", f"coverage_pool 重复 {tid}")
            pool_ids.append(tid)
            covered_by = str(item.get("covered_by", "")).strip()
            if not covered_by:
                _fail(problems, "coverage_pool_missing", f"{tid} 缺 covered_by")
            elif covered_by not in allowed:
                _fail(problems, "coverage_pool_bad_topic", f"{tid} 的 covered_by={covered_by!r} 不在 topics")
            elif expected_map.get(tid) and expected_map[tid] != covered_by:
                _fail(problems, "coverage_pool_mismatch", f"{tid} covered_by={covered_by!r}，brief 为 {expected_map[tid]!r}")
            in_main = item.get("in_main")
            if not isinstance(in_main, bool):
                _fail(problems, "coverage_pool_flag", f"{tid} 缺布尔 in_main")
            elif in_main:
                pool_main.add(tid)
        if len(pool_ids) != len(set(pool_ids)):
            _fail(problems, "coverage_pool_ids", "coverage_pool ID 不唯一")
        if expected_map and set(pool_ids) != set(expected_map):
            _fail(problems, "coverage_pool_coverage", "coverage_pool 与 brief.coverage 的 ID 不一致")
        if pool_main != set(term_ids):
            _fail(problems, "coverage_pool_main", "coverage_pool 的 in_main 集合与主表不一致")
        if target and len(pool_ids) <= int(target):
            _fail(problems, "coverage_pool_size", f"目标 {target} 条，覆盖池只有 {len(pool_ids)} 条，没有补充候选")
    elif expected_map and target and len(expected_map) > int(target):
        _fail(problems, "coverage_pool_missing", "C02 有超额候选但缺 coverage_pool")


def _expected_request_ids(corpus_root):
    if not corpus_root:
        return []
    data = None
    for name in ("change-requests.json", "change_requests.json", "requests.json"):
        path = os.path.join(corpus_root, name)
        if os.path.isfile(path):
            try:
                data = json.loads(read_text(path))
            except (OSError, ValueError):
                data = None
            break
    if isinstance(data, dict):
        for key in ("requests", "changes", "items", "data"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if not isinstance(data, list):
        return []
    ids = []
    for index, item in enumerate(data):
        if isinstance(item, dict):
            rid = item.get("id") or item.get("request_id") or f"RQ{index + 1:02d}"
        elif isinstance(item, str):
            rid = f"RQ{index + 1:02d}"
        else:
            continue
        ids.append(str(rid))
    return ids


def check_c03_requests(result, corpus_root, problems):
    """Map C03 RQ01-RQ06 one-to-one to handled entries and changes."""
    if result.get("case_type") != "c03_maintain":
        return
    handled = result.get("requests_handled")
    if not isinstance(handled, list):
        _fail(problems, "c03_requests", "C03 缺 requests_handled 数组")
        return
    expected = _expected_request_ids(corpus_root)
    ids = [str(item.get("request_id", "")) for item in handled if isinstance(item, dict)]
    if len(ids) != len(set(ids)):
        _fail(problems, "c03_request_duplicate", f"requests_handled 有重复请求：{ids}")
    if expected and set(ids) != set(expected):
        _fail(problems, "c03_request_ids", f"requests_handled={ids}，输入请求={expected}")
    if expected and ids != expected:
        _fail(problems, "c03_request_order", f"requests_handled 顺序={ids}，输入顺序={expected}")
    if expected and len(handled) != len(expected):
        _fail(problems, "c03_request_count", f"requests_handled {len(handled)} 项，输入 {len(expected)} 项")
    changes = result.get("changes") if isinstance(result.get("changes"), list) else []
    by_change = {str(item.get("change_id", "")): item for item in changes if isinstance(item, dict)}
    for item in handled:
        if not isinstance(item, dict):
            _fail(problems, "c03_request_object", "requests_handled 含非对象")
            continue
        rid = str(item.get("request_id", ""))
        if not item.get("kind"):
            _fail(problems, "c03_request_kind", f"{rid} 缺 kind")
        if not str(item.get("note", "")).strip():
            _fail(problems, "c03_request_note", f"{rid} 缺处理说明")
        change_ids = item.get("change_ids")
        if not isinstance(change_ids, list):
            _fail(problems, "c03_change_ids", f"{rid} 缺 change_ids")
            continue
        for cid in change_ids:
            change = by_change.get(str(cid))
            if change is None:
                _fail(problems, "c03_change_ref", f"{rid} 指向不存在的修改 {cid}")
                continue
            if str(change.get("request_id", "")) != rid:
                _fail(problems, "c03_change_request", f"{cid} 的 request_id={change.get('request_id')!r}，应为 {rid}")
        if not change_ids:
            uncertainty = result.get("uncertainty") if isinstance(result.get("uncertainty"), list) else []
            linked = [
                item for item in uncertainty
                if isinstance(item, dict)
                and (
                    str(item.get("request_id", "")) == rid
                    or rid in str(item.get("item", ""))
                    or rid in str(item.get("why", ""))
                )
            ]
            if not linked:
                _fail(problems, "c03_request_disposition", f"{rid} 没有 change_ids，也没有关联的 uncertainty")
    for change in changes:
        if not isinstance(change, dict):
            continue
        rid = str(change.get("request_id", ""))
        basis = str(change.get("basis", ""))
        if rid and expected and rid not in expected:
            _fail(problems, "c03_unknown_request", f"{change.get('change_id')} 的 request_id={rid} 不在输入请求中")
        if rid and not any(rid == str(item.get("request_id", "")) and str(change.get("change_id", "")) in (item.get("change_ids") or []) for item in handled):
            _fail(problems, "c03_unmapped_change", f"{change.get('change_id')} 带 request_id={rid}，但未被对应请求引用")
        if not rid and "request" in basis.lower():
            _fail(problems, "c03_missing_request_id", f"{change.get('change_id')} 的依据提到请求但缺 request_id")


def check_result(result_path, corpus_root=None, package_root=None, example_expected=None, check_package=True):
    problems = []
    try:
        result = json.loads(read_text(result_path))
    except (OSError, ValueError) as exc:
        return [("result_read", str(exc))], {}
    for key in REQUIRED_TOP:
        if key not in result:
            _fail(problems, "top_field", f"缺顶层字段 {key}")
    if not isinstance(result.get("result"), dict):
        _fail(problems, "result_alias", "顶层 result 不是对象别名")
    if not isinstance(result.get("uncertainties"), list):
        _fail(problems, "uncertainties_alias", "顶层 uncertainties 不是数组别名")
    if result.get("status") not in STATUSES:
        _fail(problems, "status_value", f"status={result.get('status')}")
    if result.get("status") in ("partial", "cannot_determine") and not result.get("uncertainty"):
        _fail(problems, "partial_uncertainty", "partial/cannot_determine 状态没有 uncertainty")
    if not result.get("case_id"):
        _fail(problems, "case_id", "case_id 为空")
    term_ids = check_terms(result, problems)
    corpus = None
    if corpus_root and os.path.isdir(corpus_root):
        data = {}
        input_json = os.path.join(corpus_root, "input.json")
        if os.path.isfile(input_json):
            try:
                data = json.loads(read_text(input_json))
            except ValueError:
                data = {}
        corpus = build_corpus(corpus_root, load_case(corpus_root, data))
    check_evidence(result, term_ids, corpus, problems)
    check_candidates(result, problems)
    check_issues(result, problems)
    check_csv(result_path, result, problems)
    check_coverage(result, term_ids, problems, corpus_root=corpus_root)
    check_c03_requests(result, corpus_root, problems)
    check_style(result_path, result, problems)
    if example_expected is True and result.get("EXAMPLE") is not True:
        _fail(problems, "example_flag", "示例结果缺 EXAMPLE=true")
    if example_expected is False and result.get("EXAMPLE"):
        _fail(problems, "example_leak", "正式产出带了 EXAMPLE 标记")
    if check_package and package_root:
        check_paths(package_root, problems)
        check_limits(package_root, problems)
    return problems, result


def _fixture(name, mutate):
    base = {
        "status": "success",
        "case_id": "C02",
        "case_type": "c02_build",
        "quantity_target": 1,
        "core_terms": ["PM001"],
        "topics": [{"topic": "示例主题", "covered": True, "term_ids": ["PM001"]}],
        "summary": "ok",
        "terms": [
            {
                "term_id": "PM001",
                "zh": "多孔材料",
                "en": "porous material",
                "domain": "总论",
                "definition": "具有孔道结构的固体材料。",
                "source": "示例 · p.1 ¶1",
                "evidence_ids": ["E0001"],
                "confidence": "high",
                "status": "collected",
                "variants": [],
                "wrong": [],
                "covered_by": "示例主题",
            }
        ],
        "candidates": [],
        "style_rules": "style_rules.md",
        "evidence": [
            {
                "evidence_id": "E0001",
                "term_ids": ["PM001"],
                "quote": "多孔材料（porous material）具有孔道结构。",
                "locator": "p.1 ¶1",
            }
        ],
        "uncertainty": [],
        "uncertainties": [],
        "result": {"status": "success", "terms": []},
        "change_log": [{"action": "test"}],
    }
    mutate(base)
    return base


def _read_csv(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def check_consistency(package):
    """Cross-check lexicon, misconceptions, style examples, docs refs and outputs."""
    problems = []

    def fail(name, detail):
        problems.append((name, detail))

    lex_path = os.path.join(package, "resources", "lexicon.csv")
    mis_path = os.path.join(package, "resources", "misconceptions.csv")
    style_path = os.path.join(package, "resources", "style_rules.md")
    for path in (lex_path, mis_path, style_path):
        if not os.path.isfile(path):
            fail("consistency_missing", os.path.relpath(path, package))

    if not problems:
        lex = _read_csv(lex_path)
        ids = [row.get("id", "").strip() for row in lex]
        zh_values = [row.get("zh", "").strip() for row in lex]
        en_values = [row.get("en", "").strip().lower() for row in lex]
        for label, values in (("id", ids), ("zh", zh_values), ("en", en_values)):
            dup = sorted({value for value in values if values.count(value) > 1})
            if dup:
                fail("consistency_lexicon_duplicate", f"{label}: {dup}")
        for row in lex:
            for field in ("id", "zh", "en", "domain", "definition", "boundary"):
                if not str(row.get(field, "")).strip():
                    fail("consistency_lexicon_empty", f"{row.get('id') or '?'} {field}")
        pairs = {}
        for row in lex:
            key = (row.get("zh", "").strip(), row.get("en", "").strip().lower())
            pairs.setdefault(key, set()).add(row.get("definition", "").strip())
        for key, definitions in pairs.items():
            if len(definitions) > 1:
                fail("consistency_lexicon_definition", f"{key}: {sorted(definitions)}")

        all_zh = set(zh_values)
        all_en = set(en_values)
        for row in lex:
            all_zh.update(part.strip() for part in str(row.get("variants", "")).split("|") if part.strip())
            all_zh.update(part.strip() for part in str(row.get("wrong", "")).split("|") if part.strip())

        mis = _read_csv(mis_path)
        for index, row in enumerate(mis, 2):
            if row.get("zh", "").strip() not in all_zh:
                fail("consistency_misconception_zh", f"line {index}: {row.get('zh')}")
            if row.get("correct_zh", "").strip() not in all_zh:
                fail("consistency_misconception_correct_zh", f"line {index}: {row.get('correct_zh')}")
            if row.get("correct_en", "").strip().lower() not in all_en:
                fail("consistency_misconception_correct_en", f"line {index}: {row.get('correct_en')}")
            if not row.get("why", "").strip():
                fail("consistency_misconception_why", f"line {index}")

        style = read_text(style_path)
        style_section = style.split("## 3.", 1)[-1].split("## 4.", 1)[0]
        for line in style_section.splitlines():
            if not line.startswith("|") or " / " not in line:
                continue
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            example = cells[-1]
            for token in re.split(r"[/；、]", example):
                token = token.strip()
                if re.search(r"[\u4e00-\u9fff]", token) and token not in all_zh:
                    fail("consistency_style_example", token)

        docs = ["SKILL.md", "README.md", "NOTES.md", "SUBMISSION.md"]
        docs += [os.path.join("resources", name) for name in ("style_rules.md", "output_schema.md", "evidence_policy.md")]
        prefixes = ("scripts/", "resources/", "examples/", "baseline/", "environment/")
        for rel_doc in docs:
            path = os.path.join(package, rel_doc)
            if not os.path.isfile(path):
                continue
            text = read_text(path)
            for match in re.finditer(r"`([^`\n]+)`", text):
                raw_ref = match.group(1).strip().split("#", 1)[0].strip()
                if not raw_ref:
                    continue
                ref = raw_ref.split()[0]
                if not ref.startswith(prefixes) or "*" in ref or "C0X" in ref or "<" in ref:
                    continue
                if not os.path.exists(os.path.join(package, ref)):
                    fail("consistency_doc_ref", f"{rel_doc}: {ref}")

        output_path = os.path.join(package, "examples", "three_case_results.json")
        if os.path.isfile(output_path):
            payload = json.loads(read_text(output_path))
            for case, box in payload.get("cases", {}).items():
                result = box.get("result", {})
                terms = result.get("terms", [])
                ids = [str(item.get("term_id")) for item in terms]
                if len(ids) != len(set(ids)):
                    fail("consistency_output_term_ids", case)
                csv_text = box.get("terms_csv", "")
                csv_rows = list(csv.DictReader(io.StringIO(csv_text)))
                if [row.get("term_id") for row in csv_rows] != ids:
                    fail("consistency_output_csv_ids", case)
                for row in csv_rows:
                    term = next((item for item in terms if str(item.get("term_id")) == row.get("term_id")), None)
                    if term and row.get("definition", "").strip() != str(term.get("definition", "")).strip():
                        fail("consistency_output_csv_definition", f"{case}:{row.get('term_id')}")
                pool = result.get("coverage_pool")
                if pool:
                    pool_ids = [str(item.get("term_id")) for item in pool]
                    if len(pool_ids) != len(set(pool_ids)):
                        fail("consistency_output_pool_ids", case)
                    main_ids = {str(item.get("term_id")) for item in pool if item.get("in_main") is True}
                    if main_ids != set(ids):
                        fail("consistency_output_pool_main", case)
                    if any(not str(item.get("covered_by", "")).strip() for item in pool):
                        fail("consistency_output_pool_covered_by", case)
                if case == "C02" and result.get("status") == "success":
                    if len(terms) != int(result.get("quantity_target") or 0):
                        fail("consistency_output_c02_target", case)
                if case == "C03":
                    request_ids = [str(item.get("request_id")) for item in result.get("requests_handled", [])]
                    if request_ids != [f"RQ{n:02d}" for n in range(1, 7)]:
                        fail("consistency_output_c03_requests", case)

        example_path = os.path.join(package, "examples", "example_terms.csv")
        if os.path.isfile(example_path):
            example_rows = _read_csv(example_path)
            if len(example_rows) != 6:
                fail("consistency_example_csv_rows", str(len(example_rows)))

    return problems


def selftest(tmpdir):
    corpus_root = os.path.join(tmpdir, "c02")
    os.makedirs(corpus_root, exist_ok=True)
    with open(os.path.join(corpus_root, "S01.md"), "w", encoding="utf-8") as fh:
        fh.write("多孔材料（porous material）具有孔道结构。\n")
    c03_root = os.path.join(tmpdir, "c03")
    os.makedirs(c03_root, exist_ok=True)
    with open(os.path.join(c03_root, "S01.md"), "w", encoding="utf-8") as fh:
        fh.write("多孔材料（porous material）具有孔道结构。\n")
    with open(os.path.join(c03_root, "change-requests.json"), "w", encoding="utf-8") as fh:
        json.dump({"requests": [{"id": "RQ01"}, {"id": "RQ02"}]}, fh, ensure_ascii=False)
    pool_root = os.path.join(tmpdir, "pool")
    os.makedirs(pool_root, exist_ok=True)
    with open(os.path.join(pool_root, "brief.json"), "w", encoding="utf-8") as fh:
        json.dump(
            {
                "topics": ["主题一", "主题二"],
                "coverage": [
                    {"topic": "主题一", "term_ids": ["PM001"]},
                    {"topic": "主题二", "term_ids": ["PM002"]},
                ],
            },
            fh,
            ensure_ascii=False,
        )
    results = []

    def run_case(name, mutate, expected_fail, example=False, check_pkg=False, csv_mutate=None, corpus=None):
        result = _fixture(name, mutate)
        case_dir = os.path.join(tmpdir, name)
        os.makedirs(case_dir, exist_ok=True)
        path = os.path.join(case_dir, "result.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False)
        terms = result.get("terms") if isinstance(result.get("terms"), list) else []
        csv_path = os.path.join(case_dir, "terms.csv")
        with open(csv_path, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_BASE_FIELDS + [CSV_COVERAGE_FIELD], extrasaction="ignore")
            writer.writeheader()
            for term in terms:
                if isinstance(term, dict):
                    writer.writerow({key: _csv_cell(term.get(key, "")) for key in writer.fieldnames})
        if csv_mutate:
            csv_mutate(csv_path)
        problems, _ = check_result(path, corpus_root=corpus or corpus_root, example_expected=example, check_package=check_pkg)
        names = [p[0] for p in problems]
        ok = (not problems) if not expected_fail else (expected_fail in names)
        results.append((name, ok, names))

    run_case("valid", lambda r: None, None)
    run_case("missing_status", lambda r: r.pop("status"), "top_field")
    run_case("bad_status", lambda r: r.update(status="done"), "status_value")
    run_case("duplicate_id", lambda r: r["terms"].append(dict(r["terms"][0])), "term_id_duplicate")
    run_case("dangling", lambda r: r["terms"][0].update(evidence_ids=["E9999"]), "dangling_evidence")
    run_case("quote", lambda r: r["evidence"][0].update(quote="这句话原文里没有。"), "quote_not_found")
    run_case("partial", lambda r: r.update(status="partial"), "partial_uncertainty")
    run_case("example", lambda r: None, "example_flag", example=True)
    run_case("example_leak", lambda r: r.update(EXAMPLE=True), "example_leak", example=False)
    run_case("no_evidence", lambda r: r["terms"][0].update(evidence_ids=[]), "term_evidence")
    run_case("coverage_missing", lambda r: r["terms"][0].pop("covered_by"), "coverage_missing")
    run_case("coverage_bad_topic", lambda r: r["terms"][0].update(covered_by="不存在的主题"), "coverage_bad_topic")

    def _with_pool(r):
        r["terms"][0]["covered_by"] = "主题一"
        r["topics"] = [
            {"topic": "主题一", "covered": True, "term_ids": ["PM001"]},
            {"topic": "主题二", "covered": False, "term_ids": []},
        ]
        r["core_terms"] = ["PM001"]
        r["coverage_pool"] = [
            {"term_id": "PM001", "zh": "多孔材料", "covered_by": "主题一", "in_main": True},
            {"term_id": "PM002", "zh": "孔容", "covered_by": "主题二", "in_main": False},
        ]

    run_case("pool_valid", _with_pool, None, corpus=pool_root)

    def _pool_missing(r):
        _with_pool(r)
        r.pop("coverage_pool", None)

    run_case("pool_missing", _pool_missing, "coverage_pool_missing", corpus=pool_root)

    def _pool_bad_main(r):
        _with_pool(r)
        r["coverage_pool"][1]["in_main"] = True

    run_case("pool_bad_main", _pool_bad_main, "coverage_pool_main", corpus=pool_root)

    def _pool_bad_topic(r):
        _with_pool(r)
        r["coverage_pool"][1]["covered_by"] = "主题三"

    run_case("pool_bad_topic", _pool_bad_topic, "coverage_pool_bad_topic", corpus=pool_root)

    def _csv_mismatch(path):
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text.replace("多孔材料", "错误术语", 1))

    run_case("csv_mismatch", lambda r: None, "terms_csv_value", csv_mutate=_csv_mismatch)

    def _c03_missing(r):
        r.update(
            case_type="c03_maintain",
            requests_handled=[{"request_id": "RQ01", "kind": "check", "note": "只处理一项", "change_ids": []}],
            changes=[],
            uncertainty=[],
        )

    run_case("c03_missing_request", _c03_missing, "c03_request_ids", corpus=c03_root)

    def _c03_wrong_order(r):
        r.update(
            case_type="c03_maintain",
            requests_handled=[
                {"request_id": "RQ02", "kind": "check", "note": "第二项", "change_ids": []},
                {"request_id": "RQ01", "kind": "check", "note": "第一项", "change_ids": []},
            ],
            changes=[],
            uncertainty=[],
        )

    run_case("c03_request_order", _c03_wrong_order, "c03_request_order", corpus=c03_root)

    # Exception path: no input must still produce status + uncertainty, never crash.
    no_input_out = os.path.join(tmpdir, "no_input_out")
    package_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    proc = subprocess.run(
        [sys.executable, os.path.join(package_root, "scripts", "run.py"), "--out", no_input_out],
        cwd=package_root,
        capture_output=True,
        text=True,
    )
    no_input_result = {}
    no_input_path = os.path.join(no_input_out, "result.json")
    if os.path.isfile(no_input_path):
        with open(no_input_path, "r", encoding="utf-8") as fh:
            no_input_result = json.load(fh)
    no_input_ok = (
        proc.returncode == 0
        and no_input_result.get("status") == "cannot_determine"
        and bool(no_input_result.get("uncertainty"))
        and os.path.isfile(os.path.join(no_input_out, "run-log.json"))
    )
    results.append(("no_input_status_uncertainty", no_input_ok, [] if no_input_ok else ["no_input_status_uncertainty"]))

    ok_all = True
    for name, ok, names in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name} {'caught=' + ','.join(names) if names else 'clean'}")
        ok_all = ok_all and ok
    return 0 if ok_all else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a terminology run against its contract.")
    parser.add_argument("--result", default=os.path.join("examples", "example_result.json"))
    parser.add_argument("--corpus", help="case directory used to verify quotes")
    parser.add_argument("--package", help="package root for path/size checks")
    parser.add_argument("--example", action="store_true", help="expect EXAMPLE=true")
    parser.add_argument("--formal", action="store_true", help="expect no EXAMPLE flag")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--consistency", action="store_true", help="cross-check lexicon, style, docs and outputs")
    args = parser.parse_args(argv)

    here = os.path.dirname(os.path.abspath(__file__))
    package = args.package or os.path.dirname(here)
    if args.consistency:
        problems = check_consistency(package)
        if problems:
            for name, detail in problems:
                print(f"[FAIL] {name}: {detail}")
            print(f"ok: False ({len(problems)} problem(s))")
            return 1
        print("ok: True")
        print("[PASS] consistency lexicon ids/zh/en/definitions")
        print("[PASS] consistency misconceptions -> lexicon")
        print("[PASS] consistency style examples -> lexicon")
        print("[PASS] consistency docs refs -> files")
        print("[PASS] consistency C01-C03 terms / CSV / coverage_pool / requests")
        return 0
    if args.selftest:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            return selftest(tmp)

    result_path = args.result
    if not os.path.isabs(result_path):
        candidate = os.path.join(package, result_path)
        result_path = candidate if os.path.isfile(candidate) else result_path
    corpus_root = args.corpus
    if not corpus_root:
        try:
            result = json.loads(read_text(result_path))
            name = result.get("run", {}).get("input_dir") or "c02"
        except (OSError, ValueError):
            name = "c02"
        for option in (os.path.join(package, "examples", name), os.path.join(package, "examples", "c02")):
            if os.path.isdir(option):
                corpus_root = option
                break
    example_expected = True if args.example else (False if args.formal else None)
    problems, result = check_result(result_path, corpus_root=corpus_root, package_root=package,
                                    example_expected=example_expected, check_package=True)
    if problems:
        for name, detail in problems:
            print(f"[FAIL] {name}: {detail}")
        print(f"ok: False ({len(problems)} problem(s))")
        return 1
    print("ok: True")
    print(f"[PASS] contract fields, {len(result.get('terms', []))} terms, {len(result.get('evidence', []))} evidence records")
    print(f"[PASS] quotes verified against {corpus_root}")
    print(f"[PASS] package limits and relative paths")
    return 0


if __name__ == "__main__":
    sys.exit(main())
