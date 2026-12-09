"""Sentence-level hedge ledger for defensive expressions.

A hedge is kept only when it protects a concrete fact or boundary that exists
in the research record.  Two hedges with the same root cause are merged into
one qualifier; a generic hedge that protects no specific claim is deleted.
The ledger records the decision for every hedge: location, original text,
verdict and the fact or boundary it protects.

The module never invents a fact.  When no matching record item is found, the
protected fact is left empty and the hedge is treated as generic.
"""

import re

from common import norm, sentences

# Root causes, checked in priority order.  The first match is the primary root;
# a sentence may mention more than one root, but the ledger records one primary
# row so that the same fact is not counted twice.
ROOTS = [
    {
        "key": "open_question",
        "zh": "待核实问题",
        "en": "open question",
        "type": "open_question",
        "patterns": [
            r"待核实", r"待验证", r"未给出答案", r"尚无答案", r"尚不清楚",
            r"未在本研究中报告", r"是否", r"open question", r"to verify", r"unanswered",
        ],
    },
    {
        "key": "speculation",
        "zh": "作者推测",
        "en": "author speculation",
        "type": "speculation",
        "patterns": [r"推测", r"假设", r"尚待.*检验", r"speculat", r"hypothes"],
    },
    {
        "key": "external",
        "zh": "外部报道",
        "en": "external report",
        "type": "external",
        "patterns": [r"外部报道", r"媒体报道", r"有报道称", r"未提供可核验", r"external report"],
    },
    {
        "key": "surrogate",
        "zh": "替代指标",
        "en": "surrogate endpoint",
        "type": "limitation",
        "patterns": [r"替代终点", r"间接推断", r"肝活检", r"纤维化", r"surrogate"],
    },
    {
        "key": "season",
        "zh": "季节/未校正",
        "en": "seasonality",
        "type": "limitation",
        "patterns": [r"季节", r"season"],
    },
    {
        "key": "open_label",
        "zh": "开放标签",
        "en": "open-label design",
        "type": "limitation",
        "patterns": [r"开放标签", r"open[ -]?label"],
    },
    {
        "key": "baseline",
        "zh": "基线差异",
        "en": "baseline difference",
        "type": "limitation",
        "patterns": [r"基线", r"未校正基线", r"baseline"],
    },
    {
        "key": "self_report",
        "zh": "自我报告/量表结局",
        "en": "self-report / scale outcome",
        "type": "limitation",
        "patterns": [r"phq-9", r"问卷", r"量表", r"自我报告.*(?:评分|症状)"],
    },
    {
        "key": "adherence",
        "zh": "依从性/测量偏倚",
        "en": "adherence / measurement bias",
        "type": "limitation",
        "patterns": [r"依从性", r"自我报告", r"测量偏倚", r"self-report", r"adherence", r"questionnaire"],
    },
    {
        "key": "confounding",
        "zh": "混杂",
        "en": "confounding",
        "type": "limitation",
        "patterns": [r"混杂", r"未控制", r"confound"],
    },
    {
        "key": "single_center",
        "zh": "单中心",
        "en": "single centre",
        "type": "limitation",
        "patterns": [r"单中心", r"单一中心", r"单家医院", r"single[ -]?cent(?:er|re)"],
    },
    {
        "key": "sample_size",
        "zh": "样本量/精度",
        "en": "sample size / precision",
        "type": "limitation",
        "patterns": [r"样本量", r"样本数", r"样本为", r"受试者", r"病例数",
                     r"亚组分析", r"亚组.*(?:精度|效能|样本|置信)",
                     r"统计效能", r"检验效能", r"精度", r"\bn\s*="],
    },
    {
        "key": "follow_up",
        "zh": "随访/观察期",
        "en": "follow-up / duration",
        "type": "limitation",
        "patterns": [r"随访", r"观察期", r"干预期", r"短期", r"长期随访", r"follow[ -]?up", r"duration"],
    },
    {
        "key": "population_scope",
        "zh": "人群/外推",
        "en": "population / generalisability",
        "type": "scope",
        "patterns": [r"人群", r"外推", r"代表性", r"单地区", r"结论适用于", r"适用范围", r"generaliz", r"population"],
    },
    {
        "key": "design_causal",
        "zh": "设计因果边界",
        "en": "design / causal boundary",
        "type": "design_boundary",
        "patterns": [r"横断面", r"观察性", r"队列", r"病例对照", r"时间顺序", r"关联而非因果",
                     r"本研究条件下", r"cross-sectional", r"observational", r"cohort", r"case-control", r"causal"],
    },
    {
        "key": "dose",
        "zh": "剂量/时间窗",
        "en": "dose / time window",
        "type": "limitation",
        "patterns": [r"剂量", r"时间窗", r"dose", r"window"],
    },
]

GENERIC_CUES = [
    r"谨慎", r"保守", r"局限", r"不足", r"有待", r"尚需", r"仍需",
    r"进一步研究", r"更多研究", r"仅供参考", r"不宜过度", r"不能过度",
    r"caution", r"limitation", r"further research", r"more research",
    r"should be interpreted",
]

CLAIM_TEMPLATES = {
    "open_question": "待核实问题「{fact}」尚无记录答案，不能写成已确认的研究缺陷或结论。",
    "speculation": "「{fact}」只是提纲中的作者推测，不能作为本研究已验证的机制。",
    "external": "「{fact}」只是外部报道，不能作为本研究的证据。",
    "surrogate": "替代指标的改善不能等同于「{fact}」所代表的临床结局改善。",
    "season": "未校正的季节变化可能影响「{fact}」的测量与解释。",
    "open_label": "开放标签使干预分配可见，限制对「{fact}」的盲法归因。",
    "baseline": "基线差异会影响「{fact}」的组间比较。",
    "adherence": "依从性或自我报告测量会影响「{fact}」的暴露估计。",
    "self_report": "自我报告量表会影响「{fact}」的结局分类，不能替代客观测量。",
    "confounding": "未控制的混杂会限制「{fact}」的因果解释。",
    "single_center": "单中心样本限制「{fact}」的外推范围。",
    "sample_size": "样本量「{fact}」限制亚组分析与精度。",
    "follow_up": "随访或观察期「{fact}」限制长期结局的解释。",
    "population_scope": "结论适用范围限于「{fact}」。",
    "design_causal": "「{fact}」的设计只能支持关联或条件内效应，不能升级为因果结论。",
    "dose": "剂量或时间窗「{fact}」限制结论的适用范围。",
}


RESULT_CUES = [
    r"p\s*=", r"95%\s*CI", r"OR\s*[0-9]", r"HR\s*[0-9]", r"组间差", r"置信区间",
    r"较对照降低", r"较对照升高", r"优于对照", r"劣于对照",
    r"lower than", r"higher than", r"did not differ",
]


def _root(rule_patterns, text):
    low = norm(text)
    return any(re.search(pattern, low, re.I) for pattern in rule_patterns)


def roots_of(text):
    """All root keys mentioned by a sentence, in priority order."""
    found = []
    for rule in ROOTS:
        if _root(rule["patterns"], text):
            found.append(rule["key"])
    return found


def root_rule(key):
    for rule in ROOTS:
        if rule["key"] == key:
            return rule
    return None


def primary_root(text):
    # A conclusion scope clause is a scope qualifier even when it also names
    # the follow-up period; otherwise it would be merged into the duration
    # limitation and the scope qualifier would disappear from the ledger.
    if re.search(r"结论(?:同时)?适用于|适用范围", text):
        return "population_scope"
    found = roots_of(text)
    return found[0] if found else ""


def _result_sentence(text):
    """A result or null-result sentence is content, not a defensive hedge."""
    if not any(re.search(pattern, text, re.I) for pattern in RESULT_CUES):
        return False
    if re.search(r"限制|局限|不能|无法|仅|适用|外推|待核实|谨慎", text):
        return False
    return True


def _generic(text):
    return any(re.search(pattern, text, re.I) for pattern in GENERIC_CUES)


def _item_text(item):
    return str(item.get("question") or item.get("text") or "").strip()


def _match_item(items, key):
    for item in items:
        text = _item_text(item)
        if text and primary_root(text) == key:
            return text, item.get("path", "")
    for item in items:
        text = _item_text(item)
        if text and key in roots_of(text):
            return text, item.get("path", "")
    return "", ""


def protected_fact(key, plan):
    """Return the concrete record fact or boundary a root protects."""
    limitations = plan.get("limitations", [])
    opened = plan.get("open", [])
    speculation = plan.get("speculation", [])
    external = plan.get("external", [])

    if key == "open_question":
        text, path = _match_item(opened, key)
        if text:
            return {"text": text, "source": path}
    if key == "speculation":
        text, path = _match_item(speculation, key)
        if not text and speculation:
            text = _item_text(speculation[0])
            path = speculation[0].get("path", "")
        if text:
            return {"text": text, "source": path}
    if key == "external":
        text, path = _match_item(external, key)
        if not text and external:
            text = _item_text(external[0])
            path = external[0].get("path", "")
        if text:
            return {"text": text, "source": path}
    if key == "design_causal":
        design = str(plan.get("design") or "").strip()
        if design:
            return {"text": design, "source": "design"}
    if key == "population_scope":
        population = str(plan.get("population") or "").strip()
        if population:
            return {"text": population, "source": "population"}
    if key == "follow_up":
        duration = str(plan.get("duration") or "").strip()
        if duration:
            return {"text": duration, "source": "duration"}

    text, path = _match_item(limitations, key)
    if text:
        return {"text": text, "source": path}
    if key == "sample_size":
        sample = str(plan.get("sample_size") or "").strip()
        if sample:
            return {"text": "样本量%s" % sample, "source": "sample_size"}
    if key == "single_center":
        setting = str(plan.get("setting") or "").strip()
        if setting:
            return {"text": setting, "source": "setting"}
    return {"text": "", "source": ""}


def _source_map(text, plan, sections=None):
    """A section name for each sentence, matching render._assemble order."""
    sections = sections if sections is not None else (plan.get("_rendered_sections") or [])
    mapping = []
    index = 0
    for section in sections:
        for sentence in sentences(section.get("text", "")):
            index += 1
            mapping.append((index, section.get("kind", ""), sentence))
    if mapping:
        return mapping
    index = 0
    out = []
    for sentence in sentences(text):
        index += 1
        out.append((index, "", sentence))
    return out


def _basis_keep(rule, fact, verdict):
    label = rule["zh"] if rule else "限定"
    if fact and fact.get("text"):
        return "保留：该句限定「%s」，对应记录中的具体事实或边界「%s」，是该根因的一次必要限定。" % (
            label, fact["text"])
    return "保留：该句限定「%s」，与记录中的具体事实或边界对应。" % label


def _basis_merge(rule, fact):
    label = rule["zh"] if rule else "限定"
    fact_text = fact.get("text") if fact else ""
    if fact_text:
        return "合并：与已保留的「%s」同根因（%s），重复设防会重复扣分；合并为一次限定，保护事实「%s」。" % (
            label, rule["key"] if rule else "other", fact_text)
    return "合并：与已保留的「%s」同根因，重复设防会重复扣分；合并为一次限定。" % label


def _basis_delete(text):
    return "删除：该句没有指向记录中的具体事实或限定（原文「%s」），属于泛化防御，删除后不影响任何具体主张。" % text


def _claim_for(key, fact):
    template = CLAIM_TEMPLATES.get(key)
    if not template:
        return ""
    fact_text = (fact or {}).get("text") or ""
    if not fact_text:
        return ""
    return template.format(fact=fact_text)


def _decision(verdict):
    return {"keep": "保留", "merge": "合并", "delete": "删除"}.get(verdict, verdict)


def _strength_fields(entry, plan):
    """An explicit, auditable strength judgement for every ledger row."""
    fact = (entry.get("protected_fact") or {}).get("text") or ""
    verdict = entry.get("verdict", "")
    if verdict == "delete":
        return "", "无", "none", "无具体主张可保护"
    if verdict == "merge":
        return fact, "重复", "duplicate", "同根因已有一次保留，后续只记合并"
    if entry.get("hedge_type") in ("open_question", "speculation", "external_report"):
        return fact, "必要", "descriptive_cautious", "只作待核实、推测或外部报道，不升格为研究结论"
    if plan.get("association_only"):
        return fact, "必要", "association_only", "观察性设计，只支持关联，不支持因果"
    return fact, "必要", "boundary_scope", "限定结论的适用范围或解释边界，不升级为效应断言"



def build_ledger(text, plan, merge_records=None, delete_records=None, sections=None):
    """Build the sentence-level ledger for the final body.

    ``merge_records`` and ``delete_records`` are produced by the renderer or by
    a draft audit; they describe hedges removed before the body was assembled.
    Every surviving hedge is recorded as ``keep``; repeated roots are recorded
    as ``merge`` with a pointer to the first kept entry.
    """
    text = str(text or "")
    merge_records = list(merge_records or [])
    delete_records = list(delete_records or [])
    mapping = _source_map(text, plan, sections)

    entries = []
    root_to_id = {}
    skip_sections = {"opening", "findings", "negative", "locked", "future",
                     "finding", "mechanism", "open"}
    header_re = re.compile(
        r"^(?:本研究的)?(?:限制与待核实问题|限制|待核实问题)(?:包括|如下)[：:]"
    )
    for index, section, sentence in mapping:
        if section in skip_sections:
            continue
        if _result_sentence(sentence):
            continue
        analysis = header_re.sub("", sentence).strip()
        if not analysis or analysis.endswith(("：", ":")):
            continue
        display = analysis if header_re.search(sentence) else sentence
        # These clauses are the tail of the preceding hedge (the answer to an
        # open question, the test status of a speculation, the evidence caveat
        # of an external report).  They are not separate qualifiers.
        if re.match(r"^(现有记录|该推测|材料未提供|记录未提供|现有数据)", analysis):
            continue
        roots = roots_of(analysis)
        if not roots:
            if _generic(analysis):
                entries.append({
                    "id": "H%03d" % (len(entries) + 1),
                    "sentence_id": "S%03d" % index,
                    "section": section,
                    "original": display,
                    "hedge_type": "generic",
                    "root_cause": "",
                    "root_label": "泛化防御",
                    "protected_fact": {"text": "", "source": ""},
                    "claim": "",
                    "verdict": "delete",
                    "decision": "删除",
                    "basis": _basis_delete(display),
                    "applied": False,
                })
            continue
        key = roots[0]
        rule = root_rule(key)
        fact = protected_fact(key, plan)
        entry = {
            "id": "H%03d" % (len(entries) + 1),
            "sentence_id": "S%03d" % index,
            "section": section,
            "original": display,
            "hedge_type": rule.get("type", "limitation") if rule else "limitation",
            "root_cause": key,
            "root_label": rule.get("zh", key) if rule else key,
            "protected_fact": fact,
            "claim": _claim_for(key, fact),
            "verdict": "keep",
            "decision": "保留",
            "basis": _basis_keep(rule, fact, "keep"),
            "applied": True,
        }
        if key in root_to_id:
            entry["verdict"] = "merge"
            entry["decision"] = "合并"
            entry["merged_into"] = root_to_id[key]
            entry["basis"] = _basis_merge(rule, fact)
        else:
            root_to_id[key] = entry["id"]
        entries.append(entry)

    for record in merge_records:
        key = record.get("root", "")
        rule = root_rule(key)
        fact = record.get("protected_fact") or protected_fact(key, plan)
        entries.append({
            "id": "H%03d" % (len(entries) + 1),
            "sentence_id": record.get("sentence_id", "-"),
            "section": record.get("section", "render_merge"),
            "original": record.get("original", ""),
            "hedge_type": rule.get("type", "limitation") if rule else "limitation",
            "root_cause": key,
            "root_label": rule.get("zh", key) if rule else key,
            "protected_fact": fact,
            "claim": _claim_for(key, fact),
            "verdict": "merge",
            "decision": "合并",
            "merged_into": root_to_id.get(key, ""),
            "basis": _basis_merge(rule, fact),
            "applied": True,
        })

    for record in delete_records:
        entries.append({
            "id": "H%03d" % (len(entries) + 1),
            "sentence_id": record.get("sentence_id", "-"),
            "section": record.get("section", "draft_audit"),
            "original": record.get("original", ""),
            "hedge_type": "generic",
            "root_cause": "",
            "root_label": "泛化防御",
            "protected_fact": {"text": "", "source": ""},
            "claim": "",
            "verdict": "delete",
            "decision": "删除",
            "basis": _basis_delete(record.get("original", "")),
            "applied": bool(record.get("applied", True)),
        })
    for entry in entries:
        limit_object, strength, claim_strength, strength_basis = _strength_fields(entry, plan)
        entry["limit_object"] = limit_object
        entry["strength"] = strength
        entry["claim_strength"] = claim_strength
        entry["strength_basis"] = strength_basis
    return entries


def covered_roots(plan):
    """Root causes already represented by a planned limitation or open item."""
    found = set()
    for item in plan.get("limitations", []):
        key = primary_root(_item_text(item))
        if key:
            found.add(key)
    for item in plan.get("open", []):
        key = primary_root(_item_text(item))
        if key:
            found.add(key)
    # The draft itself carries a design boundary and a population scope; those
    # are rendered once in the interpretation and conclusion, so expansions
    # must not repeat them.
    if plan.get("design"):
        found.add("design_causal")
    if plan.get("population") or plan.get("duration"):
        found.add("population_scope")
    return found


def to_markdown(entries):
    lines = [
        "# 句级 Hedge 账本",
        "",
        "| 编号 | 位置 | 原句 | 限定对象 | 强度 | 论断强度 | 依据 | 处理 | 根因 | 对应主张 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for entry in entries:
        location = entry.get("section", "") + " / " + entry.get("sentence_id", "-")
        decision = entry.get("decision") or _decision(entry.get("verdict", ""))
        if entry.get("verdict") == "merge" and entry.get("merged_into"):
            decision = "合并 → %s" % entry["merged_into"]
        fact = (entry.get("protected_fact") or {}).get("text") or "无"
        claim = str(entry.get("claim", "")).replace("|", "\\|") or "无具体主张"
        original = str(entry.get("original", "")).replace("|", "\\|")
        basis = str(entry.get("basis", "")).replace("|", "\\|")
        strength = str(entry.get("strength", "")).replace("|", "\\|")
        claim_strength = str(entry.get("claim_strength", "")).replace("|", "\\|")
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            entry.get("id", ""), location, original, fact.replace("|", "\\|"),
            strength, claim_strength, basis, decision,
            entry.get("root_label", ""), claim,
        ))
    counts = {"keep": 0, "merge": 0, "delete": 0}
    for entry in entries:
        counts[entry.get("verdict", "")] = counts.get(entry.get("verdict", ""), 0) + 1
    lines.extend([
        "",
        "汇总：保留 %d 条，合并 %d 条，删除 %d 条。" % (
            counts.get("keep", 0), counts.get("merge", 0), counts.get("delete", 0)),
        "",
        "正文见 `discussion.md`，账本不写入正文，正文保持完整可编辑。",
    ])
    return "\n".join(lines) + "\n"
