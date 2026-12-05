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
    r"不可否认|毋庸置疑|众所周知|显而易见|不言而喻|可以说)"
)
GENERIC_SIGNIFICANCE = re.compile(
    r"(具有重要意义|具有重要价值|具有[^。！？]{0,14}(?:意义|价值)|意义重大|影响深远|具有深远影响|"
    r"提供(?:了)?(?:重要)?(?:参考|借鉴|启示)|填补(?:了)?[^。！？]{0,12}空白|"
    r"开辟(?:了)?(?:新的)?(?:前景|视野)|具有广阔(?:的)?(?:应用)?前景)"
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
INTENSIFIER = re.compile(r"(显著地|极大地|大幅度|深刻地|全面地|系统地|深入地|有效地|至关重要|不可或缺)")
ENUM = re.compile(r"^(首先|其次|再次|最后|第一|第二|第三|其一|其二|一方面|另一方面)[，,、：:\s]")
TRANSITION = re.compile(r"^(此外|同时|另外|综上所述|总而言之|由此可见|总的来说|换言之|也就是说)[，,、：:\s]")
CAUSAL = re.compile(r"(导致|决定了|证明了|必然|完全|根本|唯一|充分说明|毫无疑问)")
PRESCRIPTION = re.compile(r"(必须|应该|应当|需要|务必|(?<![相响适对])应)[^。！？!?]{0,30}(管理|保护|恢复|干预|推荐|治理|筛查|用药|治疗|防控)")
ABSOLUTE_PRESCRIPTION = re.compile(
    r"(必须|应该|应当|需要|务必)[^。！？!?]{0,24}"
    r"(所有|全部|一律|常规|每位|每个)[^。！？!?]{0,12}(患者|人群|病例|受试者|儿童|成人)"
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
    return {
        "source": source,
        "paragraph_id": candidate.get("paragraph_id", ""),
        "char_start": candidate.get("char_start", 0),
        "char_end": candidate.get("char_end", 0),
        "locator": f"{candidate.get('paragraph_id', 'P000')} 字符 {candidate.get('char_start', 0)}-{candidate.get('char_end', 0)}",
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
    substantive = len(residue) >= 16 or (len(re.findall(r"[；;]", paragraph)) >= 3 and len(residue) >= 6)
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


def judge_candidate(packet: dict[str, Any], candidate: dict[str, Any], source: str = "") -> dict[str, Any]:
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
    is_scope = _has(SCOPE, sentence)
    is_theory = _has(THEORY, sentence)
    is_negation = _has(NEGATION, sentence)
    is_heading = bool(HEADING.match(text)) or bool(candidate.get("section") and text == section)
    has_number = bool(re.search(r"\d", sentence))
    observational = _observational(packet, context_all)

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
    if is_scope:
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
        and not (has_number or is_citation or is_scope or is_method or is_stat)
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

    if generic and _generic_tail(_marker_tail(sentence, GENERIC_SIGNIFICANCE), limit=2) and not _has(TECH_SIGNIFICANCE, sentence) and not (is_citation or has_number or is_scope or is_boundary):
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

    if emphasis and (_generic_tail(emphasis) or generic) and not (is_scope or is_boundary or is_stat or is_citation):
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


def build_fill(packet: dict[str, Any], example: bool = False) -> dict[str, Any]:
    source = packet.get("source", {}).get("docx") or packet.get("source", {}).get("input") or ""
    decisions = [judge_candidate(packet, candidate, source) for candidate in packet.get("candidates", [])]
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
        "mode": "heuristic",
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
