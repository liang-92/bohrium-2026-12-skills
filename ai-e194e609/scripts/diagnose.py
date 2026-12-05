# -*- coding: utf-8 -*-
"""Diagnose AI-ish surface features before rewriting.

This module never rewrites text.  It labels *candidates* so the writer can
decide what is worth changing; facts, numbers, citations and hedges stay put.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from typing import Any, Dict, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

PATTERNS = [
    ("empty_metadiscourse", "空泛元话语",
     r"值得注意的是|需要指出的是|众所周知|不难发现|综上所述|综上|总的来说|总而言之|显而易见|毋庸置疑|值得一提的是"),
    ("nominalization", "名词化套壳",
     r"对[^。；;]{2,20}(?:进行|开展|实施)[^。；;]{0,12}(?:分析|研究|探讨|评估|优化)"
     r"|(?:分析|研究|探讨|评估|优化)的(?:过程|结果|工作)"),
    ("vague_hedge", "模糊限定",
     r"具有一定的|具有一定|在一定程度上|某种程度上|相对来说|相对而言|在某种意义上"),
    ("vague_scope", "范围壳",
     r"在?[^。；;]{0,12}方面|层面|角度"),
    ("abstract_claim", "抽象表态",
     r"具有重要意义|具有重要价值|具有可行性|具有优势|具有潜力|具有前景"
     r"|提供了(?:新的|重要的)?(?:思路|参考|依据)|奠定了基础|开辟了(?:新的)?(?:方向|路径)"),
    ("passive", "被动/无主句", r"被[^。；;]{1,12}(?:认为|发现|证实|证明|提出)|受到[^。；;]{1,12}(?:关注|重视)|得到了[^。；;]{1,12}"),
    ("trend_repetition", "趋势动词重复", r"显示|表明|发现|揭示"),
    ("formulaic_triad", "首先其次最后", r"首先|其次|最后"),
]

AI_FEATURE_CODES = {code for code, _, _ in PATTERNS}
CONNECTIVES = ["此外", "同时", "然而", "因此", "综上", "总之", "换言之", "也就是说",
               "相比", "以及", "首先", "其次", "最后",
               "however", "moreover", "furthermore", "therefore", "in addition"]


def _sentences(value: str) -> List[str]:
    return [x.strip() for x in re.split(r"[。；;.!?]+", value) if x.strip()]


def _longest_sentence(value: str) -> int:
    sents = _sentences(value)
    if not sents:
        return 0
    return max(len(re.sub(r"\s+", "", x)) for x in sents)


def _repeated_ngram(value: str, n: int = 4) -> List[str]:
    s = re.sub(r"[\s，。；;、,.!?：“”\"'（）()]+", "", value)
    seen: Dict[str, int] = {}
    for i in range(max(0, len(s) - n + 1)):
        gram = s[i:i + n]
        seen[gram] = seen.get(gram, 0) + 1
    return sorted([g for g, c in seen.items() if c >= 2 and not g.isdigit()])[:5]


def diagnose_text(value: str) -> Dict[str, Any]:
    s = common.text(value)
    hits = []
    for code, label, pattern in PATTERNS:
        found = re.findall(pattern, s, re.I)
        if code == "trend_repetition":
            if len(found) >= 2:
                hits.append({"code": code, "label": label, "count": len(found)})
        elif found:
            hits.append({"code": code, "label": label, "count": len(found)})
    connector_hits = [x for x in CONNECTIVES if x in s.lower()]
    if len(connector_hits) >= 2:
        hits.append({"code": "connector_density", "label": "连接词堆叠", "count": len(connector_hits)})
    longest = _longest_sentence(s)
    if longest >= 60:
        hits.append({"code": "long_sentence", "label": "超长句", "count": longest})
    if s.count("，") >= 3 and longest >= 35:
        hits.append({"code": "comma_run", "label": "流水句", "count": s.count("，")})
    repeats = _repeated_ngram(s)
    if repeats:
        hits.append({"code": "repeated_ngram", "label": "四字串重复", "count": len(repeats)})
    codes = [h["code"] for h in hits]
    if not hits:
        advice = "未命中明显 AI 表面特征；若信息密度已高，可保持原样并说明理由。"
    elif "long_sentence" in codes or "comma_run" in codes or "connector_density" in codes:
        advice = "优先拆超长句、去连接词堆叠；数字、样本量、条件、引文和否定范围不动。"
    elif "empty_metadiscourse" in codes or "abstract_claim" in codes:
        advice = "删除空泛元话语或抽象表态，把评价落回具体对象和证据；不新增结论。"
    elif "nominalization" in codes:
        advice = "把“对……进行分析”还原为动词；保持主语、宾语和时态不变。"
    else:
        advice = "只做句法重排或压缩重复，保留全部事实、数字、引文和限定。"
    return {"features": [h["label"] for h in hits], "codes": codes, "hits": hits,
            "longest_sentence": longest, "repeated_ngrams": repeats, "advice": advice}


def diagnose_targets(targets: List[Dict[str, Any]]) -> Dict[str, Any]:
    out = {}
    for t in targets:
        tid = common.text(t.get("target_id")).upper()
        if not tid:
            continue
        item = diagnose_text(t.get("original"))
        item["paragraph_id"] = common.text(t.get("paragraph_id"))
        out[tid] = item
    return out


def write_diagnosis(work: str, diagnosis: Dict[str, Any]) -> None:
    common.write_json(os.path.join(work, "diagnosis.json"), diagnosis)
    lines = ["# AI 特征诊断", "",
             "只标候选，不自动改写；锁定段不进入诊断范围。", "",
             "| 目标 | 段落 | 命中特征 | 最长句 | 建议 |", "|---|---|---|---|---|"]
    for tid, item in diagnosis.items():
        lines.append("| %s | %s | %s | %s | %s |" % (
            tid, item.get("paragraph_id", ""),
            "、".join(item.get("features", [])) or "未命中",
            item.get("longest_sentence", 0), item.get("advice", "")))
    common.write_text(os.path.join(work, "diagnosis.md"), "\n".join(lines))


def selftest() -> int:
    sample = ("值得注意的是，本研究对叶片数据进行了系统分析，具有一定的参考价值。"
              "综上所述，相关结果具有重要意义，然而仍需进一步验证，同时应关注样本量。")
    d = diagnose_text(sample)
    codes = set(d["codes"])
    checks = [
        ("empty_metadiscourse", "empty_metadiscourse" in codes),
        ("nominalization", "nominalization" in codes),
        ("vague_hedge", "vague_hedge" in codes),
        ("abstract_claim", "abstract_claim" in codes),
        ("connector_density", "connector_density" in codes),
        ("advice", bool(d["advice"])),
        ("no_rewrite", "值得注意的是" in sample),
    ]
    bad = [name for name, ok in checks if not ok]
    print("DIAGNOSE_SELFTEST pass=%d fail=%d" % (len(checks) - len(bad), len(bad)))
    for name, ok in checks:
        print("%s %s" % ("PASS" if ok else "FAIL", name))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--text", default="")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.text:
        print(common.text(diagnose_text(args.text)))
        return 0
    targets_doc = common.as_dict(common.read_json(os.path.join(args.work, "targets.json"), {}))
    targets = [t for t in common.as_list(targets_doc.get("targets")) if isinstance(t, dict)]
    if not targets:
        print("DIAGNOSE cannot_determine: no targets.json")
        return 2
    diagnosis = diagnose_targets(targets)
    write_diagnosis(args.work, diagnosis)
    print("DIAGNOSE targets=%d" % len(diagnosis))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
