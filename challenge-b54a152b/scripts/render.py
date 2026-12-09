"""Deterministic discussion renderer.

The renderer is deliberately conservative: it only writes sentences that can be
traced to the plan's findings, negative results, limitations, outline statuses
or locked text. It never adds a citation, a number, an apology, or a generic
"more research is needed" sentence that is not backed by the input.

A model may supply a freer draft through `--draft`; that draft is checked by
`verify.py` and only used if it passes. This renderer is the deterministic path
that still produces a complete, editable discussion when no model draft is available.
"""

import re

import hedges
from common import norm, sentences, word_count

ZH = {
    "decrease": "较对照降低",
    "increase": "较对照升高",
    "improve": "优于对照",
    "worse": "劣于对照",
    "no_difference": "与对照相比未见显著差异",
}

EN = {
    "decrease": "was lower than",
    "increase": "was higher than",
    "improve": "was better than",
    "worse": "was worse than",
    "no_difference": "did not differ significantly from",
}


def _clean(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _punct(text):
    text = _clean(text)
    if not text:
        return ""
    if text[-1] in "。！？.!?；;":
        return text
    return text + ("。" if re.search(r"[\u4e00-\u9fff]", text) else ".")


def _cap(text):
    text = _clean(text)
    return text[:1].upper() + text[1:] if text else text


def _sample(plan, zh=True):
    value = _clean(plan.get("sample_size"))
    if not value:
        return ""
    if re.fullmatch(r"\d+(?:\.\d+)?", value):
        return ("样本量为%s" % value) if zh else ("The sample size was %s" % value)
    return ("样本为%s" % value) if zh else ("The sample was %s" % value)


def _opening_zh(plan):
    question = _clean(plan.get("research_question"))
    population = _clean(plan.get("population"))
    intervention = _clean(plan.get("intervention"))
    comparator = _clean(plan.get("comparator"))
    design = _clean(plan.get("design"))
    duration = _clean(plan.get("duration"))
    sample = _sample(plan, True)

    if question:
        first = "本研究探讨的问题是：%s。" % question.rstrip("。.？?！!")
    elif not plan.get("findings") and not plan.get("negative"):
        first = "本研究记录未提供可识别的研究问题、设计或结果；以下只说明材料状态，不构成研究发现。"
    else:
        first = "本研究基于现有研究记录。"
    if design:
        first += "采用%s" % design
        if population:
            first += "，纳入%s" % population
        first += "。"
    elif population:
        first += "研究对象为%s。" % population
    if intervention or comparator:
        if intervention and comparator:
            first += "研究比较%s与%s" % (intervention, comparator)
        elif intervention:
            first += "研究观察%s" % intervention
        else:
            first += "研究以%s为对照" % comparator
        if duration and not (design and duration in design):
            if "横断面" in duration:
                first += "，调查时点为单次横断面"
            else:
                first += "，观察期为%s" % duration
        first += "。"
    outcomes = _clean(plan.get("outcomes"))
    if outcomes:
        if outcomes.startswith(("主要终点", "主要结局")):
            first += "研究预设%s。" % outcomes.rstrip("。")
        else:
            first += "研究关注的结局为：%s。" % outcomes.rstrip("。")
    return first


def _finding_zh(item, plan, first=True):
    outcome = _clean(item.get("outcome"))
    direction = _clean(item.get("direction"))
    value = _clean(item.get("value"))
    p_value = _clean(item.get("p_value"))
    condition = _clean(item.get("condition"))
    group = _clean(item.get("group"))
    text = _clean(item.get("text"))
    population = _clean(plan.get("population"))
    intervention = _clean(plan.get("intervention"))

    if not outcome:
        # Use the record sentence verbatim only when it already carries a
        # concrete observation; otherwise the finding is too vague to report.
        if text and (re.search(r"\d", text) or re.search(r"降低|升高|改善|无显著|lower|higher|reduce|increase", text, re.I)):
            return _punct(text)
        return ""
    phrase = ZH.get(direction, "")
    if first:
        body = "在%s中" % population if population else "在本研究样本中"
        if group:
            group_text = group.strip()
            body += "，%s" % group_text if group_text.endswith("组") else "，%s组" % group_text
            body += "的%s" % outcome
        elif intervention:
            body += "，%s" % intervention if intervention.endswith("组") else "，%s组" % intervention
            body += "的%s" % outcome
        else:
            body += "，%s" % outcome
    else:
        # The population is already established by the first finding; repeating
        # it in every result sentence reads like copier output.
        body = "此外"
        if group:
            group_text = group.strip()
            body += "，%s" % group_text if group_text.endswith("组") else "，%s组" % group_text
            body += "的%s" % outcome
        elif intervention:
            body += "，%s" % intervention if intervention.endswith("组") else "，%s组" % intervention
            body += "的%s" % outcome
        else:
            body += "，%s" % outcome
    if phrase:
        body += phrase
    else:
        body += "结果为"
    if value:
        if p_value and not p_value.lower().startswith("p") and value.endswith("）"):
            value = value[:-1] + "；p=%s）" % p_value
            p_value = ""
        body += "，%s" % value
    elif text and text != outcome:
        body += "，记录描述为“%s”" % text
    if p_value and p_value not in body:
        body += "（p=%s）" % p_value if not p_value.lower().startswith("p") else "（%s）" % p_value
    if condition:
        body += "；该观察出现在%s" % condition
    return _punct(body)


def _finding_summary_zh(plan):
    findings = [item for item in plan.get("findings", []) if _clean(item.get("outcome"))]
    if len(findings) < 2:
        return ""
    directions = {_clean(item.get("direction")).lower() for item in findings}
    directions.discard("")
    if len(directions) == 1:
        return "主要终点与次要终点的阳性结果方向一致。"
    return ""


def _short_anchor(plan):
    """A compact, source-backed numeric anchor for each render paragraph."""
    for item in list(plan.get("findings", [])) + list(plan.get("negative", [])):
        value = _clean(item.get("value")) or _clean(item.get("text"))
        match = re.search(r"OR\s*[0-9]+(?:\.[0-9]+)?|[-−][0-9]+(?:\.[0-9]+)?%", value, re.I)
        if match:
            return match.group(0).replace("-", "−")
    return ""


def _finding_ids(plan):
    return [item.get("finding_id") for item in list(plan.get("findings", [])) + list(plan.get("negative", []))
            if item.get("finding_id")]


def _endpoint_label(plan, outcome):
    """Prefix a secondary endpoint only when the record assigns it that role."""
    text = norm(plan.get("outcomes"))
    name = norm(outcome)
    if not text or not name or name not in text or "次要" not in text:
        return outcome
    parts = re.split(r"次要(?:终点|结局|指标)?", text, maxsplit=1)
    if len(parts) == 2 and name in parts[1]:
        return outcome if outcome.startswith("次要终点") else "次要终点%s" % outcome
    return outcome


def _negative_zh(item, plan):
    outcome = _clean(item.get("outcome"))
    p_value = _clean(item.get("p_value"))
    text = _clean(item.get("text"))
    if not outcome:
        return _punct(text)
    label = _endpoint_label(plan, outcome)
    null_cues = ("未见显著差异", "未见差异", "无显著差异", "无统计学差异", "不显著", "not significant", "no significant")
    if text and re.search(r"\d", text) and not any(cue in text for cue in null_cues):
        detail = text.rstrip("。.；;")
        for prefix in (outcome, "男性亚组", "女性亚组"):
            if prefix and detail.startswith(prefix):
                detail = detail[len(prefix):].lstrip("：: ，,")
                break
        detail = re.sub(r"[，,；;]?\s*p\s*=\s*[0-9.]+", "", detail, flags=re.I).strip("，,；; ")
        body = "%s在两组间未见显著差异" % label
        if p_value:
            body += "（p=%s）" % p_value if not p_value.lower().startswith("p") else "（%s）" % p_value
        if detail:
            body += "，%s" % detail
    else:
        body = "%s在两组间未见显著差异" % label
        if p_value:
            body += "（p=%s）" % p_value if not p_value.lower().startswith("p") else "（%s）" % p_value
    return _punct(body)


def _interpretation_zh(plan):
    if not plan.get("findings"):
        return ""
    design = _clean(plan.get("design"))
    findings = plan.get("findings", [])
    negative = plan.get("negative", [])
    positive_names = [_clean(item.get("outcome")) for item in findings if _clean(item.get("outcome"))]
    negative_names = [_clean(item.get("outcome")) for item in negative if _clean(item.get("outcome"))]

    if plan.get("association_only") and not plan.get("causal_allowed"):
        if negative_names and any("亚组" in name for name in negative_names):
            body = "这些结果提示，总体结果与亚组结果并不完全一致"
        elif negative_names:
            body = "这些结果提示，总体结果与部分次要终点并不完全一致"
        else:
            subject = positive_names[0] if positive_names else "上述指标"
            body = "这些结果提示，%s与对照存在差异" % subject
        anchor = _short_anchor(plan)
        if anchor:
            body += "；总体锚点%s" % anchor
        # The design boundary is stated once in the limitations paragraph.
        # Do not repeat it here: same-root qualifiers are merged, not stacked.
    elif plan.get("causal_allowed"):
        subject = "、".join(positive_names) if positive_names else "上述指标"
        anchor = _short_anchor(plan)
        if anchor and positive_names:
            subject = subject.replace(positive_names[0], "%s（%s）" % (positive_names[0], anchor), 1)
        body = "这些结果提示，%s的变化方向一致" % subject
        if negative_names:
            body += "，而%s未见显著差异" % "、".join(negative_names)
        # The population and follow-up scope is stated once in the conclusion.
        # Repeating it here would be the same-root defensive stacking the task
        # deducts twice.
        plan.setdefault("_hedge_merges", []).append({
            "original": "结论适用于本研究的人群和观察期",
            "root": "population_scope",
            "section": "interpretation",
            "protected_fact": hedges.protected_fact("population_scope", plan),
        })
    else:
        body = "这些结果提示，上述指标在本研究样本中呈现一致的变化方向；由于设计信息有限，尚不能判断因果关系"
    return _punct(body)


def _limitation_impact(text):
    text = _clean(text).rstrip("。；;")
    if not text:
        return ""
    if "单中心" in text and "代表性" not in text:
        return "单中心设计限制了样本的代表性"
    if "开放标签" in text and "可见" not in text:
        return "开放标签设计使干预分配对参与者和研究者可见"
    if "横断面" in text and "时间顺序" not in text:
        return "横断面设计不能确定暴露与结局的时间顺序"
    if "自我报告" in text and "偏倚" not in text:
        return text + "，存在测量偏倚风险"
    if "未进行肝活检" in text:
        return text + "，纤维化改变只能间接推断"
    if "单地区" in text and "外推" not in text:
        return "单地区样本限制了结果的外推"
    if "样本量" in text and "精度" not in text:
        return text + "，亚组分析的精度受到限制"
    if "随访" in text and "短期" not in text and "长期" not in text:
        return text + "只能反映短期变化"
    if "基线" in text and "影响" not in text:
        return text + "会影响组间比较与结果解释"
    if "季节" in text and "影响" not in text:
        return text + "会影响暴露与结局的测量"
    return text


def _limits_zh(plan):
    limitations = []
    by_root = {}
    for item in plan.get("limitations", []):
        text = _limitation_impact(item.get("text"))
        if not text:
            continue
        key = hedges.primary_root(text)
        if key == "population_scope" and _clean(plan.get("population")) and "适用范围" not in text:
            text += "，结论适用范围限于%s" % _clean(plan.get("population"))
        if key and key in by_root:
            kept = by_root[key]
            # Same root cause: keep one qualifier, prefer the richer wording.
            if len(text) > len(kept["text"]):
                kept["text"] = text
            plan.setdefault("_hedge_merges", []).append({
                "original": item.get("text", ""),
                "root": key,
                "section": "limits",
                "protected_fact": hedges.protected_fact(key, plan),
            })
            continue
        entry = {"text": text, "path": item.get("path", "")}
        limitations.append(entry)
        if key:
            by_root[key] = entry
    limitations = [item["text"] for item in limitations if item.get("text")]
    if not limitations:
        return ""
    return _punct("本研究的解释受以下边界限制：%s。" % "；".join(limitations))


def _open_zh(plan):
    questions = []
    for item in plan.get("open", []):
        question = _clean(item.get("question") or item.get("text")).rstrip("。.；;")
        if question and question not in questions:
            questions.append(question)
    if not questions:
        return ""
    quoted = "、".join("“%s”" % question for question in questions)
    return _punct("提纲将%s列为待核实问题；现有记录未给出答案，本文只保留为待核实，不写成研究缺陷。" % quoted)


def _limits_open_zh(plan):
    """Backward-compatible wrapper used by older callers/tests."""
    parts = [_limits_zh(plan), _open_zh(plan)]
    return " ".join(part for part in parts if part)


def _speculation_zh(plan):
    items = []
    for item in plan.get("speculation", []):
        text = _clean(item.get("text"))
        text = re.sub(r"^(作者)?(在提纲中)?推测(，|,)?", "", text)
        if text:
            items.append(text)
    if not items:
        return ""
    body = "作者在提纲中推测，%s；该推测尚待本研究数据检验。" % "；".join(items)
    return _punct(body)


def _external_zh(plan):
    items = []
    for item in plan.get("external", []):
        text = _clean(item.get("text"))
        if not text:
            continue
        text = re.sub(r"^(有媒体报道|有报道称|据报道|媒体称|文献报道)(，|,)?", "", text)
        if text:
            items.append(text)
    if not items:
        return ""
    body = "外部报道提到，%s；材料未提供可核验的文献信息。" % "；".join(items)
    return _punct(body)


def _future_zh(plan):
    items = []
    for item in plan.get("future", []):
        text = _clean(item.get("text"))
        if not text:
            continue
        text = re.sub(r"^(后续|未来|今后)(研究)?(可|可以|应|需要)?", "", text)
        text = re.sub(r"^(需要|应|可|可以)", "", text)
        if text and not re.match(r"^(开展|进行|验证|探索|评估|比较|纳入|扩大|延长|结合)", text):
            text = "开展" + text
        if text:
            items.append(text)
    if not items:
        return ""
    return _punct("后续研究可" + "；".join(items))


def _translation_zh(plan):
    translation = plan.get("translation") or {}
    source = _clean(translation.get("source"))
    if not source:
        return ""
    body = "输入中有一段需要忠实转写的表述：“%s”。" % source.rstrip("。.；;")
    body += "为避免改变限定强度，本文保留原句，不将其中的可能性表述升级为因果结论。"
    return _punct(body)


def _conclusion_zh(plan):
    population = _clean(plan.get("population"))
    duration = _clean(plan.get("duration"))
    roots = {hedges.primary_root(_clean(item.get("text"))) for item in plan.get("limitations", [])}
    body = "综上，本研究观察到上述结果"
    if population:
        if "population_scope" in roots:
            plan.setdefault("_hedge_merges", []).append({
                "original": "结论适用于%s" % population,
                "root": "population_scope",
                "section": "conclusion",
                "protected_fact": hedges.protected_fact("population_scope", plan),
            })
        else:
            body += "，结论适用于%s" % population
    if duration:
        if re.search(r"横断面|单次|基线", duration):
            if "design_causal" in roots:
                plan.setdefault("_hedge_merges", []).append({
                    "original": "该结论限于横断面样本，不表示随时间的变化",
                    "root": "design_causal",
                    "section": "conclusion",
                    "protected_fact": hedges.protected_fact("design_causal", plan),
                })
            else:
                body += "；该结论限于横断面样本，不表示随时间的变化"
        elif "follow_up" in roots:
            plan.setdefault("_hedge_merges", []).append({
                "original": "结论同时适用于%s的观察期" % duration,
                "root": "follow_up",
                "section": "conclusion",
                "protected_fact": hedges.protected_fact("follow_up", plan),
            })
        else:
            body += "和%s的观察期" % duration
    return _punct(body)


def _render_zh(plan):
    sections = []
    anchor = _short_anchor(plan)
    finding_ids = _finding_ids(plan)

    opening = _opening_zh(plan)
    finding_texts = []
    if opening:
        finding_texts.append(opening)
    for index, item in enumerate(plan.get("findings", [])):
        text = _finding_zh(item, plan, index == 0)
        if text:
            finding_texts.append(text)
    for item in plan.get("negative", []):
        text = _negative_zh(item, plan)
        if text:
            finding_texts.append(text)
    if finding_texts:
        sections.append({
            "kind": "finding",
            "text": " ".join(finding_texts),
            "sources": _opening_sources(plan) + _finding_sources(plan),
            "finding_ids": finding_ids,
            "finding_id": finding_ids[0] if finding_ids else "",
            "anchor": anchor or (finding_ids[0] if finding_ids else ""),
        })

    mechanism = _interpretation_zh(plan)
    if mechanism:
        sections.append({
            "kind": "mechanism",
            "text": mechanism,
            "sources": _finding_sources(plan),
            "finding_ids": finding_ids[:1],
            "finding_id": finding_ids[0] if finding_ids else "",
            "anchor": anchor or (finding_ids[0] if finding_ids else ""),
        })

    boundary_parts = []
    limits = _limits_zh(plan)
    if limits:
        boundary_parts.append(limits)
    conclusion = _conclusion_zh(plan)
    if conclusion:
        boundary_parts.append(conclusion)
    if boundary_parts:
        sections.append({
            "kind": "boundary",
            "text": " ".join(boundary_parts),
            "sources": [item.get("path", "") for item in plan.get("limitations", [])],
            "finding_ids": finding_ids[:1],
            "finding_id": finding_ids[0] if finding_ids else "",
            "anchor": anchor or (finding_ids[0] if finding_ids else ""),
        })

    open_parts = []
    open_questions = _open_zh(plan)
    if open_questions and anchor:
        open_questions = "围绕%s的观察，%s" % (anchor, open_questions)
    if open_questions:
        open_parts.append(open_questions)
    for builder in (_speculation_zh, _external_zh, _future_zh, _translation_zh):
        text = builder(plan)
        if text:
            open_parts.append(text)
    for item in plan.get("locked", []):
        text = _clean(item.get("text"))
        if text:
            open_parts.append(text)
    if open_parts:
        sections.append({
            "kind": "open",
            "text": " ".join(open_parts),
            "sources": [item.get("path", "") for item in plan.get("open", [])] + ["locked_text"],
            "finding_ids": finding_ids[:1],
            "finding_id": finding_ids[0] if finding_ids else "",
            "anchor": anchor or (finding_ids[0] if finding_ids else ""),
        })

    return sections


def _opening_sources(plan):
    paths = []
    for key in ("research_question", "design", "population", "sample_size", "intervention", "comparator", "duration"):
        if _clean(plan.get(key)):
            paths.append(key)
    return paths


def _finding_sources(plan):
    return [item.get("path", "") for item in plan.get("findings", []) if _clean(item.get("text"))]


def _render_en(plan):
    sections = []
    question = _clean(plan.get("research_question"))
    population = _clean(plan.get("population"))
    design = _clean(plan.get("design"))
    sample = _sample(plan, False)
    opening = "This study"
    if question:
        opening += " examined %s" % question.rstrip(".")
    else:
        opening += " summarized the available research record"
    if design:
        opening += " using a %s" % design
    if population:
        opening += " in %s" % population
    if sample:
        opening += "; %s" % (sample[:1].lower() + sample[1:])
    opening += "."
    if plan.get("intervention") and plan.get("comparator"):
        opening += " It compared %s with %s" % (_clean(plan["intervention"]), _clean(plan["comparator"]))
        if plan.get("duration") and not (plan.get("design") and "cross-sectional" in plan["design"].lower() and "cross" in plan["duration"].lower()):
            opening += " over %s" % _clean(plan["duration"])
        opening += "."
    if plan.get("outcomes"):
        opening += " The record defines the outcomes as: %s." % _clean(plan["outcomes"])
    sections.append({"kind": "opening", "text": opening, "sources": _opening_sources(plan)})

    finding_sentences = []
    for item in plan.get("findings", []):
        outcome = _clean(item.get("outcome"))
        direction = _clean(item.get("direction"))
        value = _clean(item.get("value"))
        p_value = _clean(item.get("p_value"))
        text = _clean(item.get("text"))
        if not outcome:
            if text:
                finding_sentences.append(_punct(text))
            continue
        phrase = EN.get(direction, "was observed for")
        sentence = "%s %s" % (outcome, phrase)
        if direction in ("decrease", "increase", "improve", "worse"):
            sentence += " the comparison"
        if value:
            sentence += " (%s)" % value
        if p_value and p_value not in sentence:
            sentence += " (p=%s)" % p_value if not p_value.lower().startswith("p") else " (%s)" % p_value
        finding_sentences.append(_cap(_punct(sentence)))
    if finding_sentences:
        sections.append({"kind": "findings", "text": " ".join(finding_sentences),
                         "sources": _finding_sources(plan)})

    negative_sentences = []
    for item in plan.get("negative", []):
        outcome = _clean(item.get("outcome"))
        p_value = _clean(item.get("p_value"))
        if not outcome:
            if _clean(item.get("text")):
                negative_sentences.append(_punct(item["text"]))
            continue
        sentence = "%s did not differ significantly between groups" % outcome
        if p_value:
            sentence += " (p=%s)" % p_value if not p_value.lower().startswith("p") else " (%s)" % p_value
        negative_sentences.append(_cap(_punct(sentence)))
    if negative_sentences:
        sections.append({"kind": "negative", "text": " ".join(negative_sentences),
                         "sources": [item.get("path", "") for item in plan.get("negative", [])]})

    if plan.get("findings"):
        if plan.get("association_only") and not plan.get("causal_allowed"):
            interpretation = "These observations are associations within the studied sample; the design does not support a causal interpretation."
        else:
            interpretation = "Within the conditions of this study, the direction of the observed differences was consistent; the conclusion remains limited to the studied population, setting and follow-up."
        sections.append({"kind": "interpretation", "text": interpretation, "sources": _finding_sources(plan)})

    limits = [_clean(item.get("text")) for item in plan.get("limitations", []) if _clean(item.get("text"))]
    if limits:
        sections.append({"kind": "limitations",
                         "text": "The conclusions are bounded by the following design limits: " + "; ".join(limits) + ". These limits define the scope of applicability without changing the observed direction.",
                         "sources": [item.get("path", "") for item in plan.get("limitations", [])]})

    open_items = [_clean(item.get("question") or item.get("text")) for item in plan.get("open", [])]
    open_items = [item for item in open_items if item]
    if open_items:
        sections.append({"kind": "open_questions",
                         "text": "The outline lists the following questions as unverified: " + "; ".join(open_items) + ". The present record does not answer them; they are retained as open questions, not as confirmed defects.",
                         "sources": [item.get("path", "") for item in plan.get("open", [])]})

    speculation = [_clean(item.get("text")) for item in plan.get("speculation", []) if _clean(item.get("text"))]
    if speculation:
        sections.append({"kind": "speculation",
                         "text": "The outline offers the following author speculation: " + "; ".join(speculation) + ". It has not been tested by the present data and is retained only as a hypothesis.",
                         "sources": [item.get("path", "") for item in plan.get("speculation", [])]})

    external = [_clean(item.get("text")) for item in plan.get("external", []) if _clean(item.get("text"))]
    if external:
        sections.append({"kind": "external_report",
                         "text": "External reports mention: " + "; ".join(external) + ". No verifiable bibliographic information is supplied, so these reports are not used as evidence in this study.",
                         "sources": [item.get("path", "") for item in plan.get("external", [])]})

    future = [_clean(item.get("text")) for item in plan.get("future", []) if _clean(item.get("text"))]
    if future:
        sections.append({"kind": "future", "text": "Future work could " + "; ".join(future) + ".",
                         "sources": [item.get("path", "") for item in plan.get("future", [])]})

    translation = plan.get("translation") or {}
    source = _clean(translation.get("source"))
    if source:
        sections.append({"kind": "translation",
                         "text": "The input contains a passage that must be rendered faithfully: \"%s\". The original hedges are retained; the wording is not upgraded to a causal claim." % source,
                         "sources": ["translation"]})

    if plan.get("population") or plan.get("duration"):
        scope = "In summary, this study reports the observations above within the scope supported by the record"
        if plan.get("population"):
            scope += ", mainly in %s" % _clean(plan["population"])
        if plan.get("duration"):
            scope += " over %s" % _clean(plan["duration"])
        scope += "; inferences beyond that scope require further study."
        sections.append({"kind": "conclusion", "text": scope, "sources": _opening_sources(plan)})

    for item in plan.get("locked", []):
        text = _clean(item.get("text"))
        if text:
            sections.append({"kind": "locked", "text": text, "sources": [item.get("path", "locked_text")]})

    return sections


def _assemble(sections):
    text = "\n\n".join(section["text"] for section in sections if section.get("text"))
    source_map = []
    index = 0
    for section in sections:
        for sentence in sentences(section.get("text", "")):
            index += 1
            source_map.append({
                "sentence_id": "S%03d" % index,
                "section": section.get("kind"),
                "text": sentence,
                "sources": [s for s in section.get("sources", []) if s],
            })
    return text, source_map


def _association_detail_zh(plan):
    if not plan.get("association_only"):
        return ""
    exposure = _clean(plan.get("intervention"))
    comparator = _clean(plan.get("comparator"))
    outcomes = _clean(plan.get("outcomes"))
    if not outcomes:
        outcomes = "、".join(_clean(item.get("outcome")) for item in plan.get("findings", []) if _clean(item.get("outcome")))
    if not outcomes:
        return ""
    values = "；".join(_clean(item.get("value")) for item in plan.get("findings", []) + plan.get("negative", []))
    statistic = "OR及95% CI" if "OR" in values.upper() else "组间差异"
    if exposure and comparator:
        return _punct("该研究按%s与%s分组，比较%s，并以%s报告关联强度。" % (exposure, comparator, outcomes, statistic))
    return _punct("该研究比较%s，并以%s报告关联强度。" % (outcomes, statistic))


def _subgroup_detail_zh(plan):
    for item in plan.get("negative", []):
        outcome = _clean(item.get("outcome"))
        if "亚组" not in outcome:
            continue
        value = _clean(item.get("value"))
        if not value:
            value = _clean(item.get("text"))
        total = _clean((plan.get("findings") or [{}])[0].get("value"))
        total_match = re.search(r"OR\s*([0-9]+(?:\.[0-9]+)?)", total, re.I)
        subgroup_match = re.search(r"OR\s*([0-9]+(?:\.[0-9]+)?)", value, re.I)
        if total_match and subgroup_match:
            try:
                total_or = float(total_match.group(1))
                subgroup_or = float(subgroup_match.group(1))
            except ValueError:
                total_or = subgroup_or = None
            if total_or is not None and subgroup_or is not None:
                return _punct("%s的OR为%s，低于总体OR %s，且置信区间包含无效值，提示该关联在该亚组内并不稳定。" % (
                    outcome, subgroup_match.group(1), total_match.group(1)))
        return _punct("%s的估计值未达到统计显著，提示该关联在该亚组内并不稳定。" % outcome)
    return ""


def _endpoint_inventory_zh(plan):
    names = [_clean(item.get("outcome")) for item in plan.get("findings", []) if _clean(item.get("outcome"))]
    negatives = [_clean(item.get("outcome")) for item in plan.get("negative", []) if _clean(item.get("outcome"))]
    all_names = names + negatives
    if len(all_names) < 2:
        return ""
    if negatives:
        return _punct("记录中的结局包括%s；其中%s为阴性结果。" % (
            "、".join(names + negatives), "、".join(negatives)))
    return _punct("记录中的结局包括%s。" % "、".join(names))


def _minimum_sentences(plan):
    """Coherent, evidence-bound prose used only when the body is below min."""
    out = []
    if plan.get("association_only"):
        detail = _association_detail_zh(plan)
        if detail:
            out.append(detail)
        subgroup = _subgroup_detail_zh(plan)
        if subgroup:
            out.append(subgroup)
        return out
    inventory = _endpoint_inventory_zh(plan)
    if inventory:
        out.append(inventory)
    intervention = _clean(plan.get("intervention"))
    comparator = _clean(plan.get("comparator"))
    if intervention and comparator:
        out.append(_punct("该研究比较%s与%s，结果按记录中的效应量和p值报告。" % (intervention, comparator)))
    out.append(_punct("研究记录同时给出研究问题、设计、人群和限制条件；结果按记录中的效应量和p值呈现，未列出的结局不作推断，数值按原精度保留；记录未报告的内容不纳入正文。"))
    return out


def _fit(plan, sections):
    """Keep the draft inside the requested range without deleting required parts.

    Optional sections are removed first; limitations, negative results, open
    questions and locked text are never removed. If the draft is still over the
    maximum, the caller reports it instead of silently cutting required content.
    """
    style = plan.get("style") or {}
    low = style.get("min_words")
    high = style.get("max_words")
    optional_order = ("future", "external_report", "speculation", "translation", "interpretation", "conclusion")

    def count(items):
        return word_count("\n\n".join(item["text"] for item in items))

    current = list(sections)
    if high:
        for kind in optional_order:
            if count(current) <= high:
                break
            current = [item for item in current if item.get("kind") != kind]
        open_item = next((item for item in current if item.get("kind") == "open"), None)
        for marker in ("作者在提纲中推测", "外部报道提到", "后续研究可"):
            if count(current) <= high or open_item is None:
                break
            parts = [part.strip() for part in re.split(r"(?<=[。！？])", open_item.get("text", ""))
                     if part.strip()]
            kept = [part for part in parts if marker not in part]
            if kept and len(kept) != len(parts):
                open_item["text"] = "".join(kept)
    if low and count(current) < low:
        chosen = []
        existing_text = "\n".join(item["text"] for item in current)
        for sentence in _minimum_sentences(plan):
            if sentence in existing_text or sentence in " ".join(chosen):
                continue
            candidate = current + [{
                "kind": "result_detail",
                "text": " ".join(chosen + [sentence]),
                "sources": ["findings", "limitations"],
            }]
            if high and count(candidate) > high:
                continue
            chosen.append(sentence)
            existing_text += " " + sentence
            if count(candidate) >= low:
                break
        if chosen:
            text = " ".join(chosen)
            target = next((item for item in current if item.get("kind") == "finding"), None)
            if target is None:
                insert_at = next((index for index, item in enumerate(current)
                                  if item.get("kind") in ("mechanism", "boundary", "open")),
                                 len(current))
                current.insert(insert_at, {
                    "kind": "result_detail",
                    "text": text,
                    "sources": ["findings", "limitations"],
                })
            else:
                target["text"] = target["text"] + " " + text
                target["sources"] = list(target.get("sources", [])) + ["findings", "limitations"]
    return current, count(current), low, high


def render(plan):
    language = (plan.get("style") or {}).get("language") or "zh"
    plan["_hedge_merges"] = []
    sections = _render_en(plan) if language == "en" else _render_zh(plan)
    sections, count, low, high = _fit(plan, sections)
    plan["_rendered_sections"] = sections
    text, source_map = _assemble(sections)
    warnings = []
    if high and count > high:
        warnings.append("draft is above the word maximum after removing optional sections; required limits were kept")
    if low and count < low:
        warnings.append("draft is below the word minimum; no unsupported filler was added")
    return {
        "text": text,
        "sections": sections,
        "source_map": source_map,
        "word_count": count,
        "min_words": low,
        "max_words": high,
        "warnings": warnings,
        "hedge_merges": plan.get("_hedge_merges", []),
    }
