"""Turn criterion evaluations into a per-candidate judgment.

The rule table below is the contract: every tier comes from a named rule, so a
reviewer can disagree with a decision without having to guess how it was made.

Decision order (first match wins):
  R8  editorial / erratum / retraction record          -> exclude
  R1  an exclusion criterion is explicitly met          -> exclude
  R2  an inclusion constraint is explicitly not met     -> exclude
  R6  reviewer opinions conflict, or rule and opinion disagree -> pending
  R3  no abstract, so relevance cannot be read          -> pending
  R4  every inclusion criterion met, at least one       -> keep
  R5  inclusion criteria exist but some are unresolved  -> pending
  R7  no criteria at all: research-question coverage    -> keep / pending
"""

from common import clamp, norm, quote_in, round2
from facets import (
    detect_design,
    detect_species,
    evaluate_criterion,
    metadata_gaps,
    topic_coverage,
)

RULES = {
    "R1": "an exclusion criterion is explicitly met",
    "R2": "an inclusion constraint is explicitly not met",
    "R3": "no abstract, relevance cannot be read from the record",
    "R4": "all inclusion criteria are met and none is unresolved",
    "R5": "at least one inclusion criterion is unresolved",
    "R6": "reviewer opinions conflict or contradict the rule outcome",
    "R7": "no criteria supplied: research-question coverage decides",
    "R8": "record is not a research report (editorial, erratum, retraction)",
}


def _quote_ok(quote, candidate):
    if not quote:
        return False
    return quote_in(quote, candidate.get("title", "")) or quote_in(quote, candidate.get("abstract", ""))


def _annotation_block(candidate, annotations):
    labels = annotations.get(candidate["candidate_id"]) or {}
    clean = {str(k): v for k, v in labels.items() if v in ("keep", "pending", "exclude")}
    values = list(clean.values())
    state = "none"
    majority = ""
    if values:
        counts = {}
        for value in values:
            counts[value] = counts.get(value, 0) + 1
        ordered = sorted(counts.items(), key=lambda row: (-row[1], row[0]))
        majority = ordered[0][0]
        if len(counts) == 1:
            state = "unanimous"
        elif ordered[0][1] == ordered[1][1]:
            state = "conflict"
        else:
            state = "majority"
    return {"labels": clean, "state": state, "majority": majority}


def _base_confidence(hits, candidate, gaps):
    value = 0.50
    inclusion = [h for h in hits if h["polarity"] == "inclusion"]
    met = [h for h in inclusion if h["condition"] == "met"]
    unknown = [h for h in inclusion if h["condition"] == "unknown"]
    verified = [h for h in hits if h.get("quote_verified")]
    if inclusion and not unknown and met:
        value += 0.18
    elif met:
        value += 0.08
    if verified:
        value += 0.06
    if gaps:
        value -= min(0.18, 0.035 * len(gaps))
    if not candidate.get("abstract"):
        value -= 0.12
    return value


def judge_candidate(case, candidate, idf, annotations=None):
    annotations = annotations or {}
    criteria = case["criteria"]
    design = detect_design(candidate)
    species = detect_species(candidate)
    research_terms = case.get("_research_terms") or []

    hits = []
    for criterion in criteria:
        hit = evaluate_criterion(candidate, criterion, idf, design=design, species=species)
        hit["quote_verified"] = _quote_ok(hit.get("quote"), candidate)
        if hit.get("quote") and not hit["quote_verified"]:
            # A quote that cannot be found in the record is withdrawn rather
            # than shown to a reviewer who would fail to locate it.
            hit["anchor_rejected"] = True
            hit["quote"] = ""
            if hit["condition"] == "met":
                hit["condition"] = "unknown"
        hits.append(hit)

    inclusion = [h for h in hits if h["polarity"] == "inclusion"]
    exclusion = [h for h in hits if h["polarity"] == "exclusion"]
    failed_constraints = [h for h in inclusion if h["condition"] == "not_met" and h["kind"] != "topic"]
    exclusion_met = [h for h in exclusion if h["condition"] == "met"]
    unknown = [h for h in inclusion if h["condition"] == "unknown"]
    met = [h for h in inclusion if h["condition"] == "met"]

    gaps = metadata_gaps(candidate)
    annotation = _annotation_block(candidate, annotations)
    pub_type = candidate.get("publication_type", "unknown")

    tier, rule, reason = "pending", "R5", ""
    if pub_type in ("editorial", "erratum", "protocol") or "retract" in norm(candidate.get("title", "")):
        tier, rule = "exclude", "R8"
        reason = "record type is %s, not a completed research report" % pub_type
    elif exclusion_met:
        tier, rule = "exclude", "R1"
        reason = "exclusion criterion %s met: %s" % (
            exclusion_met[0]["criterion_id"], exclusion_met[0].get("note") or "explicit condition",
        )
    elif failed_constraints:
        tier, rule = "exclude", "R2"
        reason = "inclusion constraint %s not met (%s)" % (
            failed_constraints[0]["criterion_id"],
            failed_constraints[0].get("constraint") or failed_constraints[0].get("note"),
        )
    elif annotation["state"] == "conflict":
        tier, rule = "pending", "R6"
        reason = "reviewer opinions conflict (%s)" % ", ".join(
            "%s=%s" % (k, v) for k, v in sorted(annotation["labels"].items())
        )
    elif not candidate.get("abstract"):
        tier, rule = "pending", "R3"
        reason = "no abstract in the record; relevance cannot be read"
    elif inclusion and not unknown and met:
        tier, rule = "keep", "R4"
        reason = "all %d inclusion criteria met" % len(inclusion)
    elif inclusion:
        tier, rule = "pending", "R5"
        reason = "%d of %d inclusion criteria unresolved" % (len(unknown), len(inclusion))
    else:
        coverage = topic_coverage(candidate, research_terms) if research_terms else 0.0
        if coverage >= 0.55:
            tier, rule = "keep", "R7"
            reason = "no criteria supplied; research-question coverage %.2f" % coverage
        else:
            tier, rule = "pending", "R7"
            reason = "no criteria supplied; coverage %.2f below the keep threshold" % coverage

    # Reviewer opinions are evidence about the record, not ground truth. When a
    # clear majority contradicts the rule outcome, the item is escalated instead
    # of being silently overridden.
    if annotation["state"] in ("unanimous", "majority") and annotation["majority"]:
        if annotation["majority"] != tier:
            rule_tier = tier
            tier = "pending"
            rule = "R6"
            reason = "rule said %s but reviewer majority says %s" % (rule_tier, annotation["majority"])

    if tier == "keep":
        relevance = "direct"
    elif tier == "exclude":
        relevance = "irrelevant"
    else:
        coverage = topic_coverage(candidate, research_terms) if research_terms else 0.0
        relevance = "indirect" if coverage >= 0.30 else "undetermined"

    confidence = _base_confidence(hits, candidate, gaps)
    if annotation["state"] == "conflict":
        confidence = min(confidence, 0.45)
    if annotation["state"] in ("unanimous", "majority") and annotation["majority"] == tier:
        confidence += 0.05
    if rule in ("R3", "R6"):
        confidence = min(confidence, 0.55)
    confidence = round2(clamp(confidence, 0.20, 0.95))

    review_question = ""
    if tier == "pending":
        if rule == "R3":
            review_question = "Retrieve the abstract or screen the full text: does %s study the stated question?" % candidate["candidate_id"]
        elif rule == "R6":
            review_question = "Two reviewers disagree on %s; which label holds and why?" % candidate["candidate_id"]
        else:
            unresolved = ", ".join(h["criterion_id"] for h in unknown) or "criteria"
            review_question = "Resolve %s for %s from the full text." % (unresolved, candidate["candidate_id"])

    return {
        "candidate_id": candidate["candidate_id"],
        "tier": tier,
        "relevance": relevance,
        "rule": rule,
        "rule_text": RULES[rule],
        "reason": reason,
        "criteria_hits": hits,
        "criteria_summary": {
            "inclusion_total": len(inclusion),
            "inclusion_met": len(met),
            "inclusion_failed": len(failed_constraints),
            "inclusion_unknown": len(unknown),
            "exclusion_total": len(exclusion),
            "exclusion_met": len(exclusion_met),
        },
        "metadata_gaps": gaps,
        "annotation": annotation,
        "confidence": confidence,
        "confidence_basis": _confidence_basis(hits, gaps, annotation),
        "review_question": review_question,
        "design": design,
        "species": species,
        "evidence_role": pub_type,
        "topic_coverage": round2(topic_coverage(candidate, research_terms)) if research_terms else None,
    }


def _confidence_basis(hits, gaps, annotation):
    basis = []
    verified = [h["criterion_id"] for h in hits if h.get("quote_verified")]
    unknown = [h["criterion_id"] for h in hits if h["condition"] == "unknown"]
    if verified:
        basis.append("verbatim quote verified for %s" % ", ".join(verified[:4]))
    if unknown:
        basis.append("unresolved criteria: %s" % ", ".join(unknown[:4]))
    if gaps:
        basis.append("metadata gaps: %s" % ", ".join(gaps))
    if annotation.get("state") not in ("none", ""):
        basis.append("reviewer opinions: %s" % annotation["state"])
    if not basis:
        basis.append("text coverage only")
    return basis


def apply_overrides(judgments, overrides, candidates):
    """Apply reviewer-supplied semantic overrides with quote verification.

    An override may change the tier only when it names a real candidate and
    supplies a quote that exists in that record. Everything else is rejected
    and recorded, never silently dropped.
    """
    problems = []
    by_id = {j["candidate_id"]: j for j in judgments}
    cand_by_id = {c["candidate_id"]: c for c in candidates}
    allowed = ("keep", "pending", "exclude")
    rows = overrides.get("decisions") if isinstance(overrides, dict) else overrides
    if not isinstance(rows, list):
        return problems
    for row in rows:
        if not isinstance(row, dict):
            problems.append("override is not an object")
            continue
        cid = str(row.get("candidate_id") or "")
        tier = str(row.get("tier") or "")
        quote = str(row.get("quote") or "")
        if cid not in by_id:
            problems.append("override for unknown candidate %s" % cid)
            continue
        if tier not in allowed:
            problems.append("override for %s has invalid tier %s" % (cid, tier))
            continue
        if not _quote_ok(quote, cand_by_id[cid]):
            problems.append("override for %s rejected: quote not found in record" % cid)
            continue
        judgment = by_id[cid]
        judgment["rule_tier"] = judgment["tier"]
        judgment["tier"] = tier
        judgment["rule"] = "M1"
        judgment["rule_text"] = "model semantic review with a verified quote"
        judgment["reason"] = str(row.get("reason") or "model review overrode the rule outcome")
        judgment["confidence"] = round2(clamp(float(row.get("confidence") or 0.7), 0.2, 0.95))
        judgment["confidence_basis"] = ["model review", "quote verified: %s" % quote[:90]]
        judgment["override"] = {"tier": tier, "quote": quote, "source": "agent"}
        if tier == "keep":
            judgment["relevance"] = "direct"
        elif tier == "exclude":
            judgment["relevance"] = "irrelevant"
        else:
            judgment["relevance"] = "indirect"
            judgment["review_question"] = str(row.get("review_question") or "Confirm %s against the full text." % cid)
    return problems
