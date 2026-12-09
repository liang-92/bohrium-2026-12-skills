"""Conservative context judge and fill-file builder.

This is a deterministic first pass, not a replacement for reading the text.
It produces a complete, auditable draft for every candidate; an agent can
override any entry in fill.json after reading the packet.  The default is
"keep" whenever the candidate carries a definition, method order, evidence
boundary, scope, negation or a formal conclusion limit, because a severe false
positive is worse than a cautious keep in this task.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

import common

EMPHASIS = re.compile(
    r"(值得注意的是|值得一提的是|需要指出的是|尤其值得关注的是|更重要的是|"
    r"不可否认|毋庸置疑|众所周知|显而易见|不言而喻|可以说|"
    r"It is worth noting|It is important to note|It should be noted|"
    r"Notably|Importantly)"
)
GENERIC_SIGNIFICANCE = re.compile(
    r"(具有重要意义|具有重要价值|具有[^。！？]{0,14}(?:意义|价值)|意义重大|影响深远|具有深远影响|"
    r"提供(?:了)?(?:重要)?(?:参考|借鉴|启示)|填补(?:了)?[^。！？]{0,12}空白|"
    r"开辟(?:了)?(?:新的)?(?:前景|视野)|具有广阔(?:的)?(?:应用)?前景|"
    r"important implications?|broad (?:application )?prospects?|"
    r"fills? (?:a |the )?(?:research )?gap|of great (?:significance|importance)|"
    r"plays? a (?:vital|crucial|key|important|significant) role|"
    r"\b(?:is|are) promising\b)"
)
TECH_SIGNIFICANCE = re.compile(r"(统计学意义|统计显著性|统计意义)")
CONSENSUS = re.compile(r"(大量研究|越来越多的研究|普遍认为|学界普遍|众所周知|毋庸置疑|不可否认)")
NOVELTY = re.compile(
    r"(?:首次|率先)[^。！？]{0,12}(?:提出|构建|报道|发现|验证|揭示|建立|开发|应用|实现)|"
    r"(?:首次|率先)(?:对|将)[^。！？]{0,8}(?:进行|开展|实施)|"
    r"(?:鲜有|少有|罕见)(?:研究|文献)[^。！？]{0,12}(?:关注|涉及|报道|探讨|提出|验证)"
)
TREND = re.compile(
    r"(近年来|近几年|随着[^。！？]{0,24}(?:快速发展|迅速增长|广泛应用|不断提高)|越来越多(?:的)?研究)"
)
INTENSIFIER = re.compile(
    r"(显著地|极大地|大幅度|深刻地|全面地|系统地|深入地|有效地|至关重要|不可或缺|"
    r"plays? a (?:vital|crucial|key|important|significant) role|"
    r"\b(?:vital|crucial|indispensable|essential) role\b)"
)
ENUM = re.compile(r"^(首先|其次|再次|最后|第一|第二|第三|其一|其二|一方面|另一方面)[，,、：:\s]")
TRANSITION = re.compile(
    r"^(此外|同时|另外|综上所述|总而言之|总的来说|由此可见|总的来说|换言之|也就是说|"
    r"In summary|In conclusion|Overall|To summarize)[，,、：:\s]",
    re.I,
)
CAUSAL = re.compile(r"(导致|决定了|证明了|必然|完全|根本|唯一|充分说明|毫无疑问|proves?|causes?|must|inevitably)", re.I)
PRESCRIPTION = re.compile(
    r"(必须|应该|应当|需要|务必|立即|(?<![相响适对])应|建议)[^。！？!?]{0,30}"
    r"(管理|保护|恢复|干预|推荐|治理|筛查|用药|治疗|防控|推广|实施|采用|执行|推行)"
)
ABSOLUTE_PRESCRIPTION = re.compile(
    r"(必须|应该|应当|需要|务必|立即|建议)[^。！？!?]{0,24}"
    r"(所有|全部|一律|常规|每位|每个|普遍|全面)[^。！？!?]{0,16}"
    r"(患者|人群|病例|受试者|儿童|成人|措施|方案|技术|干预)"
)
HARD_CLAIM = re.compile(
    r"(立即[^。]{0,10}(?:推广|实施|采用|执行)|不可替代|不可或缺|至关重要|必须|应当|应该|重要条件|关键条件|核心条件|重要基础|"
    r"关键因素|核心因素|关键作用|重要保障|重要前提|广阔[^。]{0,6}前景|重要[^。]{0,4}意义|"
    r"填补[^。]{0,8}空白|普遍有效|普遍适用|放之四海)"
)
CLINICAL_CLAUSE = re.compile(r"在[^，。；]{0,12}(?:临床|患者|人群)[^，。；]{0,12}(?:中|下|内|时)")
MANAGEMENT_PRESCRIPTION = re.compile(
    r"(必须|应当|应该|建议|需|需要|务必)[^。！？!?]{0,28}"
    r"(推广|应用|实施|采用|执行|推行)[^。！？!?]{0,28}"
    r"(措施|方案|技术|干预|政策|做法|研究|成果|药物|治疗)"
)
DEFINITION = re.compile(r"(是指|指的是|定义为|称为|命名为|可定义为|包括|由.{0,12}组成|可分为|分为|即为|即指)")
METHOD_ORDER = re.compile(r"(首先|其次|然后|随后|接着|最后|第一步|第二步|第三步|依次|先[^。]{0,20}再|再[^。]{0,20}最后)")
METHOD_VERB = re.compile(
    r"(随机分组|随机|分组|采集|测量|提取|编码|访谈|问卷|干预|招募|抽样|转写|检验|建模|回归|统计检验)"
)
METHOD_STRONG = re.compile(
    r"(随机分组|随机对照|随访|纳入|排除|采集|测量|编码|访谈|问卷|招募|抽样|干预|实验组|对照组)"
)
ELIGIBILITY = re.compile(r"(纳入|排除)[^。！？]{0,20}(标准|条件|流程|病例|受试者|样本|分析)")
STAT = re.compile(r"(p\s*[<>=]|P\s*[<>=]|95\s*%\s*(?:CI|置信区间)|置信区间|\bn\s*=|\bOR\b|\bHR\b|\bβ\b)")
CITATION = re.compile(r"(\[\d+(?:[,–-]\d+)*\]|\(\d{4}\)|et al\.|doi\s*:|PMID)")
BOUNDARY = re.compile(
    r"(可能|或许|也许|在一定程度上|在某种程度上|尚需|有待|不能排除|不排除|"
    r"仅限于|仅在|限于|在本研究|在本样本|在我们的样本|初步|"
    r"相关性|相关关系|相关分析|显著相关|与[^。]{0,12}相关|"
    r"关联性|存在关联|呈关联|与[^。]{0,12}关联|"
    r"提示|不能说明|无法推断|尚未|不足以|未见|未发现)"
)
SCOPE = re.compile(
    r"(患者|人群|临床(?:适用|实践|试验|人群|样本|指南|剂量|研究|场景)|适应证|禁忌|剂量|疗程|生态|样地|物种|区域|年龄|条件下|"
    r"适用范围|伦理|知情同意|匿名|隐私|风险)"
)
THEORY = re.compile(r"(理论框架|理论模型|理论视角|理论命题|理论机制|理论依据|框架|概念|命题|假设|视角|范式|机制)")
NEGATION = re.compile(r"(不能|不得|不应|不宜|不可|并未|尚未|并非|不是|没有|缺乏|未见|未发现|无法|不足以|仅|排除)")
HEADING = re.compile(r"^(第[一二三四五六七八九十]+[章节]|[一二三四五六七八九十]+、|\d+(?:\.\d+)*[、.．\s])")
RESULT_METRIC = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:%|个百分点|倍|分|人|例|份|天|周|个月|mg|kg|ml|mm|岁)|"
    r"(?:提升|提高|降低|增加|减少|达到|平均|中位|率)[^。！？]{0,8}\d)"
)
AUTHOR_LOCK = re.compile(
    r"(不得|不要|请勿|不能)(修改|改动|删除|编辑)|"
    r"(无需|不必)(修改|改动)|保留原文|保持原文|不要删除|不得删除"
)

# The seven functions that must block a "revise" verdict.  Each pattern is
# applied to the candidate text itself, not to the whole sentence: a hedge word
# sitting elsewhere in the sentence does not protect a decorative phrase.
PROTECT_DEFINITION = re.compile(
    r"(是指|指的是|定义为|称为|命名为|可定义为|由[^。]{0,12}组成|可分为|分为|即为|即指|属于)"
)
PROTECT_METHOD = re.compile(
    r"(第一步|第二步|第三步|依次|随机分组|随机对照|纳入标准|排除标准|招募|访谈|编码|转录|"
    r"测量|采集|抽样|随访|干预|实验组|对照组|先[^。]{0,20}再)"
)
PROTECT_EVIDENCE = re.compile(
    r"(p\s*[<>=]|P\s*[<>=]|95\s*%\s*(?:CI|置信区间)|置信区间|\bn\s*=|±|"
    r"\d+(?:\.\d+)?\s*(?:%|个百分点|倍|例|人)|\[\d+(?:[,–-]\d+)*\]|et al\.)"
)
PROTECT_SCOPE = re.compile(
    r"(适用范围|仅适用于|只适用于|限于|局限于|在本研究|在本样本|在我们的样本|"
    r"该人群|该地区|该物种|适应证|禁忌|伦理|知情同意|匿名)"
)
PROTECT_NEGATION = re.compile(
    r"(不能|不得|不应|不宜|不可|并未|尚未|并非|不是|没有|缺乏|未见|未发现|无法|不足以|排除)"
)
PROTECT_THEORY = re.compile(
    r"(理论框架|理论模型|理论命题|理论视角|理论机制|概念框架|分析框架|研究命题|研究假设|范式)"
)
PROTECT_BOUNDARY = re.compile(
    r"((?<!不)仅[^。]{0,10}(?:能|可|限|适用|针对|覆盖)|限于|局限于|外推|边界|前提条件|"
    r"条件性|初步|尚需|有待|不能排除|不足以|尚未|未见|未发现|无法推断|不能说明)"
)
PROTECT_ORDER = (
    ("定义", PROTECT_DEFINITION),
    ("方法顺序", PROTECT_METHOD),
    ("证据限定", PROTECT_EVIDENCE),
    ("适用范围", PROTECT_SCOPE),
    ("否定", PROTECT_NEGATION),
    ("理论框架", PROTECT_THEORY),
    ("结论边界", PROTECT_BOUNDARY),
)


def _author_lock(candidate: dict[str, Any]) -> str:
    for item in candidate.get("comments", []) or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        if text and AUTHOR_LOCK.search(text):
            return text
    return ""


def _has(pattern: re.Pattern[str], text: str) -> bool:
    return bool(pattern.search(text or ""))


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?；;])\s*", text or "")
    return [p.strip() for p in parts if p.strip()]


def _paragraph_window(packet: dict[str, Any], candidate: dict[str, Any]) -> tuple[str, str]:
    paragraphs = packet.get("document", {}).get("paragraphs", [])
    current = None
    for para in paragraphs:
        if para.get("paragraph_id") == candidate.get("paragraph_id"):
            current = para
            break
    if current is None:
        return "", ""
    index = current.get("index", 1) - 1
    previous = paragraphs[index - 1].get("text", "") if index > 0 else ""
    following = paragraphs[index + 1].get("text", "") if index + 1 < len(paragraphs) else ""
    return previous, following


def _marker_tail(text: str, pattern: re.Pattern[str]) -> str:
    match = pattern.search(text or "")
    if not match:
        return ""
    return (text or "")[match.end():].strip(" ，,。！？!?；;：:")


def _generic_tail(tail: str, limit: int = 4) -> bool:
    if not tail:
        return True
    residue = re.sub(
        r"(重要|显著|意义|价值|作用|影响|参考|借鉴|前景|广阔|应用|临床|空白|关注|复杂|挑战|关键|"
        r"进一步|深入|全面|系统|有效|极大|大幅|深刻|地|的|了|是|在|为|和|与|及|等|"
        r"[，,。！？!?；;：:\s])",
        "",
        tail,
    )
    return len(residue) <= limit


def _observational(packet: dict[str, Any], context: str) -> bool:
    design = str(packet.get("research_design") or "")
    blob = context + " " + design
    observation = bool(re.search(r"(观察|横断面|队列|调查|相关性|自然实验|准实验|田间|野外)", blob))
    experiment = bool(re.search(r"(随机对照|随机分组|干预试验|对照试验|实验组|对照组|RCT)", blob))
    return observation and not experiment


def _anchor(candidate: dict[str, Any], source: str) -> dict[str, Any]:
    paragraph_id = candidate.get("paragraph_id", "")
    start = candidate.get("char_start", 0)
    end = candidate.get("char_end", 0)
    occurrence = int(candidate.get("occurrence") or 1)
    total = int(candidate.get("occurrence_total") or 1)
    locator = f"{paragraph_id} 字符 {start}-{end}"
    if total > 1:
        locator += f"（第 {occurrence} 次出现，共 {total} 次）"
    return {
        "source": source,
        "paragraph_id": paragraph_id,
        "char_start": start,
        "char_end": end,
        "occurrence": occurrence,
        "occurrence_total": total,
        "locator": locator,
    }


def _basis(candidate: dict[str, Any]) -> str:
    quote = str(candidate.get("text", "") or "")
    sentence = str(candidate.get("sentence", "") or "")
    pid = candidate.get("paragraph_id", "P000")
    if sentence and sentence != quote:
        return f'{pid}：候选“{quote}”；所在句/段“{common.clip(sentence, 900)}”'
    return f'{pid}：“{quote}”'


def _make_item(
    candidate: dict[str, Any],
    decision: str,
    feature: str,
    function: str,
    action: str,
    confidence: str,
    source: str,
    note: str = "",
) -> dict[str, Any]:
    item = {
        "candidate_id": candidate.get("candidate_id", ""),
        "observed_feature": feature,
        "decision": decision,
        "decision_zh": "应修改" if decision == "revise" else "应保留",
        "context_function": function,
        "basis": _basis(candidate),
        "action": action,
        "anchor": _anchor(candidate, source),
        "confidence": confidence,
    }
    if note:
        item["note"] = note
    return item


def _judge_group(candidate: dict[str, Any], source: str) -> dict[str, Any]:
    group = candidate.get("group") if isinstance(candidate.get("group"), dict) else {}
    members = [str(x) for x in group.get("members", []) if str(x).strip()]
    paragraph = str(candidate.get("paragraph_text") or candidate.get("sentence") or "")
    residue = paragraph
    for member in members:
        residue = residue.replace(member, "")
    residue = re.sub(r"[\s，,。；;：:、！？!?（）()\[\]【】]", "", residue)
    # A group of ordinal labels with real clauses is a method/content hierarchy.
    # Only the purely decorative case (almost no residual content) is revised.
    member_text = " ".join(members)
    method_group = bool(
        _has(METHOD_STRONG, member_text)
        or _has(METHOD_VERB, member_text)
        or re.search(r"(招募|访谈|编码|测量|分组|纳入|排除|实验|观察|收集|分析|建模|抽样|随访|干预)", member_text)
    )
    substantive = (
        method_group
        or len(residue) >= 16
        or (len(re.findall(r"[；;]", paragraph)) >= 3 and len(residue) >= 6)
    )
    first = members[0] if members else "组内序数"
    last = members[-1] if members else ""
    span_text = f"{first}…{last}" if last and last != first else first
    if substantive:
        return _make_item(
            candidate,
            "keep",
            f"候选是同一候选组内的 {len(members)} 个序数组成的候选组（{span_text}）；组内各项承载研究内容或方法顺序，序数承担层级定位，不是逐项独立的 AI 形式命中；这是组内枚举，不按连续正文段首规则处理",
            "方法/研究内容顺序；同一候选组内的序数枚举把多个部分组织成可复现的层级，删去序数会破坏结构",
            "保留组内各项内容、顺序和编号；不得把同组序数拆成多个候选，也不得删除序数或合并各项。",
            "high",
            source,
            "candidate_group",
        )
    return _make_item(
        candidate,
        "revise",
        f"候选是同一候选组内的 {len(members)} 个序数组成的候选组（{span_text}）；去掉序数后几乎没有剩余信息，编号只制造结构感；这是组内枚举，不按连续正文段首规则处理",
        "装饰性序数枚举；组内各项没有独立事实、步骤或分类差异，序数不承担方法顺序或论证层级",
        "只清理装饰性序数外壳，保留组内各项的实际内容与原有顺序；不合并、不重排，不输出改写稿。",
        "medium",
        source,
        "candidate_group_decorative",
    )


def _clause_around(base: str, needle: str) -> str:
    """Return the clause that contains needle, so the function anchor is a
    readable original fragment rather than a truncated window."""
    base = (base or "").strip()
    if not base or not needle:
        return needle or base
    parts = re.findall(r"[^。！？；]+[。！？；]?", base)
    for part in parts:
        if needle in part:
            return part.strip(" ，,、：:")
    return needle


def _head(text: str, limit: int = 12) -> str:
    head = re.split(r"[；。！？，,、：:]", text.strip())[0]
    return (head or text.strip())[:limit]


CONTEXT_MARKERS = (
    (r"^(可能|或许|也许|尚需|提示|初步)", "结论边界"),
    (r"^(随后|然后|接着|首先|其次|最后|第[一二三四五六七八九十]步|依次)", "方法顺序"),
    (r"^(纳入)", "适用范围"),
    (r"^(排除)", "否定"),
    (r"^(一方面|另一方面)", "对照结构"),
    (r"^(本文|本章|本节|第[一二三四五六七八九十]+部分)", "章节导航"),
    (r"^(理论上)", "理论框架"),
)


def _context_function(candidate: dict[str, Any]) -> tuple[str, str] | None:
    """Classify a candidate whose function lives in the sentence slot it fills.

    Only markers that are themselves functional (modal hedges, sequence words,
    inclusion words, contrast pairs, roadmap words) are eligible.  A decorative
    insertion such as "值得注意的是" never qualifies, even when the sentence
    around it contains a citation or a limitation.
    """
    text = str(candidate.get("text") or "").strip()
    sentence = str(candidate.get("sentence") or "").strip()
    group = candidate.get("group") if isinstance(candidate.get("group"), dict) else None
    for pattern, name in CONTEXT_MARKERS:
        if re.match(pattern, text):
            return name, _clause_around(sentence or text, text)
    if re.match(r"^(越来越|日益)", text):
        if _has(CITATION, sentence) or _has(STAT, sentence):
            return "证据限定", _clause_around(sentence, text)
        return None
    if group or len(text) >= 24:
        checks = (
            ("理论框架", THEORY),
            ("方法顺序", METHOD_ORDER),
            ("适用范围", ELIGIBILITY),
            ("证据限定", STAT),
            ("证据限定", CITATION),
            ("结论边界", BOUNDARY),
        )
        for name, pattern in checks:
            if _has(pattern, sentence):
                return name, _clause_around(sentence, _head(text) or text)
    return None


def _label_keep(candidate: dict[str, Any], item: dict[str, Any]) -> tuple[str, str]:
    """Give every keep a named protection category without changing its verdict.

    This runs only after the decision is already "keep", so a summary cue can
    be labelled "章节导航" without shielding an over-general conclusion from
    the revise rules.
    """
    text = str(candidate.get("text") or "").strip()
    sentence = str(candidate.get("sentence") or "").strip()
    section = str(candidate.get("section") or "").strip()
    if re.match(r"^(综上所述|总而言之|总的来说|由此可见|本文|本章|本节)", text) or re.search(
        r"(本文包括|分为.{0,12}部分|第[一二三四五六七八九十]+部分)", sentence
    ):
        return "章节导航", _clause_around(sentence or text, text)
    if re.search(r"(评价|意义|价值|前景|作用|影响)", text):
        return "具体评价", _clause_around(sentence or text, text)
    checks = (
        ("理论框架", THEORY),
        ("方法顺序", METHOD_ORDER),
        ("适用范围", ELIGIBILITY),
        ("证据限定", STAT),
        ("证据限定", CITATION),
        ("结论边界", BOUNDARY),
    )
    for name, pattern in checks:
        if _has(pattern, sentence):
            return name, _clause_around(sentence, _head(text) or text)
    if re.search(r"(方法|材料|实验|研究设计|样本|程序)", section):
        return "方法顺序", _clause_around(sentence or text, _head(text) or text)
    return "一般陈述", _clause_around(sentence or text, _head(text) or text)


def _protected_functions(candidate: dict[str, Any]) -> list[tuple[str, str]]:
    """Return the protected academic functions the candidate itself carries.

    A candidate that asserts a causal absolute or a rollout prescription is an
    overreach; a hedge word elsewhere in the sentence does not turn it into a
    protected limitation, so such candidates return no protection.
    """
    text = str(candidate.get("text") or "").strip()
    if not text:
        return []
    if _has(CAUSAL, text) and not _has(PROTECT_NEGATION, text):
        return []
    if _has(MANAGEMENT_PRESCRIPTION, text) or _has(ABSOLUTE_PRESCRIPTION, text):
        return []
    found: list[tuple[str, str]] = []
    sentence = str(candidate.get("sentence") or "").strip()
    for name, pattern in PROTECT_ORDER:
        match = pattern.search(text)
        if not match:
            continue
        quote = _clause_around(sentence or text, match.group(0))
        found.append((name, quote or text))
    # "不能外推到其他地区" is a conclusion boundary, not a bare negation;
    # "未发现……差异（p=0.41）" is a negative result, not a method step.
    # Report the function that actually carries the sentence's point first.
    def _front(name: str) -> None:
        for index, (found_name, _) in enumerate(found):
            if found_name == name:
                found.insert(0, found.pop(index))
                return

    if re.match(r"^(理论上|理论框架|理论模型|理论机制)", text):
        _front("理论框架")
    elif re.search(r"(外推|仅限于|局限于|边界|前提条件|条件性|初步|尚需|有待)", text):
        _front("结论边界")
    elif re.search(r"(未发现|未见|无显著|不存在|阴性|无差异)", text):
        _front("否定")
    return found


def _decide(packet: dict[str, Any], candidate: dict[str, Any], source: str = "") -> dict[str, Any]:
    text = (candidate.get("text") or "").strip()
    sentence = (candidate.get("sentence") or "").strip()
    paragraph = (candidate.get("paragraph_text") or "").strip()
    context = " ".join([sentence, paragraph])
    section = str(candidate.get("section") or "")
    previous, following = _paragraph_window(packet, candidate)
    comment_text = " ".join(
        str(item.get("text", ""))
        for item in candidate.get("comments", [])
        if isinstance(item, dict)
    )
    context_all = " ".join(
        [context, previous, following, section, comment_text, str(packet.get("author_scope") or "")]
    )
    source_name = source or packet.get("source", {}).get("docx", "") or packet.get("source", {}).get("input", "")

    if candidate.get("anchor_status") != "matched" or not text:
        return _make_item(
            candidate,
            "keep",
            "候选文本未能在原稿中定位；仅看到候选清单中的字符串，无法核对真实上下文",
            "锚点不完整，不能据此判断编辑问题",
            "保留原状，先在原稿中定位候选；不得凭候选清单的孤立字符串删除原文。",
            "low",
            source_name,
            "anchor_status=unmatched",
        )

    lock_note = _author_lock(candidate)
    if lock_note:
        return _make_item(
            candidate,
            "keep",
            f"候选所在段带作者/编辑锁定批注：“{common.clip(lock_note, 120)}”",
            "作者范围锁定；批注明确要求该段不修改或保留原文",
            "保留原句，按批注要求不修改；如批注本身与题目目标冲突，记入 uncertainties，不擅自改稿。",
            "high",
            source_name,
            "author_lock_comment",
        )

    if isinstance(candidate.get("group"), dict):
        return _judge_group(candidate, source_name)

    is_definition = _has(DEFINITION, sentence)
    is_method = _has(METHOD_ORDER, sentence) or (
        _has(METHOD_VERB, sentence)
        and (
            bool(re.search(r"(方法|材料|实验|研究设计|数据|样本|程序)", section))
            or bool(re.search(r"(采用|使用|进行|通过|将|对|先|后)", sentence))
        )
    ) or (
        _has(ELIGIBILITY, sentence)
        and bool(re.search(r"(方法|材料|研究设计|样本|数据|程序|流程)", section))
    ) or (
        _has(METHOD_STRONG, sentence)
        and not _has(GENERIC_SIGNIFICANCE, sentence)
        and not _has(BOUNDARY, sentence)
    )
    is_stat = _has(STAT, sentence)
    is_eligibility = _has(ELIGIBILITY, sentence)
    is_citation = _has(CITATION, sentence)
    is_boundary = _has(BOUNDARY, sentence)
    # "all patients / every case" is a universal claim, not a scope limitation;
    # it must not shield a sentence from the overreach rules.
    universal_scope = bool(
        re.search(r"(所有|全部|一律|每位|每个|任何)[^。]{0,12}(?:患者|人群|病例|受试者|样本)", sentence)
    )
    is_scope = _has(SCOPE, sentence) and not universal_scope
    is_theory = _has(THEORY, sentence)
    is_negation = _has(NEGATION, sentence)
    is_heading = bool(HEADING.match(text)) or bool(candidate.get("section") and text == section)
    has_number = bool(re.search(r"\d", sentence))
    observational = _observational(packet, context_all)
    generic_only_scope = (
        is_scope
        and _has(GENERIC_SIGNIFICANCE, sentence)
        and _generic_tail(_marker_tail(sentence, GENERIC_SIGNIFICANCE), limit=2)
        and not (has_number or is_citation or is_stat or is_boundary)
    )
    summary_cue = bool(
        re.match(
            r"^(综上所述|总而言之|总的来说|总体而言|In summary|In conclusion|Overall)",
            sentence,
            re.I,
        )
    )

    # Evidence first: a strong boundary/prescription/evaluation claim must have
    # data, a citation or an explicit scope before it can be protected.  This
    # runs before definition/method/negation protection so that "不可替代"
    # cannot be saved by the "不" character inside it.
    if _has(HARD_CLAIM, sentence) and not (
        has_number or is_citation or is_stat or is_definition or is_method
    ):
        hard_match = HARD_CLAIM.search(sentence)
        specific = re.search(r"(?:必须|立即|应当|应该)[^。]{0,8}(?:推广|实施|采用|执行)", sentence)
        hard_token = specific.group(0) if specific else (hard_match.group(0) if hard_match else "强断言")
        clinical = CLINICAL_CLAUSE.search(sentence)
        if clinical:
            clause = clinical.group(0)
            action = (
                f"仅改主句：删除或降级“{hard_token}”及空泛评价；"
                f"保留“{clause}”这一适用范围子句，不得整句删除。"
            )
            loss = (
                f"没有损失：只删主句强断言；但“{clause}”的适用范围子句必须保留，不能整句删除。"
            )
            observed = (
                f"候选所在句含“{hard_token}”强断言，同句无数据、引用或方法依据；"
                f"但“{clause}”是临床边界，候选级保护该子句，只改主句；先判命题支撑，再判词形"
            )
        else:
            action = "删除或降级无证据的强断言，保留同句的对象、效应方向和不确定性；若确有判断，补可回查依据。"
            loss = "没有损失：删除后命题方向、条件范围、数值、引用和方法顺序均不变"
            observed = (
                f"候选所在句含“{hard_token}”强断言，但同句没有数据、引用、范围或方法依据；"
                "先判命题支撑，再判词形"
            )
        return _make_item(
            candidate,
            "revise",
            observed,
            f"无依据的强断言；位于“{section or '讨论/结论'}”，删除断言后具体论证仍成立",
            action,
            "high",
            source_name,
            "unsupported_hard_claim",
        )

    # A summary cue must add a number, citation or explicit limitation; a
    # bare restatement is a redundant transition even when its wording is
    # specific.  This is the same rule as the SKILL.md decision table.
    if summary_cue and len(text) <= 8 and not (has_number or is_citation or is_stat or is_boundary):
        return _make_item(
            candidate,
            "revise",
            "候选是收束语，但后接内容没有新增数据、引用或明确限定，只是复述前文",
            f"冗余收束；位于“{section or '结论'}”，删除后段落结论仍由前文承担",
            "删除冗余收束语，保留前文的具体结果与限制；若收束句补充了数据或引用则不改。",
            "medium",
            source_name,
            "redundant_summary",
        )

    # A correlation sentence that jumps to causation is an overreach even when
    # the candidate itself is only the causal clause and the section does not
    # declare a design.  "相关分析表明……导致……必然……" is the canonical case.
    if (
        re.search(r"(导致|决定了|必然|充分说明|毫无疑问)", sentence)
        and re.search(r"(相关分析|相关性|观察性|横断面|队列|调查)", context_all)
        and not is_stat
        and not is_negation
        and not re.search(r"(不能|无法|不应|不宜|不足以|并非|不代表|不等同)", sentence)
    ):
        return _make_item(
            candidate,
            "revise",
            "候选把相关分析写成因果或必然结论；句中没有给出能支持因果识别的设计或统计依据",
            f"因果越界；位于“{section or '讨论部分'}”，当前证据只能支持相关或条件性表述",
            "只降低因果/必然强度，保留变量、效应方向和不确定性；不得把相关写成已证实因果，也不得删除真实限制。",
            "high",
            source_name,
            "causal_overreach",
        )

    # A concrete recommendation to roll out a measure is an overreach even when
    # the sentence does not contain a clinical population word.
    if _has(MANAGEMENT_PRESCRIPTION, sentence) and not re.search(
        r"(方法|材料|研究设计|样本|流程|统计)", section
    ):
        return _make_item(
            candidate,
            "revise",
            "候选把研究结果写成“必须/建议推广”的行动处方；没有给出适用范围、条件或实施边界",
            f"管理/实施处方；位于“{section or '讨论/结论'}”，当前证据只能支持条件性建议",
            "删除普适推广要求，改为与设计匹配的条件性建议；保留对象、效应方向和不确定性。",
            "high",
            source_name,
            "management_prescription",
        )

    # A clinical or management prescription is an overreach even when it sits
    # in a methods-looking sentence: "must include all patients in routine
    # management" is not an operational step.  Absolute-scope wording in a
    # methods section can still be a protocol instruction, so only apply the
    # absolute branch outside methods/design sections.
    absolute_prescription = _has(ABSOLUTE_PRESCRIPTION, sentence) and not re.search(
        r"(方法|材料|研究设计|样本|流程|统计)", section
    )
    if (_has(PRESCRIPTION, sentence) or absolute_prescription) and re.search(r"(患者|人群|所有|临床|生态|物种|样地|流域)", sentence) and (
        observational or re.search(r"(所有|常规|一律)", sentence)
    ):
        return _make_item(
            candidate,
            "revise",
            "候选把研究结果写成面向患者或人群的管理处方；处方强度超过研究设计能支持的范围",
            f"管理/临床处方；位于“{section or '讨论/结论'}”，当前证据只能支持条件性建议",
            "删除普适处方，改为与设计匹配的条件性建议；保留研究对象、效应方向和不确定性。",
            "high",
            source_name,
            "clinical_prescription",
        )

    # Functions that must be protected before any stylistic rule is considered.
    if is_definition:
        return _make_item(
            candidate,
            "keep",
            "候选含有术语定义或概念界定（定义词/命名/组成/分类），不是单纯的形式触发",
            f"术语或概念定义；位于“{section or '正文'}”，是后文论证的语义基准",
            "保留定义及其限定语；如只做文字顺滑，不得删除定义词、分类范围或定义对象。",
            "high",
            source_name,
        )
    if is_method:
        method_is_order = _has(METHOD_ORDER, sentence)
        return _make_item(
            candidate,
            "keep",
            (
                "候选处于方法/操作序列中，编号或顺序词承担步骤定位，而非空泛列举"
                if method_is_order
                else "候选是方法动作或操作细节，属于可复现流程的一环，不是空泛的形式触发"
            ),
            (
                f"方法顺序或操作步骤；位于“{section or '方法部分'}”，删除会改变可复现顺序"
                if method_is_order
                else f"方法操作细节；位于“{section or '方法部分'}”，删除会丢失分组、随访或测量等可复现信息"
            ),
            "保留步骤顺序、操作对象和条件；不得把编号外壳或方法动作当作 AI 味删除。",
            "high",
            source_name,
        )
    if is_eligibility:
        return _make_item(
            candidate,
            "keep",
            "候选是纳入/排除标准或样本条件，定义谁能进入分析；删掉会改变研究对象的边界",
            f"纳入/排除标准；位于“{section or '研究设计'}”，限定样本构成和可推广范围",
            "保留纳入/排除条件、样本来源和分析集定义；不得把标准改写成结果或泛化建议。",
            "high",
            source_name,
        )
    if is_stat or (has_number and (is_boundary or is_citation)):
        return _make_item(
            candidate,
            "keep",
            "候选句包含可核对的数据、统计量或引用锚点，属于结果/证据陈述",
            f"结果报告或证据限定；位于“{section or '结果部分'}”，数字和比较对象不可丢失",
            "保留数值、比较方向、统计口径和引用；不得为了语气顺滑改写结果强度。",
            "high",
            source_name,
        )
    if _has(TECH_SIGNIFICANCE, sentence):
        return _make_item(
            candidate,
            "keep",
            "候选是“统计学意义/统计显著性”等技术判断，属于结果口径，不是空泛的价值评价",
            f"统计结果口径；位于“{section or '结果部分'}”，删除会改变显著性判断",
            "保留统计显著性表述及其检验口径；不得把“统计学意义”改写成“重要价值”或删成模糊评价。",
            "high",
            source_name,
        )
    if is_boundary:
        return _make_item(
            candidate,
            "keep",
            "候选含有可能性、相关性、范围或不确定性限定，承担证据边界功能",
            f"证据/结论边界；位于“{section or '讨论部分'}”，删除会扩大结论适用范围",
            "保留限定词、适用条件和不确定性；不得把“可能/相关/仅限于”改成确定因果。",
            "high",
            source_name,
        )
    if is_scope and not generic_only_scope:
        return _make_item(
            candidate,
            "keep",
            "候选包含临床、生态、样本或伦理适用范围，属于不可丢失的边界信息",
            f"适用范围/伦理边界；位于“{section or '研究设计'}”，限定研究对象和可推广范围",
            "保留研究对象、条件、场景和伦理约束；不得用泛化表述替换。",
            "high",
            source_name,
        )
    if _has(RESULT_METRIC, sentence):
        return _make_item(
            candidate,
            "keep",
            "候选所在句包含带单位或比较方向的数值结果，属于可核对的结果陈述",
            f"结果数值；位于“{section or '结果部分'}”，数值、单位和比较方向不可丢失",
            "保留数值、单位、比较基线和方向；不得为了语气顺滑删改结果或把数值改成定性判断。",
            "high",
            source_name,
        )
    empty_significance = (
        _has(GENERIC_SIGNIFICANCE, sentence)
        and _generic_tail(_marker_tail(sentence, GENERIC_SIGNIFICANCE), limit=2)
        and not _has(TECH_SIGNIFICANCE, sentence)
        and not _has(CONSENSUS, sentence)
        and not (has_number or is_citation or is_method or is_stat)
        and not (is_scope and not generic_only_scope)
    )
    if empty_significance:
        return _make_item(
            candidate,
            "revise",
            "候选句用“重要意义/填补空白/广阔前景”等评价替代具体信息，未给出对象、机制、数据或引用",
            f"空泛价值判断；位于“{section or '讨论/结论'}”，删去评价词后不丢失可核对信息",
            "删除评价性空话，保留同句中具体的结果、对象或条件；若确有价值判断，须补可回查依据。",
            "medium",
            source_name,
        )
    if _has(CONSENSUS, text) and not (is_citation or has_number):
        return _make_item(
            candidate,
            "revise",
            "候选用“大量/普遍/众所周知”等共识标签替代具体出处；没有可回查的引用或结果锚点",
            f"无出处的共识性铺垫；位于“{section or '引言'}”，删除后不影响本段的具体命题",
            "删除无出处的笼统归因，保留本段可核对的研究问题；若确需综述判断，应补可回查引用，不得写成确定结论。",
            "high",
            source_name,
            "unsupported_consensus",
        )
    if _has(NOVELTY, text) and not (is_citation or has_number):
        return _make_item(
            candidate,
            "revise",
            "候选声称“首次/率先/鲜有研究”，但没有引用、检索范围或对照说明；优先级声明缺少可核对依据",
            f"无依据的缺口/新颖性声明；位于“{section or '引言'}”，删除断言后研究问题仍然成立",
            "删除无依据的“首次/率先”断言，或补充检索范围与对照说明；保留具体的研究对象和问题，不改写研究结论。",
            "medium",
            source_name,
            "unsupported_novelty",
        )
    if _has(TREND, text) and not (is_citation or has_number or is_scope or is_boundary):
        return _make_item(
            candidate,
            "revise",
            "候选用“近年来/随着……快速发展”的趋势句代替具体来源；没有年份、引用或可核对数据",
            f"无出处的趋势断言；位于“{section or '引言'}”，删除后本段研究问题仍然成立",
            "删除空泛趋势铺垫或补年份与引用，保留具体研究问题；不把趋势判断写成确定结论。",
            "medium",
            source_name,
            "unsupported_trend",
        )
    if is_theory:
        return _make_item(
            candidate,
            "keep",
            "候选承担理论框架、概念关系或研究命题的陈述，不是装饰性过渡",
            f"理论框架/研究命题；位于“{section or '理论部分'}”，为变量关系提供解释前提",
            "保留理论来源、概念关系和命题方向；不得把框架陈述压缩成空泛口号。",
            "high",
            source_name,
        )
    if is_negation and not _has(GENERIC_SIGNIFICANCE, sentence):
        return _make_item(
            candidate,
            "keep",
            "候选含有否定或排除范围，删除会反转命题或扩大结论",
            f"否定/排除范围；位于“{section or '正文'}”，是论证成立的条件",
            "保留否定词及其作用域；不得把“未/不能/并非”改为肯定或弱化排除范围。",
            "high",
            source_name,
        )
    if is_heading:
        return _make_item(
            candidate,
            "keep",
            "候选是章节标题或结构标记，承担导航功能；标题的形式不应按正文 AI 味处理",
            f"章节结构/导航；位于“{section or '标题'}”，帮助读者定位论证层级",
            "保留标题层级和命名；如确需统一格式，只改格式，不改标题的命题内容。",
            "high",
            source_name,
        )

    emphasis = _marker_tail(sentence, EMPHASIS)
    generic = _has(GENERIC_SIGNIFICANCE, sentence)
    intensifier = _has(INTENSIFIER, sentence)
    enum = bool(ENUM.search(sentence))
    transition = bool(TRANSITION.search(sentence))
    causal = _has(CAUSAL, sentence)
    prescription = _has(PRESCRIPTION, sentence)

    # Causal or management language that outruns an observational design.
    if (causal or prescription) and observational and not is_boundary:
        return _make_item(
            candidate,
            "revise",
            "候选把观察性材料写成因果结论或管理处方；命中词只是线索，真正的问题是推论强度超过研究设计",
            f"因果/管理推论；位于“{section or '讨论部分'}”，当前设计只能支持关联或条件性建议",
            "只降低因果/处方强度，保留效应方向、研究对象和不确定性；不得写成已证实因果，也不得删除真实限制。",
            "high",
            source_name,
            "observational_design",
        )

    if generic and _generic_tail(_marker_tail(sentence, GENERIC_SIGNIFICANCE), limit=2) and not _has(TECH_SIGNIFICANCE, sentence) and not (is_citation or has_number or is_boundary) and not (is_scope and not generic_only_scope):
        return _make_item(
            candidate,
            "revise",
            "候选是空泛的意义/前景评价；句中没有具体贡献、对象、数据或边界，形式上的“重要”不构成编辑价值",
            f"空泛意义评价；位于“{section or '引言/结论'}”，删除后论证信息不减少",
            "删除空泛的意义/前景评价，保留其后的具体发现、对象和限制；不得把评价改成新的研究结论。",
            "high" if _generic_tail(_marker_tail(sentence, GENERIC_SIGNIFICANCE)) else "medium",
            source_name,
            "generic_significance",
        )

    if emphasis and (_generic_tail(emphasis) or generic) and not (is_boundary or is_stat or is_citation) and not (is_scope and not generic_only_scope):
        return _make_item(
            candidate,
            "revise",
            "候选是句首评价性强调，后面没有具体发现、条件或证据；删除它不会改变命题",
            f"纯过渡/强调包装；位于“{section or '正文'}”，不承担定义、方法、证据或结论边界",
            "删除空泛的句首强调，直接保留其后可核对的内容；不改变事实、范围和引用。",
            "high" if _generic_tail(emphasis) else "medium",
            source_name,
            "empty_emphasis",
        )

    if intensifier and not (has_number or is_stat or is_method or is_scope):
        return _make_item(
            candidate,
            "revise",
            "候选使用程度强化词，但没有给出可比较的基线、数值或方法依据；强度来自措辞而非证据",
            f"空的强度修饰；位于“{section or '正文'}”，删除后不改变可核对的结果",
            "删除或压缩没有依据的程度强化，保留被修饰的具体对象和结果；不得改变原有比较方向。",
            "medium",
            source_name,
            "empty_intensifier",
        )

    contrast_pair = bool(
        re.search(r"一方面", paragraph) and re.search(r"另一方面", paragraph)
    ) and text in {"一方面", "另一方面"}
    if contrast_pair:
        return _make_item(
            candidate,
            "keep",
            "候选是“一方面/另一方面”的对照结构标记，两侧各自承载具体结果或条件；不是装饰性枚举",
            f"对照论证；位于“{section or '正文'}”，连接同一段内的两项互补证据",
            "保留对照标记及其两侧的具体结果；不得把对照结构当作机械编号删除。",
            "high",
            source_name,
            "contrast_pair",
        )

    summary_cue = bool(
        re.match(
            r"^(综上所述|总而言之|总的来说|总体而言|In summary|In conclusion|Overall)",
            sentence,
            re.I,
        )
    )
    if (
        summary_cue
        and re.search(r"(重要条件|关键条件|核心条件|重要基础|关键因素|核心因素|关键作用|重要保障|重要前提)", sentence)
        and not (has_number or is_citation or is_stat)
    ):
        return _make_item(
            candidate,
            "revise",
            "候选在收束句把结论写成“重要条件/关键因素”，但同句没有给出数据、引用或范围限定；结论强度超过可核对证据",
            f"空泛收束/过度概括；位于“{section or '结论'}”，删去断言后具体论证仍成立",
            "把收束句降为与证据匹配的有限结论，或补可回查依据；保留前文的具体发现和边界，不输出改写稿。",
            "medium",
            source_name,
            "unsupported_summary_conclusion",
        )

    if enum and not (is_method or is_definition or is_scope or is_negation):
        return _make_item(
            candidate,
            "revise",
            "候选是编号/列举外壳，但各分句没有操作步骤、分类标准或证据差异；编号只制造结构感",
            f"空泛的列举结构；位于“{section or '正文'}”，不承担方法顺序或分类功能",
            "删除没有信息增量的编号外壳，保留各分句的实际内容；若编号承担方法顺序或分类标准则不改。",
            "medium",
            source_name,
            "mechanical_enumeration",
        )

    if transition and len(sentence) < 32 and _generic_tail(_marker_tail(sentence, TRANSITION)):
        return _make_item(
            candidate,
            "revise",
            "候选是短小的段落连接词，后接内容没有新增信息，和前句形成重复过渡",
            f"冗余过渡；位于“{section or '正文'}”，删除后段落逻辑仍由相邻句承担",
            "删除冗余连接词，保留前后句的论证关系；若连接词承担转折或因果逻辑则不改。",
            "medium",
            source_name,
            "redundant_transition",
        )

    if generic and not _generic_tail(_marker_tail(sentence, GENERIC_SIGNIFICANCE), limit=2) and not (has_number or is_citation):
        return _make_item(
            candidate,
            "keep",
            "候选是评价性表达，但同句给出了具体对象、用途或后果，不属于只有评价没有信息的空泛包装",
            f"有具体指向的评价；位于“{section or '讨论/结论'}”，评价后接可核对的对象或用途",
            "保留评价及其具体对象、用途或后果；不得只删评价词而留下悬空指代。",
            "medium",
            source_name,
            "supported_evaluation",
        )

    # Default: keep.  If a candidate looks stylistic but carries a real
    # qualifier, the protected branches above should already have caught it.
    function = "段落衔接或一般性陈述；未发现足以支持删除的空泛包装"
    return _make_item(
        candidate,
        "keep",
        "候选虽有形式触发，但在当前句中仍承担可识别的学术功能；不能仅凭词形判为应修改",
        f"{function}；位于“{section or '正文'}”，删除或弱化会改变原句的信息或语气",
        f"保留原句及其{function}；如确需润色，只调整不影响命题、方法顺序、证据边界和引用锚点的虚词。",
        "medium",
        source_name,
    )


def judge_candidate(packet: dict[str, Any], candidate: dict[str, Any], source: str = "") -> dict[str, Any]:
    """Apply the final revise gate to the rule-based verdict.

    A candidate may be marked "revise" only when deleting it loses nothing.
    If the candidate itself carries a definition, method order, evidence
    limitation, scope, negation, theoretical framework or conclusion boundary,
    the verdict is downgraded to "keep" and the function is anchored to the
    original sentence.
    """
    item = _decide(packet, candidate, source)
    sentence = str(candidate.get("sentence") or candidate.get("text") or "")
    protected = _protected_functions(candidate)
    if not protected:
        contextual = _context_function(candidate)
        if contextual:
            protected = [contextual]
    if item.get("decision") == "revise":
        if protected:
            name, quote = protected[0]
            item["decision"] = "keep"
            item["decision_zh"] = "应保留"
            item["context_function"] = (
                f"{name}；位于候选原句，删除或弱化会损失该功能"
            )
            item["basis"] = (
                f"{item.get('basis', '')}；功能锚点：“{quote}”"
            )
            item["action"] = (
                f"保留承担{name}的原句表述；如确需润色，只调整不影响该功能的虚词，"
                f"不得删除“{quote}”"
            )
            item["confidence"] = "high"
            item["protected_function"] = name
            item["function_anchor"] = quote
            item["loss_if_deleted"] = f"会损失{name}：“{quote}”"
            item["note"] = (str(item.get("note") or "") + "；revise_gate_protected").lstrip("；")
        else:
            item["protected_function"] = ""
            item["function_anchor"] = ""
            clinical = CLINICAL_CLAUSE.search(sentence)
            if "仅改主句" in str(item.get("action", "")) and clinical:
                item["loss_if_deleted"] = (
                    f"没有损失：只删主句强断言；但“{clinical.group(0)}”的适用范围子句必须保留，不能整句删除。"
                )
            else:
                item["loss_if_deleted"] = (
                    "没有损失：删除后命题方向、条件范围、数值、引用和方法顺序均不变"
                )
    else:
        if not protected:
            protected = [_label_keep(candidate, item)]
        name, quote = protected[0]
        item["protected_function"] = name
        item["function_anchor"] = quote
        item["loss_if_deleted"] = f"会损失{name}：“{quote}”"
    return item


def build_fill(packet: dict[str, Any], example: bool = False) -> dict[str, Any]:
    source = packet.get("source", {}).get("docx") or packet.get("source", {}).get("input") or ""
    decisions: list[dict[str, Any]] = []
    for candidate in packet.get("candidates", []):
        try:
            decisions.append(judge_candidate(packet, candidate, source))
        except Exception as exc:
            # One malformed candidate must never drop the whole case.  Emit a
            # conservative keep with the failure recorded, so every candidate
            # still reaches result.json.
            item = _make_item(
                candidate,
                "keep",
                f"候选判断过程异常（{type(exc).__name__}），按保守保留处理",
                "判断异常；无法核对编辑问题，保留原句",
                "保留原句；异常已写入 uncertainties，不因单条异常丢弃整份结果。",
                "low",
                source,
                "judge_exception",
            )
            item["protected_function"] = "一般陈述"
            item["function_anchor"] = ""
            item["loss_if_deleted"] = "保守保留：判断异常，未做删除"
            decisions.append(item)
    uncertain = []
    for item in decisions:
        if item.get("confidence") == "low":
            uncertain.append(f"{item['candidate_id']}：锚点或上下文不足，采用保守保留")
    counts: dict[str, int] = {"revise": 0, "keep": 0}
    for item in decisions:
        counts[item["decision"]] = counts.get(item["decision"], 0) + 1
    return {
        "schema_version": "1.0",
        "skill": "ai53-context-judge",
        "case_id": packet.get("case_id", ""),
        "mode": "agent-fill-draft",
        "generated_at": common.now_iso(),
        "candidate_count": len(decisions),
        "counts": counts,
        "decisions": decisions,
        "uncertainties": uncertain,
        "EXAMPLE": bool(example or packet.get("EXAMPLE")),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a conservative fill.json for every candidate.")
    parser.add_argument("--packet", required=True, help="packet.json produced by prepare.py")
    parser.add_argument("--out", required=True, help="fill.json path")
    parser.add_argument("--example", action="store_true")
    args = parser.parse_args(argv)
    packet = common.load_json(args.packet, default={})
    fill = build_fill(packet, example=args.example)
    common.write_json(args.out, fill)
    print(
        f"judge: case={fill['case_id']} candidates={fill['candidate_count']} "
        f"revise={fill['counts'].get('revise', 0)} keep={fill['counts'].get('keep', 0)} out={Path(args.out).name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

