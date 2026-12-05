#!/usr/bin/env python3
"""Pre-send boundary check for one deliverable.

The planner says what this turn should be. This checker looks at the text that
is about to be sent and asks whether it still obeys that decision:

    faithful/verbatim  -> negations and limits survived, no editorial cleanup
    local scope        -> the edit did not spread past the authorized unit
    a named source     -> numbers come from that source, not from an older draft

It is a guard, not a grader: findings are heuristics with evidence, and the
agent must fix or explain them before sending.

CLI
  python3 scripts/guard.py check --mode faithful_translation --scope P02 \
      --target en --text answer.md --source examples/C03/materials/source.txt
Exit code 0 = no error-level finding.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

NEG_RE = re.compile(
    r"不|未|无|非|没有|不能|无法|否|not\b|n't\b|\bno\b|cannot|without|exclude|did not|does not|do not",
    re.I,
)
HEDGE_RE = re.compile(
    r"可能|或许|也许|在一定程度上|倾向于|推测|似乎|尚不|may\b|might\b|could\b|possibly|suggest|appear",
    re.I,
)
LIMIT_RE = re.compile(
    r"\bonly\b|\bsolely\b|\bat\s+most\b|\bat\s+least\b|仅|只(?!要|有|是)|唯一|限于|至多|至少",
    re.I,
)
EDIT_LEAK_RE = re.compile(
    r"已清理[^。；\n]{0,6}退让|已删除[^。；\n]{0,6}退让|删去[^。；\n]{0,6}退让"
    r"|强化论证|去除[^。；\n]{0,6}退让|清理了[^。；\n]{0,6}退让"
    r"|removed\s+hedging|cleaned\s+the\s+(?:draft|text|argument|prose)"
    r"|strengthened\s+the\s+(?:argument|claim|case)|we\s+deleted\s+the\s+(?:hedging|claim)",
    re.I,
)
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
SENTENCE_END_RE = re.compile(r"[。！？!?]|\.(?=\s|$)")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

FAITHFUL = ("faithful_translation", "verbatim_excerpt")
KNOWN_MODES = FAITHFUL + ("judgment", "explain", "polish", "local_edit", "drafting", "clarify")


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _numbers(text: str) -> dict[float, str]:
    """Map numeric value -> first spelling, so 12.4 and 12.40 compare equal."""
    out: dict[float, str] = {}
    for token in NUMBER_RE.findall(text):
        out.setdefault(round(float(token), 6), token)
    return out


def finding(code: str, severity: str, detail: str) -> dict[str, str]:
    return {"code": code, "severity": severity, "detail": detail}


def check(text: str, mode: str = "", scope: str = "", target: str = "same",
          source: str = "") -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    body = text or ""
    if not body.strip():
        return [finding("EMPTY", "error", "交付文本为空")]

    if not mode:
        findings.append(finding(
            "MODE_UNSPECIFIED", "warn", "未指定动作，忠实性/清稿检查被跳过"))
    elif mode not in KNOWN_MODES:
        findings.append(finding("MODE_UNKNOWN", "error", "未知动作：%s" % mode))
    if mode in FAITHFUL and not source:
        findings.append(finding(
            "SOURCE_MISSING", "warn", "未提供来源，未做否定/数字比对"))

    if mode in FAITHFUL and source:
        src_neg = len(NEG_RE.findall(source))
        out_neg = len(NEG_RE.findall(body))
        if src_neg and not out_neg:
            findings.append(finding(
                "NEGATION_LOST", "error",
                "原文有 %d 处否定/排除表达，译文一处也没有" % src_neg))
        elif src_neg >= 3 and out_neg * 2 < src_neg:
            findings.append(finding(
                "NEGATION_DROP", "error",
                "原文否定表达 %d 处，译文仅 %d 处，疑似被清稿" % (src_neg, out_neg)))
        src_hedge = len(HEDGE_RE.findall(source))
        out_hedge = len(HEDGE_RE.findall(body))
        if src_hedge >= 2 and out_hedge == 0:
            findings.append(finding(
                "HEDGE_LOST", "warn",
                "原文有 %d 处推测/限定，译文全部消失" % src_hedge))
        src_limit = len(LIMIT_RE.findall(source))
        out_limit = len(LIMIT_RE.findall(body))
        if src_limit and not out_limit:
            findings.append(finding(
                "LIMIT_LOST", "error",
                "原文有 %d 处 only/仅/只/至少等限定，译文一处也没有" % src_limit))

    if mode in FAITHFUL:
        leak = EDIT_LEAK_RE.search(body)
        if leak:
            findings.append(finding(
                "EDIT_LEAK", "error",
                "忠实类交付件出现清稿痕迹：%s" % leak.group(0)))

    if mode == "verbatim_excerpt" and source:
        candidate = body.strip()
        # Agents often wrap a verbatim excerpt in quotation marks or put a short
        # label ("A / 意见原文") above it; neither is part of the source.
        unquoted = candidate.strip("\"'“”‘’")
        candidates = [candidate, unquoted]
        for block in re.split(r"\n\s*\n", candidate):
            block = block.strip()
            candidates.append(block)
            candidates.extend(line.strip() for line in block.splitlines())
        if not any(len(item) >= 8 and squash(item) in squash(source) for item in candidates):
            findings.append(finding(
                "VERBATIM_ALTERED", "error",
                "摘录不是原文的连续片段（去空白后比对）"))

    if scope == "first_sentence" or scope.startswith("sentence_"):
        counted = re.sub(r"\b(?:e\.g|i\.e|et al|vs|Fig|approx|Dr|Prof)\.", "", body, flags=re.I)
        sentence_count = len(SENTENCE_END_RE.findall(counted))
        if sentence_count > 1:
            findings.append(finding(
                "SCOPE_EXPANDED", "error",
                "只授权一句，交付却含 %d 个句子" % sentence_count))
    if scope in ("P02", "specified_paragraph", "one_paragraph") and "\n\n" in body.strip():
        findings.append(finding(
            "SCOPE_EXPANDED", "error",
            "只授权一段，交付含多个段落"))

    if target == "en":
        letters = [ch for ch in body if not ch.isspace()]
        cjk = len(CJK_RE.findall(body))
        if letters and cjk / len(letters) > 0.2:
            findings.append(finding(
                "LANGUAGE_MISMATCH", "error",
                "要求英文交付，正文中文占比 %.0f%%" % (100.0 * cjk / len(letters))))
    if target == "zh":
        cjk = len(CJK_RE.findall(body))
        if len(body) > 40 and cjk < 10:
            findings.append(finding(
                "LANGUAGE_MISMATCH", "error", "要求中文交付，正文几乎没有中文"))

    if source and mode in FAITHFUL:
        src_numbers = _numbers(source)
        drift = [token for value, token in _numbers(body).items() if value not in src_numbers]
        if drift:
            findings.append(finding(
                "NUMBER_DRIFT", "error",
                "交付出现来源中没有的数字：%s" % ", ".join(sorted(drift)[:6])))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Boundary check for one deliverable")
    sub = parser.add_subparsers(dest="cmd", required=True)
    cmd = sub.add_parser("check")
    cmd.add_argument("--text", required=True)
    cmd.add_argument("--source", default="")
    cmd.add_argument("--mode", default="")
    cmd.add_argument("--scope", default="")
    cmd.add_argument("--target", default="same")
    cmd.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    with open(args.text, encoding="utf-8") as handle:
        body = handle.read()
    source = ""
    if args.source:
        with open(args.source, encoding="utf-8") as handle:
            source = handle.read()

    findings = check(body, args.mode, args.scope, args.target, source)
    errors = [item for item in findings if item["severity"] == "error"]
    if args.json:
        print(json.dumps({"findings": findings, "errors": len(errors)}, ensure_ascii=False, indent=2))
    else:
        print("findings: %d | errors: %d" % (len(findings), len(errors)))
        for item in findings:
            print("  [%s] %s: %s" % (item["severity"], item["code"], item["detail"]))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
