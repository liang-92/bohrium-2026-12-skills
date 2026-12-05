"""Shared helpers for the context-judgment Skill.

Only the Python standard library is used.  The module deliberately avoids
network access and package-absolute paths so the Skill can run from
/skills/weekly-skill as well as from a local checkout.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Iterable

TEXT_EXTENSIONS = {
    ".md",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".csv",
    ".tex",
    ".py",
    ".sh",
    ".js",
    ".html",
    ".css",
    ".svg",
}

BINARY_EXTENSIONS = {
    ".docx",
    ".doc",
    ".docm",
    ".pdf",
    ".pptx",
    ".ppt",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".zip",
    ".7z",
    ".rar",
    ".pyc",
    ".pyo",
    ".exe",
    ".dll",
}

STATUS_VALUES = {"success", "partial", "cannot_determine", "refused"}
DECISION_VALUES = {"revise", "keep"}


def package_root() -> Path:
    return Path(__file__).resolve().parents[1]


def now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_json(path: str | os.PathLike[str], default: Any = None) -> Any:
    p = Path(path)
    if not p.is_file():
        return default
    with p.open("r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def write_json(path: str | os.PathLike[str], data: Any, *, ensure_ascii: bool = False) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=ensure_ascii, indent=2) + "\n"
    p.write_text(payload, encoding="utf-8", newline="\n")


def write_text(path: str | os.PathLike[str], text: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def read_text(path: str | os.PathLike[str]) -> str:
    return Path(path).read_text(encoding="utf-8-sig")


def sha256_file(path: str | os.PathLike[str]) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def norm_space(text: str) -> str:
    if text is None:
        return ""
    text = str(text).replace("\u00a0", " ").replace("\u3000", " ")
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


def norm_key(text: str) -> str:
    """Casefold key used for ids and loose comparisons."""
    return re.sub(r"\s+", "", norm_space(text)).casefold()


def norm_ws(text: str) -> str:
    """Collapse any whitespace run to one ASCII space."""
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _normalized_with_map(text: str) -> tuple[str, list[int]]:
    chars: list[str] = []
    index_map: list[int] = []
    in_space = False
    for idx, ch in enumerate(text):
        if ch.isspace():
            if not in_space and chars:
                chars.append(" ")
                index_map.append(idx)
            in_space = True
        else:
            chars.append(ch)
            index_map.append(idx)
            in_space = False
    return "".join(chars), index_map


def find_quote(text: str, quote: str) -> dict[str, Any] | None:
    """Locate a quote exactly, then with whitespace normalization.

    Returns start/end offsets into the original *text* and a precision label.
    Punctuation and visible characters must still match; only whitespace is
    normalized in the fallback pass.
    """
    text = text or ""
    quote = (quote or "").strip()
    if not quote:
        return None
    pos = text.find(quote)
    if pos >= 0:
        return {"start": pos, "end": pos + len(quote), "precision": "exact"}
    norm_text, index_map = _normalized_with_map(text)
    norm_quote = norm_ws(quote)
    pos = norm_text.find(norm_quote)
    if pos < 0 or not index_map:
        return None
    end_norm = pos + len(norm_quote)
    if end_norm > len(index_map):
        return None
    return {
        "start": index_map[pos],
        "end": index_map[end_norm - 1] + 1,
        "precision": "whitespace",
    }


_TRIM_CHARS = "“”\"'‘’《》〈〉，,。.；;：:、！？!?（）()[]【】 \t\r\n"


def find_quote_loose(text: str, quote: str) -> dict[str, Any] | None:
    """Locate a quote, tolerating edge punctuation added by the candidate list.

    The returned span always refers to real characters in *text*, so callers
    must use text[start:end] as the verbatim quote.
    """
    found = find_quote(text, quote)
    if found:
        return found
    core = (quote or "").strip().strip(_TRIM_CHARS)
    if core and core != (quote or "").strip():
        found = find_quote(text, core)
        if found:
            found["precision"] = "trimmed"
            return found
    return None


def quote_in_text(text: str, quote: str) -> bool:
    return find_quote(text, quote) is not None


def sentence_around(text: str, start: int, end: int) -> dict[str, Any]:
    """Return the sentence containing [start, end), with offsets.

    Chinese and English sentence punctuation are treated as boundaries.  A
    newline is also a boundary in Word paragraphs that contain manual breaks.
    """
    text = text or ""
    start = max(0, min(int(start), len(text)))
    end = max(start, min(int(end), len(text)))
    left = max(text.rfind(ch, 0, start) for ch in "。！？!?；;\n")
    right_candidates = [text.find(ch, end) for ch in "。！？!?；;\n"]
    right_candidates = [x for x in right_candidates if x >= 0]
    right = min(right_candidates) + 1 if right_candidates else len(text)
    if left < 0:
        left = 0
    else:
        left += 1
    sentence = text[left:right].strip()
    return {
        "sentence": sentence,
        "start": left,
        "end": right,
    }


def clip(text: str, limit: int = 800) -> str:
    text = text or ""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def relpath(path: str | os.PathLike[str], base: str | os.PathLike[str] | None = None) -> str:
    try:
        p = Path(path).resolve()
        b = Path(base).resolve() if base else package_root()
        return str(p.relative_to(b)).replace("\\", "/")
    except Exception:
        return Path(path).name


def text_files(root: str | os.PathLike[str]) -> list[Path]:
    root = Path(root)
    result: list[Path] = []
    for p in root.rglob("*"):
        if p.is_file() and not p.is_symlink() and p.suffix.lower() in TEXT_EXTENSIONS:
            result.append(p)
    return sorted(result)


def all_files(root: str | os.PathLike[str]) -> list[Path]:
    root = Path(root)
    return sorted(p for p in root.rglob("*") if p.is_file() or p.is_symlink())


def package_stats(root: str | os.PathLike[str]) -> dict[str, Any]:
    root = Path(root)
    files = all_files(root)
    texts = [p for p in files if p.suffix.lower() in TEXT_EXTENSIONS and not p.is_symlink()]
    binary = [p for p in files if p.suffix.lower() in BINARY_EXTENSIONS]
    unknown = [
        p for p in files
        if not p.is_symlink() and p.suffix.lower() not in TEXT_EXTENSIONS and p.suffix.lower() not in BINARY_EXTENSIONS
    ]
    total = sum(p.stat().st_size for p in texts)
    return {
        "file_count": len(files),
        "text_count": len(texts),
        "binary_files": [p.name for p in binary],
        "unknown_files": [p.name for p in unknown],
        "total_text_bytes": total,
        "max_text_bytes": max((p.stat().st_size for p in texts), default=0),
    }


_POSIX_USERS = "/" + "Users/"
_POSIX_HOME = "/" + "home/"
_WIN_USERS = chr(92) + chr(92) + "Users" + chr(92) + chr(92)


def contains_windows_abs_path(text: str) -> bool:
    value = str(text or "")
    if re.search(r"(?i)\b[A-Z]:[\\/]", value):
        return True
    return any(marker in value for marker in (_POSIX_USERS, _POSIX_HOME, _WIN_USERS))


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def first_nonempty(*values: Any, default: Any = "") -> Any:
    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        if isinstance(value, (list, dict)) and not value:
            continue
        return value
    return default


def flatten_strings(value: Any) -> list[str]:
    out: list[str] = []
    for item in as_list(value):
        if isinstance(item, str):
            if item.strip():
                out.append(item.strip())
        elif isinstance(item, dict):
            for key in ("text", "quote", "requirement", "rule", "value", "description", "note"):
                if isinstance(item.get(key), str) and item[key].strip():
                    out.append(item[key].strip())
                    break
            else:
                out.append(json.dumps(item, ensure_ascii=False))
        elif item is not None:
            out.append(str(item))
    return out
