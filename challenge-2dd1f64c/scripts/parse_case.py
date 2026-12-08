"""Schema-tolerant case loader.

The platform hands us /input/case.json plus /input/task.md. Field names differ
between cases, so every accessor below works from shape and aliases instead of a
fixed schema. Anything that cannot be recognised is reported in
`case["unrecognised"]` rather than dropped silently.
"""

import os
import re

from common import cue_in, norm, read_json, read_text, sentences, tokens

TITLE_KEYS = (
    "title", "paper_title", "article_title", "document_title", "name",
    "heading", "题名", "标题", "论文标题",
)
ABSTRACT_KEYS = (
    "abstract", "summary", "teaser", "abstract_text", "abstracts",
    "摘要",
)
YEAR_KEYS = (
    "year", "pub_year", "publication_year", "published_year", "issued",
    "publication_date", "published_date", "pub_date", "date_published",
    "published_print", "published_online", "published-print", "published-online",
    "issued_date", "date", "published", "year_published", "年份", "发表年份",
)
VENUE_KEYS = (
    "venue", "journal", "journal_title", "source_title", "container_title",
    "publication", "publisher", "proceedings", "期刊", "来源",
)
AUTHOR_KEYS = (
    "authors", "author", "author_names", "author_list", "creators",
    "作者",
)
DOI_KEYS = ("doi", "DOI", "Doi", "digital_object_identifier")
PMID_KEYS = ("pmid", "pubmed_id", "pm_id")
TYPE_KEYS = (
    "publication_type", "pub_type", "document_type", "article_type", "type",
    "record_type", "文献类型",
)
ID_KEYS = (
    "candidate_id", "paper_id", "record_id", "doc_id", "entry_id", "item_id",
    "pmid", "doi", "id", "编号",
)
URL_KEYS = ("url", "link", "landing_page", "fulltext_url", "href")

RQ_KEYS = (
    "research_question", "researchQuestion", "research_goal", "research_objective",
    "question", "objective", "aim", "topic", "problem", "rq", "query_intent",
    "研究问题", "研究目标", "检索问题",
)
CRITERIA_KEYS = (
    "criteria", "eligibility_criteria", "screening_criteria", "selection_criteria",
    "inclusion_criteria", "inclusion", "exclusion_criteria", "exclusion",
    "include", "exclude", "nahan", "纳排标准", "纳入排除标准", "筛选标准",
)
QUERY_KEYS = (
    "queries", "search_queries", "query_log", "search_log", "search_queries_run",
    "检索式", "检索记录",
)
ANNOTATION_KEYS = (
    "annotations", "labels", "reviewer_labels", "review_opinions", "reviewer_opinions",
    "opinions", "votes", "judgements", "judgments", "decisions", "标注", "人工标注",
)
NOTE_KEYS = (
    "errors", "warnings", "permissions", "access", "access_notes", "limitations",
    "notes", "status_note", "constraints", "运行说明", "限制",
)
CANDIDATE_LIST_KEYS = (
    "candidates", "records", "papers", "articles", "items", "hits", "pool",
    "corpus", "documents", "entries", "search_results", "candidate_papers",
    "candidate_records", "screening_pool", "result_records", "candidate_set",
    "候选文献", "候选集", "检索结果",
)
SKIP_SUBTREES = {
    "references", "bibliography", "cited_by", "citations", "similar",
    "related", "recommendations", "cited_references", "reference_list",
}

LABEL_MAP = {
    "include": "keep", "included": "keep", "eligible": "keep", "relevant": "keep",
    "retain": "keep", "keep": "keep", "accept": "keep", "yes": "keep",
    "纳入": "keep", "保留": "keep", "相关": "keep", "直接相关": "keep",
    "exclude": "exclude", "excluded": "exclude", "ineligible": "exclude",
    "irrelevant": "exclude", "reject": "exclude", "no": "exclude",
    "排除": "exclude", "剔除": "exclude", "不相关": "exclude",
    "maybe": "pending", "uncertain": "pending", "unsure": "pending",
    "pending": "pending", "borderline": "pending", "review": "pending",
    "待定": "pending", "不确定": "pending", "存疑": "pending",
}

YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2}|203\d)\b")
REGISTRATION_RE = re.compile(
    r"\b(NCT\d{6,9}|ISRCTN\d{6,9}|ChiCTR[\-A-Za-z0-9]{6,}|ACTRN\d{10,}|"
    r"DRKS\d{6,}|EUCTR\d{4}-\d{6}-\d{2}|CRD\d{6,})\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Generic walkers
# ---------------------------------------------------------------------------


def _as_text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        for key in ("text", "value", "content", "question", "title", "description"):
            if key in value:
                return _as_text(value[key])
        return ""
    if isinstance(value, list):
        return "; ".join(_as_text(v) for v in value if _as_text(v))
    return ""


def _first(mapping, keys):
    if not isinstance(mapping, dict):
        return None
    lowered = {str(k).lower(): k for k in mapping.keys()}
    for key in keys:
        if key in mapping:
            return mapping[key]
        low = key.lower()
        if low in lowered:
            return mapping[lowered[low]]
    return None


def _looks_like_candidate(item):
    if not isinstance(item, dict):
        return False
    if _first(item, TITLE_KEYS) is not None:
        return True
    # A record without a title is still a record if it carries an identifier
    # and an abstract; it will surface as a metadata gap later.
    has_id = any(k in item for k in ("doi", "DOI", "pmid", "pmcid"))
    has_abs = _first(item, ABSTRACT_KEYS) is not None
    return bool(has_id and has_abs)


def _keyed_records(node):
    """A mapping used as a record table: {"p001": {...}, "p002": {...}}.

    Some exports key records by id instead of wrapping them in a list. Treating
    that mapping as one candidate would silently lose every record but the
    first, so it is detected before the generic recursion.
    """
    if not isinstance(node, dict) or _looks_like_candidate(node):
        return None
    values = [(str(k), v) for k, v in node.items() if isinstance(v, dict)]
    if not values:
        return None
    if not all(_looks_like_candidate(v) for _k, v in values):
        return None
    return values


def _walk_lists(node, path=(), parent_is_candidate=False, found=None):
    """Collect lists that look like candidate collections, with their paths."""
    if found is None:
        found = []
    if isinstance(node, list):
        candidates = [x for x in node if _looks_like_candidate(x)]
        if candidates and not parent_is_candidate:
            found.append((".".join(path) or "<root>", node, len(candidates)))
        return found
    if isinstance(node, dict):
        keyed = _keyed_records(node)
        if keyed and not parent_is_candidate:
            records = []
            for key, value in keyed:
                record = dict(value)
                record.setdefault("candidate_id", key)
                records.append(record)
            found.append((".".join(path) or "<root>", records, len(records)))
            return found
        for key, value in node.items():
            key_low = str(key).lower()
            if key_low in SKIP_SUBTREES:
                continue
            _walk_lists(value, path + (str(key),), parent_is_candidate=_looks_like_candidate(node), found=found)
    return found


def _year_of(value):
    if value is None:
        return None
    if isinstance(value, int) and 1900 <= value <= 2035:
        return value
    if isinstance(value, dict):
        parts = value.get("date-parts") or value.get("date_parts")
        if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
            try:
                year = int(parts[0][0])
                if 1900 <= year <= 2035:
                    return year
            except (TypeError, ValueError):
                pass
        for key in ("year", "value", "date"):
            got = _year_of(value.get(key))
            if got:
                return got
        return None
    if isinstance(value, list):
        for entry in value:
            got = _year_of(entry)
            if got:
                return got
        return None
    text = str(value)
    match = YEAR_RE.search(text)
    return int(match.group(1)) if match else None


def _authors_of(value):
    names = []
    if not value:
        return names
    if isinstance(value, str):
        for part in re.split(r";|,|、| and ", value):
            part = part.strip()
            if part:
                names.append(part)
        return names[:12]
    if isinstance(value, dict):
        return _authors_of([value])
    if isinstance(value, list):
        for entry in value:
            if isinstance(entry, str):
                names.append(entry.strip())
            elif isinstance(entry, dict):
                family = entry.get("family") or entry.get("last") or entry.get("surname")
                given = entry.get("given") or entry.get("first") or ""
                if family:
                    names.append((str(family) + (" " + str(given) if given else "")).strip())
                elif entry.get("name"):
                    names.append(str(entry["name"]).strip())
    return [n for n in names if n][:12]


def _surname(name):
    name = norm(name)
    if not name:
        return ""
    if "," in name:
        return name.split(",")[0].strip()
    parts = name.split()
    return parts[-1] if parts else name


def _abstract_of(value):
    text = _as_text(value)
    if isinstance(value, list):
        text = " ".join(_as_text(v) for v in value)
    return text.strip()


def _doi_of(value):
    if not value:
        return ""
    text = str(value).strip()
    match = re.search(r"10\.\d{4,9}/[^\s\"<>]+", text)
    if match:
        doi = match.group(0).rstrip(".,;)")
        return doi.lower()
    return ""


def _pub_type_of(item):
    raw = _first(item, TYPE_KEYS)
    text = norm(_as_text(raw))
    title = norm(_as_text(_first(item, TITLE_KEYS)))
    haystack = text + " " + title[:160]
    if re.search(r"erratum|corrigendum|correction|retraction|retracted", haystack):
        return "erratum"
    if re.search(r"editorial|commentary|comment\b|reply|letter to the editor|perspective", haystack):
        return "editorial"
    if re.search(r"protocol\b|study protocol", haystack):
        return "protocol"
    if re.search(r"systematic review|meta-?analysis|scoping review|umbrella review", haystack):
        return "review"
    if re.search(r"preprint|posted preprint|biorxiv|medrxiv|arxiv", haystack):
        return "preprint"
    if re.search(r"conference abstract|meeting abstract|poster", haystack):
        return "conference_abstract"
    if re.search(r"case report", haystack):
        return "case_report"
    if text in ("journal-article", "journal article", "article", "research-article", "original research"):
        return "journal_article"
    return text[:40] if text else "unknown"


def _record_view(raw):
    """Merge common nested metadata containers into one lookup view.

    Export formats differ: some put bibliographic fields under `metadata`,
    `bib`, `record` or `source`. The view keeps the top level authoritative
    while still finding nested values, so no field is lost to packaging.
    """
    view = {}
    if isinstance(raw, dict):
        for key in ("metadata", "meta", "bib", "bibliographic", "biblio", "record", "source", "details", "info"):
            sub = raw.get(key)
            if isinstance(sub, dict):
                for sub_key, sub_value in sub.items():
                    view.setdefault(sub_key, sub_value)
        for key, value in raw.items():
            view[key] = value
    return view


def canonical_candidate(raw, index):
    view = _record_view(raw)
    title = _as_text(_first(view, TITLE_KEYS))
    abstract = _abstract_of(_first(view, ABSTRACT_KEYS))
    year = _year_of(_first(view, YEAR_KEYS))
    authors = _authors_of(_first(view, AUTHOR_KEYS))
    doi = _doi_of(_first(view, DOI_KEYS))
    if not doi:
        for key, value in view.items():
            if isinstance(value, str) and "10." in value and "/" in value:
                doi = _doi_of(value)
                if doi:
                    break
    registration = ""
    blob = " ".join([title, abstract, _as_text(_first(view, ("registration", "trial_id", "registry_id")))])
    match = REGISTRATION_RE.search(blob)
    if match:
        registration = match.group(1).upper()
    raw_id = _first(view, ID_KEYS)
    candidate_id = _as_text(raw_id) if raw_id not in (None, "") else ""
    if not candidate_id:
        candidate_id = "c%03d" % (index + 1)
    return {
        "candidate_id": candidate_id,
        "source_index": index,
        "title": title,
        "abstract": abstract,
        "year": year,
        "venue": _as_text(_first(view, VENUE_KEYS)),
        "authors": authors,
        "first_author": _surname(authors[0]) if authors else "",
        "doi": doi,
        "pmid": _as_text(_first(view, PMID_KEYS)),
        "registration": registration,
        "publication_type": _pub_type_of(view),
        "url": _as_text(_first(view, URL_KEYS)),
        "raw_keys": sorted(view.keys()),
        "raw": raw,
    }


# ---------------------------------------------------------------------------
# Criteria
# ---------------------------------------------------------------------------

EXCLUSION_CUES = (
    "exclude", "excluded", "exclusion", "not eligible", "ineligible",
    "not include", "omit", "reject", "排除", "不纳入", "剔除", "不予纳入",
)
DESIGN_LEXICON = {
    "systematic_review": ("systematic review", "meta-analysis", "meta analysis", "scoping review", "系统综述", "荟萃分析"),
    "rct": ("randomized controlled trial", "randomised controlled trial", "randomized", "randomised", "rct", "随机对照"),
    "cohort": ("cohort", "prospective study", "longitudinal", "follow-up", "队列"),
    "case_control": ("case-control", "case control", "病例对照"),
    "cross_sectional": ("cross-sectional", "cross sectional", "survey", "横断面", "问卷"),
    "qualitative": ("qualitative", "interview", "focus group", "ethnograph", "质性"),
    "modeling": ("simulation", "modelling", "modeling", "machine learning", "deep learning", "in silico", "computational", "模型", "仿真"),
    "in_vitro": ("in vitro", "cell line", "cell culture", "细胞"),
    "animal": ("mice", "mouse", "rats", "rat ", "murine", "zebrafish", "primate", "animal model", "小鼠", "大鼠", "动物"),
}
SPECIES_LEXICON = {
    "human": ("patient", "patients", "participant", "participants", "adults", "children", "women", "men", "human", "volunteers", "受试者", "患者", "人群"),
    "animal": ("animal", "animals", "mice", "mouse", "rats", "murine", "zebrafish", "primate", "pig", "rabbit", "小鼠", "大鼠", "动物"),
    "cell": ("cell line", "cells", "in vitro", "细胞", "培养"),
}
TYPE_CUES = {
    "review": ("review", "meta-analysis", "systematic review", "综述"),
    "preprint": ("preprint", "预印本"),
    "editorial": ("editorial", "comment", "letter", "社论", "评论"),
    "conference_abstract": ("conference abstract", "meeting abstract", "poster", "会议摘要"),
    "primary": ("original research", "primary study", "primary research", "原始研究"),
}


def _clauses(text):
    text = str(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    parts = re.split(r"\n+|;|；|。|•|\u2022|(?:\s-\s)|(?:\d+[.)]\s)|(?:[（(]\d+[)）])", text)
    out = []
    for part in parts:
        part = part.strip(" \t-*·")
        if len(part) < 8:
            continue
        if len(tokens(part)) < 2:
            continue
        out.append(part)
    return out


def _criterion_kinds(text):
    """All constraint kinds a clause mentions, most specific first."""
    low = norm(text)
    kinds = []
    if YEAR_RE.search(low) and re.search(r"since|after|before|between|from|to|until|published|年|以后|之前|期间|至", low):
        kinds.append("year")
    if re.search(r"\breviews?\b|meta-?analys[ei]s|systematic reviews?|综述|荟萃", low):
        kinds.append("type")
    if re.search(r"\bhuman\b|\banimal\b|patients?|mice|rats|participants|adults|人群|动物|细胞", low):
        kinds.append("species")
    if re.search(r"randomi[sz]ed|cohort|case-control|cross-sectional|qualitative|in vitro|in vivo|trial|study design|研究设计|随机|队列|横断面", low):
        kinds.append("design")
    if re.search(r"english|chinese|language|语言|英文|中文", low):
        kinds.append("language")
    if re.search(r"sample size|participants|n\s*[><=]|样本量|例数", low):
        kinds.append("sample")
    return kinds


def _criterion_kind(text):
    kinds = _criterion_kinds(text)
    return kinds[0] if kinds else "topic"


def _year_window(text):
    low = norm(text)
    years = [int(y) for y in YEAR_RE.findall(low)]
    if not years:
        return None
    if len(years) >= 2:
        return {"from": min(years), "to": max(years)}
    year = years[0]
    if re.search(r"after|since|from|newer|later|以后|以来|之后|≥|>=", low):
        return {"from": year, "to": None}
    if re.search(r"before|until|earlier|prior|之前|以前|≤|<=", low):
        return {"from": None, "to": year}
    return {"from": year, "to": year}


def _sample_threshold(text):
    low = norm(text)
    match = re.search(r"(?:n\s*)?(?:>=|≥|>|at least|不少于|至少)\s*(\d{2,6})", low)
    if match:
        return int(match.group(1))
    match = re.search(r"(?:n\s*)?(?:<=|≤|<|no more than|不超过|至多)\s*(\d{2,6})", low)
    if match:
        return -int(match.group(1))
    return None


def _criteria_from_value(value, default_polarity="inclusion", key_hint=""):
    items = []
    hint_low = norm(key_hint)
    polarity_default = default_polarity
    if "exclu" in hint_low or "排除" in hint_low or hint_low == "exclude":
        polarity_default = "exclusion"
    if "inclu" in hint_low or "纳入" in hint_low or hint_low == "include":
        polarity_default = "inclusion"

    if isinstance(value, str):
        for clause in _clauses(value):
            items.append((clause, polarity_default))
        return items
    if isinstance(value, dict):
        for key, sub in value.items():
            key_low = norm(str(key))
            polarity = polarity_default
            if "exclu" in key_low or "排除" in key_low:
                polarity = "exclusion"
            elif "inclu" in key_low or "纳入" in key_low:
                polarity = "inclusion"
            if isinstance(sub, (str, list, dict)):
                items.extend(_criteria_from_value(sub, polarity, str(key)))
        return items
    if isinstance(value, list):
        for entry in value:
            if isinstance(entry, str):
                for clause in _clauses(entry):
                    items.append((clause, polarity_default))
            elif isinstance(entry, dict):
                text = _as_text(entry)
                if not text:
                    continue
                flag = norm(_as_text(entry.get("type") or entry.get("kind") or entry.get("polarity")))
                polarity = polarity_default
                if "exclu" in flag or "排除" in flag:
                    polarity = "exclusion"
                elif "inclu" in flag or "纳入" in flag:
                    polarity = "inclusion"
                elif any(cue in norm(text)[:24] for cue in EXCLUSION_CUES):
                    polarity = "exclusion"
                for clause in _clauses(text) or [text]:
                    items.append((clause, polarity))
    return items


def _collect_criteria(node, collected):
    for key in CRITERIA_KEYS:
        if key in node:
            collected.extend(_criteria_from_value(node[key], "inclusion", key))
    # Nested containers, one level deep (e.g. {"screening": {"inclusion": ...}})
    for key in ("screening", "eligibility", "selection", "screening_plan", "screening_criteria"):
        sub = node.get(key)
        if isinstance(sub, dict):
            for sub_key, sub_value in sub.items():
                collected.extend(_criteria_from_value(sub_value, "inclusion", str(sub_key)))


def parse_criteria(case):
    collected = []
    _collect_criteria(case, collected)
    # The platform may wrap the case body in `case` / `input`; criteria can sit
    # one or two levels down, so look there before concluding none were given.
    for root_key in ("case", "input", "task", "scenario_input", "scenario"):
        node = case.get(root_key)
        if not isinstance(node, dict):
            continue
        _collect_criteria(node, collected)
        for inner in ("input", "case", "task", "scenario"):
            sub = node.get(inner)
            if isinstance(sub, dict):
                _collect_criteria(sub, collected)

    seen = set()
    criteria = []
    counters = {"inclusion": 0, "exclusion": 0}
    for text, polarity in collected:
        text = re.sub(r"\s+", " ", str(text)).strip()
        key = norm(text)
        if not key or key in seen:
            continue
        seen.add(key)
        if any(cue in key[:40] for cue in EXCLUSION_CUES):
            polarity = "exclusion"
        counters[polarity] += 1
        prefix = "I" if polarity == "inclusion" else "E"
        kinds = _criterion_kinds(text)
        criteria.append({
            "criterion_id": "%s%d" % (prefix, counters[polarity]),
            "text": text,
            "polarity": polarity,
            "kind": kinds[0] if kinds else "topic",
            "kinds": kinds,
            "year_window": _year_window(text) if "year" in kinds else None,
            "sample_threshold": _sample_threshold(text),
            "design_terms": [d for d, cues in DESIGN_LEXICON.items() if any(cue_in(key, c) for c in cues)],
            "species_terms": [s for s, cues in SPECIES_LEXICON.items() if any(cue_in(key, c) for c in cues)],
            "type_terms": [t for t, cues in TYPE_CUES.items() if any(cue_in(key, c) for c in cues)],
        })
    return criteria


# ---------------------------------------------------------------------------
# Annotations
# ---------------------------------------------------------------------------


def _normalise_label(value):
    text = norm(_as_text(value))
    if not text:
        return ""
    if text in LABEL_MAP:
        return LABEL_MAP[text]
    for token in re.split(r"[^a-z\u4e00-\u9fff]+", text):
        if token in LABEL_MAP:
            return LABEL_MAP[token]
    return "unknown"


def parse_annotations(case, candidates):
    """Collect per-candidate opinions from either candidate rows or a side table."""
    by_id = {}
    for cand in candidates:
        values = {}
        for key in ANNOTATION_KEYS:
            if key in cand["raw"]:
                values[key] = cand["raw"][key]
        if values:
            by_id[cand["candidate_id"]] = _opinion_block(values)

    for view in _case_views(case):
        for key in ANNOTATION_KEYS:
            block = view.get(key)
            if block is None:
                continue
            if isinstance(block, dict):
                for cand_id, value in block.items():
                    if str(cand_id) in {c["candidate_id"] for c in candidates}:
                        by_id.setdefault(str(cand_id), {}).update(_opinion_block(value))
            elif isinstance(block, list):
                for row in block:
                    if not isinstance(row, dict):
                        continue
                    cand_id = ""
                    for id_key in ("candidate_id", "paper_id", "record_id", "doc_id", "id"):
                        if id_key in row:
                            cand_id = _as_text(row[id_key])
                            break
                    if not cand_id:
                        continue
                    reviewer = _as_text(row.get("reviewer") or row.get("annotator") or row.get("source") or row.get("rater"))
                    label = _normalise_label(row.get("label") or row.get("decision") or row.get("vote") or row.get("judgement"))
                    if not label:
                        continue
                    entry = by_id.setdefault(cand_id, {})
                    entry[reviewer or ("r%d" % (len(entry) + 1))] = label
    return by_id


def _opinion_block(value):
    out = {}
    if isinstance(value, str):
        label = _normalise_label(value)
        if label:
            out["label"] = label
        return out
    if isinstance(value, list):
        for index, entry in enumerate(value):
            if isinstance(entry, str):
                label = _normalise_label(entry)
                if label:
                    out["r%d" % (index + 1)] = label
            elif isinstance(entry, dict):
                reviewer = _as_text(entry.get("reviewer") or entry.get("annotator") or entry.get("source"))
                label = _normalise_label(entry.get("label") or entry.get("decision") or entry.get("vote"))
                if label:
                    out[reviewer or ("r%d" % (index + 1))] = label
        return out
    if isinstance(value, dict):
        for key, sub in value.items():
            if isinstance(sub, dict):
                label = _normalise_label(sub.get("label") or sub.get("decision") or sub.get("vote"))
                if label:
                    out[_as_text(sub.get("reviewer")) or str(key)] = label
            else:
                label = _normalise_label(sub)
                if label:
                    out[str(key)] = label
    return out


# ---------------------------------------------------------------------------
# Queries, issues, contract
# ---------------------------------------------------------------------------


def _case_views(case):
    views = [case]
    for key in ("case", "input", "task", "scenario_input"):
        sub = case.get(key)
        if isinstance(sub, dict):
            views.append(sub)
            for inner in ("input", "task", "scenario"):
                nested = sub.get(inner)
                if isinstance(nested, dict):
                    views.append(nested)
    return views


def parse_queries(case):
    block = None
    for view in _case_views(case):
        for key in QUERY_KEYS:
            if key in view:
                block = view[key]
                break
        if block is not None:
            break
    out = []
    if isinstance(block, str):
        block = [block]
    if isinstance(block, dict):
        block = [{"query_id": k, "query": v} for k, v in block.items()]
    if isinstance(block, list):
        for index, entry in enumerate(block):
            if isinstance(entry, str):
                out.append({"query_id": "Q%d" % (index + 1), "text": entry.strip(), "executed": None})
            elif isinstance(entry, dict):
                text = _as_text(entry.get("query") or entry.get("q") or entry.get("query_string")
                                or entry.get("term") or entry.get("string") or entry.get("text"))
                if not text:
                    continue
                executed = entry.get("executed")
                if executed is None and "status" in entry:
                    executed = norm(str(entry.get("status"))) not in ("not run", "planned", "unexecuted")
                out.append({
                    "query_id": _as_text(entry.get("query_id") or entry.get("id") or ("Q%d" % (index + 1))),
                    "text": text,
                    "source": _as_text(entry.get("source") or entry.get("database") or entry.get("origin")),
                    "executed": executed if isinstance(executed, bool) else None,
                    "reported_hits": entry.get("hits") if isinstance(entry.get("hits"), (int, float)) else None,
                })
    return out


def parse_declared_issues(case):
    issues = []
    for view in _case_views(case):
        for key in NOTE_KEYS:
            block = view.get(key)
            if block is None:
                continue
            texts = []
            if isinstance(block, str):
                texts = [block]
            elif isinstance(block, list):
                texts = [_as_text(x) for x in block]
            elif isinstance(block, dict):
                texts = [_as_text(v) if not isinstance(v, (dict, list)) else _as_text(v) for v in block.values()]
            for text in texts:
                text = (text or "").strip()
                if not text:
                    continue
                low = norm(text)
                if re.search(r"permission|denied|forbidden|unauthor|timeout|unavailable|error|failed|权限|拒绝|超时|异常|失败", low):
                    issues.append({"source": key, "text": text[:400]})
    return issues


def _collect_contract(node, fields, files, enums, depth=0):
    if depth > 4:
        return
    if isinstance(node, dict):
        for key, value in node.items():
            low = str(key).lower()
            if low in ("required_fields", "fields", "required_output_fields") and isinstance(value, list):
                fields.extend(str(x) for x in value if isinstance(x, (str, int)))
            elif low in ("required_files", "files") and isinstance(value, list):
                files.extend(str(x) for x in value if isinstance(x, str))
            elif low in ("status_enum", "status_values", "allowed_status") and isinstance(value, list):
                enums.extend(str(x) for x in value if isinstance(x, str))
            elif isinstance(value, (dict, list)):
                _collect_contract(value, fields, files, enums, depth + 1)
    elif isinstance(node, list):
        for entry in node:
            _collect_contract(entry, fields, files, enums, depth + 1)


def parse_contract(case):
    contract = None
    views = [case]
    for key in ("case", "input", "task", "scenario_input"):
        sub = case.get(key)
        if isinstance(sub, dict):
            views.append(sub)
    for view in views:
        for key in ("output_contract", "outputContract", "contract", "output_schema"):
            if key in view and isinstance(view[key], (dict, list)):
                contract = view[key]
                break
        if contract is not None:
            break
    if contract is None:
        return {"required_fields": [], "required_files": [], "status_enum": [], "raw": None, "nested": False}
    fields, files, enums = [], [], []
    _collect_contract(contract, fields, files, enums)
    seen = set()
    unique_fields = []
    for name in fields:
        key = norm(name)
        if key and key not in seen:
            seen.add(key)
            unique_fields.append(name)
    nested = isinstance(contract, dict) and any(
        isinstance(v, dict) for v in contract.values()
    )
    return {
        "required_fields": unique_fields,
        "required_files": files,
        "status_enum": enums,
        "raw": contract,
        "nested": nested,
    }


# ---------------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------------


def _case_id(case, path):
    views = [case]
    for key in ("case", "input", "task", "scenario_input"):
        sub = case.get(key)
        if isinstance(sub, dict):
            views.append(sub)
    for view in views:
        for key in ("case_id", "caseId", "caseID", "search_id", "task_id", "id"):
            value = view.get(key)
            text = _as_text(value)
            if text and len(text) <= 120:
                return text
    return os.path.splitext(os.path.basename(path))[0]


def _research_question(case):
    views = [case]
    for key in ("case", "input", "task", "scenario_input"):
        sub = case.get(key)
        if isinstance(sub, dict):
            views.append(sub)
            for inner in ("input", "task", "scenario", "case"):
                if isinstance(sub.get(inner), dict):
                    views.append(sub[inner])
    for view in views:
        for key in RQ_KEYS:
            if key in view:
                text = _as_text(view[key])
                if len(text) >= 8:
                    return text
    for view in views:
        for key in ("brief", "scenario", "task", "description", "background", "context"):
            text = _as_text(view.get(key))
            if len(text) >= 20:
                parts = sentences(text)
                return parts[0][:500] if parts else text[:500]
    return ""


def _candidate_lists(case):
    found = _walk_lists(case)
    return found


def _string_candidates(case):
    """Recover records that are given as bare titles or abstract strings."""
    out = []
    queue = [case]
    while queue:
        node = queue.pop(0)
        if isinstance(node, dict):
            for key, value in node.items():
                key_low = str(key).lower()
                if key_low in SKIP_SUBTREES:
                    continue
                if isinstance(value, list) and key_low in CANDIDATE_LIST_KEYS:
                    strings = [v for v in value if isinstance(v, str) and len(v.strip()) >= 12]
                    if strings and len(strings) == len(value):
                        for text in strings:
                            out.append({"title": text.strip()})
                        continue
                if isinstance(value, (dict, list)):
                    queue.append(value)
        elif isinstance(node, list):
            queue.extend([v for v in node if isinstance(v, (dict, list))])
    return out


def load_case(input_path):
    """Load a case from either an input directory or a direct case.json path.

    The platform contract names /input/case.json, while the README passes
    /input; both must work so a harness cannot fail on a path-shape mismatch.
    """
    if os.path.isfile(input_path):
        case_path = input_path
        input_dir = os.path.dirname(os.path.abspath(input_path)) or "."
    else:
        input_dir = input_path
        case_path = os.path.join(input_dir, "case.json")
        if not os.path.exists(case_path):
            alt = [p for p in sorted(os.listdir(input_dir)) if p.lower().endswith(".json")]
            if not alt:
                raise FileNotFoundError("case.json not found under %s" % input_dir)
            case_path = os.path.join(input_dir, alt[0])
    case = read_json(case_path)
    if not isinstance(case, dict):
        case = {"case": case}

    task_md = ""
    task_path = os.path.join(input_dir, "task.md")
    if os.path.exists(task_path):
        task_md = read_text(task_path)

    lists = _candidate_lists(case)
    raw_candidates = []
    seen_objects = set()
    for path, items, _count in lists:
        for item in items:
            if not isinstance(item, dict):
                continue
            if id(item) in seen_objects:
                continue
            seen_objects.add(id(item))
            raw_candidates.append(item)

    if not raw_candidates and "case" in case and isinstance(case["case"], dict):
        for _path, items, _count in _walk_lists(case["case"]):
            for item in items:
                if isinstance(item, dict) and id(item) not in seen_objects:
                    seen_objects.add(id(item))
                    raw_candidates.append(item)

    # A candidate list may be a flat list of titles. Those records carry no
    # metadata, so they are kept and marked as metadata-poor instead of dropped.
    if not raw_candidates:
        raw_candidates = _string_candidates(case)

    candidates = [canonical_candidate(item, index) for index, item in enumerate(raw_candidates)]

    annotations = parse_annotations(case, candidates)
    criteria = parse_criteria(case)
    contract = parse_contract(case)

    echo = {}
    for key, value in case.items():
        if isinstance(value, (str, int, float, bool)) and len(str(value)) <= 400:
            echo[str(key)] = value
    echo["_keys"] = sorted(str(k) for k in case.keys())

    unrecognised = []
    if not candidates:
        unrecognised.append("no candidate list recognised")
    if not criteria:
        unrecognised.append("no screening criteria recognised")
    if not _research_question(case):
        unrecognised.append("no research question recognised")

    return {
        "case_id": _case_id(case, case_path),
        "case_path": case_path,
        "task_md_present": bool(task_md),
        "task_md_excerpt": task_md[:2000],
        "research_question": _research_question(case),
        "criteria": criteria,
        "candidates": candidates,
        "queries": parse_queries(case),
        "annotations": annotations,
        "declared_issues": parse_declared_issues(case),
        "contract": contract,
        "case_echo": echo,
        "candidate_lists": [{"path": path, "items": count} for path, _items, count in lists],
        "unrecognised": unrecognised,
        "raw": case,
    }
