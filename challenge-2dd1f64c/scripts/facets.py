"""Lexical evidence engine: criterion terms, explicit constraints, anchors.

The engine never decides "irrelevant" because a keyword is absent. Absence of
evidence yields `condition=unknown`, and the decision table sends unknown items
to the pending queue. `not_met` is only produced by an explicit constraint
(wrong design, wrong species, out of the year window, wrong publication type,
sample below threshold) whose value is present in the record.
"""

import math
import re

from common import (
    GENERIC_TERMS,
    NEGATION_CUES,
    clamp,
    cue_in,
    norm,
    sentences,
    tokens,
)
from parse_case import DESIGN_LEXICON, SPECIES_LEXICON

TOP_TERMS = 12


def idf_table(candidates):
    docs = []
    for cand in candidates:
        docs.append(set(tokens(cand.get("title", ""))) | set(tokens(cand.get("abstract", ""))))
    total = len(docs)
    df = {}
    for doc in docs:
        for term in doc:
            df[term] = df.get(term, 0) + 1
    table = {}
    for term, count in df.items():
        value = math.log((total + 1.0) / (count + 1.0)) + 1.0
        table[term] = round(min(value, 4.0), 4)
    return table


def _weight(term, idf):
    base = idf.get(term, 2.0)
    if term in GENERIC_TERMS:
        base *= 0.6
    return base


def weighted_terms(text, idf, limit=TOP_TERMS):
    counts = {}
    for term in tokens(text):
        counts[term] = counts.get(term, 0) + 1
    ranked = []
    unseen = []
    for term, count in counts.items():
        weight = _weight(term, idf) * (1.0 + 0.15 * (count - 1))
        if idf and term not in idf:
            # A term that no candidate mentions cannot be matched; counting it
            # would depress every coverage score for no reason.
            unseen.append((round(weight, 4), term))
            continue
        ranked.append((round(weight, 4), term))
    if not ranked:
        ranked = unseen
    ranked.sort(key=lambda row: (-row[0], row[1]))
    seen = set()
    out = []
    for weight, term in ranked:
        if term in seen:
            continue
        seen.add(term)
        out.append({"term": term, "weight": weight})
        if len(out) >= limit:
            break
    return out


def criterion_terms(criterion, idf):
    if criterion.get("_terms"):
        return criterion["_terms"]
    return weighted_terms(criterion["text"], idf)


def topic_terms(research_question, idf):
    return weighted_terms(research_question, idf, limit=14)


def _term_hits(terms, text_set):
    return [t for t in terms if t["term"] in text_set]


def _best_sentence(cand_sentences, terms):
    best = ("", -1.0)
    for sentence in cand_sentences:
        sentence_set = set(tokens(sentence))
        score = sum(t["weight"] for t in terms if t["term"] in sentence_set)
        if score > best[1]:
            best = (sentence, score)
    return best


def _negated_near(sentence, terms):
    low = norm(sentence)
    for term in terms:
        needle = term["term"]
        start = 0
        while True:
            index = low.find(needle, start)
            if index < 0:
                break
            window = low[max(0, index - 42):index]
            if any(cue in window for cue in NEGATION_CUES):
                return True
            start = index + len(needle)
    return False


def detect_design(candidate):
    text = norm(candidate.get("title", "") + " " + candidate.get("abstract", ""))
    for design in ("systematic_review", "rct", "cohort", "case_control", "cross_sectional",
                   "qualitative", "modeling", "in_vitro", "animal"):
        if any(cue_in(text, cue) for cue in DESIGN_LEXICON[design]):
            return design
    pub_type = candidate.get("publication_type", "")
    if pub_type == "review":
        return "systematic_review"
    if pub_type == "case_report":
        return "case_report"
    return "unknown"


def detect_species(candidate):
    text = norm(candidate.get("title", "") + " " + candidate.get("abstract", ""))
    animal_hit = any(cue_in(text, cue) for cue in SPECIES_LEXICON["animal"])
    cell_hit = any(cue_in(text, cue) for cue in SPECIES_LEXICON["cell"])
    human_hit = any(cue_in(text, cue) for cue in SPECIES_LEXICON["human"])
    if animal_hit and not human_hit:
        return "animal"
    if cell_hit and not human_hit:
        return "cell"
    if human_hit:
        return "human"
    if animal_hit:
        return "animal"
    return "unknown"


def _numbers_in(text):
    return [int(x) for x in re.findall(r"\b(\d{1,6})\b", norm(text))]


def sample_size(candidate):
    text = norm(candidate.get("abstract", ""))
    patterns = (
        r"\bn\s*=\s*(\d{1,6})",
        r"(\d{1,6})\s+(?:participants|patients|subjects|samples|individuals|cases|children|adults|受试者|患者|例)",
        r"(?:sample|cohort|total)\s+of\s+(\d{1,6})",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                continue
    return None


def _constraint(candidate, criterion, design, species):
    kind = criterion["kind"]
    detail = {"kind": kind}
    if kind == "year":
        window = criterion.get("year_window") or {}
        year = candidate.get("year")
        detail.update({"window": window, "year": year})
        if not year:
            return "unknown", detail
        low, high = window.get("from"), window.get("to")
        if low and year < low:
            return "not_met", detail
        if high and year > high:
            return "not_met", detail
        return "met", detail
    if kind == "design":
        wanted = criterion.get("design_terms") or []
        detail.update({"wanted": wanted, "found": design})
        if not wanted:
            return "unknown", detail
        if design == "unknown":
            return "unknown", detail
        return ("met" if design in wanted else "not_met"), detail
    if kind == "species":
        wanted = criterion.get("species_terms") or []
        detail.update({"wanted": wanted, "found": species})
        if not wanted:
            return "unknown", detail
        if species == "unknown":
            return "unknown", detail
        if "human" in wanted and species == "human":
            return "met", detail
        if "animal" in wanted and species == "animal":
            return "met", detail
        if "cell" in wanted and species == "cell":
            return "met", detail
        return "not_met", detail
    if kind == "type":
        wanted = criterion.get("type_terms") or []
        pub_type = candidate.get("publication_type", "unknown")
        detail.update({"wanted": wanted, "found": pub_type})
        if not wanted:
            return "unknown", detail
        if pub_type == "unknown":
            return "unknown", detail
        if pub_type in wanted:
            return "met", detail
        if "primary" in wanted and pub_type in ("journal_article", "preprint"):
            return "met", detail
        return "not_met", detail
    if kind == "sample":
        threshold = criterion.get("sample_threshold")
        size = sample_size(candidate)
        detail.update({"threshold": threshold, "found": size})
        if not threshold or size is None:
            return "unknown", detail
        if threshold > 0:
            return ("met" if size >= threshold else "not_met"), detail
        return ("met" if size <= abs(threshold) else "not_met"), detail
    return "unknown", detail


def evaluate_criterion(candidate, criterion, idf, design=None, species=None):
    design = design or detect_design(candidate)
    species = species or detect_species(candidate)
    terms = criterion_terms(criterion, idf)
    title = candidate.get("title", "")
    abstract = candidate.get("abstract", "")
    text_set = set(tokens(title)) | set(tokens(abstract))
    hits = _term_hits(terms, text_set)
    total_weight = sum(t["weight"] for t in terms) or 1.0
    coverage = round(sum(t["weight"] for t in hits) / total_weight, 4)

    cand_sentences = []
    if title:
        cand_sentences.append(title)
    cand_sentences.extend(sentences(abstract))
    quote, quote_score = _best_sentence(cand_sentences, terms)
    negated = _negated_near(quote, hits) if quote else False

    result = {
        "criterion_id": criterion["criterion_id"],
        "polarity": criterion["polarity"],
        "kind": criterion["kind"],
        "condition": "unknown",
        "basis": "text",
        "coverage": coverage,
        "matched_terms": [t["term"] for t in hits][:8],
        "quote": quote if hits else "",
        "negated": negated,
        "constraint": None,
        "note": "",
    }

    if criterion["kind"] != "topic":
        kinds = criterion.get("kinds") or [criterion["kind"]]
        details = {}
        conditions = {}
        for kind in kinds:
            probe = dict(criterion)
            probe["kind"] = kind
            condition, detail = _constraint(candidate, probe, design, species)
            conditions[kind] = condition
            details[kind] = detail
        if criterion.get("polarity") == "exclusion":
            # An exclusion clause lists alternative grounds: any one met is
            # enough to exclude.
            if any(value == "met" for value in conditions.values()):
                condition = "met"
            elif conditions and all(value == "not_met" for value in conditions.values()):
                condition = "not_met"
            else:
                condition = "unknown"
        else:
            if any(value == "not_met" for value in conditions.values()):
                condition = "not_met"
            elif conditions and all(value == "met" for value in conditions.values()):
                condition = "met"
            else:
                condition = "unknown"
        result["basis"] = "constraint"
        result["constraint"] = details
        if condition == "unknown" and (coverage >= 0.55 or any(
            t["weight"] >= 0.5 * total_weight for t in hits
        )) and not negated:
            condition = "met"
            result["basis"] = "constraint+text"
        result["condition"] = condition
        result["note"] = "explicit constraint from record metadata" if condition != "unknown" else "constraint value not present in record"
        return result

    core_hits = [t for t in terms[:2] if t["term"] in text_set]
    dominant = any(t["weight"] >= 0.5 * total_weight for t in hits)
    if (coverage >= 0.55 or dominant) and core_hits and not negated:
        result["condition"] = "met"
        result["note"] = "text coverage %.2f with core term" % coverage
    elif coverage >= 0.55 and negated:
        result["condition"] = "unknown"
        result["note"] = "matched terms appear under negation; needs reading"
    elif coverage >= 0.30:
        result["condition"] = "unknown"
        result["note"] = "partial text coverage %.2f" % coverage
    else:
        result["condition"] = "unknown"
        result["note"] = "no supporting sentence above threshold"
    return result


def topic_coverage(candidate, terms):
    title_set = set(tokens(candidate.get("title", "")))
    abstract_set = set(tokens(candidate.get("abstract", "")))
    total = sum(t["weight"] for t in terms) or 1.0
    score = 0.0
    for term in terms:
        if term["term"] in title_set:
            score += term["weight"]
        elif term["term"] in abstract_set:
            score += term["weight"] * 1.15
    return round(clamp(score / total), 4)


def combined_coverage(candidate, research_terms, criterion_term_lists):
    pool = list(research_terms)
    for terms in criterion_term_lists:
        pool.extend(terms)
    dedup = {}
    for term in pool:
        key = term["term"]
        if key not in dedup or term["weight"] > dedup[key]["weight"]:
            dedup[key] = term
    return topic_coverage(candidate, list(dedup.values()))


def metadata_gaps(candidate):
    gaps = []
    if not candidate.get("title"):
        gaps.append("title")
    if not candidate.get("abstract"):
        gaps.append("abstract")
    if not candidate.get("year"):
        gaps.append("year")
    if not candidate.get("authors"):
        gaps.append("authors")
    if not candidate.get("doi") and not candidate.get("pmid"):
        gaps.append("identifier")
    if candidate.get("venue") in ("", "unknown"):
        gaps.append("venue")
    return gaps
