"""Deterministic scoring, ordering and cut-off.

The model never writes the order. Every score below is a fixed function of the
judgment and the record, rounded to two decimals, with a fixed tie-break key.
Running the same input twice therefore produces byte-identical output.
"""

import math

from common import clamp, round2
from facets import topic_coverage

WEIGHTS = {
    "criteria": 0.20,
    "topic": 0.20,
    "evidence": 0.20,
    "metadata": 0.20,
    "recency": 0.20,
}

CONSTRAINT_KINDS = ("year", "design", "species", "type", "sample")

ROLE_ORDER = {
    "journal_article": 0,
    "review": 1,
    "preprint": 2,
    "protocol": 3,
    "conference_abstract": 4,
    "case_report": 5,
    "unknown": 6,
    "editorial": 7,
    "erratum": 8,
}


def _criterion_weight(hit):
    return 1.3 if hit.get("kind") in CONSTRAINT_KINDS else 1.0


def criteria_score(judgment):
    hits = judgment.get("criteria_hits") or []
    inclusion = [h for h in hits if h["polarity"] == "inclusion"]
    if not inclusion:
        return None
    total = sum(_criterion_weight(h) for h in inclusion)
    earned = 0.0
    for hit in inclusion:
        weight = _criterion_weight(hit)
        if hit["condition"] == "met":
            earned += weight
        elif hit["condition"] == "unknown":
            earned += weight * 0.45 * clamp(hit.get("coverage") or 0.0)
    return round2(earned / total) if total else None


def evidence_score(judgment):
    hits = judgment.get("criteria_hits") or []
    with_quote = [h for h in hits if h.get("quote_verified")]
    ratio = len(with_quote) / float(len(hits)) if hits else 0.0
    base = 0.5 + 0.5 * ratio
    if not judgment.get("metadata_gaps"):
        base += 0.1
    return round2(clamp(base))


def metadata_score(candidate):
    total = 6.0
    present = 0
    for key in ("title", "abstract", "year", "authors", "venue"):
        if candidate.get(key):
            present += 1
    if candidate.get("doi") or candidate.get("pmid"):
        present += 1
    return round2(present / total)


def recency_score(candidate, case, year_window=None, max_year=None):
    year = candidate.get("year")
    if not year:
        return 0.35
    if year_window:
        low, high = year_window.get("from"), year_window.get("to")
        if (low and year < low) or (high and year > high):
            return 0.0
        return 1.0
    if not max_year:
        return 0.7
    gap = max_year - year
    if gap <= 5:
        return 1.0
    if gap <= 10:
        return 0.8
    if gap <= 20:
        return 0.55
    return 0.35


def _year_window(case):
    for criterion in case.get("criteria") or []:
        if criterion.get("kind") == "year" and criterion.get("year_window"):
            return criterion["year_window"]
    return None


def score_candidate(judgment, candidate, case, max_year):
    criteria = criteria_score(judgment)
    topic = topic_coverage(candidate, case.get("_research_terms") or []) if case.get("_research_terms") else 0.0
    if criteria is None:
        criteria = topic
    components = {
        "criteria": round2(criteria),
        "topic": round2(topic),
        "evidence": evidence_score(judgment),
        "metadata": metadata_score(candidate),
        "recency": round2(recency_score(candidate, case, _year_window(case), max_year)),
    }
    base = sum(WEIGHTS[key] * components[key] for key in WEIGHTS)
    penalty = 0.0
    role = candidate.get("publication_type") or "unknown"
    if role == "preprint":
        penalty += 3.0
    elif role == "protocol":
        penalty += 8.0
    elif role in ("editorial", "erratum"):
        penalty += 30.0
    elif role == "unknown":
        penalty += 2.0
    if judgment.get("tier") == "pending":
        penalty += 2.0
    confidence = float(judgment.get("confidence") or 0.5)
    value = base * 100.0 * (0.85 + 0.15 * confidence) - penalty
    return {
        "score": round2(clamp(value, 0.0, 100.0)),
        "components": components,
        "penalty": round2(penalty),
        "weights": dict(WEIGHTS),
    }


def tie_key(row):
    """Fixed tie-break: score, year, role, confidence, candidate id."""
    return (
        -row["score"],
        -(row["year"] or 0),
        ROLE_ORDER.get(row["evidence_role"], 9),
        -row["confidence"],
        row["candidate_id"],
    )


def rank(judgments, candidates, case):
    by_id = {c["candidate_id"]: c for c in candidates}
    max_year = max([c["year"] for c in candidates if c.get("year")] or [0])
    rows = []
    for judgment in judgments:
        candidate = by_id[judgment["candidate_id"]]
        scored = score_candidate(judgment, candidate, case, max_year)
        rows.append({
            "candidate_id": judgment["candidate_id"],
            "tier": judgment["tier"],
            "relevance": judgment["relevance"],
            "score": scored["score"],
            "components": scored["components"],
            "penalty": scored["penalty"],
            "year": candidate.get("year"),
            "evidence_role": candidate.get("publication_type") or "unknown",
            "confidence": judgment["confidence"],
            "metadata_gaps": judgment["metadata_gaps"],
            "title": candidate.get("title", ""),
            "counted": judgment.get("group_counted", True),
        })

    # A suppressed version stays visible in `candidates` but never takes a slot
    # in the reading order: the preferred record already represents that work.
    ordered = sorted([r for r in rows if r["tier"] in ("keep", "pending") and r["counted"]], key=tie_key)
    position = 0
    tier_position = {"keep": 0, "pending": 0}
    for row in ordered:
        position += 1
        row["rank"] = position
        tier_position[row["tier"]] += 1
        row["rank_in_tier"] = tier_position[row["tier"]]

    total = len(candidates)
    k = min(20, max(5, int(math.ceil(0.2 * total)))) if total else 0
    k = min(k, len(ordered))
    return {
        "ranked": ordered,
        "excluded": sorted([r for r in rows if r["tier"] == "exclude"], key=tie_key),
        "k": k,
        "k_ids": [row["candidate_id"] for row in ordered[:k]],
        "beyond_k": max(0, len(ordered) - k),
        "max_year": max_year,
        "weights": dict(WEIGHTS),
    }
