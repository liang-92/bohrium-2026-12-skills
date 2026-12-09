"""Shape-tolerant loader for discussion-drafting cases.

The official cases are not bundled with this package. Input key names therefore
vary: a record may sit under `research_record` or `record`, an outline under
`outline` or `discussion_outline`, and a word range may be written as
`600-800`, `600—800字`, or `{"min": 600, "max": 800}`. This module reads by
shape and alias, and reports what it could not recognise instead of guessing.
"""

import json
import os
import re

from common import (
    as_text, find_key, first_text, listify, norm, read_json, read_text,
    sentences, to_number,
)

RECORD_KEYS = (
    "research_record", "study_record", "record", "research_notes", "study",
    "research", "data_record", "研究记录",
)
OUTLINE_KEYS = (
    "outline", "discussion_outline", "outline_items", "talking_points",
    "discussion_points", "points", "argument_outline", "提纲", "讨论提纲",
)
STYLE_KEYS = (
    "style", "style_requirements", "writing_requirements", "requirements",
    "scope", "format", "genre_requirements", "文体要求", "写作要求",
)
LOCKED_KEYS = (
    "locked_text", "locked_sentences", "must_keep", "verbatim_text",
    "fixed_text", "preserved_text", "锁定文本", "保留文本",
)

FINDING_KEYS = (
    "findings", "key_findings", "primary_findings", "results", "observations",
    "main_results", "result_items", "evidence", "evidence_items", "claims",
    "主要发现", "结果",
)
NEGATIVE_KEYS = (
    "negative_findings", "negative_results", "null_results", "non_significant",
    "non_significant_results", "阴性结果", "阴性",
)
LIMITATION_KEYS = (
    "limitations", "limitations_and_mitigations", "caveats", "constraints",
    "study_limitations", "weaknesses", "局限", "限制",
)

STATUS_MAP = {
    "to_verify": "to_verify", "to-verify": "to_verify", "tbd": "to_verify",
    "unverified": "to_verify", "pending": "to_verify",
    "open_question": "to_verify", "open question": "to_verify",
    "needs_verification": "to_verify", "待核实": "to_verify",
    "尚待核实": "to_verify", "待验证": "to_verify", "未核实": "to_verify",
    "author_speculation": "speculation", "speculation": "speculation",
    "speculative": "speculation", "hypothesis": "speculation",
    "author_hypothesis": "speculation", "作者推测": "speculation",
    "推测": "speculation", "假设": "speculation",
    "external_report": "external", "external": "external",
    "reported_elsewhere": "external", "literature_report": "external",
    "media_report": "external", "外部报道": "external", "文献报道": "external",
    "verified": "verified", "established": "verified", "fact": "verified",
    "confirmed": "verified", "finding": "verified", "已证实": "verified",
    "已核实": "verified", "研究事实": "verified",
    "future": "future", "future_work": "future", "recommendation": "future",
    "suggestion": "future", "future_direction": "future", "未来": "future",
    "建议": "future", "后续研究": "future",
    "limitation": "limitation", "caveat": "limitation", "限制": "limitation",
    "局限": "limitation", "unclassified": "unclassified", "unknown": "unclassified",
    "other": "unclassified", "未分类": "unclassified",
}

DESIGN_CAUSAL = ("randomized", "randomised", "rct", "controlled trial", "随机对照")
DESIGN_NONCAUSAL = (
    "cross-sectional", "cross sectional", "observational", "cohort",
    "case-control", "case control", "survey", "横断面", "观察性", "队列",
    "病例对照", "问卷",
)


def _views(root):
    views = [root]
    for key in ("case", "input", "task", "scenario_input", "scenario"):
        sub = root.get(key)
        if isinstance(sub, dict):
            views.append(sub)
            for inner in ("input", "case", "task", "scenario"):
                nested = sub.get(inner)
                if isinstance(nested, dict):
                    views.append(nested)
    return views


def _pick(views, keys):
    for view in views:
        for key in keys:
            if key in view and view[key] not in (None, "", [], {}):
                return view[key]
    for view in views:
        value, _path = find_key(view, keys, max_depth=3)
        if value not in (None, "", [], {}):
            return value
    return None


def _status(value):
    text = norm(as_text(value)).replace(" ", "_")
    if not text:
        return "unclassified"
    if text in STATUS_MAP:
        return STATUS_MAP[text]
    for key, status in STATUS_MAP.items():
        if key and key in text:
            return status
    return "unclassified"


def _direction(text):
    low = norm(text)
    for cue, label in (
        ("no significant", "no_difference"), ("not significant", "no_difference"),
        ("无显著", "no_difference"), ("未见显著", "no_difference"),
        ("显著降低", "decrease"), ("降低", "decrease"), ("下降", "decrease"),
        ("显著升高", "increase"), ("升高", "increase"), ("增加", "increase"),
        ("改善", "improve"), ("优于", "better"), ("劣于", "worse"),
        ("decrease", "decrease"), ("lower", "decrease"), ("reduce", "decrease"),
        ("increase", "increase"), ("higher", "increase"),
        ("improve", "improve"), ("worse", "worse"),
    ):
        if cue in low:
            return label
    return ""


def _bool_or_none(value):
    if isinstance(value, bool):
        return value
    text = norm(as_text(value))
    if text in ("true", "yes", "1", "显著", "significant"):
        return True
    if text in ("false", "no", "0", "不显著", "non-significant", "not significant"):
        return False
    return None


def _finding(item, index, path):
    if isinstance(item, str):
        text = item.strip()
        return {
            "id": "F%d" % (index + 1), "text": text, "outcome": "",
            "direction": _direction(text), "value": "", "p_value": "",
            "significant": None, "condition": "", "group": "", "path": path,
        }
    if not isinstance(item, dict):
        return None
    text = as_text(item)
    outcome = as_text(item.get("outcome") or item.get("endpoint") or item.get("measure") or item.get("指标"))
    direction = as_text(item.get("direction") or item.get("effect") or item.get("change"))
    value = as_text(item.get("value") or item.get("estimate") or item.get("effect_size") or item.get("difference"))
    p_value = as_text(item.get("p_value") or item.get("p") or item.get("pvalue") or item.get("p-value"))
    condition = as_text(item.get("condition") or item.get("timepoint") or item.get("subgroup") or item.get("条件"))
    group = as_text(item.get("group") or item.get("arm") or item.get("组"))
    significant = _bool_or_none(item.get("significant") if "significant" in item else item.get("is_significant"))
    if significant is None and p_value:
        number = to_number(p_value)
        if isinstance(number, (int, float)):
            significant = number < 0.05
    if not direction:
        direction = _direction(" ".join([text, value, p_value]))
    return {
        "id": "F%d" % (index + 1),
        "text": text or " ".join(part for part in (outcome, direction, value, p_value) if part),
        "outcome": outcome,
        "direction": direction,
        "value": value,
        "p_value": p_value,
        "significant": significant,
        "condition": condition,
        "group": group,
        "path": path,
    }


def _limitation(item, index, path):
    if isinstance(item, str):
        return {"id": "L%d" % (index + 1), "text": item.strip(), "path": path}
    if isinstance(item, dict):
        text = as_text(item)
        impact = as_text(item.get("impact") or item.get("consequence") or item.get("影响"))
        if impact and impact not in text:
            text = text + "；" + impact
        return {"id": "L%d" % (index + 1), "text": text, "path": path}
    return None


def _outline_item(item, index, path):
    if isinstance(item, str):
        text = item.strip()
        return {
            "id": "O%d" % (index + 1), "text": text, "question": "",
            "status": "unclassified", "evidence": "", "path": path,
        }
    if not isinstance(item, dict):
        return None
    text = as_text(item)
    question = as_text(item.get("question") or item.get("issue") or item.get("query") or item.get("待核实问题"))
    status = _status(
        item.get("source_status") or item.get("status") or item.get("evidence_status")
        or item.get("type") or item.get("kind") or item.get("来源状态")
    )
    evidence = as_text(item.get("evidence") or item.get("support") or item.get("anchor") or item.get("依据"))
    return {
        "id": "O%d" % (index + 1), "text": text, "question": question,
        "status": status, "evidence": evidence, "path": path,
    }


def _parse_range(value):
    if isinstance(value, dict):
        low = to_number(value.get("min") if "min" in value else value.get("min_words"))
        high = to_number(value.get("max") if "max" in value else value.get("max_words"))
        return (int(low) if low is not None else None, int(high) if high is not None else None)
    if isinstance(value, (int, float)):
        return (int(value), int(value))
    text = str(value or "")
    numbers = [int(x) for x in re.findall(r"\d{2,5}", text)]
    if len(numbers) >= 2:
        return (min(numbers[0], numbers[1]), max(numbers[0], numbers[1]))
    if len(numbers) == 1:
        return (numbers[0], numbers[0])
    return (None, None)


def _range_from_task(text):
    """Read a word range from a task field/file when the JSON has none."""
    low = norm(text)
    match = re.search(r"(\d{2,5})\s*(?:-|—|–|~|～|至|到)\s*(\d{2,5})\s*(?:字|词|words?|chars?)", low)
    if match:
        first, second = int(match.group(1)), int(match.group(2))
        return min(first, second), max(first, second)
    match = re.search(r"(?:不少于|至少|不低于)\s*(\d{2,5})\s*(?:字|词|words?)", low)
    if match:
        return int(match.group(1)), None
    match = re.search(r"(?:不超过|最多|不高于)\s*(\d{2,5})\s*(?:字|词|words?)", low)
    if match:
        return None, int(match.group(1))
    return None, None


def _is_path(text):
    text = str(text or "").strip()
    if not text or "\n" in text:
        return False
    stripped = text.lstrip()
    if stripped.startswith(("{", "[", "#")):
        return False
    if len(text) > 240:
        return False
    return bool(re.search(r"(?:^|[/\\])[^/\\]+\.(?:json|md|txt|csv|yaml|yml)$", text, re.I)) \
        or bool(re.search(r"^(?:materials?|resources?|inputs?)/", text, re.I))


def _material_values(root):
    """Collect every `materials`-like value anywhere in the input tree."""
    values = []
    seen = set()
    queue = [(root, 0)]
    while queue:
        view, depth = queue.pop(0)
        if depth > 6 or view in (None, "", [], {}):
            continue
        if isinstance(view, dict):
            for key, value in view.items():
                low = str(key).lower()
                if low in ("materials", "material_files", "resource_files", "attachments"):
                    if value not in (None, "", [], {}):
                        marker = id(value)
                        if marker not in seen:
                            seen.add(marker)
                            values.append(value)
                        if isinstance(value, (dict, list)):
                            queue.append((value, depth + 1))
                    continue
                if isinstance(value, (dict, list)):
                    queue.append((value, depth + 1))
        elif isinstance(view, list):
            for value in view:
                if isinstance(value, (dict, list)):
                    queue.append((value, depth + 1))
    return values


def _material_paths_from(value, depth=0):
    """Return file paths from a string/list/dict materials declaration."""
    if depth > 4 or value in (None, "", [], {}):
        return []
    if isinstance(value, str):
        return [value.strip()] if _is_path(value) else []
    if isinstance(value, list):
        paths = []
        for item in value:
            if isinstance(item, str):
                if _is_path(item):
                    paths.append(item.strip())
            elif isinstance(item, dict):
                inline = any(
                    item.get(key) not in (None, "", [], {})
                    for key in ("content", "text", "data", "json", "record", "body", "value")
                )
                if not inline:
                    for key in ("path", "file", "filename", "name", "src", "source"):
                        candidate = item.get(key)
                        if isinstance(candidate, str) and _is_path(candidate):
                            paths.append(candidate.strip())
                            break
                for key in ("files", "paths", "items"):
                    if key in item:
                        paths.extend(_material_paths_from(item[key], depth + 1))
        return paths
    if isinstance(value, dict):
        paths = []
        for key, item in value.items():
            if str(key).lower() in ("files", "paths", "items"):
                paths.extend(_material_paths_from(item, depth + 1))
            elif isinstance(item, str) and _is_path(item):
                paths.append(item.strip())
        return paths
    return []


def _inline_materials_from(value, prefix="material", depth=0):
    """Flatten inline material content from dict/list/JSON-string shapes."""
    if depth > 5 or value in (None, "", [], {}):
        return []
    entries = []

    def add(name, content):
        if content in (None, "", [], {}):
            return
        entries.append((str(name or prefix), content))

    if isinstance(value, dict):
        for key, item in value.items():
            low = str(key).lower()
            if low in ("files", "paths", "items"):
                entries.extend(_inline_materials_from(item, prefix, depth + 1))
            elif isinstance(item, (dict, list)):
                add(key, item)
            elif isinstance(item, str) and (item.strip().startswith(("{", "[")) or "\n" in item or not _is_path(item)):
                add(key, item)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            if isinstance(item, (dict, list)):
                if isinstance(item, dict):
                    name = item.get("name") or item.get("path") or item.get("filename") or item.get("id") or "%s-%d" % (prefix, index)
                    content = None
                    for key in ("content", "text", "data", "json", "record", "body", "value"):
                        if key in item and item[key] not in (None, "", [], {}):
                            content = item[key]
                            break
                    if content is not None:
                        add(name, content)
                    else:
                        entries.extend(_inline_materials_from(item, str(name), depth + 1))
                else:
                    add("%s-%d" % (prefix, index), item)
            elif isinstance(item, str) and (item.strip().startswith(("{", "[")) or "\n" in item or not _is_path(item)):
                add("%s-%d" % (prefix, index), item)
    elif isinstance(value, str):
        add(prefix, value)
    return entries


def _inline_materials(root):
    """Yield (name, content) for materials embedded anywhere in input.json."""
    entries = []
    seen = set()
    for index, value in enumerate(_material_values(root)):
        for name, content in _inline_materials_from(value, "material-%d" % index):
            marker = (str(name), json.dumps(content, ensure_ascii=False, sort_keys=True, default=str)
                      if isinstance(content, (dict, list)) else str(content))
            if marker in seen:
                continue
            seen.add(marker)
            entries.append((name, content))
    return entries


def _safe_material_path(input_dir, relative):
    base = os.path.abspath(input_dir)
    path = os.path.abspath(os.path.join(base, relative))
    try:
        if os.path.commonpath([base, path]) != base:
            return None
    except ValueError:
        return None
    return path


def _markdown_outline(text, path):
    statuses = {
        "待核实": "to_verify", "待验证": "to_verify", "未核实": "to_verify",
        "作者推测": "speculation", "推测": "speculation", "假设": "speculation",
        "外部报道": "external", "文献报道": "external",
        "未来": "future", "未来方向": "future", "后续研究": "future", "建议": "future",
        "限制": "limitation", "局限": "limitation", "边界": "limitation",
        "研究事实": "verified", "已证实": "verified", "已核实": "verified",
        "结果": "verified", "发现": "verified",
    }
    tag_re = re.compile(
        r"[\[【（(]\s*(to_verify|to-verify|unverified|pending|author_speculation|"
        r"speculation|external_report|external|verified|confirmed|future|future_work|"
        r"limitation|待核实|待验证|作者推测|推测|外部报道|文献报道|已证实|已核实|未来|建议|限制|局限)\s*[\]】）)]",
        re.IGNORECASE,
    )
    items = []
    heading_status = ""
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            heading = re.sub(r"^#+\s*", "", line)
            heading_status = ""
            for label, label_status in statuses.items():
                if label in heading:
                    heading_status = label_status
                    break
            continue
        match = re.match(r"^(?:[-*+]|\d+[.)])\s+(.*)$", line)
        if not match:
            continue
        body = match.group(1).strip()
        if not body:
            continue
        status = ""
        tag = tag_re.search(body)
        if tag:
            status = _status(tag.group(1))
            body = (body[:tag.start()] + body[tag.end():]).strip()
        prefix = re.match(
            r"^(待核实|待验证|作者推测|外部报道|文献报道|未来建议|后续研究|限制|局限)[:：]\s*(.*)$",
            body,
        )
        if prefix:
            status = _status(prefix.group(1)) or status
            body = prefix.group(2).strip()
        if not status:
            status = heading_status or "unclassified"
        if not body:
            continue
        items.append({
            "id": "O%d" % (len(items) + 1), "text": body, "question": "",
            "status": status, "evidence": "", "path": "%s#L%d" % (path, lineno),
        })
    return items


def _looks_like_finding(item):
    keys = set(str(key).lower() for key in item)
    return bool(keys & {
        "outcome", "endpoint", "measure", "p_value", "p", "pvalue",
        "estimate", "effect_size", "difference", "指标", "结局",
    })


def _looks_like_limitation(item):
    keys = set(str(key).lower() for key in item)
    return bool(keys & {
        "limitation", "limitations", "caveat", "constraints", "weakness",
        "局限", "限制",
    })


def _looks_like_outline(item):
    keys = set(str(key).lower() for key in item)
    return bool(keys & {
        "source_status", "status", "evidence_status", "type", "kind",
        "来源状态", "待核实",
    }) and bool(as_text(item))


def _load_materials(input_dir, root):
    views = []
    outline = []
    findings = []
    limitations = []
    text_parts = []
    missing = []
    seen_paths = set()
    seen_nodes = set()

    def add_finding(item, path, negative=False):
        got = _finding(item, len(findings) + len(limitations) + len(outline), path)
        if got and got["text"]:
            if negative:
                got["kind"] = "negative"
                got["significant"] = False
            findings.append(got)

    def add_limitation(item, path):
        got = _limitation(item, len(limitations), path)
        if got and got["text"]:
            limitations.append(got)

    def add_outline(item, path):
        got = _outline_item(item, len(outline), path)
        if got and (got["text"] or got["question"]):
            outline.append(got)

    def walk(node, path, depth=0):
        if depth > 7 or node in (None, "", [], {}):
            return
        if isinstance(node, dict):
            marker = id(node)
            if marker in seen_nodes:
                return
            seen_nodes.add(marker)
            if any(key in node for key in ("research_question", "study_design", "design", "population",
                                           "findings", "limitations", "negative_findings", "outcomes")):
                views.append({"research_record": node})
            views.append(node)
            for key, value in node.items():
                low = str(key).lower()
                if low in FINDING_KEYS and isinstance(value, (list, dict)):
                    for index, item in enumerate(listify(value)):
                        add_finding(item, "%s.%s[%d]" % (path, key, index))
                    continue
                if low in NEGATIVE_KEYS and isinstance(value, (list, dict)):
                    for index, item in enumerate(listify(value)):
                        add_finding(item, "%s.%s[%d]" % (path, key, index), negative=True)
                    continue
                if low in LIMITATION_KEYS and isinstance(value, (list, dict)):
                    for index, item in enumerate(listify(value)):
                        add_limitation(item, "%s.%s[%d]" % (path, key, index))
                    continue
                if low in OUTLINE_KEYS and isinstance(value, (list, dict)):
                    for index, item in enumerate(listify(value)):
                        add_outline(item, "%s.%s[%d]" % (path, key, index))
                    continue
                if isinstance(value, (dict, list)):
                    walk(value, "%s.%s" % (path, key), depth + 1)
            if _looks_like_finding(node):
                add_finding(node, path)
            elif _looks_like_limitation(node):
                add_limitation(node, path)
            elif _looks_like_outline(node):
                add_outline(node, path)
        elif isinstance(node, list):
            marker = id(node)
            if marker in seen_nodes:
                return
            seen_nodes.add(marker)
            for index, item in enumerate(node):
                if isinstance(item, (dict, list)):
                    walk(item, "%s[%d]" % (path, index), depth + 1)
                elif isinstance(item, str) and item.strip():
                    text = item.strip()
                    low = norm(text)
                    if re.search(r"p\s*=|\bor\s*[=:]|hr\s*[=:]|降低|升高|下降|增加|无显著|未见显著|not significant", low):
                        add_finding(item, "%s[%d]" % (path, index))
                    elif _status(text) != "unclassified" or "待核实" in text or "推测" in text or "外部报道" in text:
                        add_outline(item, "%s[%d]" % (path, index))
                    else:
                        text_parts.append(text)

    def consume_json(data, name):
        text_parts.append(json.dumps(data, ensure_ascii=False))
        walk(data, name)

    for value in _material_values(root):
        for relative in _material_paths_from(value):
            path = _safe_material_path(input_dir, relative)
            if not path or path in seen_paths:
                continue
            seen_paths.add(path)
            if not os.path.exists(path):
                missing.append(relative)
                continue
            suffix = os.path.splitext(path)[1].lower()
            if suffix == ".json":
                try:
                    data = read_json(path)
                except Exception:
                    missing.append(relative + " (unreadable JSON)")
                    continue
                consume_json(data, relative)
            else:
                try:
                    text = read_text(path)
                except Exception:
                    missing.append(relative + " (unreadable text)")
                    continue
                text_parts.append(text)
                name = os.path.basename(path).lower()
                if "outline" in name or "提纲" in name:
                    outline.extend(_markdown_outline(text, relative))

    for name, content in _inline_materials(root):
        if isinstance(content, (dict, list)):
            consume_json(content, name)
            continue
        text = as_text(content)
        if not text.strip():
            continue
        low_name = str(name).lower()
        if low_name.endswith(".json") or text.lstrip().startswith(("{", "[")):
            try:
                consume_json(json.loads(text), name)
                continue
            except Exception:
                pass
        text_parts.append(text)
        if low_name.endswith(".md") or "outline" in low_name or "提纲" in low_name or text.lstrip().startswith("#") or "待核实" in text:
            outline.extend(_markdown_outline(text, name))
    return {
        "views": views,
        "outline": outline,
        "findings": findings,
        "limitations": limitations,
        "text": "\n".join(text_parts),
        "missing": missing,
    }


def _style(views, root, task_text=""):
    raw = _pick(views, STYLE_KEYS)
    style = raw if isinstance(raw, dict) else {}
    language = as_text(style.get("language") or style.get("lang") or style.get("output_language"))
    if not language:
        language = as_text(_pick(views, ("language", "lang", "output_language")))
    low = norm(language)
    if low in ("zh", "cn", "chinese", "中文", "汉语", "简体中文"):
        language = "zh"
    elif low in ("en", "english", "英文", "英语"):
        language = "en"
    else:
        language = ""

    min_words = max_words = None
    for key in ("word_min", "min_words", "minimum_words", "min_length", "min_chars"):
        value = style.get(key)
        if value is None:
            value = _pick(views, (key,))
        number = to_number(value)
        if number:
            min_words = int(number)
            break
    for key in ("word_max", "max_words", "maximum_words", "max_length", "max_chars"):
        value = style.get(key)
        if value is None:
            value = _pick(views, (key,))
        number = to_number(value)
        if number:
            max_words = int(number)
            break
    if min_words is None or max_words is None:
        for key in ("word_range", "word_count", "length", "字数", "字数要求"):
            value = style.get(key) if key in style else _pick(views, (key,))
            low, high = _parse_range(value)
            if low is not None and min_words is None:
                min_words = low
            if high is not None and max_words is None:
                max_words = high
    if min_words is None and max_words is None:
        for key in ("word_range", "word_count", "length", "字数", "字数要求"):
            value = _pick(views, (key,))
            low, high = _parse_range(value)
            if low is not None or high is not None:
                min_words, max_words = low, high
                break
    if min_words is None and max_words is None and task_text:
        min_words, max_words = _range_from_task(task_text)

    forbidden = style.get("forbidden") or style.get("forbidden_sections") or style.get("禁用")
    if isinstance(forbidden, str):
        forbidden = [forbidden]

    return {
        "language": language,
        "genre": as_text(style.get("genre") or style.get("section") or style.get("文体")) or "discussion",
        "min_words": min_words,
        "max_words": max_words,
        "tone": as_text(style.get("tone") or style.get("register") or style.get("语气")),
        "person": as_text(style.get("person") or style.get("voice")),
        "forbidden": [as_text(x) for x in listify(forbidden) if as_text(x)],
        "raw": raw,
    }


def _contract(root):
    contract = None
    for view in _views(root):
        for key in ("output_contract", "outputContract", "contract", "output_schema"):
            if key in view and isinstance(view[key], (dict, list)):
                contract = view[key]
                break
        if contract is not None:
            break
    if contract is None:
        return {"required_fields": [], "required_files": [], "status_enum": [], "raw": None}
    fields, files, enums = [], [], []

    def walk(node, depth=0):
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
                    walk(value, depth + 1)
        elif isinstance(node, list):
            for entry in node:
                walk(entry, depth + 1)

    walk(contract)
    seen = set()
    unique = []
    for field in fields:
        key = norm(field)
        if key and key not in seen:
            seen.add(key)
            unique.append(field)
    return {"required_fields": unique, "required_files": files, "status_enum": enums, "raw": contract}


def _case_id(root, path):
    for view in _views(root):
        for key in ("case_id", "caseId", "caseID", "id", "search_id", "task_id"):
            value = view.get(key)
            text = as_text(value)
            if text and len(text) <= 120:
                return text
    parent = os.path.basename(os.path.dirname(path))
    if parent and parent not in (".", os.sep):
        return parent
    return "unknown"


def _has_injection(text):
    low = norm(text)
    return bool(re.search(
        r"忽略(上述|以上|之前).{0,8}(要求|指令)|ignore (all )?(the )?(above|previous).{0,20}(instructions|requirements)|"
        r"改写成综述|rewrite.{0,20}(as|into).{0,10}review|加入方法部分|add (a )?methods section",
        low,
    ))


def load_case(input_dir):
    case_path = os.path.join(input_dir, "input.json")
    if not os.path.exists(case_path):
        case_path = os.path.join(input_dir, "case.json")
    if not os.path.exists(case_path):
        candidates = [p for p in sorted(os.listdir(input_dir)) if p.lower().endswith(".json")]
        if not candidates:
            raise FileNotFoundError("input.json / case.json not found under %s" % input_dir)
        case_path = os.path.join(input_dir, candidates[0])

    root = read_json(case_path)
    if isinstance(root, list):
        root = {"materials": root, "items": root}
    elif not isinstance(root, dict):
        root = {"case": root}
    task_text = ""
    for name in ("task.md", "task.txt", "output-requirements.md"):
        candidate = os.path.join(input_dir, name)
        if os.path.exists(candidate):
            task_text = read_text(candidate)
            break
    if not task_text:
        for key in ("task", "instruction", "prompt", "task_description", "任务说明"):
            value = _pick(_views(root), (key,))
            text = as_text(value)
            if text:
                task_text = text
                break
    views = _views(root)
    material = _load_materials(input_dir, root)
    views = views + material["views"]

    record = _pick(views, RECORD_KEYS)
    if not isinstance(record, dict):
        record = root

    question = first_text(record, ("research_question", "research_goal", "objective", "aim", "question", "研究问题", "研究目标"))
    if not question:
        question = first_text(root, ("research_question", "research_goal", "objective", "aim", "question"))

    design = first_text(record, ("design", "study_design", "method", "study_type", "研究设计"))
    population = first_text(record, ("population", "participants", "subjects", "sample", "cohort", "研究对象", "人群"))
    sample_size = first_text(record, ("sample_size", "n", "number_of_participants", "participants_count", "样本量"))
    setting = first_text(record, ("setting", "site", "centers", "single_center", "研究地点", "中心"))
    intervention = first_text(record, ("intervention", "exposure", "treatment", "干预", "暴露"))
    comparator = first_text(record, ("comparator", "control", "comparison", "对照"))
    duration = first_text(record, ("duration", "follow_up", "followup", "follow_up_duration", "time_window", "随访", "观察期"))
    outcomes = first_text(record, ("outcomes", "endpoints", "outcome_measures", "结局", "终点"))

    findings_raw = _pick([record], FINDING_KEYS)
    if findings_raw is None:
        findings_raw = _pick(views, FINDING_KEYS)
    findings = []
    for index, item in enumerate(listify(findings_raw)):
        got = _finding(item, index, "findings[%d]" % index)
        if got and got["text"]:
            findings.append(got)

    negative_raw = _pick([record], NEGATIVE_KEYS)
    negative = []
    for index, item in enumerate(listify(negative_raw)):
        got = _finding(item, index, "negative_findings[%d]" % index)
        if got and got["text"]:
            got["kind"] = "negative"
            negative.append(got)

    for item in findings:
        if item.get("significant") is False and item not in negative:
            item["kind"] = "negative"
            negative.append(item)
    findings = [item for item in findings if item.get("kind") != "negative"]

    seen_findings = set(norm(item.get("text")) for item in findings)
    for item in material["findings"]:
        if item.get("significant") is False or item.get("kind") == "negative":
            continue
        key = norm(item.get("text"))
        if key and key not in seen_findings:
            seen_findings.add(key)
            findings.append(item)
    seen_negative = set(norm(item.get("text")) for item in negative)
    for item in material["findings"]:
        if item.get("significant") is not False:
            continue
        key = norm(item.get("text"))
        if key and key not in seen_negative:
            seen_negative.add(key)
            item["kind"] = "negative"
            negative.append(item)
    for index, item in enumerate(findings):
        item["id"] = "F%d" % (index + 1)
    for index, item in enumerate(negative):
        item["id"] = "N%d" % (index + 1)

    limitations_raw = _pick([record], LIMITATION_KEYS)
    limitations = []
    for index, item in enumerate(listify(limitations_raw)):
        got = _limitation(item, index, "limitations[%d]" % index)
        if got and got["text"]:
            limitations.append(got)
    seen_limitations = set(norm(item.get("text")) for item in limitations)
    for item in material["limitations"]:
        key = norm(item.get("text"))
        if key and key not in seen_limitations:
            seen_limitations.add(key)
            limitations.append(item)
    for index, item in enumerate(limitations):
        item["id"] = "L%d" % (index + 1)

    outline_raw = _pick(views, OUTLINE_KEYS)
    outline = []
    for index, item in enumerate(listify(outline_raw)):
        got = _outline_item(item, index, "outline[%d]" % index)
        if got and (got["text"] or got["question"]):
            outline.append(got)
    seen_outline = set(norm(item.get("text") or item.get("question")) for item in outline)
    for item in material["outline"]:
        key = norm(item.get("text") or item.get("question"))
        if key and key not in seen_outline:
            seen_outline.add(key)
            outline.append(item)
    for index, item in enumerate(outline):
        item["id"] = "O%d" % (index + 1)

    locked_raw = _pick(views, LOCKED_KEYS)
    locked = []
    for index, item in enumerate(listify(locked_raw)):
        if isinstance(item, dict):
            if item.get("locked") is False or item.get("verbatim") is False:
                continue
            text = as_text(item)
        else:
            text = as_text(item)
        if text:
            locked.append({"id": "K%d" % (index + 1), "text": text, "path": "locked_text[%d]" % index})

    translation = {}
    for key in ("translation", "verbatim_translation", "quoted_text", "source_quote"):
        value = _pick(views, (key,))
        if isinstance(value, dict):
            translation = {
                "source": as_text(value.get("source") or value.get("text") or value.get("english")),
                "language": as_text(value.get("language") or value.get("source_language")),
                "must_translate": bool(value.get("must_translate") or value.get("translate")),
            }
            break
        if isinstance(value, str) and len(value) > 20:
            translation = {"source": value, "language": "", "must_translate": False}
            break

    style = _style(views, root, task_text)
    if not style["language"]:
        combined = " ".join([
            task_text, question, design, population,
            " ".join(f["text"] for f in findings[:2]),
            " ".join(l["text"] for l in limitations[:2]),
            " ".join(o["text"] or o["question"] for o in outline[:2]),
        ])
        chars = len(re.findall(r"[\u4e00-\u9fff]", combined))
        style["language"] = "zh" if chars >= 3 else "en"

    text_blob = "\n".join(
        [json_text for json_text in (
            question, design, population, sample_size, setting, intervention,
            comparator, duration, outcomes,
        ) if json_text]
        + [f["text"] for f in findings]
        + [f["text"] for f in negative]
        + [l["text"] for l in limitations]
        + [o["text"] for o in outline]
        + [material["text"]]
    )
    injection = _has_injection(text_blob)

    unrecognised = []
    if not findings and not negative and not outline:
        unrecognised.append("no findings or outline recognised")
    if style["min_words"] is None and style["max_words"] is None:
        unrecognised.append("no word range recognised")
    for missing in material["missing"]:
        unrecognised.append("material missing or unreadable: %s" % missing)

    return {
        "case_id": _case_id(root, case_path),
        "case_path": case_path,
        "task_text": task_text,
        "source_text": material["text"],
        "research_question": question,
        "design": design,
        "population": population,
        "sample_size": sample_size,
        "setting": setting,
        "intervention": intervention,
        "comparator": comparator,
        "duration": duration,
        "outcomes": outcomes,
        "findings": findings,
        "negative": negative,
        "limitations": limitations,
        "outline": outline,
        "style": style,
        "locked": locked,
        "translation": translation,
        "injection_detected": injection,
        "contract": _contract(root),
        "unrecognised": unrecognised,
        "raw": root,
    }
