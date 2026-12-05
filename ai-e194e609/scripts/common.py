# -*- coding: utf-8 -*-
"""Shared helpers for the ai-e194e609 fidelity rewrite skill.

The module is deliberately standard-library only.  It never reads a remote
resource and never writes absolute source paths into result.json.
"""
from __future__ import annotations

import base64
import difflib
import hashlib
import json
import os
import re
import tempfile
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

STATUS = {"success", "partial", "cannot_determine", "refused", "failed"}
FIDELITY_KEYS = ("facts", "conditions", "citations", "evidence", "claim_strength")
FIDELITY_OK = {"kept", "not_applicable", "na", "unchanged"}

# Numbers used for scientific claims.  Keep the token boundary ASCII so
# Chinese units next to a number still split correctly.
NUM_RE = re.compile(r"(?<![A-Za-z0-9_.])\d+(?:[.,]\d+)?(?![A-Za-z0-9_])")
CITATION_RE = re.compile(
    r"\[\s*\d+(?:\s*[-–,，]\s*\d+)*\s*\]"
    r"|\([A-Z][A-Za-z'’\-]+(?:\s+et\s+al\.)?,\s*\d{4}[a-z]?\)"
    r"|[A-Z][A-Za-z'’\-]+(?:\s+et\s+al\.)?\s*\(\d{4}[a-z]?\)"
)
NEG_RE = re.compile(
    r"不能|无法|没有|并非|不(?!同|断|仅|论|少|久|管|过|得|妨)|未(?!来)|无(?!论|数|需|须|疑)"
    r"|\b(?:not|no|none|without|cannot|unable)\b",
    re.I,
)

# Scientific units that must stay attached to their number.  Longest first so
# "mg/mL" is not read as "mg" plus stray text.
_UNIT_ALTS = [
    "mg/mL", "mg/g", "pg/mL", "ng/mL", "μg/mL", "ug/mL", "mm/s", "m/s", "km/h",
    "μmol/L", "umol/L", "mmol/L", "mol/L", "kPa", "MPa", "Hz", "kHz",
    "℃", "°C", "%", "‰", "mg", "kg", "μg", "ug", "ng", "pg", "km", "cm", "mm",
    "μm", "um", "nm", "min", "wk", "h", "d", "s", "g", "m", "r", "p", "n", "CI",
    "OR", "HR", "RR", "L", "mL",
    "小时", "分钟", "公里", "厘米", "毫米", "千克", "毫克", "毫升",
    "平方米", "立方米", "平方厘米", "立方厘米",
    "例", "名", "人", "位", "个", "次", "周", "天", "月", "年", "日", "岁",
    "篇", "项", "段", "处", "组", "所", "间", "份", "套", "台", "辆", "只",
    "头", "株", "孔", "管", "块", "张", "页", "章", "节", "门", "种", "类",
    "级", "分", "倍", "成", "米", "克", "升",
]
UNIT_RE = re.compile(
    r"(?P<num>(?<![A-Za-z0-9_.])\d+(?:[.,]\d+)?)\s*(?P<unit>"
    + "|".join(re.escape(x) for x in sorted(_UNIT_ALTS, key=len, reverse=True))
    + r")(?![A-Za-z0-9])"
)

PLAN_RE = re.compile(
    r"计划(?:于|在)?"
    r"|安排(?:于|在)"
    # ``拟`` is a productive plan marker ("拟联合使用", "拟采用").  Exclude
    # the lexicalised non-plan words 模拟/虚拟/拟人/拟态.
    r"|(?<![模虚])拟(?![人态])(?=\s*[\u4e00-\u9fa5])"
    r"|将(?=\s*(?:在|于|会|进一步|开展|进行|采用|使用|对|把|以|验证|测试|评估|分析|比较|构建|建立|纳入|招募|收集|检测|测量|随机|分配|实施|完成|提交|发表|申请))"
    r"|待(?:补充|验证|冻结|开展|确认|定|测|分析|研究|发表|提交|完成|进一步|处理|评估|比较|纳入|招募|收集|检测)"
    r"|尚未|未开展|未开始|未验证|进行中|预注册|投稿中|待定|尚需|仍需|还需"
    r"|\b(?:plan(?:ned)?|propose[sd]?|will|pending|not\s+yet|ongoing|pre-?regist(?:er|ered))\b",
    re.I,
)
DONE_RE = re.compile(
    r"已完成|已开展|已验证|已证实|已证明|已通过|结果显示|结果表明|本研究表明|研究发现"
    r"|\b(?:completed|validated|confirmed|demonstrated|we\s+found|results\s+show(?:ed)?|"
    r"showed\s+that)\b",
    re.I,
)

DIRECTION_POS = {
    "提高", "提升", "升高", "增高", "增加", "增大", "增长", "上升", "增强", "加强", "促进", "改善", "正相关", "正向", "上调",
    "increase", "increases", "increased", "higher", "raise", "raises", "raised",
    "enhance", "enhances", "enhanced", "boost", "boosts", "boosted",
    "improve", "improves", "improved", "elevate", "elevated",
    "positive", "positively", "promote", "promoted", "promotion", "upregulate", "upregulated",
}
DIRECTION_NEG = {
    "降低", "压低", "下降", "减少", "缩小", "减弱", "减缓", "抑制", "负相关", "负向", "下调",
    "decrease", "decreases", "decreased", "lower", "lowered", "reduce", "reduces", "reduced",
    "decline", "declines", "declined", "diminish", "diminished", "weaken", "weakened",
    "suppress", "suppressed", "negative", "negatively", "inhibit", "inhibited", "inhibition",
    "downregulate", "downregulated",
}
DIRECTION_RE = re.compile(
    "|".join(re.escape(x) for x in sorted(DIRECTION_POS | DIRECTION_NEG, key=len, reverse=True)),
    re.I,
)
CAUSAL_RE = re.compile(
    r"导致|引起|造成|致使|使得|因为|由于|归因于|驱动|影响"
    r"|\b(?:cause[sd]?|lead(?:s|ing)?\s+to|result(?:s|ed)?\s+in|due\s+to|because\s+of|driv(?:e|en|ing)|affect(?:s|ed|ing)?)\b",
    re.I,
)
GENERAL_RE = re.compile(
    r"普遍|所有|全部|始终|必然|总是|在任何|无条件"
    r"|\b(?:all|always|universal(?:ly)?|invariably|necessarily|in\s+all)\b",
    re.I,
)
EMPTY_PHRASE_RE = re.compile(
    r"值得注意的是|需要指出的是|具有重要意义|提供了新思路|效果明显|综上所述|综上"
    r"|不容忽视|至关重要|it is worth noting|it is important to note"
    r"|plays? an important role|provides? new insights?",
    re.I,
)

GENERIC_NOTE = {
    "已核对", "核对无误", "已保留", "保留", "保留原意", "保持原意", "未改动", "无改动",
    "已优化", "已经优化", "已改写", "已修改", "已润色", "仅作微调", "仅作调整",
    "无", "none", "ok", "kept", "同上",
    "保留原段的对象、状态、数字和比较基准", "保留原段条件/阶段/适用范围",
    "保留原有引文标记与归属", "没有新增或删除证据，只重排句间关系",
    "保留原有限定，不扩大结论",
}
SHALLOW_SIMILARITY = 0.92


def is_generic_text(value: Any) -> bool:
    s = text(value).strip().strip("。．.；;，, ")
    return s.lower() in GENERIC_NOTE

_CONNECTIVES = (
    "此外", "同时", "然而", "因此", "首先", "其次", "最后", "总之", "综上",
    "值得注意的是", "需要指出的是", "换言之", "也就是说",
    "however", "moreover", "furthermore", "therefore", "in addition",
)

# Function words/punctuation that may change in a legitimate cleanup without
# counting as a synonym swap of scientific content (e.g. 采用 -> 用).
_FUNCTION_WORDS = {
    "采用", "使用", "利用", "进行", "开展", "作为", "对于", "关于", "通过",
    "并且", "同时", "仍然", "可以", "能够", "以及", "然后", "首先", "其次",
    "最后", "此外", "因此", "所以", "但是", "不过", "然而", "而且", "并且",
    "用", "并", "且", "与", "和", "及", "或", "而", "则", "仍", "尚",
    "其", "该", "本", "此", "这", "那", "之", "的", "了", "着", "过",
    "是", "为", "在", "对", "将", "把", "由", "从", "以", "等", "所",
    "被", "让", "使", "中", "上", "下", "内", "外", "前", "后", "时",
}
_FUNCTION_CHARS = set(
    "，。；：、,.!?;: \t\r\n"
    "并和与及或而则因此所以但是不过然而仍尚可可能够其该本此这那之的了着过"
    "是为在对将把由从以及等所被让使中上下内外前后时"
)


def _functional_edit(original: Any, replacement: Any) -> bool:
    a, b = canon(original), canon(replacement)
    sm = difflib.SequenceMatcher(None, a, b)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        for seq, start, end in ((a, i1, i2), (b, j1, j2)):
            block = seq[start:end]
            if not block:
                continue
            if block in _FUNCTION_WORDS:
                continue
            if all(ch in _FUNCTION_CHARS for ch in block):
                continue
            # A one-character fragment of a longer function phrase can appear
            # when the rest of the phrase matches the other side (采|用).
            if len(block) == 1:
                context = seq[max(0, start - 1):min(len(seq), end + 1)]
                if any(word in context for word in _FUNCTION_WORDS if len(word) > 1):
                    continue
            return False
    return True


def read_json(path: str, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def write_json(path: str, payload: Any) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def write_text(path: str, text: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(text(x) for x in value if x is not None)
    return str(value)


def canon(value: Any) -> str:
    """Whitespace-insensitive comparison form, not a content rewrite."""
    s = text(value).replace("\u00ad", "").replace("\u200b", "")
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"-\s*\n\s*", "", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def compact(value: Any) -> str:
    return re.sub(r"\s+", "", text(value))


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 128), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(value: Any) -> str:
    return hashlib.sha256(text(value).encode("utf-8")).hexdigest()


def _canon_number(raw: str) -> str:
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw):
        return raw.replace(",", "")
    return raw.replace(",", ".")


def numbers(value: Any) -> List[str]:
    return [_canon_number(raw) for raw in NUM_RE.findall(text(value))]


def measures(value: Any) -> List[str]:
    """Return number+unit tokens, e.g. ``0.82|m/s`` (units are case sensitive)."""
    out = []
    for m in UNIT_RE.finditer(text(value)):
        num = _canon_number(m.group("num"))
        unit = m.group("unit").replace("°C", "℃").replace("ug/", "μg/").replace("umol/", "μmol/")
        out.append("%s|%s" % (num, unit))
    return out


def plan_markers(value: Any) -> List[str]:
    return sorted({x.lower() for x in PLAN_RE.findall(text(value))})


def done_markers(value: Any) -> List[str]:
    return sorted({x.lower() for x in DONE_RE.findall(text(value))})


def direction_markers(value: Any) -> Dict[str, List[str]]:
    pos = {x.lower() for x in DIRECTION_POS}
    neg = {x.lower() for x in DIRECTION_NEG}
    out = {"+": [], "-": []}
    for raw in DIRECTION_RE.findall(text(value)):
        low = raw.lower()
        if low in pos:
            out["+"].append(low)
        elif low in neg:
            out["-"].append(low)
    return {k: sorted(set(v)) for k, v in out.items()}


def causal_markers(value: Any) -> List[str]:
    return sorted({x.lower() for x in CAUSAL_RE.findall(text(value))})


def generalization_markers(value: Any) -> List[str]:
    return sorted({x.lower() for x in GENERAL_RE.findall(text(value))})


# ---------------------------------------------------------------------------
# Semantic boundary guards.
#
# These are deliberately small, high-risk vocabularies rather than a general
# semantic parser.  Each guard only answers one question: did a design limit,
# a stage sequence, an evidence owner, or a protected term change?  When the
# answer is yes the row is marked for review; it is never silently accepted.
# ---------------------------------------------------------------------------

_DESIGN_GROUPS = (
    ("single_center", "单中心/单点", (
        r"单中心", r"单一中心", r"单个中心", r"一家中心",
        r"单一(?:风场|站点|中心)", r"单个(?:风场|站点|中心)",
        r"单点(?:观测)?", r"single[- ](?:cent(?:er|re)|site)",
    )),
    ("multi_center", "多中心", (
        r"多中心", r"多家中心", r"multiple[- ](?:cent(?:er|re)|site)s?",
    )),
    ("non_random", "非随机", (
        r"非随机(?:化)?", r"不是随机(?:化)?", r"未随机(?:化)?",
        r"non[- ]?random(?:i[sz]ed)?",
    )),
    ("random", "随机", (
        r"(?<!非)随机(?:化)?",
        r"(?<!non-)\brandom(?:i[sz]ed)?\b",
    )),
    ("single_arm", "单臂", (r"单臂", r"single[- ]arm")),
    ("retrospective", "回顾性", (r"回顾性", r"retrospective")),
    ("prospective", "前瞻性", (r"前瞻性", r"prospective")),
    ("cross_sectional", "横断面", (r"横断面", r"cross[- ]sectional")),
    ("in_vitro", "体外", (r"体外(?:实验|研究)?", r"in[- ]vitro")),
    ("animal", "动物实验", (r"动物实验", r"动物模型", r"animal (?:study|model|experiment)")),
    ("small_sample", "小样本", (r"小样本", r"small[- ]sample")),
    ("convenience", "便利样本", (r"便利样本", r"方便样本", r"convenience sample")),
    ("open_label", "开放标签", (r"开放标签", r"open[- ]label")),
    ("blinded", "盲法", (r"盲法", r"双盲", r"单盲", r"blinded", r"double[- ]blind")),
    ("cohort", "队列", (r"队列研究", r"队列", r"cohort")),
    ("case_control", "病例对照", (r"病例对照", r"case[- ]control")),
)

_STAGE_GROUPS = (
    ("concept", "概念验证", (
        r"概念验证", r"概念性验证", r"概念阶段",
        r"proof[- ]of[- ]concept", r"concept(?:ual)? validation",
    )),
    ("pilot", "中试", (r"中试(?:规模)?", r"pilot(?:[- ]scale| plant)?")),
    ("field", "现场验证", (
        r"现场验证", r"现场试验", r"现场测试", r"现场",
        r"field(?: validation| test| trial)?",
    )),
    ("lab", "实验室", (r"实验室", r"laboratory", r"\blab\b")),
    ("scale", "规模化", (r"规模化", r"scale[- ]up")),
)

_EVIDENCE_GROUPS = (
    ("prior", "他人/既有证据", (
        r"已有研究", r"既有研究", r"已有报道", r"据报道", r"文献\s*\[\s*\d+",
        r"文献(?:显示|报道|报告|指出)", r"前人研究", r"先前研究", r"此前研究",
        r"相关研究", r"已有证据",
        r"previous (?:work|studies|research)", r"prior (?:work|studies|research)",
        r"reported previously", r"earlier (?:work|studies)",
        r"it (?:has been|was) reported", r"reference\s*\[\s*\d+\]",
    )),
    ("current", "本研究", (
        r"本报告", r"本项研究", r"本试验", r"本实验", r"课题组",
        r"我们(?:的)?(?:研究|结果|发现|报告)?",
        r"our (?:study|research|work|results?|findings?)",
        r"we (?:found|report|show|observed|conducted|plan|will|aim|intend)",
        r"this study", r"the present study",
    )),
)

_TERM_GROUPS = (
    ("null_model", "零模型", (r"零模型", r"null[- ]model"), {"control_quadrat"}),
    ("control_quadrat", "对照样方", (r"对照样方", r"对照小区", r"control (?:quadrat|plot)"), {"null_model"}),
    ("seed_mass", "种子质量", (r"种子质量", r"seed mass"), {"seed_size"}),
    ("seed_size", "种子大小", (r"种子大小", r"seed size"), {"seed_mass"}),
    ("richness", "物种丰富度", (r"物种丰富度", r"species richness"), {"abundance"}),
    ("abundance", "多度", (r"多度", r"abundance"), {"richness"}),
    ("survival_rate", "存活率", (r"存活率", r"survival rate"), {"survival"}),
    ("survival", "存活", (r"存活(?!率)", r"survival(?! rate)"), {"survival_rate"}),
    ("detection_limit", "检测限", (r"检测限", r"detection limit"), {"acceptance_value"}),
    ("acceptance_value", "验收值", (r"验收值", r"acceptance value"), {"detection_limit"}),
)


def _group_hits(value: Any, groups) -> Dict[str, Tuple[str, int]]:
    s = text(value)
    hits: Dict[str, Tuple[str, int]] = {}
    for key, label, patterns in groups:
        positions = [m.start() for pat in patterns for m in re.finditer(pat, s, re.I)]
        if positions:
            hits[key] = (label, min(positions))
    return hits


def design_terms_lost(original: Any, replacement: Any) -> List[str]:
    """Design qualifiers present in the source but absent from the rewrite."""
    before = _group_hits(original, _DESIGN_GROUPS)
    after = _group_hits(replacement, _DESIGN_GROUPS)
    return [label for key, (label, _pos) in before.items() if key not in after]


def _stage_hits(value: Any) -> List[Tuple[int, str, str]]:
    s = text(value)
    out: List[Tuple[int, str, str]] = []
    for key, label, patterns in _STAGE_GROUPS:
        combined = re.compile("|".join(sorted(patterns, key=len, reverse=True)), re.I)
        out.extend((m.start(), key, label) for m in combined.finditer(s))
    return sorted(out)


def stage_checks(original: Any, replacement: Any) -> Dict[str, Any]:
    """Compare an explicit stage sequence (concept -> pilot -> field)."""
    before = _stage_hits(original)
    after = _stage_hits(replacement)
    before_keys = [key for _pos, key, _label in before]
    after_keys = [key for _pos, key, _label in after]
    # Only run this guard when the source actually spells out a staged plan.
    if len(set(before_keys)) < 2:
        return {}
    cue = re.search(r"先|首先|再|然后|最后|后|阶段|按|依次|推进|当前", text(original))
    if not cue:
        return {}
    labels = {key: label for _pos, key, label in before + after}
    out: Dict[str, Any] = {}
    lost = sorted({k for k in before_keys} - {k for k in after_keys})
    added = sorted({k for k in after_keys} - {k for k in before_keys})
    if lost:
        out["stage_terms_lost"] = [labels.get(k, k) for k in lost]
    if added:
        out["stage_terms_added"] = [labels.get(k, k) for k in added]
    if before_keys != after_keys:
        out["stage_sequence_changed"] = {
            "original": [labels.get(k, k) for k in before_keys],
            "replacement": [labels.get(k, k) for k in after_keys],
        }
    return out


def evidence_identity_issues(original: Any, replacement: Any) -> List[str]:
    """Detect moving a claim from prior work to this study (or the reverse)."""
    before = set(_group_hits(original, _EVIDENCE_GROUPS))
    after = set(_group_hits(replacement, _EVIDENCE_GROUPS))
    out: List[str] = []
    if "prior" in before and "prior" not in after:
        out.append("prior_evidence_lost")
    if "prior" not in before and "prior" in after:
        out.append("prior_evidence_added")
    if "current" in before and "current" not in after:
        out.append("current_study_lost")
    if "current" not in before and "current" in after:
        out.append("current_study_added")
    if "prior" in before and "current" in after and "prior" not in after:
        out.append("prior_to_current_shift")
    if "current" in before and "prior" in after and "current" not in after:
        out.append("current_to_prior_shift")
    return sorted(set(out))


def _term_hits(value: Any) -> Dict[str, Tuple[str, Set[str]]]:
    s = text(value)
    out: Dict[str, Tuple[str, Set[str]]] = {}
    for key, label, patterns, conflicts in _TERM_GROUPS:
        if any(re.search(pat, s, re.I) for pat in patterns):
            out[key] = (label, conflicts)
    return out


def terminology_issues(original: Any, replacement: Any) -> Dict[str, List[str]]:
    """Catch a protected term replaced by a conflicting comparison term.

    The built-in table covers the high-risk terms used by the fixed cases and
    the adversarial controls.  Case-specific terms still belong in
    ``references/terminology.md`` and the fidelity note.
    """
    before = _term_hits(original)
    after = _term_hits(replacement)
    out: Dict[str, List[str]] = {}
    for key, (label, conflicts) in before.items():
        if key in after:
            continue
        crossed = [after[c][0] for c in conflicts if c in after]
        if crossed:
            out.setdefault("terminology_shift", []).append("%s→%s" % (label, crossed[0]))
        else:
            out.setdefault("terminology_lost", []).append(label)
    for key, (label, conflicts) in after.items():
        if key in before:
            continue
        if any(c in before for c in conflicts):
            out.setdefault("terminology_added", []).append(label)
    return {k: sorted(set(v)) for k, v in out.items()}


def citations(value: Any) -> List[str]:
    return [re.sub(r"\s+", "", x) for x in CITATION_RE.findall(text(value))]


def negations(value: Any) -> List[str]:
    """Negative/limiting markers, excluding ``之前不进入`` plan wording.

    ``验收值冻结之前，不进入现场验证`` is the same plan condition as
    ``待验收值冻结后，再进入现场验证``.  Counting the ``不`` as a brand-new
    negation would make a faithful paraphrase look like a truth change.  The
    filter is deliberately local: only ``不 + action verb`` preceded by
    ``之前/前`` is skipped.
    """
    s = text(value)
    out: List[str] = []
    for m in NEG_RE.finditer(s):
        token = m.group(0).lower()
        if token == "不":
            tail = s[m.end():m.end() + 4]
            head = s[max(0, m.start() - 12):m.start()]
            if (re.match(r"(?:进入|开展|进行|实施|启动|提交|发表|申请)", tail)
                    and ("之前" in head or head.rstrip().endswith("前"))):
                continue
        out.append(token)
    return out


def missing_multiset(original: Iterable[str], revised: Iterable[str]) -> List[str]:
    """Items present in original but fewer in revised."""
    a, b = list(original), list(revised)
    out = []
    for item in a:
        if b.count(item) < a.count(item):
            out.append(item)
    return sorted(set(out))


def added_multiset(original: Iterable[str], revised: Iterable[str]) -> List[str]:
    a, b = list(original), list(revised)
    out = []
    for item in b:
        if a.count(item) < b.count(item):
            out.append(item)
    return sorted(set(out))


def _content_terms(value: Any) -> Set[str]:
    s = text(value)
    terms: Set[str] = set()
    for chunk in re.findall(r"[\u4e00-\u9fff]{2,}", s):
        for i in range(len(chunk) - 1):
            terms.add(chunk[i:i + 2])
    for word in re.findall(r"[A-Za-z]{3,}", s):
        low = word.lower()
        if low not in {"the", "and", "for", "with", "that", "this", "from", "were", "was", "are"}:
            terms.add(low)
    return terms


def citation_contexts(value: Any) -> List[Dict[str, Any]]:
    """Record the punctuation-delimited clause around each citation marker."""
    s = text(value)
    out = []
    for m in CITATION_RE.finditer(s):
        cit = re.sub(r"\s+", "", m.group(0))
        left_bound = max([s.rfind(ch, 0, m.start()) for ch in "，,；;。.!?"] + [-1])
        rights = [s.find(ch, m.end()) for ch in "，,；;。.!?"]
        rights = [x for x in rights if x != -1]
        right_bound = min(rights) if rights else len(s)
        clause = s[left_bound + 1:right_bound].strip()
        out.append({"citation": cit, "terms": _content_terms(clause), "clause": clause})
    return out


def citation_context_issues(original: Any, replacement: Any) -> List[str]:
    """Detect a citation moved to a different local claim after rewriting."""
    issues = []
    repl = citation_contexts(replacement)
    for ctx in citation_contexts(original):
        cit = ctx["citation"]
        matches = [c for c in repl if c["citation"] == cit]
        if not matches:
            issues.append("citation_lost:%s" % cit)
            continue
        best = max(len(ctx["terms"] & m["terms"]) for m in matches)
        need = 2 if len(ctx["terms"]) >= 4 else 1
        if best < need:
            issues.append("citation_context_moved:%s" % cit)
    return sorted(set(issues))


def similarity(original: Any, replacement: Any) -> float:
    a, b = canon(original), canon(replacement)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def sentence_count(value: Any) -> int:
    return len([x for x in re.split(r"[。；;.!?]+", text(value)) if x.strip()])


def connectives(value: Any) -> List[str]:
    s = text(value).lower()
    return sorted({x for x in _CONNECTIVES if x in s})


def _has_empty_phrase(value: Any) -> bool:
    return bool(EMPTY_PHRASE_RE.search(text(value)))


def shallow_edit(original: Any, replacement: Any) -> bool:
    """Heuristic: punctuation/synonym-level change without information regrouping.

    A 0.97+ replacement is shallow only when its content terms also changed
    (a pure punctuation split is not a content rewrite).  In the 0.92--0.97
    band, flag only when the sentence count and connectives are unchanged, the
    edit is not a function-word cleanup, and an empty evaluative phrase such as
    ``具有重要意义`` survives on both sides.  This keeps faithful light edits
    from being punished while still catching the "synonym-only" adversarial
    case.
    """
    if canon(original) == canon(replacement):
        return False
    sim = similarity(original, replacement)
    if sim >= 0.97:
        return (_content_terms(original) != _content_terms(replacement)
                and not _functional_edit(original, replacement))
    if sim < SHALLOW_SIMILARITY:
        return False
    if sentence_count(original) != sentence_count(replacement):
        return False
    if connectives(original) != connectives(replacement):
        return False
    if _functional_edit(original, replacement):
        return False
    return _has_empty_phrase(original) and _has_empty_phrase(replacement)


def normalize_case_id(value: Any) -> str:
    s = text(value).strip()
    m = re.search(r"(?<![A-Za-z0-9])([CP]0\d)(?![0-9])", s, re.I)
    if m:
        return m.group(1).upper()
    s = re.sub(r"\.(docx?|json|md)$", "", s, flags=re.I)
    s = re.sub(r"[_\- ]*(固定案例|公开开发案例|案例|fixture|case)$", "", s, flags=re.I)
    return s.strip() or "unknown"


BLOCKING_CODES = {
    "target_count_short", "highlight_missing", "multi_target", "extract_error",
    "table_target_ignored", "targets_short",
}


def uncertainty_level(item: Any) -> str:
    if isinstance(item, dict):
        if item.get("blocking") is True:
            return "blocking"
        if item.get("blocking") is False:
            return "info"
        code = text(item.get("code") or item.get("item"))
        if code in BLOCKING_CODES:
            return "blocking"
    return "info"


def as_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def find_case_file(input_dir: str) -> Optional[str]:
    for name in ("case.json", "input.json", "task.json"):
        path = os.path.join(input_dir, name)
        if os.path.isfile(path):
            return path
    return None


def _decode_docx_b64(raw: str) -> Optional[str]:
    """Decode a base64/data-URI docx into a temp file; reject non-zip strings."""
    text = "".join(raw.split())
    if text.startswith("data:") and "," in text:
        text = text.split(",", 1)[1]
    if not text.startswith("UEsDB"):
        return None
    try:
        data = base64.b64decode(text, validate=True)
    except Exception:
        return None
    if not data.startswith(b"PK"):
        return None
    fd, path = tempfile.mkstemp(prefix="fidelity-", suffix=".docx")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    return path


def find_docx(input_dir: str, case: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Find the manuscript docx without assuming a fixed filename."""
    candidates: List[str] = []
    case = as_dict(case)
    for key in ("docx_base64", "docx_b64", "word_base64", "document_base64"):
        raw = case.get(key)
        if isinstance(raw, str) and raw:
            path = _decode_docx_b64(raw)
            if path:
                return path
    for key in ("docx", "docx_path", "file", "manuscript", "input_docx"):
        raw = case.get(key)
        if isinstance(raw, str) and raw:
            path = _decode_docx_b64(raw)
            if path:
                return path
            candidates.append(raw)
    for raw in candidates:
        path = raw if os.path.isabs(raw) else os.path.join(input_dir, raw)
        if os.path.isfile(path) and path.lower().endswith(".docx"):
            return path
    found = []
    for root, dirs, files in os.walk(input_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if name.lower().endswith(".docx") and not name.startswith("~$"):
                found.append(os.path.join(root, name))
    found.sort()
    return found[0] if found else None


def rel_source(path: str, input_dir: str) -> str:
    """A basename-only source label; never leak an absolute path."""
    try:
        rel = os.path.relpath(path, input_dir)
        if not rel.startswith(".."):
            return rel.replace("\\", "/")
    except Exception:
        pass
    return os.path.basename(path)


def truncate(value: Any, n: int = 280) -> str:
    s = text(value)
    return s if len(s) <= n else s[:n] + "…"


def load_config(skill_dir: Optional[str] = None) -> Dict[str, Any]:
    root = skill_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = as_dict(read_json(os.path.join(root, "config.json"), {}))
    defaults = {
        "language": "auto",
        "genre": "academic",
        "target_pattern": r"(?m)^\s*([Ee]\d{1,2})(?=\s|[:：、.．]|$)",
        "locked_scope": "unnumbered_paragraphs",
        "tone_requirements": "academic, concise, no hype",
        "max_targets": 9,
        "allow_unchanged_max": 1,
        "strict_units": True,
        "require_citation_anchor": True,
    }
    defaults.update(cfg)
    return defaults
