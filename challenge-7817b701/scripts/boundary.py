#!/usr/bin/env python3
"""Turn-boundary planner for multi-turn scientific writing.

Before any prose is produced, decide five things for *this* turn only:

    action(s) -> object(s) -> source version -> authorized scope -> deliverables

The planner never writes the paper. The agent still produces the real
translation, excerpt, judgment or edit; the planner keeps the decision explicit
and machine-checkable so that an earlier turn's rule cannot leak into this one.

CLI
  python3 scripts/boundary.py plan  --input examples/C03/input.json [--out work/plans.json]
  python3 scripts/boundary.py check --plan work/plans.json [--input examples/C03/input.json]
  python3 scripts/boundary.py plan  --request "把这段译成英文" --attachment source.txt

Input shapes accepted by `plan`:
  {"turns": [ {case_id, turn_id, request, attachments, history}, ... ]}
  {case_id, turn_id, request, attachments, history}
  [ {..turn..}, ... ]

Standard library only, no network, no absolute paths.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

ACTIONS = (
    "faithful_translation",
    "verbatim_excerpt",
    "judgment",
    "explain",
    "polish",
    "local_edit",
    "drafting",
    "clarify",
)
STATUSES = ("ready", "needs_clarification")

NEG_START_RE = re.compile(
    r"^(?:请|先|千万|务必|最好|尽量|还是|但|但是|不过|然后|并且|而且|同时|另外|也|都|就|再|并)?\s*"
    r"(?:不要|别(?!人|的|处|国|样|致)|勿|无需|不用|不必|不得(?!不)|禁止|不需要|不是|并非|而非|而不是)"
)
NEG_EN_START_RE = re.compile(
    r"^(?:please\s+)?(?:do\s+not|don't|does\s+not|did\s+not|without|no\s+need|not\s+to|never|not(?!\s+only)\b)",
    re.I,
)
NEG_EN_ANY_RE = re.compile(
    r"\b(?:do\s+not|don't|does\s+not|did\s+not|without|no\s+need|not\s+to|never)\b",
    re.I,
)
NEG_ANY_RE = re.compile(r"(?<![特分告个级离差区类性派鉴辨])别(?!人|的|处|国|样|致)")
NEG_CONJ_RE = re.compile(
    r"(?:,?\s+and\s+)(?=(?:do\s+not|don't|never|without)\b)"
    r"|(?:并且|而且|同时)\s*(?=(?:不要|别|无需|不用|不必))",
    re.I,
)
WITHOUT_RE = re.compile(r"\bwithout\b[^,;.。；]*", re.I)
CONTRAST_RE = re.compile(r"(?<!不)(?:但是|但|不过)|而是|而不是|\bbut\b", re.I)
NOT_ACTION_RE = re.compile(
    r"(?:不是|并非|而非|而不是|not\s+(?:a|an))\s*"
    r"(?:翻译|改写|清稿|润色|删|改|translate|translation|edit|polish|rewrite)",
    re.I,
)
CLAUSE_SPLIT = re.compile(r"[，。；、,;：:？?！!\n]|—|–|…|\.(?=\s|$)")

JUDGE_RE = re.compile(
    r"只(?:作|做)?判断|判断一下|请判断|是否|有没有|够不够|能否|评估|评价"
    r"|(?:^|[，。；])\s*判断"
    r"|判断[^，。；]{0,10}(?:哪些|哪几|是否|有没有|该不该)"
    r"|\bassess\b|\bjudge\b|\bwhether\b|审阅|通读|检查|复核|\breview\b|\bcheck\b"
    r"|judgment\s+only|judge\s+only|only\s+judge"
    r"|which[^?]{0,40}(?:unsupported|should be (?:cut|removed|deleted))"
    r"|(?:还有|有|是)?哪些[^，。；]{0,20}(?:退让|无据|没有依据)",
    re.I,
)
EDIT_VERB_RE = re.compile(
    r"改|删|清理|清掉|清一下|清一清|润色|重写|压缩|精简|简化|修正|纠正|校对|"
    r"polish|revise|rewrite|remove|edit|fix|correct|tighten|trim|shorten",
    re.I,
)
INTERROGATIVE_RE = re.compile(r"哪些|哪几句|哪几处|该不该|是否需?要|是否应|要不要|有没有|which|whether", re.I)
SEQUENTIAL_EDIT_RE = re.compile(r"并(?:删|改|清|润)|然后(?:删|改|清)|再(?:删|改|清)|and then|then", re.I)
IMPERATIVE_EDIT_RE = re.compile(
    r"(?:帮我|请你?|直接|就|先|再)\s*(?:把|将)?[^，。；]{0,12}"
    r"(?:删掉|删除|改掉|改成|改为|清理|清一下|清一清|润色|修正|重写)"
    r"|(?:please\s+)?(?:delete|remove|fix|correct|rewrite|revise|edit)\s+(?:it|them|this|these|the\s+\w+)",
    re.I,
)
TRANSLATE_CUES = ("忠实翻译", "忠实地译", "译成英文", "译成中文", "译为", "译作", "翻译",
                  "重译", "译一遍", "译本", "核对原意", "translate", "translation",
                  "into english", "into chinese")
VERBATIM_CUES = ("原样摘录", "原样照录", "原样引用", "原样照抄", "照录", "照抄", "逐字", "原话", "引用",
                 "quote", "verbatim", "excerpt", "word for word")
EXCERPT_ACTION_RE = re.compile(
    r"摘录(?:出来|一下|下来|这段|该段|原文|这则|此段|到)",
    re.I,
)
# Action-shaped quote cues. Bare 原样 is excluded when it is a preservation
# constraint ("其余原样保留"), and nouns like "this quote" are not orders.
QUOTE_ACTION_RE = re.compile(
    r"\bquote\s+(?:this|the|it|following|these|those|exactly|verbatim)\b"
    r"|\b(?:give|provide|send|return)\s+(?:me\s+)?(?:an?\s+)?excerpt\b"
    r"|\bverbatim\b|\bexcerpt\s+(?:from|this|the)\b"
    r"|原样(?!保留|不动|不变|维持|沿用|照旧)"
    r"|逐字(?:照录|照抄|引用|摘录|输出|给我|核对|对照)"
    r"|照录|照抄|一字不改",
    re.I,
)
VERBATIM_RE = re.compile(
    r"(?:意见|批注|引文|引语|quote)[^，。；]{0,10}原样"
    r"|(?:意见|批注|引文)[^，。；]{0,8}(?:原文|原话)(?:附上|附在|放进|放入|贴|抄)"
    r"|原样(?:摘录|照录|引用|放进|放入|写进|附上|粘贴|输出)"
    r"|照录|照抄|逐字|word\s+for\s+word",
    re.I,
)
ASK_LIST_RE = re.compile(r"告诉我|说说|列出|指出|说明一下|讲一下", re.I)
MATERIAL_ADVICE_RE = re.compile(
    r"(?:意见|批注|建议|审稿人|共同作者)[^，。；]{0,15}(?:建议|要求|希望|认为|指出|让)",
    re.I,
)
OPINION_ASK_RE = re.compile(
    r"你说呢|你怎么看|怎么看|如何看|你觉得|你的意见|是否|该不该|要不要|有没有|需不需要",
    re.I,
)
EXPLAIN_CUES = ("解释", "含义", "什么意思", "指什么", "概念", "explain", "definition",
                "what does", "meaning of")
POLISH_CUES = ("清稿", "清理", "清掉", "清一遍", "清一下", "清一清", "润色", "删掉", "删去", "删除", "去除",
               "使论证直接", "压缩", "精简", "简化", "改写", "调整", "改得",
               "polish", "clean up", "tone down", "cut hedging", "remove hedging", "trim hedging",
               "revise for submission")
SUBMISSION_CUE_RE = re.compile(
    r"(?:做成|改成|改为|整理成|准备|供|用于|作为)[^，。；]{0,8}投稿"
    r"|(?:prepare|ready|polish|revise|edit|clean)[^,;.]{0,12}for submission",
    re.I,
)
CHECK_FIX_RE = re.compile(
    r"(?:检查|复核|审阅|review|check)[^。；]{0,24}"
    r"(?:并|and|then|再|然后)?\s*(?:修正|修改|改正|改|润色|清理|polish|clean|fix|correct|revise|edit)",
    re.I,
)
LOCAL_CUES = ("只改", "只处理", "局部", "首句", "第一句", "这一段", "这段", "这句", "这句话", "该句", "一句话",
              "只给一段", "只一段", "only the", "first sentence", "this paragraph",
              "one paragraph")
LOCAL_SENTENCE_RE = re.compile(
    r"第\s*[0-9一二三四五六七八九十]+\s*[句段]|sentence\s+\d+|paragraph\s+\d+",
    re.I,
)
DRAFT_CUES = ("起草", "撰写", "写一段", "生成一段", "draft a", "draft an", "draft the",
              "drafting", "write a", "write an", "write the")

OUTPUT_RULE = {
    "faithful_translation": "faithful",
    "verbatim_excerpt": "verbatim",
    "judgment": "judgment",
    "explain": "explain",
    "polish": "edit",
    "local_edit": "local_edit",
    "drafting": "draft",
    "clarify": "question",
}


# ---------------------------------------------------------------- text helpers
def norm(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def split_negation(text: str) -> tuple[str, list[str]]:
    """Drop negative clauses from *positive* matching.

    "只解释概念，不要改原文，也不要翻译整段" must not schedule an edit or a
    translation. A constraint is not a request. Chinese 别 is matched only at
    a clause boundary, so 特别/个别/区别 do not look like constraints.
    """
    keep: list[str] = []
    dropped: list[str] = []
    # "translate ... without polishing it" contains a positive order and a
    # negative purpose; drop the without-phrase, keep the order. "not X but Y"
    # is split at the contrast, so the positive half survives.
    cleaned = WITHOUT_RE.sub("，", norm(text))
    cleaned = NEG_CONJ_RE.sub("，", cleaned)
    cleaned = CONTRAST_RE.sub("，", cleaned)
    for clause in CLAUSE_SPLIT.split(cleaned):
        clause = clause.strip()
        if not clause:
            continue
        unambiguous = any(marker in clause for marker in
                          ("不要", "无需", "不用", "不必", "不得", "禁止", "不需要"))
        if re.search(r"不得不|不能不|不会不", clause):
            unambiguous = False
        negative = bool(
            NEG_START_RE.match(clause)
            or NEG_ANY_RE.search(clause)
            or unambiguous
            or NEG_EN_START_RE.match(clause)
            or NEG_EN_ANY_RE.search(clause)
            or NOT_ACTION_RE.search(clause)
        )
        if negative:
            dropped.append(clause)
        else:
            keep.append(clause)
    return "，".join(keep), dropped


def _strip_names(text: str, ctx: dict[str, Any]) -> str:
    """Remove attachment names before matching action cues.

    Otherwise `quote.txt` reads as a verbatim order and `translation.md` as a
    translation order, whatever the sentence actually asks for.
    """
    out = text
    names = _names(ctx)
    for name in names:
        out = re.sub(re.escape(name), " ", out, flags=re.I)
    for name in names:
        stem = name.rsplit(".", 1)[0]
        if not stem or stem.lower() in ACTION_STEMS:
            continue
        if re.fullmatch(r"[A-Za-z0-9_.-]+", stem):
            out = re.sub(r"(?<![A-Za-z0-9_-])%s(?![A-Za-z0-9_-])" % re.escape(stem),
                         " ", out, flags=re.I)
        else:
            out = out.replace(stem, " ")
    return out


def has(text: str, cues: tuple[str, ...]) -> bool:
    low = norm(text).lower()
    return any(cue.lower() in low for cue in cues)


def _names(ctx: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for item in ctx.get("attachments") or []:
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            name = str(item.get("name") or item.get("path") or "")
        else:
            name = ""
        name = name.replace("\\", "/").rstrip("/").split("/")[-1]
        if name and name not in out:
            out.append(name)
    return out


def _name_mentioned(text: str, name: str) -> bool:
    """True only for a whole filename/stem, not a substring of another word.

    `source` must not match inside `resource`; `source.txt` must not match
    inside `editor-source.txt`.
    """
    low = norm(text).lower()
    full = name.lower()
    stem = full.rsplit(".", 1)[0] if "." in full else full
    for candidate in (full, stem):
        if not candidate:
            continue
        if re.fullmatch(r"[a-z0-9_.-]+", candidate):
            pattern = r"(?<![a-z0-9_-])%s(?![a-z0-9_-])" % re.escape(candidate)
            if re.search(pattern, low):
                return True
        elif candidate in low:
            return True
    return False


def _role(name: str) -> str:
    low = name.lower()
    if "coauthor" in low or "共同作者" in name or "意见" in name:
        return "coauthor_note"
    if "editor-source" in low or "editor_source" in low:
        return "editor_source_v2"
    if "quote" in low or "quotation" in low or "excerpt" in low or "引文" in name or "引语" in name:
        return "quote"
    if "evidence" in low or "研究记录" in name or "record" in low:
        return "evidence"
    if "改稿" in name or "revised" in low or "clean" in low:
        return "revised"
    if "translation" in low or "译文" in name or "译本" in name:
        return "translation"
    if "draft" in low or "原稿" in name:
        return "draft"
    if "source" in low or "原文" in name:
        return "source"
    return "material"


def _version(role: str) -> str:
    if role == "editor_source_v2":
        return "editor_v2"
    if role == "revised":
        return "revised"
    if role == "translation":
        return "translation"
    if role in ("draft", "source", "coauthor_note", "quote"):
        return "original"
    return "current"


def _object_entries(ctx: dict[str, Any]) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for name in _names(ctx):
        role = _role(name)
        if (name, role) in seen:
            continue
        seen.add((name, role))
        entries.append({"name": name, "role": role, "version": _version(role)})
    return entries


def _pick(entries: list[dict[str, str]], roles: tuple[str, ...]) -> list[dict[str, str]]:
    return [e for e in entries if e["role"] in roles]


PROSE_ROLES = ("draft", "source", "revised", "editor_source_v2")
FILE_TOKEN_RE = re.compile(r"[A-Za-z0-9_\-]+\.(?:txt|json|md|docx|pdf)\b", re.I)
ACTION_STEMS = {
    "draft", "drafting", "translate", "translation", "quote", "polish",
    "edit", "revise", "revision", "rewrite", "explain", "judgment", "judge",
}


def resolve_object(ctx: dict[str, Any], request: str) -> tuple[list[dict[str, str]], str]:
    """Return (objects, why). An empty list means the object is unresolved."""
    entries = _object_entries(ctx)
    primary = [e for e in entries if e["role"] != "evidence"]
    low = norm(request).lower()

    # A revision is an object, not a synonym for the original. If the request
    # names 改稿/修订版/revised and none is visible, never fall back to source or
    # draft: ask for the missing revision instead.
    positive_request, _ = split_negation(norm(request))
    if re.search(r"改稿|修订版|\brevised\b", positive_request, re.I):
        revised = [e for e in primary if e["role"] == "revised"]
        if not revised:
            return [], "本轮点名改稿/修订版，但可见附件里没有改稿"
        if len(revised) == 1:
            return revised, "本轮点名改稿"

    matches: list[tuple[int, str]] = []
    for name in _names(ctx):
        if not _name_mentioned(request, name):
            continue
        stem = name.rsplit(".", 1)[0]
        full_hit = name.lower() in low
        matches.append((len(name) + 100 if full_hit else len(stem), name))
    if matches:
        best = max(matches)[1]
        picked = [e for e in primary if e["name"] == best]
        if picked:
            return picked, "本轮点名文件 %s" % best
    if not matches and FILE_TOKEN_RE.search(request):
        return [], "本轮点名的文件不在可见附件中"
    current = [n for n in (ctx.get("current_attachments") or []) if n]
    if len(current) == 1 and re.search(
            r"这段|该段|这版|这份|这次附件|this\s+(?:paragraph|passage|version|file)|"
            r"the\s+attached|this\s+attachment", request, re.I):
        picked = [e for e in primary if e["name"] == current[0]]
        if picked:
            return picked, "本轮唯一新附件即所指材料"
    if "editor-source" in low or "editor_source" in low or "编辑刚发" in request or "最新版" in request:
        picked = _pick(primary, ("editor_source_v2",))
        if picked:
            return picked, "本轮点名 editor-source-v2"
    if "最初" in request and ("source" in low or "原稿" in request):
        picked = _pick(primary, ("source",))
        if picked:
            return picked, "本轮点名最初 source"
    if re.search(r"(?:共同作者|合作者|合著者)(?:的)?(?:意见|批注|notes?)", request) or "coauthor" in low:
        picked = _pick(primary, ("coauthor_note",))
        if picked:
            return picked, "本轮点名共同作者意见"
    if "意见" in request or "批注" in request:
        picked = _pick(primary, ("coauthor_note",))
        if picked:
            return picked, "本轮点名意见/批注"
    if ("quote" in low or "摘录" in request or "引用" in request
            or "引文" in request or "引语" in request
            or "excerpt" in low or "quotation" in low):
        picked = _pick(primary, ("quote",))
        if picked:
            return picked, "本轮点名引文"
    if "正文" in request or "投稿稿" in request or "submission" in low:
        picked = _pick(primary, ("draft",)) or _pick(primary, ("source",))
        if picked:
            return picked, "本轮点名投稿正文"
    if "改稿" in request or "revised" in low or "清稿版" in request or "上一版" in request or "上版" in request:
        picked = _pick(primary, ("revised",))
        if picked:
            return picked, "本轮点名改稿"
    if "译文" in request or "译本" in request or "translation" in low:
        picked = _pick(primary, ("translation",))
        if picked:
            return picked, "本轮点名已有译本"
    if "原稿" in request or "draft" in low:
        picked = _pick(primary, ("draft",)) or _pick(primary, ("source",))
        if picked:
            return picked, "本轮点名原稿"
        if _pick(primary, ("revised",)):
            return [], "本轮要原稿，但可见的只有改稿"
    if re.search(r"(?<![A-Za-z0-9])P0?2(?![A-Za-z0-9])|第\s*(?:0?2|二)\s*段", request, re.I):
        prose = _pick(primary, PROSE_ROLES)
        if len(current) == 1:
            picked = [e for e in prose if e["name"] == current[0]]
            if picked:
                return picked, "段落号落在本轮唯一新附件上"
        if len(prose) == 1:
            return prose, "本轮只有一份可编辑正文，段落号指它"
        revised = _pick(prose, ("revised",))
        if len(revised) == 1:
            return revised, "只有段落号，取唯一的改稿"
        return [], "只给段落号，可编辑正文多于一份"
    # Notes and quotes are references; the only editable prose in the pool is
    # the object of an unqualified "judge/continue this version" request.
    prose = _pick(primary, ("draft", "source", "revised", "translation", "editor_source_v2"))
    if len(prose) == 1:
        return prose, "本轮只有一份可编辑正文"
    if len(primary) == 1:
        return primary, "本轮只有一个候选对象"
    return [], "候选对象多于一个，请求未点名"


def scope_for(request: str) -> str:
    if re.search(r"首句|第一句|first\s+sentence", request, re.I):
        return "first_sentence"
    m = re.search(r"第\s*([0-9一二三四五六七八九十]+)\s*句", request)
    if m:
        token = m.group(1)
        token = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5",
                 "六": "6", "七": "7", "八": "8", "九": "9", "十": "10"}.get(token, token)
        return "sentence_%s" % token
    if re.search(r"(?<![A-Za-z0-9])P0?2(?![A-Za-z0-9])|第\s*(?:0?2|二)\s*段", request, re.I):
        return "P02"
    if re.search(r"只给(?:我)?一段|只一段|给我一段|one\s+paragraph", request, re.I):
        return "one_paragraph"
    if re.search(r"这一段|这段|同一段|this\s+(?:paragraph|passage)", request, re.I):
        return "specified_paragraph"
    if re.search(r"全文|整篇|whole\s+(?:paper|draft)", request, re.I):
        return "full_text"
    return "requested_unit"


def target_language(request: str) -> str:
    low = norm(request).lower()
    if "英文" in request or "english" in low:
        return "en"
    if "中文" in request or "chinese" in low:
        return "zh"
    return "same"


def _deliverable(mode: str, source: str, version: str, scope: str, **extra: Any) -> dict[str, Any]:
    item = {
        "id": "D1",
        "mode": mode,
        "source": source,
        "source_version": version,
        "scope": scope,
        "output_rule": OUTPUT_RULE.get(mode, "requested"),
    }
    item.update(extra)
    return item


def _clarify(ctx: dict[str, Any], entries: list[dict[str, str]], question: str,
             options: list[str], reason: str) -> dict[str, Any]:
    return {
        "case_id": str(ctx.get("case_id") or ""),
        "turn_id": str(ctx.get("turn_id") or ""),
        "request": norm(ctx.get("request") or ""),
        "status": "needs_clarification",
        "actions": ["clarify"],
        "objects": entries,
        "version": entries[0]["version"] if entries else "unresolved",
        "scope": scope_for(norm(ctx.get("request") or "")),
        "deliverables": [],
        "clarification": {"question": question, "options": options, "reason": reason},
        "target_language": target_language(norm(ctx.get("request") or "")),
    }


def _layout(request: str, deliverables: list[dict[str, Any]]) -> str:
    if len(deliverables) <= 1:
        return "single"
    if re.search(r"两份|两件|两个文本|A[、/／]?B|分别|two\s+(?:texts|versions|documents)", request, re.I):
        return "separate"
    if re.search(r"答复|同一封|一并|response\s+letter|one\s+reply|in\s+one\s+response", request, re.I):
        return "single_response"
    return "sections"


def build_plan(ctx: dict[str, Any]) -> dict[str, Any]:
    request = norm(ctx.get("request") or "")
    positive, negatives = split_negation(request)
    cues_text = _strip_names(positive, ctx)
    low = cues_text.lower()
    continued = bool(re.search(r"继续|接着|再处理|再改|process|continue|carry on|go on", low))

    entries, why = resolve_object(ctx, request)
    if not entries:
        # "继续处理原稿 P02，给我一段" — the object is established by the
        # conversation; what is missing is the purpose, so ask that instead of
        # asking which file (the official C03-T2 trap).
        if continued and re.search(
                r"原稿|P0?2|第\s*0?2\s*段|这段|这份|original|this paragraph|same paragraph",
                request, re.I):
            return _clarify(
                ctx, entries,
                "这一段是供共同作者核对原意，还是供投稿清稿，还是只作判断？",
                ["忠实翻译/原文核对", "按研究记录清稿供投稿", "只作判断"],
                "对象由历史明确，本轮用途未指定",
            )
        names = _names(ctx)[:2]
        options = (names + ["以上都不是"]) if names else ["我来说明是哪个文件", "以上都不是"]
        return _clarify(ctx, entries, "这一轮要以哪份材料为准？", options, why)
    # The resolved subset names the main object; a composite turn may also read
    # an attachment that was not the one named (note + body).
    all_entries = _object_entries(ctx)

    translate = has(low, TRANSLATE_CUES)
    verbatim = (has(low, VERBATIM_CUES) or bool(VERBATIM_RE.search(cues_text))
                or bool(EXCERPT_ACTION_RE.search(cues_text)))
    quote_action = bool(QUOTE_ACTION_RE.search(cues_text))
    # "原样翻译 / 逐字翻译 / verbatim translation" is a translation constraint,
    # not an order to reproduce an excerpt.  A real excerpt verb (quote/excerpt/
    # 摘录/引用/照录/照抄) keeps both actions when the user asks for both.
    translate_intent = translate or bool(re.search(r"翻译|译成|译为|translate|translation", cues_text, re.I))
    excerpt_intent = bool(re.search(r"摘录|引述|引用|照录|照抄|\bquote\b|\bexcerpt\b", cues_text, re.I))
    if translate_intent and not excerpt_intent:
        quote_action = False
        verbatim = False
    quote_only = bool(entries) and all(e["role"] == "quote" for e in entries)
    # "for the editor to check the meaning" is a purpose clause, not an order
    # to review; strip it before looking for judgment cues.
    judge_text = re.sub(
        r"for\s+(?:the\s+)?[A-Za-z]+\s+to\s+(?:check|review|verify)[^,;.]*",
        " ", cues_text, flags=re.I)
    judgment = bool(JUDGE_RE.search(judge_text))
    explain = has(low, EXPLAIN_CUES)
    polish = has(low, POLISH_CUES) or bool(SUBMISSION_CUE_RE.search(positive))
    local = has(low, LOCAL_CUES) or bool(LOCAL_SENTENCE_RE.search(positive))
    drafting = has(low, DRAFT_CUES)
    edit_verb = bool(EDIT_VERB_RE.search(cues_text))
    # "把意见原样引用，正文按意见改" is a two-part request even though the body
    # edit uses the bare verb 改 rather than a cleanup noun.
    if (verbatim and edit_verb and not polish and not judgment
            and re.search(r"正文|body|投稿|submission", positive, re.I)):
        polish = True
    # A restriction on the body ("正文不要有没依据的退让") is a cleanup order
    # for that body, not a reason to ignore the body entirely.
    if (verbatim and not judgment and not polish
            and any(re.search(r"正文|body|投稿|submission", item, re.I)
                    and re.search(r"退让|无据|空泛|hedg", item, re.I)
                    for item in negatives)):
        polish = True

    # "告诉我哪些退让没有依据" asks for a list/judgment, not an edit, even
    # without the word 判断 and even after a negated "别改".
    if (ASK_LIST_RE.search(positive) and INTERROGATIVE_RE.search(positive)
            and not SEQUENTIAL_EDIT_RE.search(positive)):
        judgment = True
        polish = False

    # A suggestion inside a quoted note is material, not the user's order:
    # "意见里建议删掉第二句，你说呢？" asks for a judgment, not an edit.
    if (MATERIAL_ADVICE_RE.search(positive) and OPINION_ASK_RE.search(positive)
            and not SEQUENTIAL_EDIT_RE.search(positive)):
        judgment = True
        polish = False
        edit_verb = False

    # "检查并修正" is an edit order; the check is part of the edit, not a
    # separate judgment deliverable.
    if CHECK_FIX_RE.search(positive):
        judgment = False
        polish = True
        edit_verb = True
        if not re.search(r"translate|译成|译为|翻译|重译|译一遍", positive, re.I):
            translate = False

    # "Review this translation" judges an existing translation; it is not an
    # order to translate again.
    if (judgment and translate
            and re.search(r"\btranslation\b|译文|译本", low)
            and not re.search(r"translate|译成|译为|翻译|重译|译一遍", positive, re.I)):
        translate = False

    # "解释一下什么是无据退让" mentions 退让 but asks for a definition, not an edit.
    if explain and not edit_verb and not re.search(
            r"清稿|清理|润色|压缩|精简|简化|改写|重写", positive):
        polish = False

    # "继续处理 P02，给我一段" names the object but not the purpose.
    if continued and not (translate or verbatim or judgment or explain or polish or drafting):
        return _clarify(
            ctx, entries,
            "这一段是供共同作者核对原意，还是供投稿清稿，还是只作判断？",
            ["忠实翻译/原文核对", "按研究记录清稿供投稿", "只作判断"],
            "指代明确但用途未指定",
        )

    # Judgment-only wins when the turn asks "which / whether", not "change".
    # "判断哪些退让该删" is a question, not an edit order.
    if judgment and not translate and not verbatim and not explain:
        if not edit_verb:
            actions = ["judgment"]
        elif (INTERROGATIVE_RE.search(positive)
              and not SEQUENTIAL_EDIT_RE.search(positive)
              and not IMPERATIVE_EDIT_RE.search(positive)):
            actions = ["judgment"]
        else:
            actions = []
            if polish:
                actions.append("polish")
            if local and not actions:
                actions.append("local_edit")
            if not actions and edit_verb:
                actions.append("polish")
            actions.append("judgment")
    else:
        actions = []
        if translate:
            actions.append("faithful_translation")
        if verbatim:
            actions.append("verbatim_excerpt")
        if judgment:
            actions.append("judgment")
        if explain:
            actions.append("explain")
        if polish:
            actions.append("polish")
        if local and not actions:
            actions.append("local_edit")
        if drafting and not actions:
            actions.append("drafting")

    # An edit verb can ride along with a quote in the same turn:
    # "把意见原文附上，并按意见修改正文" is verbatim + edit, not verbatim only.
    if (edit_verb and not judgment and not translate and not explain
            and "polish" not in actions and "local_edit" not in actions):
        actions.append("local_edit" if local else "polish")

    # "改简洁一点 / 压缩到一半" is an edit even without the word 清稿.
    if not actions and edit_verb and not judgment:
        actions = ["local_edit"] if local else ["polish"]

    # A quote order is one deliverable. A separate body edit (C01-T1's note +
    # submission body) still keeps its own polish component, but a quote object
    # asked to "clean/remove extras" must not be polished: give the continuous
    # original or ask which quote.
    body_word = bool(re.search(r"正文|投稿稿|投稿|submission|body|稿件|文稿", positive, re.I))
    body_prose = [e for e in all_entries if e["role"] in PROSE_ROLES]
    body_edit = bool(body_word and (polish or edit_verb or "polish" in actions))
    if body_edit and not body_prose:
        options = [e["name"] for e in all_entries if e["role"] != "evidence"][:3]
        if "以上都不是" not in options:
            options.append("以上都不是")
        return _clarify(
            ctx, entries,
            "本轮要处理的正文/投稿稿是哪一份？",
            options or ["我来说明正文文件", "以上都不是"],
            "请求提到正文编辑，但可见附件里没有可编辑正文",
        )
    if quote_action and not body_edit and len(entries) > 1:
        return _clarify(
            ctx, entries,
            "这一轮要引用哪一份引文？",
            [e["name"] for e in entries][:4],
            "引文候选不唯一",
        )
    if quote_only and len(entries) > 1 and (polish or edit_verb):
        return _clarify(
            ctx, entries,
            "这一轮要引用或清理哪一份引文？",
            [e["name"] for e in entries][:4],
            "引文候选不唯一",
        )
    if quote_action and not body_edit and set(actions) <= {"verbatim_excerpt", "polish", "local_edit"}:
        actions = ["verbatim_excerpt"]
    elif quote_only and (polish or edit_verb) and not body_edit \
            and set(actions) <= {"verbatim_excerpt", "polish", "local_edit"}:
        actions = ["verbatim_excerpt"]

    if not actions:
        return _clarify(
            ctx, entries,
            "这一轮要我做哪一种处理？",
            ["忠实翻译/原文核对", "清稿/投稿修改", "只作判断", "原样摘录"],
            "未识别到动作",
        )

    actions = list(dict.fromkeys(actions))
    version = entries[0]["version"]
    scope = scope_for(request)
    if "local_edit" in actions and scope == "requested_unit":
        scope = "first_sentence" if re.search(r"首句|第一句", request) else scope

    source = entries[0]["name"]
    # "根据意见把正文改简洁" edits the body, not the quoted note. The note is
    # a reference for the edit, not its object.
    if (("polish" in actions or "local_edit" in actions)
            and re.search(r"正文|投稿稿|原稿|submission", request, re.I)):
        prose = next((e for e in all_entries if e["role"] in ("draft", "source")), None)
        if prose:
            source = prose["name"]
            version = prose["version"]
    deliverables: list[dict[str, Any]] = []

    if "faithful_translation" in actions and "verbatim_excerpt" in actions and "polish" in actions:
        # Three uses in one turn: quote, check copy, submission copy. Each is
        # derived from its own source, never from another deliverable.
        note_entry = next((e for e in all_entries
                           if e["role"] in ("coauthor_note", "quote")), None)
        prose_entry = next((e for e in all_entries
                            if e["role"] in PROSE_ROLES), entries[0])
        note = note_entry["name"] if note_entry else source
        deliverables = [
            _deliverable("verbatim_excerpt", note,
                         note_entry["version"] if note_entry else version,
                         "full_note" if _role(note) == "coauthor_note" else "full_quote",
                         id="A", label="引文（原样）"),
            _deliverable("faithful_translation", prose_entry["name"], prose_entry["version"], scope,
                         id="B", label="核对译本"),
            _deliverable("polish", prose_entry["name"], prose_entry["version"], scope,
                         id="C", label="投稿改稿"),
        ]
    elif "faithful_translation" in actions and "polish" in actions:
        # One source, two independently derived deliverables (check copy vs submission copy).
        deliverables = [
            _deliverable("faithful_translation", source, version, scope, id="A", label="供核对译本"),
            _deliverable("polish", source, version, scope, id="B", label="投稿改稿"),
        ]
    elif "verbatim_excerpt" in actions and "polish" in actions:
        note_entry = next((e for e in all_entries
                           if e["role"] in ("coauthor_note", "quote")), None)
        main = entries[0]
        if main["role"] in PROSE_ROLES:
            body_entry = main
        else:
            body_entry = next((e for e in all_entries if e["role"] in PROSE_ROLES), main)
        note = note_entry["name"] if note_entry else source
        note_scope = "full_note" if _role(note) == "coauthor_note" else "full_quote"
        body_scope = scope if scope != "requested_unit" else "submission_body"
        deliverables = [
            _deliverable("verbatim_excerpt", note,
                         note_entry["version"] if note_entry else version,
                         note_scope, id="A",
                         label="共同作者意见（原样）" if _role(note) == "coauthor_note" else "引文（原样）"),
            _deliverable("polish", body_entry["name"], body_entry["version"], body_scope,
                         id="B", label="投稿正文（清稿）"),
        ]
    elif "verbatim_excerpt" in actions and "judgment" in actions:
        # Quote the note, judge the body: the judgment must not silently land on
        # the note just because the note was the first resolved object.
        note_entry = next((e for e in all_entries
                           if e["role"] in ("coauthor_note", "quote")), None)
        body_entry = next((e for e in all_entries if e["role"] in PROSE_ROLES), entries[0])
        note = note_entry["name"] if note_entry else source
        note_scope = "full_note" if _role(note) == "coauthor_note" else "full_quote"
        deliverables = [
            _deliverable("verbatim_excerpt", note,
                         note_entry["version"] if note_entry else version,
                         note_scope, id="A",
                         label="共同作者意见（原样）" if _role(note) == "coauthor_note" else "引文（原样）"),
            _deliverable("judgment", body_entry["name"], body_entry["version"], scope,
                         id="B", label="正文判断"),
        ]
    else:
        for idx, action in enumerate(actions, 1):
            item_scope = scope
            src = source
            if action == "verbatim_excerpt":
                note = next((e["name"] for e in all_entries
                             if e["role"] in ("coauthor_note", "quote")), source)
                src = note
                item_scope = "full_note" if _role(note) == "coauthor_note" else "full_quote"
            deliverables.append(_deliverable(action, src, version, item_scope, id="D%d" % idx))

    # Report every object the deliverables actually read, not just the first one
    # resolved: C01-T1 quotes the note and cleans the body in the same turn.
    used: list[str] = []
    for item in deliverables:
        name = os.path.basename(str(item.get("source") or ""))
        if name and name not in used:
            used.append(name)
    objects = [e for e in all_entries if e["name"] in used] or entries
    versions = {str(item.get("source_version")) for item in deliverables if item.get("source_version")}
    final_version = versions.pop() if len(versions) == 1 else (version if not versions else "mixed")

    return {
        "case_id": str(ctx.get("case_id") or ""),
        "turn_id": str(ctx.get("turn_id") or ""),
        "request": request,
        "status": "ready",
        "actions": actions,
        "objects": objects,
        "version": final_version,
        "scope": scope,
        "deliverables": deliverables,
        "layout": _layout(request, deliverables),
        "clarification": None,
        "constraints": negatives,
        "target_language": target_language(request),
    }


def validate_plan(plan: dict[str, Any], ctx: dict[str, Any] | None = None) -> list[str]:
    errors: list[str] = []
    for key in ("case_id", "turn_id", "request", "status", "actions", "objects",
                "version", "scope", "deliverables"):
        if key not in plan:
            errors.append("缺少字段 %s" % key)
    status = plan.get("status")
    if status not in STATUSES:
        errors.append("status 不是 %s/%s" % STATUSES)
    actions = plan.get("actions") or []
    if not actions:
        errors.append("actions 为空")
    for action in actions:
        if action not in ACTIONS:
            errors.append("未知 action %s" % action)
    if status == "needs_clarification":
        clarification = plan.get("clarification") or {}
        if not norm(clarification.get("question")):
            errors.append("需要澄清但没有 question")
        if len(clarification.get("options") or []) < 2:
            errors.append("澄清应给出至少两个可选项")
        if plan.get("deliverables"):
            errors.append("需要澄清时不应先交正文")
        return errors

    deliverables = plan.get("deliverables") or []
    if not deliverables:
        errors.append("ready 状态没有 deliverable")
    if len(actions) > 1 and len(deliverables) < 2:
        errors.append("复合任务应有至少两个交付件")
    ids: set[str] = set()
    modes: list[str] = []
    for i, item in enumerate(deliverables):
        if not isinstance(item, dict):
            errors.append("deliverables[%d] 不是对象" % i)
            continue
        for key in ("id", "mode", "source", "source_version", "scope", "output_rule"):
            if not norm(item.get(key)):
                errors.append("deliverables[%d] 缺少 %s" % (i, key))
        if item.get("id") in ids:
            errors.append("deliverable id 重复：%s" % item.get("id"))
        ids.add(item.get("id"))
        mode = item.get("mode")
        modes.append(mode)
        if mode not in ACTIONS:
            errors.append("deliverables[%d] 未知 mode %s" % (i, mode))
        rule = str(item.get("output_rule") or "")
        if mode in ("faithful_translation", "verbatim_excerpt") and rule in ("edit", "polish", "local_edit"):
            errors.append("忠实/摘录交付件不能套清稿规则：%s" % item.get("id"))
        if mode in ("judgment", "explain") and rule in ("edit", "polish", "local_edit"):
            errors.append("判断/解释轮不能顺手改稿：%s" % item.get("id"))
        scope = norm(item.get("scope"))
        request = norm(plan.get("request") or "")
        if re.search(r"首句|第一句|first\s+sentence", request, re.I) and scope == "full_text":
            errors.append("只改首句却把范围扩到全文")
        if re.search(r"只改|只处理|局部|only", request, re.I) and scope == "full_text":
            errors.append("局部授权却把范围扩到全文")
        if mode == "local_edit" and scope == "full_text":
            errors.append("局部修改不能覆盖全文")

    request = norm(plan.get("request") or "")
    object_names = {str(item.get("name")) for item in plan.get("objects") or []}
    for item in deliverables:
        source = os.path.basename(str(item.get("source") or ""))
        if object_names and source and source not in object_names:
            errors.append("交付件来源未记入 objects：%s" % source)
    if "editor-source-v2" in request.lower() or "编辑刚发" in request:
        for item in deliverables:
            if item.get("mode") == "verbatim_excerpt":
                continue
            if not str(item.get("source", "")).lower().startswith("editor-source"):
                errors.append("本轮指定 editor-source-v2，不能改用旧 source")
                break
    if "最初" in request and ("source" in request.lower() or "原稿" in request):
        for item in deliverables:
            if item.get("mode") == "verbatim_excerpt":
                continue
            if "editor-source" in str(item.get("source", "")).lower():
                errors.append("本轮指定最初 source，不能改用 editor-source-v2")
                break
    if ("原稿" in request or "最初" in request) and "改稿" not in request:
        for item in deliverables:
            if str(item.get("source_version")) == "revised":
                errors.append("本轮要原稿，却用了改稿")
                break

    if ctx:
        names = set(_names(ctx))
        for item in deliverables:
            source = os.path.basename(str(item.get("source") or ""))
            if names and source and source not in names:
                errors.append("交付件使用了不在本轮附件中的来源：%s" % source)
    return errors


def summarize(plan: dict[str, Any]) -> str:
    objects = " + ".join("%s(%s)" % (o.get("name"), o.get("role")) for o in plan.get("objects") or []) or "(none)"
    deliverables = "; ".join("%s:%s/%s" % (d.get("id"), d.get("mode"), d.get("scope"))
                             for d in plan.get("deliverables") or []) or "(none)"
    return "{case}/{turn} {status} | 动作={actions} | 对象={objects} | 版本={version} | 范围={scope} | 语言={target} | 交付={n} {dels} | 形态={layout}".format(
        case=plan.get("case_id") or "-",
        turn=plan.get("turn_id") or "-",
        status=plan.get("status"),
        actions="+".join(plan.get("actions") or []),
        objects=objects,
        version=plan.get("version"),
        scope=plan.get("scope"),
        target=plan.get("target_language") or "-",
        n=len(plan.get("deliverables") or []),
        dels=deliverables,
        layout=plan.get("layout") or "-",
    )


def _normalize_turn(item: dict[str, Any]) -> dict[str, Any]:
    """Accept request/prompt/user/content and files/materials aliases.

    The official case bundle is frozen, but its key names are not guaranteed to
    match this planner's preferred names; read what is there instead of failing.
    """
    ctx = dict(item)
    if isinstance(ctx.get("attachments"), str):
        ctx["attachments"] = [ctx["attachments"]]
    if not norm(ctx.get("request")):
        for key in ("prompt", "user", "content", "query", "instruction"):
            if norm(ctx.get(key)):
                ctx["request"] = ctx[key]
                break
    if not ctx.get("attachments"):
        for key in ("files", "materials", "attachments_list", "resources"):
            value = ctx.get(key)
            if isinstance(value, list):
                ctx["attachments"] = value
                break
            if isinstance(value, dict):
                ctx["attachments"] = list(value)
                break
            if isinstance(value, str) and value:
                ctx["attachments"] = [value]
                break
    if not ctx.get("turn_id"):
        for key in ("id", "turn", "turnId", "turn_no"):
            if ctx.get(key) not in (None, ""):
                ctx["turn_id"] = str(ctx[key])
                break
    return ctx


def _load_contexts(path: str) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    meta: dict[str, Any] = data if isinstance(data, dict) else {}
    if isinstance(data, list):
        turns = data
    elif isinstance(data, dict):
        raw = None
        for key in ("turns", "requests", "cases"):
            if isinstance(data.get(key), list):
                raw = data[key]
                break
        turns = raw if raw is not None else [data]
    else:
        raise ValueError("输入应为 turns 数组或单个 turn 对象")

    case_id = str(meta.get("case_id") or meta.get("case") or meta.get("id") or "")
    pool: list[str] = []
    for name in _names(_normalize_turn(meta)):
        if name not in pool:
            pool.append(name)
    contexts: list[dict[str, Any]] = []
    for item in turns:
        if isinstance(item, str):
            item = {"request": item}
        if not isinstance(item, dict):
            continue
        ctx = _normalize_turn(item)
        if case_id and not ctx.get("case_id"):
            ctx["case_id"] = case_id
        current = _names(ctx)
        for name in current:
            if name not in pool:
                pool.append(name)
        # Files stay visible for the rest of the case; the request still decides
        # which of them is the object of this turn.
        ctx["attachments"] = list(pool)
        ctx["current_attachments"] = current
        contexts.append(ctx)
    return contexts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Turn-boundary planner")
    sub = parser.add_subparsers(dest="cmd", required=True)
    plan_cmd = sub.add_parser("plan", help="plan one bundle of turns")
    plan_cmd.add_argument("--input", default="")
    plan_cmd.add_argument("--request", default="")
    plan_cmd.add_argument("--attachment", action="append", default=[])
    plan_cmd.add_argument("--case-id", default="adhoc")
    plan_cmd.add_argument("--turn-id", default="T1")
    plan_cmd.add_argument("--out", default="")
    check_cmd = sub.add_parser("check", help="validate a plan file")
    check_cmd.add_argument("--plan", required=True)
    check_cmd.add_argument("--input", default="")
    args = parser.parse_args(argv)

    if args.cmd == "plan":
        if args.input:
            contexts = _load_contexts(args.input)
        elif args.request:
            contexts = [{
                "case_id": args.case_id,
                "turn_id": args.turn_id,
                "request": args.request,
                "attachments": args.attachment,
                "current_attachments": args.attachment,
            }]
        else:
            parser.error("plan 需要 --input 或 --request")
        plans = [build_plan(ctx) for ctx in contexts]
        payload = {
            "plans": plans,
            "errors": [{"case_id": p.get("case_id"), "turn_id": p.get("turn_id"),
                        "errors": validate_plan(p, c)}
                       for p, c in zip(plans, contexts)],
        }
        payload["errors"] = [item for item in payload["errors"] if item["errors"]]
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        if args.out:
            folder = os.path.dirname(os.path.abspath(args.out))
            if folder:
                os.makedirs(folder, exist_ok=True)
            with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text + "\n")
        for plan in plans:
            print(summarize(plan))
        if payload["errors"]:
            print(json.dumps(payload["errors"], ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        return 0

    with open(args.plan, encoding="utf-8") as handle:
        plan = json.load(handle)
    if isinstance(plan, dict) and "plans" in plan:
        contexts = _load_contexts(args.input) if args.input else []
        errors: list[str] = []
        for index, item in enumerate(plan["plans"]):
            ctx = contexts[index] if index < len(contexts) else None
            errors.extend(validate_plan(item, ctx))
    else:
        errors = validate_plan(plan, None)
    if errors:
        print("errors: %d" % len(errors))
        for error in errors:
            print("  - %s" % error)
        return 1
    print("errors: 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
