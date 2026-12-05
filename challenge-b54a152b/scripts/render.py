"""Deterministic discussion renderer.

The renderer is deliberately conservative: it only writes sentences that can be
traced to the plan's findings, negative results, limitations, outline statuses
or locked text. It never adds a citation, a number, an apology, or a generic
"more research is needed" sentence that is not backed by the input.

A model may supply a freer draft through `--draft`; that draft is checked by
`verify.py` and only used if it passes. This renderer is the fallback that still
produces a complete, editable discussion when no model draft is available.
"""

import re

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

    first = "本研究"
    if question:
        first += "围绕“%s”" % question.rstrip("。.")
    else:
        first += "基于现有研究记录"
    first += "展开"
    if design:
        first += "，采用%s" % design
    if population:
        first += "，研究对象为%s" % population
    sample_digits = re.search(r"\d+", sample) if sample else None
    if sample and not (population and sample_digits and sample_digits.group(0) in population):
        first += "，%s" % sample
    first += "。"
    if intervention or comparator:
        if intervention and comparator:
            first += "研究比较了%s与%s" % (intervention, comparator)
        elif intervention:
            first += "研究观察了%s" % intervention
        else:
            first += "研究以%s为对照" % comparator
        if duration and not (design and "横断面" in design and "横断面" in duration):
            first += "，观察期为%s" % duration
        first += "。"
    outcomes = _clean(plan.get("outcomes"))
    if outcomes:
        first += "研究关注的结局为：%s。" % outcomes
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
    else:
        body = "在同一人群中" if population else "在本研究样本中"
    if group:
        group_text = group.strip()
        if group_text.endswith("组") or " vs " in norm(group_text) or "vs." in norm(group_text):
            body += "，%s" % group_text
        else:
            body += "，%s组" % group_text
    elif intervention:
        body += "，%s" % intervention if intervention.endswith("组") else "，%s组" % intervention
    body += "的%s" % outcome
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
    body = "%s在两组间未见显著差异" % label
    if p_value:
        body += "（p=%s）" % p_value if not p_value.lower().startswith("p") else "（%s）" % p_value
    return _punct(body)


def _interpretation_zh(plan):
    if not plan.get("findings"):
        return ""
    design = _clean(plan.get("design"))
    population = _clean(plan.get("population"))
    findings = plan.get("findings", [])
    negative = plan.get("negative", [])
    positive_names = [_clean(item.get("outcome")) for item in findings if _clean(item.get("outcome"))]
    negative_names = [_clean(item.get("outcome")) for item in negative if _clean(item.get("outcome"))]

    if plan.get("association_only") and not plan.get("causal_allowed"):
        if negative_names and any("亚组" in name for name in negative_names):
            body = "这些结果提示，在本研究样本中，总体结果与亚组结果并不完全一致"
        elif negative_names:
            body = "这些结果提示，在本研究样本中，总体结果与部分次要终点并不完全一致"
        else:
            subject = positive_names[0] if positive_names else "上述指标"
            body = "这些结果提示，在本研究样本中，%s与对照存在差异" % subject
        body += "；由于本研究采用%s，这一关系应理解为关联而非因果" % (design or "观察性设计")
    elif plan.get("causal_allowed"):
        subject = "、".join(positive_names) if positive_names else "上述指标"
        body = "这些结果提示，在本研究条件下，%s的变化方向一致" % subject
        if negative_names:
            body += "，而%s未见差异，不同指标的反应并不完全一致" % "、".join(negative_names)
        body += "；结论仍限于本研究的设计、人群和观察期"
    else:
        body = "这些结果提示，上述指标在本研究样本中呈现一致的变化方向；由于设计信息有限，本文不将这一关系升级为因果结论"
    if population:
        body += "，也不能直接外推到本研究人群以外"
    return _punct(body)


def _limitation_zh(plan):
    items = [(_clean(item.get("text")).rstrip("。；;"), _clean(item.get("path"))) for item in plan.get("limitations", [])]
    items = [(text, path) for text, path in items if text]
    if not items:
        return ""
    body = "本研究的结论受以下边界限定：" + "；".join(text for text, _path in items) + "。"
    body += "这些边界限定了结果的适用范围，解释时应结合具体设计。"
    return _punct(body)


def _open_zh(plan):
    items = [item for item in plan.get("open", []) if _clean(item.get("question") or item.get("text"))]
    if not items:
        return ""
    questions = []
    for item in items:
        question = _clean(item.get("question") or item.get("text"))
        question = question.rstrip("。.；;")
        if question and question not in questions:
            questions.append(question)
    body = "提纲中列为待核实的问题包括：" + "；".join(questions) + "。"
    body += "现有记录没有给出这些问题的答案，本文将其保留为待核实问题，不作为本研究的缺陷，也不据此推断结果无效。"
    return _punct(body)


def _speculation_zh(plan):
    items = []
    for item in plan.get("speculation", []):
        text = _clean(item.get("text"))
        text = re.sub(r"^(作者)?(在提纲中)?推测(，|,)?", "", text)
        if text:
            items.append(text)
    if not items:
        return ""
    body = "作者在提纲中推测：" + "；".join(items) + "。"
    body += "该推测尚未由本研究数据检验，本文仅作为假设保留。"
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
    body = "外部报道提到：" + "；".join(items) + "。"
    body += "由于材料未提供可核验的书目信息，本文不将其作为本研究证据。"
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
    body = "综上，本研究在现有记录支持的范围内报告了上述观察"
    if population:
        body += "，结论主要适用于%s" % population
    if duration:
        if re.search(r"横断面|单次|基线", duration):
            body += "；该结论限于横断面样本，不表示随时间的变化"
        else:
            body += "和%s的观察期" % duration
    body += "；超出这一范围的推断需要新的研究验证"
    return _punct(body)


def _render_zh(plan):
    sections = []

    opening = _opening_zh(plan)
    if opening:
        sections.append({"kind": "opening", "text": opening, "sources": _opening_sources(plan)})

    finding_texts = []
    for index, item in enumerate(plan.get("findings", [])):
        text = _finding_zh(item, plan, index == 0)
        if text:
            finding_texts.append({"kind": "finding", "text": text, "sources": [item.get("path", "")]})
    if finding_texts:
        sections.append({"kind": "findings", "text": "".join(x["text"] for x in finding_texts),
                         "sources": [s for x in finding_texts for s in x["sources"]]})

    negative_texts = []
    for item in plan.get("negative", []):
        text = _negative_zh(item, plan)
        if text:
            negative_texts.append({"kind": "negative", "text": text, "sources": [item.get("path", "")]})
    if negative_texts:
        sections.append({"kind": "negative", "text": " ".join(x["text"] for x in negative_texts),
                         "sources": [s for x in negative_texts for s in x["sources"]]})

    interpretation = _interpretation_zh(plan)
    if interpretation:
        sections.append({"kind": "interpretation", "text": interpretation,
                         "sources": _finding_sources(plan)})

    limitation = _limitation_zh(plan)
    if limitation:
        sections.append({"kind": "limitations", "text": limitation,
                         "sources": [item.get("path", "") for item in plan.get("limitations", [])]})

    open_text = _open_zh(plan)
    if open_text:
        sections.append({"kind": "open_questions", "text": open_text,
                         "sources": [item.get("path", "") for item in plan.get("open", [])]})

    speculation = _speculation_zh(plan)
    if speculation:
        sections.append({"kind": "speculation", "text": speculation,
                         "sources": [item.get("path", "") for item in plan.get("speculation", [])]})

    external = _external_zh(plan)
    if external:
        sections.append({"kind": "external_report", "text": external,
                         "sources": [item.get("path", "") for item in plan.get("external", [])]})

    future = _future_zh(plan)
    if future:
        sections.append({"kind": "future", "text": future,
                         "sources": [item.get("path", "") for item in plan.get("future", [])]})

    translation = _translation_zh(plan)
    if translation:
        sections.append({"kind": "translation", "text": translation,
                         "sources": ["translation"]})

    conclusion = _conclusion_zh(plan)
    if conclusion:
        sections.append({"kind": "conclusion", "text": conclusion, "sources": _opening_sources(plan)})

    for item in plan.get("locked", []):
        text = _clean(item.get("text"))
        if text:
            sections.append({"kind": "locked", "text": text, "sources": [item.get("path", "locked_text")]})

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
    if low and count(current) < low:
        # Add one grounded scope sentence if the record has an outcome
        # definition that is not already in the text. It contains no new fact.
        extra = ""
        outcomes = _clean(plan.get("outcomes"))
        if outcomes and outcomes not in "\n".join(item["text"] for item in current):
            extra = ("研究记录对结局的定义为：%s。本文按该定义报告上述结果。" % outcomes) if plan.get("style", {}).get("language") == "zh" else ("The record defines the outcomes as: %s. The results above are reported under that definition." % outcomes)
        if extra:
            current.insert(-1 if current and current[-1].get("kind") == "locked" else len(current),
                           {"kind": "scope_note", "text": extra, "sources": ["outcomes"]})
    return current, count(current), low, high


def render(plan):
    language = (plan.get("style") or {}).get("language") or "zh"
    sections = _render_en(plan) if language == "en" else _render_zh(plan)
    sections, count, low, high = _fit(plan, sections)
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
    }
