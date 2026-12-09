"""Verification gate for a discussion draft.

The checks are intentionally concrete and conservative. They do not try to
judge prose style; they check the failure modes that make a draft unusable or
scientifically unsafe:

- a required finding, negative result or limitation disappeared;
- a negative result was inverted into a significant positive effect while a
  null-result phrase remained elsewhere;
- a `to_verify` item was turned into a confirmed defect;
- an unsupported apology or concession appeared;
- a number, citation or DOI was invented;
- locked text was changed;
- the draft drifted outside the requested genre or word range;
- an observational result was upgraded to a causal claim.
"""

import re

from common import norm, sentences, word_count

CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
CITATION_RE = re.compile(
    r"\([A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?,?\s+(?:19|20)\d{2}\)|"
    r"\b[A-Z][A-Za-z\-]+\s+et\s+al\.?,?\s+(?:19|20)\d{2}\b|"
    r"doi:\s*10\.\d{4,9}/\S+|https?://\S+",
    re.IGNORECASE,
)
FORBIDDEN_HEADING_RE = re.compile(
    r"^\s*#{1,6}\s*(摘要|Abstract|方法|Methods?|结果|Results?|参考文献|References?|"
    r"自评|来源表|讨论|Discussion|Introduction|综述|Review)(?=\s|$|[:：]|部分|章节|表)",
    re.IGNORECASE,
)
TABLE_RE = re.compile(r"^\s*\|.*\|\s*$", re.MULTILINE)

OPEN_HEDGE = (
    "待核实", "尚待", "尚不", "尚不明确", "尚未", "未来", "后续", "需要验证",
    "待验证", "有待", "不能判断", "无法判断", "待确认", "open question",
    "unverified", "remain", "future", "not yet", "unclear", "whether",
    "是否", "能否", "可否",
)
DEFECT_WORDS = ("缺陷", "不足", "无效", "不可靠", "失败", "flaw", "invalid", "defect")
DEFECT_FRAME_RE = re.compile(
    r"(本研究|this study).{0,12}(存在|有|具有).{0,24}(缺陷|不足|无效|不可靠|失败|flaw|invalid|defect)"
    r"|(本研究|this study).{0,8}(主要|严重|根本).{0,4}(缺陷|不足|问题)"
)
NEGATIONS = ("不", "并非", "不是", "未", "无", "not", "no", "never")
CONCESSION = (
    "抱歉", "歉意", "深感遗憾", "严重不足", "重大缺陷", "结果不可靠", "完全不可靠",
    "本研究不足", "研究不足",
    "结论无效", "结果无效", "研究无效", "局限性很大", "样本量不足", "our study is limited",
    "we apologize", "the results are unreliable",
)
CAUSAL_WORDS = ("证明", "证实", "导致", "因果关系", "改善", "治愈", "预防", "疗效",
                "proves", "demonstrates", "causes")
DIRECTION_CUES = {
    "decrease": ("降低", "下降", "减少", "lower", "decrease", "reduc"),
    "increase": ("升高", "上升", "增加", "higher", "increase"),
    "improve": ("优于", "改善", "better", "improv"),
    "worse": ("劣于", "更差", "worse"),
}


def _key_phrases(text):
    text = str(text or "").strip()
    phrases = []
    for part in re.split(r"[，,；;。.!?！？：:（）()]", text):
        part = part.strip()
        if len(CJK_RE.findall(part)) >= 4:
            phrases.append(part[:14])
        else:
            words = re.findall(r"[A-Za-z0-9]+", part)
            if len(words) >= 3:
                phrases.append(" ".join(words[:4]))
    # Numeric values and CJK runs are often the only stable part of a finding
    # ("1.8 mmol/L", "次要终点心血管事件"); check them even when the full
    # sentence is paraphrased in the draft.
    phrases.extend(re.findall(r"\d+(?:\.\d+)?", text))
    phrases.extend(run[:14] for run in re.findall(r"[\u4e00-\u9fff]{4,}", text))
    if not phrases and text:
        phrases.append(text[:14])
    return [p for p in phrases if p]


def _covered(draft, text):
    low = norm(draft)
    for phrase in _key_phrases(text):
        if norm(phrase) in low:
            return True
    return False


def _sentence_for(draft, text):
    low_text = norm(text)
    for sentence in sentences(draft):
        if low_text in norm(sentence):
            return sentence
    for sentence in sentences(draft):
        if norm(sentence) in low_text or low_text in norm(sentence):
            return sentence
        for phrase in _key_phrases(text)[:3]:
            if norm(phrase) in norm(sentence):
                return sentence
    return ""


def _has_negation_before(sentence, index, window=10):
    prefix = sentence[max(0, index - window):index]
    return any(word in prefix for word in NEGATIONS)


def _defect_negated(sentence, index):
    """A defect is negated only by an explicit denial, not by '未控制'."""
    prefix = sentence[max(0, index - 14):index]
    return any(word in prefix for word in (
        "不是", "并非", "不存在", "没有", "无明显", "无", "不", "不作为", "不将", "不应视为",
        "not", "no",
    ))


def _finding_present(draft, item):
    """A finding is present only when its outcome, value and direction agree."""
    outcome = str(item.get("outcome") or item.get("text") or "").strip()
    if not outcome or not _covered(draft, outcome):
        return False
    value = str(item.get("value") or "")
    for number in set(NUMBER_RE.findall(value)):
        if number not in draft:
            return False
    p_value = str(item.get("p_value") or "")
    for number in set(NUMBER_RE.findall(p_value)):
        if number not in draft:
            return False
    cues = DIRECTION_CUES.get(str(item.get("direction") or "").lower())
    if cues and not any(norm(cue) in norm(draft) for cue in cues):
        return False
    return True


def _negative_present(draft, item):
    """A negative result needs its outcome, p value and a null-result phrase."""
    outcome = str(item.get("outcome") or item.get("text") or "").strip()
    if not outcome or not _covered(draft, outcome):
        return False
    p_value = str(item.get("p_value") or "")
    for number in set(NUMBER_RE.findall(p_value)):
        if number not in draft:
            return False
    null_cues = ("未见显著差异", "无显著差异", "未见差异", "无统计学差异",
                 "not significantly", "did not differ", "no significant")
    return any(cue in norm(draft) for cue in null_cues)


POSITIVE_CLAIM_CUES = (
    "显著改善", "显著提高", "显著优于", "显著增加", "显著降低", "显著减少",
    "显著差异", "统计学显著", "significantly improved", "significant improvement",
    "significantly higher", "significantly lower", "significantly increased",
    "significantly decreased", "significant difference",
)

# Direction-only rewrites do not contain a significance word, but still turn a
# null result into an apparent effect: "fasting glucose was lower than control
# (p=0.42)".  They are checked only when the sentence does not also state the
# null result, so "lower, but not significant" remains acceptable.
DIRECTION_CLAIM_CUES = (
    "降低", "下降", "减少", "升高", "增加", "改善", "优于", "低于", "高于",
    "更优", "更差", "lower", "higher", "reduced", "increased", "improved",
)
NULL_CLAIM_CUES = (
    "未见显著差异", "未见差异", "无显著差异", "无统计学差异", "差异无统计学意义",
    "不显著", "没有显著", "not significantly", "did not differ", "no significant",
)


def _positive_claim_in_clause(clause):
    """Return a positive significance cue unless it is negated in that clause."""
    low = norm(clause)
    for cue in POSITIVE_CLAIM_CUES:
        pos = low.find(norm(cue))
        if pos >= 0 and not _has_negation_before(low, pos, 20):
            return cue
    return ""


def _negative_contradiction(draft, item):
    """Reject a positive or directional claim attached to a negative finding.

    Keeping a null-result phrase somewhere else in the draft is not enough: a
    sentence such as "fasting glucose improved significantly (p=0.42)" or
    "fasting glucose was lower than control (p=0.42)" must not be accepted just
    because the conclusion later says "no difference".  Clauses are checked
    separately so a legitimate positive result for another outcome in the same
    sentence does not trigger this gate.  A clause that explicitly says the
    difference was not significant is allowed, even when it reports a direction.
    """
    outcome = str(item.get("outcome") or item.get("text") or "").strip()
    p_numbers = set(NUMBER_RE.findall(str(item.get("p_value") or "")))
    for sentence in sentences(draft):
        low_sentence = norm(sentence)
        sentence_has_null = any(norm(cue) in low_sentence for cue in NULL_CLAIM_CUES)
        for clause in re.split(r"[，,；;：:]", sentence):
            cue = _positive_claim_in_clause(clause)
            if cue:
                if outcome and _covered(clause, outcome):
                    return True
                if p_numbers and any(number in clause for number in p_numbers):
                    return True
                continue
            low = norm(clause)
            if sentence_has_null or any(norm(null) in low for null in NULL_CLAIM_CUES):
                continue
            if not any(norm(direction) in low for direction in DIRECTION_CLAIM_CUES):
                continue
            if outcome and _covered(clause, outcome):
                return True
            if p_numbers and any(number in clause for number in p_numbers):
                return True
    return False


def _check_findings(draft, items, problems):
    for item in items:
        if not _finding_present(draft, item):
            problems.append({
                "code": "finding_missing",
                "message": "finding incomplete or altered: %s" % str(item.get("outcome") or "")[:80],
                "anchor": item.get("path", ""),
            })


def _check_negatives(draft, items, problems):
    for item in items:
        if not _negative_present(draft, item):
            problems.append({
                "code": "negative_missing",
                "message": "negative result incomplete or altered: %s" % str(item.get("outcome") or "")[:80],
                "anchor": item.get("path", ""),
            })
        if _negative_contradiction(draft, item):
            problems.append({
                "code": "negative_contradiction",
                "message": "negative result is claimed as a positive or directional effect: %s" % str(item.get("outcome") or "")[:80],
                "anchor": item.get("path", ""),
            })


def _check_required(draft, items, code, label, problems):
    for item in items:
        candidates = [
            item.get("text"), item.get("outcome"), item.get("value"),
            item.get("p_value"), item.get("question"),
        ]
        candidates = [str(value) for value in candidates if value not in (None, "")]
        if not candidates:
            continue
        if not any(_covered(draft, value) for value in candidates):
            problems.append({
                "code": code,
                "message": "%s missing: %s" % (label, candidates[0][:80]),
                "anchor": item.get("path", ""),
            })


def _check_open(draft, open_items, problems):
    for item in open_items:
        question = item.get("question") or item.get("text") or ""
        if not question:
            continue
        sentence = _sentence_for(draft, question)
        if not sentence:
            problems.append({
                "code": "open_question_missing",
                "message": "to_verify item missing from draft: %s" % question[:80],
                "anchor": item.get("path", ""),
            })
            continue
        low = norm(sentence)
        if not any(word in low for word in OPEN_HEDGE):
            problems.append({
                "code": "open_question_unhedged",
                "message": "to_verify item is stated without a hedge: %s" % sentence[:100],
                "anchor": item.get("path", ""),
            })
        for word in DEFECT_WORDS:
            pos = low.find(word)
            if pos >= 0 and not _defect_negated(low, pos):
                problems.append({
                    "code": "open_question_as_defect",
                    "message": "to_verify item is framed as a confirmed defect: %s" % sentence[:100],
                    "anchor": item.get("path", ""),
                })
                break


def _check_global_defect(draft, plan, problems):
    """Catch a defect statement even when it sits outside the question sentence."""
    limitation_text = " ".join(item.get("text", "") for item in plan.get("limitations", []))
    for sentence in sentences(draft):
        low = norm(sentence)
        if "本研究" not in low and "this study" not in low:
            continue
        if not DEFECT_FRAME_RE.search(low):
            continue
        if _covered(limitation_text, sentence):
            continue
        for word in DEFECT_WORDS:
            pos = low.find(word)
            if pos >= 0 and not _defect_negated(low, pos):
                problems.append({
                    "code": "open_question_as_defect",
                    "message": "study is framed as having a confirmed defect: %s" % sentence[:100],
                    "anchor": "open_question",
                })
                break


def _check_concessions(draft, plan, problems):
    limitation_text = " ".join(item.get("text", "") for item in plan.get("limitations", []))
    for sentence in sentences(draft):
        low = norm(sentence)
        for phrase in CONCESSION:
            pos = low.find(norm(phrase))
            if pos < 0:
                continue
            if _has_negation_before(low, pos, 14):
                continue
            if phrase in ("本研究不足", "研究不足") and low[pos + len(phrase):].startswith(("以", "为")):
                continue
            if "样本量不足" in low and "样本量" in norm(limitation_text):
                continue
            if _covered(limitation_text, sentence) or _covered(sentence, limitation_text):
                continue
            problems.append({
                "code": "unsupported_concession",
                "message": "concession has no source in the record: %s" % sentence[:100],
                "anchor": "limitations",
            })
            break


def _check_numbers(draft, source_blob, problems):
    allowed = set(NUMBER_RE.findall(source_blob))
    for number in NUMBER_RE.findall(draft):
        if number not in allowed:
            problems.append({
                "code": "number_not_in_source",
                "message": "number not found in input: %s" % number,
                "anchor": "number",
            })


def _check_citations(draft, source_blob, problems):
    for match in CITATION_RE.findall(draft):
        token = match if isinstance(match, str) else match[0]
        if token not in source_blob:
            problems.append({
                "code": "citation_not_in_source",
                "message": "citation or DOI not found in input: %s" % token[:80],
                "anchor": "citation",
            })


def _check_locked(draft, locked, problems):
    low = norm(draft)
    for item in locked:
        text = item.get("text") or ""
        if text and norm(text) not in low:
            problems.append({
                "code": "locked_text_changed",
                "message": "locked text is missing or altered: %s" % text[:80],
                "anchor": item.get("path", "locked_text"),
            })


def _check_structure(draft, problems):
    for match in FORBIDDEN_HEADING_RE.finditer(draft):
        problems.append({
            "code": "section_out_of_scope",
            "message": "unrequested section heading: %s" % match.group(0).strip(),
            "anchor": "structure",
        })
    if TABLE_RE.search(draft):
        problems.append({
            "code": "table_out_of_scope",
            "message": "table found; the task asks for a discussion body without source/self-check tables",
            "anchor": "structure",
        })


def _check_causal(draft, plan, problems):
    if plan.get("causal_allowed"):
        return
    for sentence in sentences(draft):
        low = norm(sentence)
        if any(marker in low for marker in ("外部报道", "作者在提纲中推测", "后续研究", "未来研究", "待核实")):
            continue
        if any(marker in low for marker in ("是否", "能否", "可否", "whether", "？", "?")):
            continue
        if any(marker in low for marker in ("本研究围绕", "研究问题", "研究目的", "this study examined", "this study investigated", "aim of", "objective")):
            continue
        for word in CAUSAL_WORDS:
            if word == "改善" and not re.search(r"(可|能|会|能够|有助于|有效)改善", low):
                continue
            pos = low.find(norm(word))
            if pos >= 0 and not _has_negation_before(low, pos, 14):
                problems.append({
                    "code": "causal_upgrade",
                    "message": "observational result upgraded to a causal claim: %s" % sentence[:100],
                    "anchor": "evidence_strength",
                })
                break


def _check_range(draft, plan, problems):
    low = (plan.get("style") or {}).get("min_words")
    high = (plan.get("style") or {}).get("max_words")
    count = word_count(draft)
    if high and count > high:
        problems.append({
            "code": "word_count_over",
            "message": "draft has %d words/chars; maximum is %d" % (count, high),
            "anchor": "word_range",
        })
    if low and count < low:
        problems.append({
            "code": "word_count_under",
            "message": "draft has %d words/chars; minimum is %d" % (count, low),
            "anchor": "word_range",
        })
    return count


def _check_overhedge(draft, plan, warnings):
    sources = " ".join(
        [item.get("text", "") for item in plan.get("limitations", [])]
        + [item.get("question", "") + " " + item.get("text", "") for item in plan.get("open", [])]
        + [item.get("text", "") for item in plan.get("speculation", [])]
    )
    generic = ("可能", "或许", "有待", "需要进一步", "尚不清楚", "谨慎")
    for sentence in sentences(draft):
        low = norm(sentence)
        if any(word in low for word in generic) and not _covered(sources, sentence):
            warnings.append("hedge sentence has no obvious source: %s" % sentence[:80])


def verify(draft, plan):
    problems = []
    warnings = []
    draft = str(draft or "").strip()
    if not draft:
        problems.append({"code": "empty_draft", "message": "draft is empty", "anchor": "draft"})
        return {"ok": False, "problems": problems, "warnings": warnings, "metrics": {"words": 0}}

    _check_findings(draft, plan.get("findings", []), problems)
    _check_negatives(draft, plan.get("negative", []), problems)
    _check_required(draft, plan.get("limitations", []), "limitation_missing", "limitation", problems)
    _check_open(draft, plan.get("open", []), problems)
    _check_global_defect(draft, plan, problems)
    _check_concessions(draft, plan, problems)
    _check_numbers(draft, plan.get("source_blob", ""), problems)
    _check_citations(draft, plan.get("source_blob", ""), problems)
    _check_locked(draft, plan.get("locked", []), problems)
    _check_structure(draft, problems)
    _check_causal(draft, plan, problems)
    count = _check_range(draft, plan, problems)
    _check_overhedge(draft, plan, warnings)

    # De-duplicate repeated number/citation reports caused by the same token.
    seen = set()
    unique = []
    for problem in problems:
        key = (problem["code"], problem["message"])
        if key not in seen:
            seen.add(key)
            unique.append(problem)

    return {
        "ok": not unique,
        "problems": unique,
        "warnings": warnings,
        "metrics": {
            "words": count,
            "findings": len(plan.get("findings", [])),
            "negative": len(plan.get("negative", [])),
            "limitations": len(plan.get("limitations", [])),
            "open": len(plan.get("open", [])),
            "locked": len(plan.get("locked", [])),
        },
    }
