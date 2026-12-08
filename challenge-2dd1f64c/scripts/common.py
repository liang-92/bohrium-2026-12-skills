"""Shared helpers for the literature screening skill.

Standard library only. Deterministic: no randomness, no network, no clock in
scoring (a run timestamp is recorded separately and never affects order).
"""

import hashlib
import json
import os
import re
import unicodedata

# ---------------------------------------------------------------------------
# IO
# ---------------------------------------------------------------------------


def _reject_nonstandard_json(value):
    raise ValueError("non-standard JSON constant: %s" % value)


def read_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh, parse_constant=_reject_nonstandard_json)


def read_text(path):
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        return fh.read()


def write_json(path, obj):
    """Write strict JSON (no NaN/Infinity) that any judge can parse."""
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, sort_keys=False, allow_nan=False)
        fh.write("\n")


def dumps_line(obj):
    """Single-line UTF-8 JSON for stdout hand-off to a harness or judge."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def write_text(path, text):
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def stable_dumps(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(stable_dumps(obj).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Text normalisation
# ---------------------------------------------------------------------------

_TAG_RE = re.compile(r"<[^<>]{1,300}>")
_SPACE_RE = re.compile(r"\s+")
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_LATIN_RE = re.compile(r"[a-z0-9][a-z0-9\-']*")
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?;])\s+|(?<=[。；！？])|[\r\n]+")

STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "also", "among",
    "an", "and", "any", "are", "as", "at", "be", "because", "been", "before",
    "being", "below", "between", "both", "but", "by", "can", "could", "did",
    "do", "does", "doing", "down", "during", "each", "few", "for", "from",
    "further", "had", "has", "have", "having", "he", "her", "here", "hers",
    "him", "his", "how", "if", "in", "into", "is", "it", "its", "itself",
    "just", "may", "me", "might", "more", "most", "must", "my", "no", "nor",
    "not", "now", "of", "off", "on", "once", "only", "or", "other", "our",
    "out", "over", "own", "same", "she", "should", "so", "some", "such",
    "than", "that", "the", "their", "them", "then", "there", "these", "they",
    "this", "those", "through", "to", "too", "under", "until", "up", "very",
    "was", "we", "were", "what", "when", "where", "which", "while", "who",
    "whom", "why", "will", "with", "would", "you", "your", "using", "used",
    "study", "studies", "paper", "papers", "article", "articles", "result",
    "results", "however", "therefore", "thus", "per", "via", "within",
    "的", "了", "和", "与", "及", "在", "对", "是", "有", "为", "中", "等",
    "被", "将", "也", "不", "其", "这", "那", "我们", "他们", "以", "于",
    "从", "到", "由", "并", "而", "或", "但", "则", "者", "所", "上", "下",
    "一个", "一种", "进行", "通过", "基于", "以及", "对于", "关于",
}

NEGATION_CUES = (
    "not ", "no ", "never", "without", "none", "failed to", "did not",
    "does not", "was not", "were not", "non-", "excluded", "unable",
    "不", "未", "无", "非", "没有", "不能", "未见", "不存在",
)

# Generic academic words. They are allowed as terms but weighted down through
# IDF; listed separately so reports can explain why they did not drive a match.
GENERIC_TERMS = {
    "research", "review", "analysis", "evidence", "data", "effect", "effects",
    "association", "associations", "outcome", "outcomes", "factor", "factors",
    "method", "methods", "approach", "approaches", "model", "models",
    "report", "reported", "reports", "measure", "measured", "assess", "assessed",
    "研究", "分析", "影响", "作用", "方法", "结果", "证据", "数据",
}


def norm(text):
    """NFKC, strip markup, lower case, collapse whitespace."""
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    text = unicodedata.normalize("NFKC", text)
    text = _TAG_RE.sub(" ", text)
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    text = text.lower()
    return _SPACE_RE.sub(" ", text).strip()


def has_cjk(text):
    return bool(_CJK_RE.search(text or ""))


def cue_in(text, cue):
    """Whole-word match for latin cues, substring for CJK.

    Plain substring matching turns "experiments" into "men" and "treatment"
    into "men", which silently changes the study population. Short latin cues
    are therefore matched on token boundaries.
    """
    if not text or not cue:
        return False
    text = norm(text)
    cue = norm(cue)
    if not cue:
        return False
    if has_cjk(cue):
        return cue in text
    pattern = r"(?<![a-z0-9])" + re.escape(cue.strip()) + r"(?:s|es)?(?![a-z0-9])"
    return re.search(pattern, text) is not None


def sentences(text):
    text = norm(text)
    if not text:
        return []
    parts = [p.strip(" \t-•·") for p in _SENT_SPLIT_RE.split(text)]
    return [p for p in parts if len(p) >= 12]


def _stem(word):
    if len(word) <= 4:
        return word
    for suffix in ("ies", "ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            if suffix == "ies":
                return word[:-3] + "y"
            if suffix == "s" and word.endswith("ss"):
                return word
            return word[: -len(suffix)]
    return word


def tokens(text):
    """Return content terms: latin stems + CJK bigrams, stopwords removed."""
    text = norm(text)
    out = []
    for raw in _LATIN_RE.findall(text):
        raw = raw.strip("-'")
        if len(raw) < 3 or raw in STOPWORDS:
            continue
        stem = _stem(raw)
        if stem in STOPWORDS:
            continue
        out.append(stem)
    for run in re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+", text):
        if len(run) == 1:
            continue
        for i in range(len(run) - 1):
            bigram = run[i:i + 2]
            if bigram in STOPWORDS:
                continue
            out.append(bigram)
    return out


def term_set(text):
    return set(tokens(text))


def word_count(text):
    return len(tokens(text))


def plural_fix(term):
    return term


# ---------------------------------------------------------------------------
# Comparison helpers
# ---------------------------------------------------------------------------


def jaccard(a, b):
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / float(len(sa | sb))


def ratio(a, b):
    """Character-level similarity using difflib (stdlib)."""
    import difflib

    return difflib.SequenceMatcher(None, a or "", b or "").ratio()


def quote_in(quote, text, min_len=8):
    """True when `quote` appears in `text` after whitespace normalisation.

    This is the anti-fabrication gate: a rationale may only cite text that is
    present in the candidate record.
    """
    if not quote or not text:
        return False
    q = norm(quote)
    t = norm(text)
    if len(q) < min_len:
        return False
    return q in t


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def round2(value):
    return float(f"{value:.2f}")


_DRIVE_RE = re.compile(r"(^|[\s\"'(])[A-Za-z]:[\\/]")
_POSIX_HOME_RE = re.compile(r"(^|[\s\"'(])/(users|home|root|mnt|private)/", re.IGNORECASE)


def contains_abs_path(text):
    """True when a string embeds a machine-specific absolute path.

    Used by the self-check so a bundle never leaks the author's local layout.
    """
    if not isinstance(text, str):
        return False
    return bool(_DRIVE_RE.search(text) or _POSIX_HOME_RE.search(text))
