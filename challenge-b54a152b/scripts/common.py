"""Shared utilities for the discussion-drafting skill.

Only the Python standard library is used. Nothing here reads the network or
writes outside the paths the caller passes in.
"""

import hashlib
import json
import os
import re
import unicodedata

CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['-][A-Za-z0-9]+)*")
SENTENCE_END = "。！？!?；;"


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def read_json(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return json.load(handle)


def write_text(path, text):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def write_json(path, payload):
    write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def norm(value):
    text = unicodedata.normalize("NFKC", str(value or "")).lower()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def as_text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        for key in ("text", "value", "content", "sentence", "finding", "claim", "statement", "point", "description", "summary", "question"):
            if key in value and value[key] not in (None, ""):
                got = as_text(value[key])
                if got:
                    return got
        return ""
    if isinstance(value, list):
        return "; ".join(as_text(item) for item in value if as_text(item))
    return ""


def listify(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, dict):
        for key in ("items", "records", "list", "findings", "results", "points", "entries"):
            if isinstance(value.get(key), list):
                return value[key]
        return [value]
    return [value]


def sentences(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return []
    out = []
    start = 0
    for index, char in enumerate(text):
        if char in SENTENCE_END:
            chunk = text[start:index + 1].strip()
            if chunk:
                out.append(chunk)
            start = index + 1
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


def word_count(text):
    """Count CJK characters plus Latin word tokens.

    The platform cases mix Chinese and English; this is the count used by the
    word-range check and reported as `word_count`.
    """
    text = str(text or "")
    cjk = len(CJK_RE.findall(text))
    latin = len(WORD_RE.findall(text))
    return cjk + latin


def digest(value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def tokens(text):
    text = norm(text)
    latin = set(WORD_RE.findall(text))
    cjk = set(CJK_RE.findall(text))
    return latin | cjk


def overlap(left, right):
    a = tokens(left)
    b = tokens(right)
    if not a or not b:
        return 0.0
    return len(a & b) / float(min(len(a), len(b)))


def contains_any(text, needles):
    low = norm(text)
    return any(norm(needle) in low for needle in needles if needle)


def find_key(node, aliases, max_depth=8):
    """Breadth-first search for the first key matching an alias.

    Returns (value, dotted_path) or (None, ""). The path is used for evidence
    anchors in the result, not as a fixed contract.
    """
    aliases = [str(alias).lower() for alias in aliases]
    queue = [(node, "")]
    seen = set()
    depth = 0
    while queue and depth <= max_depth:
        next_queue = []
        for current, path in queue:
            if id(current) in seen:
                continue
            seen.add(id(current))
            if isinstance(current, dict):
                for key, value in current.items():
                    key_low = str(key).lower()
                    child_path = "%s.%s" % (path, key) if path else str(key)
                    if key_low in aliases:
                        return value, child_path
                    if isinstance(value, (dict, list)):
                        next_queue.append((value, child_path))
            elif isinstance(current, list):
                for index, value in enumerate(current):
                    if isinstance(value, (dict, list)):
                        next_queue.append((value, "%s[%d]" % (path, index)))
        queue = next_queue
        depth += 1
    return None, ""


def find_all_keys(node, aliases, max_depth=6):
    """All values whose key matches an alias, with paths."""
    aliases = [str(alias).lower() for alias in aliases]
    found = []
    queue = [(node, "", 0)]
    seen = set()
    while queue:
        current, path, depth = queue.pop(0)
        if id(current) in seen or depth > max_depth:
            continue
        seen.add(id(current))
        if isinstance(current, dict):
            for key, value in current.items():
                key_low = str(key).lower()
                child_path = "%s.%s" % (path, key) if path else str(key)
                if key_low in aliases:
                    found.append((value, child_path))
                if isinstance(value, (dict, list)):
                    queue.append((value, child_path, depth + 1))
        elif isinstance(current, list):
            for index, value in enumerate(current):
                if isinstance(value, (dict, list)):
                    queue.append((value, "%s[%d]" % (path, index), depth + 1))
    return found


def first_text(node, aliases, default=""):
    value, _path = find_key(node, aliases)
    text = as_text(value)
    return text if text else default


def to_number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = str(value or "")
    match = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
    if not match:
        return None
    try:
        return float(match.group(0)) if "." in match.group(0) else int(match.group(0))
    except ValueError:
        return None
