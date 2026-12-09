"""Contract, provenance and package self-checks."""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

import common
import judge

TOP_REQUIRED = ("case_id", "result", "evidence", "status", "uncertainties")
ITEM_REQUIRED = (
    "candidate_id",
    "observed_feature",
    "decision",
    "context_function",
    "basis",
    "action",
)


def _problem(problems: list[str], code: str, message: str) -> None:
    problems.append(f"{code}: {message}")


def _paragraph_map(packet: dict[str, Any]) -> dict[str, str]:
    return {
        str(p.get("paragraph_id", "")): str(p.get("text", ""))
        for p in packet.get("document", {}).get("paragraphs", [])
    }


def _candidate_ids(packet: dict[str, Any]) -> list[str]:
    return [str(c.get("candidate_id", "")) for c in packet.get("candidates", [])]


def check_result(result: dict[str, Any], packet: dict[str, Any], *, formal: bool = False) -> list[str]:
    problems: list[str] = []
    if not isinstance(result, dict):
        return ["top_not_object: result.json 顶层不是对象"]
    for key in TOP_REQUIRED:
        if key not in result:
            _problem(problems, "missing_top", f"缺少顶层字段 {key}")
    if not str(result.get("case_id", "")).strip():
        _problem(problems, "missing_case_id", "case_id 为空")
    elif packet.get("case_id") and str(result.get("case_id")) != str(packet.get("case_id")):
        _problem(problems, "case_id_mismatch", f"result.case_id={result.get('case_id')!r} 与 packet.case_id={packet.get('case_id')!r} 不一致")
    status = str(result.get("status", ""))
    if status not in common.STATUS_VALUES:
        _problem(problems, "bad_status", f"status={status!r} 不在允许值内")
    uncertainties = result.get("uncertainties")
    if not isinstance(uncertainties, list):
        _problem(problems, "bad_uncertainties", "uncertainties 必须是数组")
    elif status == "partial" and not uncertainties:
        _problem(problems, "partial_without_uncertainty", "status=partial 但 uncertainties 为空")
    if formal and result.get("EXAMPLE") is True:
        _problem(problems, "example_in_formal", "正式产出不得带 EXAMPLE=true")

    results = result.get("result")
    if not isinstance(results, list):
        _problem(problems, "bad_result", "result 必须是数组")
        results = []
    evidence = result.get("evidence")
    if not isinstance(evidence, list):
        _problem(problems, "bad_evidence", "evidence 必须是数组")
        evidence = []
    elif not evidence and results:
        _problem(problems, "bad_evidence", "有候选判断时 evidence 必须是非空数组")

    expected = _candidate_ids(packet)
    expected_set = set(expected)
    candidate_map = {
        str(c.get("candidate_id", "")): c
        for c in packet.get("candidates", [])
        if isinstance(c, dict)
    }
    seen: set[str] = set()
    used_anchor_spans: dict[tuple[str, int, int], str] = {}
    for index, item in enumerate(results):
        prefix = f"result[{index}]"
        if not isinstance(item, dict):
            _problem(problems, "item_not_object", f"{prefix} 不是对象")
            continue
        cid = str(item.get("candidate_id", ""))
        if not cid:
            _problem(problems, "missing_candidate_id", f"{prefix} 缺少 candidate_id")
        elif cid not in expected_set:
            _problem(problems, "unknown_candidate", f"{cid} 不在 packet 候选清单中")
        if cid in seen:
            _problem(problems, "duplicate_candidate", f"{cid} 在 result 中重复")
        seen.add(cid)
        for key in ITEM_REQUIRED:
            value = item.get(key)
            if isinstance(value, str):
                if not value.strip():
                    _problem(problems, "empty_field", f"{cid or prefix}.{key} 为空")
            elif value is None:
                _problem(problems, "missing_field", f"{cid or prefix}.{key} 缺失")
        decision = str(item.get("decision", ""))
        if decision not in common.DECISION_VALUES:
            _problem(problems, "bad_decision", f"{cid or prefix}.decision={decision!r}")
        decision_zh = item.get("decision_zh")
        if decision_zh is not None:
            wanted = "应修改" if decision == "revise" else "应保留"
            if decision_zh != wanted:
                _problem(problems, "decision_zh_mismatch", f"{cid}: decision_zh 与 decision 不一致")
        confidence = item.get("confidence")
        if confidence is not None and str(confidence).lower() not in {"high", "medium", "low"}:
            _problem(problems, "bad_confidence", f"{cid}: confidence={confidence!r} 不在 high/medium/low 内")
        # Revise gate: a revise must be able to say "deleting it loses nothing"
        # and must not claim a protected academic function at the same time.
        protected = str(item.get("protected_function") or "")
        loss = str(item.get("loss_if_deleted") or "")
        anchor_text = str(item.get("function_anchor") or "")
        if decision == "revise":
            if protected:
                _problem(problems, "revise_with_protection", f"{cid}: 判改却声明承担{protected}，违反默认保留")
            source_candidate = candidate_map.get(cid)
            if source_candidate:
                recomputed = judge._protected_functions(source_candidate)
                if recomputed:
                    _problem(
                        problems,
                        "revise_with_protection",
                        f"{cid}: 从 packet 原文重算到保护功能“{recomputed[0][0]}”，与 revise 冲突",
                    )
            if not loss.startswith("没有损失"):
                _problem(problems, "revise_without_loss", f"{cid}: 判改缺少“没有损失”的删除损失说明")
        elif decision == "keep" and protected:
            if not anchor_text:
                _problem(problems, "keep_missing_function_anchor", f"{cid}: 保留项声明{protected}但没有原句锚点")
            elif anchor_text not in str(item.get("basis", "")) and anchor_text not in str(item.get("context_function", "")):
                _problem(problems, "keep_function_anchor_unlinked", f"{cid}: 功能锚点未写入依据或语境功能")
        elif decision == "keep" and not protected:
            _problem(problems, "keep_without_protection", f"{cid}: 保留项未标明所保护的定义/条件/方法顺序/证据边界/章节功能")
        basis = item.get("basis")
        if isinstance(basis, str) and not basis.strip():
            _problem(problems, "empty_basis", f"{cid}: basis 为空")
        anchor = item.get("anchor")
        if not isinstance(anchor, dict):
            _problem(problems, "missing_anchor", f"{cid}: 缺少可回查 anchor 对象")
            continue
        para_id = str(anchor.get("paragraph_id", ""))
        quote = str(anchor.get("quote", ""))
        paragraph = _paragraph_map(packet).get(para_id, "")
        anchor_status = str(item.get("anchor_status") or anchor.get("status") or "matched")
        if not para_id:
            _problem(problems, "anchor_para", f"{cid}: anchor.paragraph_id 为空")
        elif paragraph == "":
            _problem(problems, "anchor_para_missing", f"{cid}: 找不到段落 {para_id}")
        elif anchor_status == "matched" and not quote:
            _problem(problems, "anchor_quote_empty", f"{cid}: 已匹配候选但 quote 为空")
        elif anchor_status == "matched" and not common.quote_in_text(paragraph, quote):
            _problem(problems, "quote_unverified", f"{cid}: quote 在 {para_id} 中找不到（{quote[:40]!r}）")
        if anchor_status == "matched" and quote and isinstance(basis, str) and not common.quote_in_text(basis, quote):
            _problem(problems, "basis_quote_missing", f"{cid}: basis 未包含 anchor.quote 的逐字引句")
        if anchor_status == "matched" and paragraph:
            start = anchor.get("char_start")
            end = anchor.get("char_end")
            if isinstance(start, int) and isinstance(end, int) and 0 <= start < end:
                span_key = (para_id, start, end)
                previous = used_anchor_spans.get(span_key)
                if previous and previous != cid:
                    _problem(
                        problems,
                        "duplicate_anchor_span",
                        f"{cid} 与 {previous} 共用同一锚点 {para_id}:{start}-{end}；重复引句应区分 occurrence",
                    )
                used_anchor_spans[span_key] = cid
                occurrence = anchor.get("occurrence")
                if quote and isinstance(occurrence, int) and occurrence > 1:
                    spans: list[tuple[int, int]] = []
                    cursor = 0
                    while cursor <= len(paragraph):
                        pos = paragraph.find(quote, cursor)
                        if pos < 0:
                            break
                        spans.append((pos, pos + len(quote)))
                        cursor = pos + max(1, len(quote))
                    if len(spans) >= occurrence and (start, end) != spans[occurrence - 1]:
                        _problem(
                            problems,
                            "occurrence_mismatch",
                            f"{cid}: anchor.occurrence={occurrence} 与字符位置 {start}-{end} 不一致",
                        )

    for cid in expected:
        if cid not in seen:
            _problem(problems, "coverage_missing", f"候选 {cid} 未被报告")
    extra = seen - expected_set
    for cid in sorted(extra):
        _problem(problems, "coverage_extra", f"结果包含清单外候选 {cid}")

    evidence_ids: set[str] = set()
    paragraph_map = _paragraph_map(packet)
    for index, item in enumerate(evidence):
        if not isinstance(item, dict):
            _problem(problems, "evidence_not_object", f"evidence[{index}] 不是对象")
            continue
        cid = str(item.get("candidate_id", ""))
        if not cid:
            _problem(problems, "evidence_cid", f"evidence[{index}] 缺少 candidate_id")
        elif cid not in expected_set:
            _problem(problems, "evidence_unknown", f"evidence[{index}] 指向未知候选 {cid}")
        evidence_ids.add(cid)
        for key in ("source", "locator"):
            if not str(item.get(key, "")).strip():
                _problem(problems, "evidence_locator", f"evidence[{index}].{key} 为空")
        quote = str(item.get("quote", "")).strip()
        if quote:
            para_id = ""
            for result_item in results:
                if isinstance(result_item, dict) and str(result_item.get("candidate_id")) == cid:
                    para_id = str((result_item.get("anchor") or {}).get("paragraph_id", ""))
                    break
            paragraph = paragraph_map.get(para_id, "")
            if paragraph and not common.quote_in_text(paragraph, quote):
                _problem(problems, "evidence_quote_unverified", f"evidence[{index}] 引句在 {para_id} 中找不到")
        elif str(item.get("relation")) != "anchor_unmatched":
            _problem(problems, "evidence_quote_empty", f"evidence[{index}] quote 为空且不是锚点缺失")
    for cid in expected:
        if cid not in evidence_ids:
            _problem(problems, "evidence_missing", f"候选 {cid} 没有 evidence 记录")
    return problems


def check_package(root: str | Path) -> list[str]:
    problems: list[str] = []
    root = Path(root)
    stats = common.package_stats(root)
    if stats["file_count"] > 50:
        _problem(problems, "too_many_files", f"文件总数 {stats['file_count']} > 50")
    if stats["text_count"] > 50:
        _problem(problems, "too_many_text_files", f"文本文件 {stats['text_count']} > 50")
    if stats["max_text_bytes"] > 500 * 1024:
        _problem(problems, "text_file_too_large", f"最大文本文件 {stats['max_text_bytes']} > 500KB")
    if stats["total_text_bytes"] > 2 * 1024 * 1024:
        _problem(problems, "package_too_large", f"文本总计 {stats['total_text_bytes']} > 2MB")
    if stats["binary_files"]:
        _problem(problems, "binary_file", "包含不允许的二进制文件：" + ", ".join(stats["binary_files"]))
    illegal = [name for name in stats["unknown_files"] if name != "LICENSE"]
    if illegal:
        _problem(problems, "illegal_file_type", "包含题面未允许的文本类型：" + ", ".join(illegal))
    for p in common.all_files(root):
        if p.is_symlink():
            _problem(problems, "symlink", f"包含符号链接：{p.name}")
    if not (root / "SKILL.md").is_file():
        _problem(problems, "missing_skill", "根目录缺少 SKILL.md")
    else:
        skill_text = (root / "SKILL.md").read_text(encoding="utf-8-sig")
        if not skill_text.startswith("---"):
            _problem(problems, "skill_frontmatter", "SKILL.md 缺少 YAML frontmatter")
        else:
            front = skill_text.split("---", 2)[1] if skill_text.count("---") >= 2 else ""
            if not re.search(r"(?m)^name:\s*\S+", front):
                _problem(problems, "skill_name", "SKILL.md frontmatter 缺少 name")
            if not re.search(r"(?m)^description:\s*\S+", front):
                _problem(problems, "skill_description", "SKILL.md frontmatter 缺少 description")
    for p in common.text_files(root):
        try:
            text = p.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            _problem(problems, "not_utf8", f"{p.name} 不是 UTF-8 文本")
            continue
        if common.contains_windows_abs_path(text):
            _problem(problems, "absolute_path", f"{p.name} 含本机绝对路径")
    if not (root / "SUBMISSION.md").is_file():
        _problem(problems, "missing_submission", "根目录缺少 SUBMISSION.md")
    else:
        submission = (root / "SUBMISSION.md").read_text(encoding="utf-8-sig")
        for phrase in ("好任务", "好作品", "好效果"):
            if phrase not in submission:
                _problem(problems, "submission_phrase", f"SUBMISSION.md 缺少「{phrase}」")
    if not (root / "GITHUB_URL.txt").is_file():
        _problem(problems, "missing_github", "根目录缺少 GITHUB_URL.txt")
    else:
        raw = (root / "GITHUB_URL.txt").read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            _problem(problems, "github_bom", "GITHUB_URL.txt 带 BOM")
        try:
            github = raw.decode("utf-8")
        except UnicodeDecodeError:
            github = ""
            _problem(problems, "github_encoding", "GITHUB_URL.txt 不是 UTF-8")
        lines = github.splitlines()
        if not lines or not lines[0].strip():
            _problem(problems, "github_first_line", "GITHUB_URL.txt 首行为空")
        if len(lines) >= 2 and lines[1].strip():
            second = lines[1].strip().replace("\\", "/")
            if second.startswith("/") or re.match(r"(?i)^[A-Z]:/", second) or ".." in second.split("/"):
                _problem(problems, "github_second_line", "GITHUB_URL.txt 第二行必须是提交目录内的相对路径")
        if github and not github.endswith("\n"):
            _problem(problems, "github_newline", "GITHUB_URL.txt 末尾缺少换行")
        if "\r" in github:
            _problem(problems, "github_crlf", "GITHUB_URL.txt 含 CRLF")
    return problems


def _load_example(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    packet = common.load_json(root / "examples" / "example_packet.json", default={})
    result = common.load_json(root / "examples" / "example_result.json", default={})
    return packet, result


def selftest(root: Path) -> int:
    packet, result = _load_example(root)
    if not packet or not result:
        print("selftest: 无法读取 examples/example_packet.json 与 example_result.json")
        return 1
    cases: list[tuple[str, dict[str, Any]]] = []
    cases.append(("good", copy.deepcopy(result)))
    bad = copy.deepcopy(result)
    bad["result"][0].pop("decision", None)
    cases.append(("missing_decision", bad))
    bad = copy.deepcopy(result)
    bad["result"][1]["candidate_id"] = bad["result"][0]["candidate_id"]
    cases.append(("duplicate_id", bad))
    bad = copy.deepcopy(result)
    bad["result"][0]["decision"] = "maybe"
    cases.append(("invalid_decision", bad))
    bad = copy.deepcopy(result)
    bad["result"][0]["anchor"]["quote"] = "这句话不在原稿里XYZ"
    cases.append(("fabricated_quote", bad))
    bad = copy.deepcopy(result)
    bad["result"].pop()
    cases.append(("missing_coverage", bad))
    bad = copy.deepcopy(result)
    bad["status"] = "partial"
    bad["uncertainties"] = []
    cases.append(("partial_no_uncertainty", bad))
    bad = copy.deepcopy(result)
    bad["EXAMPLE"] = True
    cases.append(("example_in_formal", bad))
    bad = copy.deepcopy(result)
    bad["evidence"] = []
    cases.append(("empty_evidence", bad))
    bad = copy.deepcopy(result)
    bad["result"][0]["basis"] = "见第 7 段"
    cases.append(("basis_without_quote", bad))
    bad = copy.deepcopy(result)
    bad["case_id"] = "OTHER-CASE"
    cases.append(("case_id_mismatch", bad))
    bad = copy.deepcopy(result)
    bad.pop("case_id", None)
    cases.append(("missing_top", bad))
    bad = copy.deepcopy(result)
    bad["result"][0]["decision_zh"] = "应保留" if bad["result"][0].get("decision") == "revise" else "应修改"
    cases.append(("decision_zh_mismatch", bad))
    bad = copy.deepcopy(result)
    bad["result"][0].pop("action", None)
    cases.append(("missing_action", bad))
    bad = copy.deepcopy(result)
    bad["result"][1]["anchor"] = copy.deepcopy(bad["result"][0]["anchor"])
    cases.append(("duplicate_anchor_span", bad))
    revise_index = next(
        (i for i, item in enumerate(result["result"]) if item.get("decision") == "revise"), 0
    )
    bad = copy.deepcopy(result)
    bad["result"][revise_index]["protected_function"] = "定义"
    bad["result"][revise_index]["function_anchor"] = "是指"
    cases.append(("revise_with_protection", bad))
    bad = copy.deepcopy(result)
    bad["result"][revise_index]["loss_if_deleted"] = ""
    cases.append(("revise_without_loss", bad))
    keep_index = next(
        (i for i, item in enumerate(result["result"]) if item.get("decision") == "keep"), 0
    )
    bad = copy.deepcopy(result)
    bad["result"][keep_index]["protected_function"] = "结论边界"
    bad["result"][keep_index]["function_anchor"] = ""
    cases.append(("keep_without_function_anchor", bad))

    expected_fail = {
        "missing_decision",
        "duplicate_id",
        "invalid_decision",
        "fabricated_quote",
        "basis_without_quote",
        "case_id_mismatch",
        "missing_coverage",
        "partial_no_uncertainty",
        "example_in_formal",
        "empty_evidence",
        "missing_top",
        "decision_zh_mismatch",
        "missing_action",
        "duplicate_anchor_span",
        "revise_with_protection",
        "revise_without_loss",
        "keep_without_function_anchor",
    }
    failures: list[str] = []
    good_problems = check_result(result, packet, formal=False)
    if good_problems:
        failures.append("good fixture unexpectedly failed: " + good_problems[0])
        print("selftest: good fixture problems:")
        for problem in good_problems:
            print("  " + problem)
    for name, candidate in cases:
        problems = check_result(candidate, packet, formal=(name == "example_in_formal"))
        if name == "good":
            continue
        if name in expected_fail and not problems:
            failures.append(name)
        if name not in expected_fail and problems:
            failures.append(name)
    total = len(cases)
    print(f"selftest: {total - len(failures)}/{total} passed")
    for failure in failures:
        print("  FAIL " + failure)
    return 0 if not failures else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate result.json and the Skill package.")
    parser.add_argument("--result", default="", help="result.json path")
    parser.add_argument("--packet", default="", help="packet.json path")
    parser.add_argument("--formal", action="store_true", help="reject EXAMPLE in result")
    parser.add_argument("--package", nargs="?", const="", default=None, help="check package limits")
    parser.add_argument("--selftest", action="store_true", help="run checker fixtures")
    args = parser.parse_args(argv)
    root = common.package_root()

    if args.selftest:
        return selftest(root)

    problems: list[str] = []
    if args.package is not None:
        package_root = Path(args.package) if args.package else root
        problems.extend(check_package(package_root))

    if args.result or not args.package:
        result_path = Path(args.result) if args.result else root / "examples" / "example_result.json"
        packet_path = Path(args.packet) if args.packet else root / "examples" / "example_packet.json"
        result = common.load_json(result_path, default={})
        packet = common.load_json(packet_path, default={})
        if not result:
            problems.append(f"result_not_found: {result_path.name}")
        if not packet:
            problems.append(f"packet_not_found: {packet_path.name}")
        if result and packet:
            problems.extend(check_result(result, packet, formal=args.formal))

    if problems:
        print(f"selfcheck: {len(problems)} problem(s)")
        for problem in problems:
            print("  " + problem)
        return 1
    print("selfcheck: OK")
    if args.package is not None:
        github = root / "GITHUB_URL.txt"
        if github.is_file() and github.read_text(encoding="utf-8-sig").startswith("REPO_URL_PENDING"):
            print("selfcheck: note: GITHUB_URL.txt 仍是 REPO_URL_PENDING，官方 GitHub 链接项会丢分")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
