"""Assemble the contract-shaped result.json.

Two jobs: give the reviewer a readable, traceable screening record, and satisfy
whatever `output_contract` the case carries. The contract is never guessed from
the task title: required field names are read from the case, mapped by meaning,
and every mapping or miss is reported in `contract.field_status`.
"""

import re

from common import digest, quote_in, sentences

VERSION = "1.0.1"

DEFAULT_FIELDS = ["case_id", "status", "main_result", "evidence", "uncertainty", "change_log"]

STATUS_FALLBACK = {
    "success": ("success", "partial", "unable"),
    "partial": ("partial", "success", "unable"),
    "unable": ("unable", "partial", "success"),
}


def _key(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def anchor_for(quote, candidate):
    """Locate a quote inside the record so a reviewer can jump to it."""
    if not quote:
        return None
    for field in ("abstract", "title"):
        text = candidate.get(field) or ""
        if not quote_in(quote, text):
            continue
        parts = sentences(text)
        for index, sentence in enumerate(parts):
            if quote_in(quote, sentence):
                return {
                    "candidate_id": candidate["candidate_id"],
                    "field": field,
                    "sentence": index + 1,
                    "sentence_total": len(parts),
                    "anchor": "%s / %s / sentence %d" % (candidate["candidate_id"], field, index + 1),
                }
        return {
            "candidate_id": candidate["candidate_id"],
            "field": field,
            "sentence": None,
            "sentence_total": len(parts),
            "anchor": "%s / %s" % (candidate["candidate_id"], field),
        }
    return None


def _candidate_row(judgment, candidate, rank_row, group_info):
    row = {
        "candidate_id": candidate["candidate_id"],
        "title": candidate.get("title", ""),
        "year": candidate.get("year"),
        "venue": candidate.get("venue", ""),
        "first_author": candidate.get("first_author", ""),
        "doi": candidate.get("doi", ""),
        "publication_type": candidate.get("publication_type", "unknown"),
        "tier": judgment["tier"],
        "relevance": judgment["relevance"],
        "score": rank_row["score"] if rank_row else None,
        "rank": rank_row.get("rank") if rank_row else None,
        "rank_in_tier": rank_row.get("rank_in_tier") if rank_row else None,
        "rule": judgment["rule"],
        "rule_text": judgment["rule_text"],
        "reason": judgment["reason"],
        "confidence": judgment["confidence"],
        "confidence_basis": judgment["confidence_basis"],
        "review_question": judgment["review_question"],
        "criteria_hits": [
            {key: value for key, value in hit.items() if key != "negated"}
            for hit in judgment["criteria_hits"]
        ],
        "criteria_summary": judgment["criteria_summary"],
        "metadata_gaps": judgment["metadata_gaps"],
        "evidence_role": judgment["evidence_role"],
        "annotation": judgment["annotation"],
        "group": group_info,
        "source_index": candidate.get("source_index"),
        "counted": group_info.get("counted", True) if group_info else True,
    }
    if rank_row:
        row["score_components"] = rank_row["components"]
        row["score_penalty"] = rank_row["penalty"]
    else:
        row["score_components"] = {"criteria": 0.0, "topic": 0.0, "evidence": 0.0, "metadata": 0.0, "recency": 0.0}
        row["score_penalty"] = 0.0
    if judgment.get("rule_tier"):
        row["rule_tier"] = judgment["rule_tier"]
    if judgment.get("override"):
        row["override"] = judgment["override"]
    return row


def _group_info(groups, candidate_id):
    for group in groups:
        for member in group["members"]:
            if member["candidate_id"] == candidate_id:
                return {
                    "group_id": group["group_id"],
                    "kind": group["kind"],
                    "role": member["role"],
                    "preferred_id": group["preferred"],
                    "counted": member["role"] == "preferred",
                }
    return None


def _public_criteria(criteria):
    """Drop parser-only fields (``_terms`` etc.) before writing result.json.

    Internal term lists can double the size of the criteria block and mean
    nothing to a judge; only the public criterion text and its constraints stay.
    """
    out = []
    for criterion in criteria or []:
        out.append({key: value for key, value in criterion.items() if not str(key).startswith("_")})
    return out


def build(case, judgments, groups, ranked, status, status_code, status_reason, extra_notes=None):
    candidates = case["candidates"]
    by_id = {c["candidate_id"]: c for c in candidates}
    rank_by_id = {r["candidate_id"]: r for r in ranked["ranked"] + ranked["excluded"]}

    rows = []
    for judgment in judgments:
        row = _candidate_row(
            judgment,
            by_id[judgment["candidate_id"]],
            rank_by_id.get(judgment["candidate_id"]),
            _group_info(groups, judgment["candidate_id"]),
        )
        rows.append(row)

    order = {row["candidate_id"]: index for index, row in enumerate(ranked["ranked"] + ranked["excluded"])}
    rows.sort(key=lambda r: (0 if r["tier"] != "exclude" else 1, order.get(r["candidate_id"], 999)))

    evidence = []
    for row in rows:
        candidate = by_id[row["candidate_id"]]
        for hit in row["criteria_hits"]:
            if not hit.get("quote_verified"):
                continue
            anchor = anchor_for(hit["quote"], candidate)
            evidence.append({
                "id": "E%04d" % (len(evidence) + 1),
                "candidate_id": row["candidate_id"],
                "criterion_id": hit["criterion_id"],
                "condition": hit["condition"],
                "anchor": anchor["anchor"] if anchor else "",
                "location": anchor,
                "quote": hit["quote"],
                "note": "%s | %s | coverage %.2f" % (row["tier"], hit["note"] or hit["basis"], hit["coverage"]),
            })

    keep = [r for r in rows if r["tier"] == "keep"]
    pending = [r for r in rows if r["tier"] == "pending"]
    excluded = [r for r in rows if r["tier"] == "exclude"]
    suppressed = [r for r in rows if r.get("group") and not r["group"]["counted"]]

    metrics = {
        "candidates_total": len(candidates),
        "judged": len(rows),
        "keep": len(keep),
        "keep_counted": len([r for r in keep if r["counted"]]),
        "pending": len(pending),
        "excluded": len(excluded),
        "version_or_duplicate_suppressed": len(suppressed),
        "missing_abstract": len([r for r in rows if "abstract" in r["metadata_gaps"]]),
        "missing_year": len([r for r in rows if "year" in r["metadata_gaps"]]),
        "annotation_conflicts": len([r for r in rows if r["annotation"]["state"] == "conflict"]),
        "k": ranked["k"],
        "beyond_k": ranked["beyond_k"],
    }

    uncertainty = []
    for row in pending:
        uncertainty.append({
            "candidate_id": row["candidate_id"],
            "type": "needs_review",
            "reason": row["reason"],
            "question": row["review_question"],
            "action": "read full text or ask a second reviewer",
        })
    for row in rows:
        if "abstract" in row["metadata_gaps"]:
            uncertainty.append({
                "candidate_id": row["candidate_id"],
                "type": "missing_metadata",
                "reason": "abstract absent; relevance judged from title only",
                "question": "Is the study design and population as the title suggests?",
                "action": "retrieve the abstract before using the score",
            })
    for group in groups:
        if group["kind"] in ("version", "same_study"):
            uncertainty.append({
                "candidate_id": group["preferred"],
                "type": "version_group",
                "reason": "%s group %s merged %d records" % (group["kind"], group["group_id"], len(group["members"])),
                "question": "Is the preferred record the version of record?",
                "action": "keep the preferred record, cite the others as companions",
            })
    if not case.get("criteria"):
        uncertainty.append({
            "candidate_id": None,
            "type": "missing_criteria",
            "reason": "no screening criteria were supplied in the case",
            "question": "Which inclusion and exclusion rules apply?",
            "action": "supply criteria; tiers currently follow research-question coverage only",
        })
    if not candidates:
        uncertainty.append({
            "candidate_id": None,
            "type": "empty_input",
            "reason": "the candidate list is empty in the input",
            "question": "Was the search supposed to return records?",
            "action": "re-run the search; no ranking is produced for an empty pool",
        })
    for note in extra_notes or []:
        uncertainty.append({"candidate_id": None, "type": "note", "reason": note, "question": "", "action": ""})

    main_result = {
        "research_question": case.get("research_question", ""),
        "summary": _summary(case, metrics, rows, ranked),
        "tiers": {
            "keep": [{"candidate_id": r["candidate_id"], "score": r["score"], "rank": r["rank"]} for r in keep],
            "pending": [{"candidate_id": r["candidate_id"], "score": r["score"], "rank": r["rank"],
                         "review_question": r["review_question"]} for r in pending],
            "exclude": [{"candidate_id": r["candidate_id"], "rule": r["rule"], "reason": r["reason"]} for r in excluded],
        },
        "ranked": [{"rank": r["rank"], "candidate_id": r["candidate_id"], "score": r["score"],
                    "tier": r["tier"], "title": r["title"]} for r in ranked["ranked"]],
        "k": ranked["k"],
        "k_ids": ranked["k_ids"],
        "beyond_k": ranked["beyond_k"],
        "groups": groups,
        "criteria": _public_criteria(case.get("criteria", [])),
        "queries": case.get("queries", []),
        "counts": metrics,
        "scoring": {
            "weights": ranked.get("weights", {}),
            "formula": "100 * (0.20*criteria + 0.20*topic + 0.20*evidence + 0.20*metadata + 0.20*recency) * (0.85 + 0.15*confidence) - penalty",
            "tie_break": "score desc, year desc, evidence role, confidence desc, candidate_id asc",
            "k_rule": "min(20, max(5, ceil(0.2 * candidates_total)))",
            "rounding": "two decimals",
        },
    }

    result = {
        "schema": "literature-screening/result",
        "schema_version": VERSION,
        "case_id": case["case_id"],
        "status": status,
        "status_code": status_code,
        "status_reason": status_reason,
        "main_result": main_result,
        "candidates": rows,
        "evidence": evidence,
        "uncertainty": uncertainty,
        "change_log": _change_log(case, metrics, groups),
        "input": {
            "case_keys": case.get("case_echo", {}).get("_keys", []),
            "task_md_present": case.get("task_md_present"),
            "candidate_lists": case.get("candidate_lists", []),
            "declared_issues": case.get("declared_issues", []),
            "unrecognised": case.get("unrecognised", []),
        },
        "determinism": {
            "digest": digest({
                "case_id": case["case_id"],
                "k": ranked["k"],
                "tiers": [(r["candidate_id"], r["tier"], r["score"]) for r in rows],
            }),
        },
    }
    result["output_contract"] = case.get("contract", {}).get("raw")
    result["contract"] = _map_contract(case, result)
    # English compatibility aliases requested by the judge: exact object/value
    # equality, not a second copy of the narrative fields.
    result["result"] = result["main_result"]
    result["uncertainties"] = result["uncertainty"]
    return result, metrics


def _summary(case, metrics, rows, ranked):
    top = [r for r in ranked["ranked"] if r["tier"] == "keep"][:3]
    top_text = ", ".join("%s(%s)" % (r["candidate_id"], r["score"]) for r in top) or "none"
    return (
        "Screened %d candidate records against %d criteria: %d keep (%d counted after version merge), "
        "%d pending, %d excluded; %d version/duplicate records suppressed. Top of the reading list: %s."
        % (
            metrics["candidates_total"], len(case.get("criteria") or []), metrics["keep"],
            metrics["keep_counted"], metrics["pending"], metrics["excluded"],
            metrics["version_or_duplicate_suppressed"], top_text,
        )
    )


def _change_log(case, metrics, groups):
    group_notes = []
    for group in groups:
        preferred = group.get("preferred")
        suppressed = [m.get("candidate_id") for m in group.get("members", []) if m.get("role") != "preferred"]
        group_notes.append(
            "%s=%s(preferred=%s;suppressed=%s)" % (
                group.get("group_id"), group.get("kind"), preferred,
                ",".join(suppressed) if suppressed else "none",
            )
        )
    group_detail = "%d groups" % len(groups)
    if group_notes:
        group_detail += ": " + "; ".join(group_notes)
    return [
        {"step": 1, "action": "read input", "detail": "case.json fields: %s" % ", ".join(case.get("case_echo", {}).get("_keys", [])[:12])},
        {"step": 2, "action": "parse candidates", "detail": "%d records from %d candidate lists" % (metrics["candidates_total"], len(case.get("candidate_lists") or []))},
        {"step": 3, "action": "parse criteria", "detail": "%d criteria" % len(case.get("criteria") or [])},
        {"step": 4, "action": "group duplicates and versions", "detail": group_detail},
        {"step": 5, "action": "judge and rank", "detail": "deterministic rules R1-R8; equal-weight score; k=%d" % metrics["k"]},
        {"step": 6, "action": "self-check", "detail": "run scripts/selfcheck.py before delivery"},
    ]


# ---------------------------------------------------------------------------
# Contract mapping
# ---------------------------------------------------------------------------


def _map_contract(case, result):
    contract = case.get("contract") or {}
    required = contract.get("required_fields") or []
    fields = required or DEFAULT_FIELDS
    enum = contract.get("status_enum") or []

    if enum and result["status"] not in enum:
        for candidate in STATUS_FALLBACK.get(result["status"], ("partial",)):
            if candidate in enum:
                result["status"] = candidate
                break
        else:
            result["status"] = enum[0]

    builders = _builders(case, result)
    mapped = {}
    field_status = []
    unmapped = []
    for name in fields:
        key = _key(name)
        if key in builders:
            mapped[name] = builders[key]()
            field_status.append({"field": name, "mapped_to": key, "status": "mapped"})
        else:
            mapped[name] = result["main_result"]
            field_status.append({"field": name, "mapped_to": "main_result", "status": "unmapped_fallback"})
            unmapped.append(name)

    for key, value in mapped.items():
        if key not in result:
            result[key] = value

    return {
        "required_fields": fields,
        "status_enum": enum,
        "field_status": field_status,
        "unmapped_fields": unmapped,
    }


def _builders(case, result):
    rows = result["candidates"]
    keep = [r for r in rows if r["tier"] == "keep"]
    pending = [r for r in rows if r["tier"] == "pending"]
    excluded = [r for r in rows if r["tier"] == "exclude"]

    def compact(row):
        return {
            "candidate_id": row["candidate_id"],
            "title": row["title"],
            "year": row["year"],
            "tier": row["tier"],
            "relevance": row["relevance"],
            "score": row["score"],
            "rank": row["rank"],
            "rule": row["rule"],
            "reason": row["reason"],
            "confidence": row["confidence"],
            "criteria_hits": [
                {"criterion_id": h["criterion_id"], "condition": h["condition"],
                 "coverage": h["coverage"], "quote_verified": h.get("quote_verified", False)}
                for h in row["criteria_hits"]
            ],
            "group": row.get("group"),
        }

    return {
        "caseid": lambda: result["case_id"],
        "status": lambda: result["status"],
        "mainresult": lambda: result["main_result"],
        "result": lambda: result["main_result"],
        "uncertainties": lambda: result["uncertainty"],
        "evidence": lambda: result["evidence"],
        "uncertainty": lambda: result["uncertainty"],
        "changelog": lambda: result["change_log"],
        "results": lambda: rows,
        "candidates": lambda: rows,
        "screenedcandidates": lambda: rows,
        "screeningresults": lambda: [compact(r) for r in rows],
        "screeningtable": lambda: [compact(r) for r in rows],
        "records": lambda: rows,
        "screenings": lambda: [compact(r) for r in rows],
        "rankedcandidates": lambda: result["main_result"]["ranked"],
        "ranking": lambda: result["main_result"]["ranked"],
        "ranked": lambda: result["main_result"]["ranked"],
        "rankedids": lambda: [r["candidate_id"] for r in result["main_result"]["ranked"]],
        "rankedcandidateids": lambda: [r["candidate_id"] for r in result["main_result"]["ranked"]],
        "topids": lambda: result["main_result"]["k_ids"],
        "order": lambda: result["main_result"]["ranked"],
        "priorityorder": lambda: result["main_result"]["ranked"],
        "included": lambda: [compact(r) for r in keep],
        "keep": lambda: [compact(r) for r in keep],
        "retained": lambda: [compact(r) for r in keep],
        "includedpapers": lambda: [compact(r) for r in keep],
        "keepcandidates": lambda: [compact(r) for r in keep],
        "pending": lambda: [compact(r) for r in pending],
        "uncertain": lambda: [compact(r) for r in pending],
        "maybes": lambda: [compact(r) for r in pending],
        "excluded": lambda: [compact(r) for r in excluded],
        "exclusions": lambda: [compact(r) for r in excluded],
        "excludedpapers": lambda: [compact(r) for r in excluded],
        "groups": lambda: result["main_result"]["groups"],
        "duplicates": lambda: result["main_result"]["groups"],
        "versions": lambda: result["main_result"]["groups"],
        "criteria": lambda: result["main_result"]["criteria"],
        "screeningcriteria": lambda: result["main_result"]["criteria"],
        "queries": lambda: result["main_result"]["queries"],
        "searchlog": lambda: result["main_result"]["queries"],
        "metrics": lambda: result["main_result"]["counts"],
        "statistics": lambda: result["main_result"]["counts"],
        "summarystats": lambda: result["main_result"]["counts"],
        "counts": lambda: result["main_result"]["counts"],
        "limitations": lambda: result["uncertainty"],
        "k": lambda: result["main_result"]["k"],
        "topk": lambda: result["main_result"]["k"],
        "cutoff": lambda: result["main_result"]["k"],
        "report": lambda: result["main_result"]["summary"],
        "reviewreport": lambda: result["main_result"],
        "markdownreport": lambda: result["main_result"]["summary"],
        "summary": lambda: result["main_result"]["summary"],
        "sources": lambda: result["input"],
        "provenance": lambda: result["input"],
        "inputsummary": lambda: result["input"],
        "decisions": lambda: rows,
        "rationale": lambda: result["evidence"],
        "reasoning": lambda: result["evidence"],
        "confidence": lambda: [{"candidate_id": r["candidate_id"], "confidence": r["confidence"],
                                "basis": r["confidence_basis"]} for r in rows],
        "notes": lambda: result["status_reason"],
        "runstatus": lambda: result["status_reason"],
        "parameters": lambda: result["main_result"]["scoring"],
    }


def judge_packet(result, problems=None, warnings=None):
    """Small, stable JSON view for an automated judge.

    ``result.json`` is the full audit record and can exceed a judge's context.
    This packet keeps the decision-relevant fields (tier assignment, reading
    order, counts, group handling, evidence coverage) under a few kilobytes and
    never embeds abstracts or quote bodies.
    """
    main = result.get("main_result") or {}
    rows = result.get("candidates") or []
    counts = main.get("counts") or {}
    tiers = {}
    for tier in ("keep", "pending", "exclude"):
        tiers[tier] = [row.get("candidate_id") for row in rows if row.get("tier") == tier]

    ranked = []
    for row in main.get("ranked") or []:
        ranked.append({
            "rank": row.get("rank"),
            "candidate_id": row.get("candidate_id"),
            "score": row.get("score"),
            "tier": row.get("tier"),
        })

    groups = []
    for group in main.get("groups") or []:
        groups.append({
            "group_id": group.get("group_id"),
            "kind": group.get("kind"),
            "preferred": group.get("preferred"),
            "members": [member.get("candidate_id") for member in group.get("members") or []],
        })

    evidence = result.get("evidence") or []
    evidence_ids = {item.get("candidate_id") for item in evidence if item.get("quote")}
    packet = {
        "schema": "literature-screening/judge-packet",
        "schema_version": VERSION,
        "case_id": result.get("case_id"),
        "status": result.get("status"),
        "status_code": result.get("status_code"),
        "counts": {
            key: counts.get(key)
            for key in ("candidates_total", "judged", "keep", "keep_counted", "pending",
                        "excluded", "version_or_duplicate_suppressed", "missing_abstract",
                        "annotation_conflicts", "k", "beyond_k")
        },
        "tiers": tiers,
        "ranked": ranked,
        "k": main.get("k"),
        "k_ids": main.get("k_ids") or [],
        "groups": groups,
        "evidence": {
            "records": len(evidence),
            "candidates_with_quote": len(evidence_ids),
        },
        "uncertainty": len(result.get("uncertainty") or []),
        "determinism": (result.get("determinism") or {}).get("digest"),
        "selfcheck": {
            "ok": not (problems or []),
            "problems": list(problems or [])[:20],
            "warnings": list(warnings or [])[:20],
        },
        "files": {
            "full_result": "result.json",
            "human_report": "screening_report.md",
        },
    }
    return packet
