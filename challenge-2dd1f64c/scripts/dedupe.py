"""Duplicate, version and same-study grouping.

Screening fails quietly when one paper is counted twice. This module groups the
records before any tiering so that each work is counted once, while every input
record keeps its own row so nothing disappears from the audit trail.
"""

import re

from common import norm, ratio

PREPRINT_PREFIXES = (
    "10.1101",   # bioRxiv / medRxiv
    "10.21203",  # Research Square
    "10.31219",  # OSF preprints
    "10.48550",  # arXiv
    "10.2139",   # SSRN
    "10.20944",  # Preprints.org
    "10.22541",  # Authorea
    "10.36227",  # TechRxiv
)

_SECONDARY_TITLE_CUES = (
    "secondary analysis", "post hoc", "post-hoc", "follow-up", "follow up",
    "protocol", "substudy", "sub-study", "ancillary", "interim analysis",
)


class _UnionFind:
    def __init__(self, size):
        self.parent = list(range(size))
        self.rank = [0] * size

    def find(self, node):
        while self.parent[node] != node:
            self.parent[node] = self.parent[self.parent[node]]
            node = self.parent[node]
        return node

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1
        return True


def clean_title(title):
    text = norm(title)
    text = re.sub(r"^(preprint|abstract|article|research article)\s*[:\-]\s*", "", text)
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def is_preprint(candidate):
    doi = (candidate.get("doi") or "").lower()
    if any(doi.startswith(prefix) for prefix in PREPRINT_PREFIXES):
        return True
    return candidate.get("publication_type") == "preprint"


def _author_surnames(candidate):
    out = set()
    for name in candidate.get("authors", [])[:10]:
        low = norm(name)
        if not low:
            continue
        if "," in low:
            out.add(low.split(",")[0].strip())
        else:
            parts = low.split()
            if parts:
                out.add(parts[-1])
    return out


def _metadata_score(candidate):
    score = 0
    if candidate.get("abstract"):
        score += 3
    if candidate.get("year"):
        score += 1
    if candidate.get("doi"):
        score += 2
    if candidate.get("authors"):
        score += 1
    if candidate.get("venue") not in ("", "unknown"):
        score += 1
    if candidate.get("registration"):
        score += 1
    return score


def _secondary(candidate):
    low = norm(candidate.get("title", ""))
    return any(cue in low for cue in _SECONDARY_TITLE_CUES)


def _preferred_index(members, candidates, kind):
    def key(index):
        cand = candidates[index]
        if kind == "version":
            return (1 if is_preprint(cand) else 0, _secondary(cand), -_metadata_score(cand), index)
        return (_secondary(cand), 1 if is_preprint(cand) else 0, -_metadata_score(cand), index)

    return min(members, key=key)


def _kind_rank(kind):
    return {"duplicate": 1, "version": 2, "same_study": 3}.get(kind, 0)


def group_candidates(candidates):
    count = len(candidates)
    uf = _UnionFind(count)
    signals = {}
    titles = [clean_title(c.get("title", "")) for c in candidates]
    years = [c.get("year") for c in candidates]
    firsts = [c.get("first_author", "") for c in candidates]

    def record(i, j, kind, detail):
        key = (min(i, j), max(i, j))
        current = signals.get(key)
        if current is None or _kind_rank(kind) > _kind_rank(current["kind"]):
            signals[key] = {"kind": kind, "detail": detail}

    for i in range(count):
        for j in range(i + 1, count):
            a, b = candidates[i], candidates[j]
            # A correction, editorial or protocol shares a title with the paper
            # but is a different record; it must stay a separate row.
            if (a.get("publication_type") in ("editorial", "erratum", "protocol")
                    or b.get("publication_type") in ("editorial", "erratum", "protocol")):
                continue
            if a.get("doi") and a.get("doi") == b.get("doi"):
                uf.union(i, j)
                record(i, j, "duplicate", "same DOI %s" % a["doi"])
                continue
            if years[i] and years[j] and abs(years[i] - years[j]) > 4:
                continue
            if a.get("registration") and a.get("registration") == b.get("registration"):
                uf.union(i, j)
                record(i, j, "same_study", "same registration %s" % a["registration"])
                continue
            title_sim = ratio(titles[i], titles[j])
            threshold = 0.45 if (_secondary(a) or _secondary(b)) else 0.62
            if title_sim < threshold:
                continue
            shared_authors = _author_surnames(a) & _author_surnames(b)
            same_first = bool(firsts[i]) and firsts[i] == firsts[j]
            if title_sim >= 0.93 and (same_first or shared_authors):
                kind = "version" if (is_preprint(a) != is_preprint(b)) else "duplicate"
                uf.union(i, j)
                record(i, j, kind, "title similarity %.2f with overlapping author" % title_sim)
                continue
            if same_first and len(shared_authors) >= 1 and title_sim >= 0.65:
                if not years[i] or not years[j] or abs(years[i] - years[j]) <= 2:
                    uf.union(i, j)
                    record(i, j, "same_study", "same first author and %.2f title similarity" % title_sim)
                    continue
            # A secondary analysis or follow-up paper restates the parent study
            # in its title; the marker plus the same first author is enough even
            # when the wording drops the similarity score.
            if same_first and shared_authors and title_sim >= 0.45 and (_secondary(a) or _secondary(b)):
                if not years[i] or not years[j] or abs(years[i] - years[j]) <= 3:
                    uf.union(i, j)
                    record(i, j, "same_study", "secondary report by the same first author (%.2f title similarity)" % title_sim)

    clusters = {}
    for index in range(count):
        root = uf.find(index)
        clusters.setdefault(root, []).append(index)

    groups = []
    by_candidate = {}
    gid = 0
    for root in sorted(clusters.keys()):
        members = clusters[root]
        if len(members) < 2:
            continue
        gid += 1
        group_id = "G%02d" % gid
        kinds = []
        reasons = []
        for i in members:
            for j in members:
                if i < j and (i, j) in signals:
                    kinds.append(signals[(i, j)]["kind"])
                    reasons.append(signals[(i, j)]["detail"])
        if "version" in kinds:
            kind = "version"
        elif "same_study" in kinds:
            kind = "same_study"
        else:
            kind = "duplicate"
        preferred = _preferred_index(members, candidates, kind)
        representative = candidates[preferred]["candidate_id"]
        role_by_index = {}
        for index in members:
            if index == preferred:
                role_by_index[index] = "preferred"
            elif kind == "version":
                role_by_index[index] = "companion" if _secondary(candidates[index]) else "version"
            elif kind == "same_study":
                role_by_index[index] = "companion"
            else:
                role_by_index[index] = "duplicate"

        rows = []
        for index in members:
            rows.append({
                "candidate_id": candidates[index]["candidate_id"],
                "role": role_by_index[index],
                "reason": "grouped with %s (%s)" % (representative, kind),
            })
            by_candidate[candidates[index]["candidate_id"]] = {
                "group_id": group_id,
                "kind": kind,
                "role": role_by_index[index],
                "preferred_id": representative,
                "counted": index == preferred,
            }
        groups.append({
            "group_id": group_id,
            "kind": kind,
            "preferred": representative,
            "members": rows,
            "reason": "; ".join(sorted(set(reasons)))[:300],
            "signals": _signals(members, candidates, titles, signals),
        })

    return groups, by_candidate


def _signals(members, candidates, titles, signals):
    out = {
        "doi_match": False,
        "title_similarity_max": 0.0,
        "shared_authors_max": 0,
        "preprint_members": [candidates[i]["candidate_id"] for i in members if is_preprint(candidates[i])],
    }
    for i in members:
        for j in members:
            if i >= j:
                continue
            key = (i, j)
            if key in signals:
                out["doi_match"] = out["doi_match"] or "DOI" in signals[key]["detail"]
            out["title_similarity_max"] = max(out["title_similarity_max"], round(ratio(titles[i], titles[j]), 3))
            out["shared_authors_max"] = max(
                out["shared_authors_max"],
                len(_author_surnames(candidates[i]) & _author_surnames(candidates[j])),
            )
    return out
