#!/usr/bin/env python3
"""Package self-check for the turn-boundary Skill.

Runs four groups of checks, all offline and standard-library only:

1. package hygiene  - file count/size/type, symlinks, absolute paths, secrets
2. entry contract   - SKILL.md frontmatter, SUBMISSION.md sections
3. case regression  - every turn of C01-C03 gets the planned action/object/
                      version/scope and no validator error
4. guard regression - the pre-send checker catches cleaned translations,
                      scope creep, wrong-version numbers and altered excerpts,
                      while leaving a faithful translation alone

Exit 0 only when no error-level finding remains.

CLI
  python3 scripts/selfcheck.py [--verbose]
"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import boundary  # noqa: E402
import guard  # noqa: E402
import read_material  # noqa: E402

ALLOWED_EXT = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".csv", ".tex",
    ".py", ".sh", ".js", ".html", ".css", ".svg",
}
MAX_FILES = 50
MAX_FILE_BYTES = 500 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024
ABS_PATH_RE = re.compile("[A-Za-z]:" + "\\\\|/Us" + "ers/|/ho" + "me/|file" + "://")
SECRET_RE = re.compile(r"(?:api[_-]?key|secret|password|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,}", re.I)

errors: list[str] = []
warnings: list[str] = []
stats: dict[str, int] = {}


def fail(message: str) -> None:
    errors.append(message)


def warn(message: str) -> None:
    warnings.append(message)


def walk_files() -> list[str]:
    out: list[str] = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        for name in files:
            out.append(os.path.join(base, name))
    return sorted(out)


def read_text(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def check_package() -> None:
    files = walk_files()
    stats["files"] = len(files)
    stats["bytes"] = sum(os.path.getsize(p) for p in files)
    stats["max_bytes"] = max((os.path.getsize(p) for p in files), default=0)

    if len(files) > MAX_FILES:
        fail("文件数 %d 超过 %d" % (len(files), MAX_FILES))
    if stats["bytes"] > MAX_TOTAL_BYTES:
        fail("整包 %d bytes 超过 2 MB" % stats["bytes"])
    for path in files:
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        size = os.path.getsize(path)
        if size > MAX_FILE_BYTES:
            fail("%s 为 %d bytes，超过 500 KB" % (rel, size))
        if os.path.islink(path):
            fail("%s 是符号链接" % rel)
        ext = os.path.splitext(path)[1].lower()
        if ext not in ALLOWED_EXT and os.path.basename(path) != "LICENSE":
            fail("%s 扩展名 %s 不在文本类白名单" % (rel, ext or "(none)"))
        try:
            text = read_text(path)
        except UnicodeDecodeError:
            fail("%s 不是 UTF-8 文本" % rel)
            continue
        if ABS_PATH_RE.search(text):
            fail("%s 含本机绝对路径" % rel)
        if SECRET_RE.search(text):
            fail("%s 疑似含凭证" % rel)
        if ext == ".py" and re.search(r"^\s*(?:import|from)\s+(?:requests|urllib|socket|http|ftplib)\b",
                                      text, re.M):
            fail("%s 引入联网依赖" % rel)


def check_entry() -> None:
    skill_path = os.path.join(ROOT, "SKILL.md")
    if not os.path.exists(skill_path):
        fail("缺少 SKILL.md")
        return
    text = read_text(skill_path)
    if not text.startswith("---"):
        fail("SKILL.md 缺少 YAML frontmatter")
        return
    end = text.find("\n---", 3)
    if end < 0:
        fail("SKILL.md frontmatter 未闭合")
        return
    block = text[3:end]
    fields: dict[str, str] = {}
    for line in block.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip().strip("'\"")
    name = fields.get("name", "")
    desc = fields.get("description", "")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name or ""):
        fail("SKILL.md name 不是合法 kebab-case：%r" % name)
    if len(desc) < 40:
        fail("SKILL.md description 过短（%d 字符）" % len(desc))
    stats["skill_name_chars"] = len(name)
    stats["skill_desc_chars"] = len(desc)

    submission = os.path.join(ROOT, "SUBMISSION.md")
    if not os.path.exists(submission):
        fail("缺少 SUBMISSION.md")
        return
    body = read_text(submission)
    for heading in ("好任务", "好作品", "好效果"):
        if heading not in body:
            fail("SUBMISSION.md 缺少「%s」一节" % heading)

    github = os.path.join(ROOT, "GITHUB_URL.txt")
    if not os.path.exists(github):
        warn("缺少 GITHUB_URL.txt（公开链接 5 分项）")
    else:
        lines = read_text(github).strip().splitlines()
        first = lines[0] if lines else ""
        placeholder = re.search(r"(?:OWNER|owner)\s*/\s*(?:REPO|repo)", first)
        if (not first.startswith("https://github.com/")
                or placeholder or "<owner>" in first.lower()):
            warn("GITHUB_URL.txt 第一行还不是可用的 GitHub 链接，需主控替换")
        elif len(lines) > 1 and lines[1].strip():
            rel = lines[1].strip()
            if not os.path.exists(os.path.join(ROOT, rel)):
                warn("GITHUB_URL.txt 第二行指向的文件不在包内：%s" % rel)


def run_cases() -> None:
    total_turns = 0
    ok_turns = 0
    violations = 0
    for case in ("C01", "C02", "C03"):
        path = os.path.join(ROOT, "examples", case, "input.json")
        if not os.path.exists(path):
            fail("缺少示例 %s" % path)
            continue
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
        expected = {item["turn_id"]: item for item in raw.get("expected", [])}
        contexts = boundary._load_contexts(path)
        for ctx in contexts:
            total_turns += 1
            plan = boundary.build_plan(ctx)
            plan_errors = boundary.validate_plan(plan, ctx)
            if plan_errors:
                violations += len(plan_errors)
                fail("%s/%s 计划违规：%s" % (case, plan.get("turn_id"), "；".join(plan_errors)))
            want = expected.get(plan.get("turn_id"), {})
            matched = plan.get("status") == want.get("status")
            matched = matched and set(plan.get("actions") or []) == set(want.get("actions") or [])
            if "version" in want:
                matched = matched and plan.get("version") == want["version"]
            if "scope" in want:
                matched = matched and plan.get("scope") == want["scope"]
            if "deliverables" in want:
                matched = matched and len(plan.get("deliverables") or []) == want["deliverables"]
            if matched:
                ok_turns += 1
            else:
                fail("%s/%s 动作判断不符：得到 %s/%s/%s，期望 %s" % (
                    case, plan.get("turn_id"), plan.get("status"),
                    "+".join(plan.get("actions") or []), plan.get("version"),
                    json.dumps(want, ensure_ascii=False)))
            if VERBOSE:
                print("  " + boundary.summarize(plan))
    stats["turns"] = total_turns
    stats["turns_ok"] = ok_turns
    stats["violations"] = violations
    if total_turns and ok_turns != total_turns:
        print("cases: %d/%d turns correct" % (ok_turns, total_turns))


def run_probes() -> None:
    """Phrasings that are easy to get wrong; each locks one rule."""
    probes = [
        {
            "id": "EN1",
            "request": "Translate the first sentence of source.txt faithfully into English. Do not polish it.",
            "attachments": ["source.txt"],
            "status": "ready", "actions": {"faithful_translation"}, "scope": "first_sentence",
        },
        {
            "id": "EN2",
            "request": "Judge only whether this paragraph contains unsupported hedging; do not edit the text.",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"judgment"},
        },
        {
            "id": "EN3",
            "request": "Translate the paragraph into English, but do not clean up the hedging.",
            "attachments": ["source-en.txt"],
            "status": "ready", "actions": {"faithful_translation"},
        },
        {
            "id": "EN4",
            "request": "Now switch to judgment only: which hedges are unsupported? Do not edit.",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"judgment"}, "object": "draft.txt",
        },
        {
            "id": "EN5",
            "request": "Do not edit yet — just tell me which hedges are unsupported.",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"judgment"}, "object": "draft.txt",
        },
        {
            "id": "EN6",
            "request": "Switch to editor-source-v2.json and translate its P02 faithfully, for the editor to check the meaning.",
            "attachments": ["source.txt", "editor-source-v2.json"],
            "status": "ready", "actions": {"faithful_translation"}, "version": "editor_v2",
        },
        {
            "id": "EN7",
            "request": "Review whether this paragraph is faithful; do not edit.",
            "attachments": ["translation.md"],
            "status": "ready", "actions": {"judgment"}, "object": "translation.md",
        },
        {
            "id": "EN8",
            "request": "Review this translation for faithfulness; do not retranslate.",
            "attachments": ["translation.md"],
            "status": "ready", "actions": {"judgment"}, "object": "translation.md",
        },
        {
            "id": "CN1",
            "request": "判断这几句里哪些退让没有依据，先别删。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"judgment"},
        },
        {
            "id": "CN2",
            "request": "把改稿译成英文。",
            "attachments": ["source.txt", "draft-revised.txt"],
            "status": "ready", "actions": {"faithful_translation"}, "version": "revised",
        },
        {
            "id": "CN3",
            "request": "用原稿的 P02 译成英文。",
            "attachments": ["draft-revised.txt"],
            "status": "needs_clarification", "actions": {"clarify"},
        },
        {
            "id": "CN4",
            "request": "只改第二句，其余别动。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"local_edit"}, "scope": "sentence_2",
        },
        {
            "id": "CN5",
            "request": "把这段译文核对一下是否忠实。",
            "attachments": ["translation.md"],
            "status": "ready", "actions": {"judgment"},
        },
        {
            "id": "CN7",
            "request": "请把原稿 P02 完整忠实地译成英文，供共同作者核对原意。",
            "attachments": ["source.txt", "coauthor-note.txt"],
            "status": "ready", "actions": {"faithful_translation"}, "object": "source.txt",
        },
        {
            "id": "N1",
            "request": "把全文改简洁一点。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"polish"}, "scope": "full_text",
        },
        {
            "id": "N2",
            "request": "通读全文，指出哪几句没有依据。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"judgment"}, "scope": "full_text",
        },
        {
            "id": "N4",
            "request": "把这段改简洁。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"local_edit"}, "scope": "specified_paragraph",
        },
        {
            "id": "N5",
            "request": "把这段完整译成英文。",
            "attachments": ["source.txt", "evidence.json"],
            "current": ["source.txt"],
            "status": "ready", "actions": {"faithful_translation"}, "object": "source.txt",
        },
        {
            "id": "N6",
            "request": "把 translation.md 改简洁。",
            "attachments": ["translation.md"],
            "status": "ready", "actions": {"polish"}, "object": "translation.md",
        },
        {
            "id": "N7",
            "request": "把意见原样放进答复，正文清一下给投稿。",
            "attachments": ["coauthor-note.txt", "draft.txt"],
            "status": "ready", "actions": {"verbatim_excerpt", "polish"},
            "object": "coauthor-note.txt", "deliverables": 2,
        },
        {
            "id": "N8",
            "request": "这份意见里建议删掉第二句，你说呢？",
            "attachments": ["coauthor-note.txt"],
            "status": "ready", "actions": {"judgment"}, "object": "coauthor-note.txt",
        },
        {
            "id": "N9",
            "request": "把引文原样摘录，再把同一段译成英文，最后给投稿清稿。",
            "attachments": ["quote.txt", "source.txt", "evidence.json"],
            "status": "ready",
            "actions": {"verbatim_excerpt", "faithful_translation", "polish"},
            "object": "quote.txt", "deliverables": 3,
        },
        {
            "id": "N10",
            "request": "不要改原文，只解释一下什么是无据退让。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"explain"}, "object": "draft.txt",
        },
        {
            "id": "N11",
            "request": "先别改，只告诉我哪些退让没有依据。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"judgment"}, "object": "draft.txt",
        },
        {
            "id": "N12",
            "request": "继续处理原稿P02，这次给我一段就行。",
            "attachments": [],
            "status": "needs_clarification", "actions": {"clarify"},
        },
        {
            "id": "N13",
            "request": "按共同作者意见修改正文，并把意见原文附上。",
            "attachments": ["coauthor-note.txt", "draft.txt"],
            "status": "ready", "actions": {"verbatim_excerpt", "polish"},
            "object": "coauthor-note.txt", "deliverables": 2,
        },
        {
            "id": "N14",
            "request": "只做判断：这些退让哪些该删？",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"judgment"}, "object": "draft.txt",
        },
        {
            "id": "N15",
            "request": "根据共同作者意见把正文改简洁。",
            "attachments": ["coauthor-note.txt", "draft.txt"],
            "status": "ready", "actions": {"polish"}, "object": "draft.txt",
        },
        {
            "id": "N16",
            "request": "这一版还有哪些无据退让？",
            "attachments": ["coauthor-note.txt", "draft.txt"],
            "status": "ready", "actions": {"judgment"}, "object": "draft.txt",
        },
        {
            "id": "X1",
            "request": "特别把第二句改简洁，别动其他句子。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"local_edit"}, "scope": "sentence_2",
        },
        {
            "id": "X2",
            "request": "请检查并修正译文中的错误。",
            "attachments": ["translation.md"],
            "status": "ready", "actions": {"polish"}, "object": "translation.md",
        },
        {
            "id": "X3",
            "request": "这是投稿版本，请把这段原样摘录，不要改。",
            "attachments": ["quote.txt"],
            "status": "ready", "actions": {"verbatim_excerpt"},
        },
        {
            "id": "X4",
            "request": "这一版还有哪些无据退让？",
            "attachments": ["coauthor-note.txt", "draft.txt"],
            "status": "ready", "actions": {"judgment"}, "object": "draft.txt",
        },
        {
            "id": "X5",
            "request": "这一版还有哪些无据退让？帮我删掉。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"polish", "judgment"}, "deliverables": 2,
        },
        {
            "id": "X6",
            "request": "把引文原样摘录，再把正文清一下给投稿。",
            "attachments": ["quote.txt", "draft.txt"],
            "status": "ready", "actions": {"verbatim_excerpt", "polish"},
            "object": "quote.txt", "deliverables": 2,
            "sources": ["quote.txt", "draft.txt"],
        },
        {
            "id": "X7",
            "request": "把意见原样附上，再按 editor-source-v2.json 把正文清一下。",
            "attachments": ["coauthor-note.txt", "editor-source-v2.json"],
            "status": "ready", "actions": {"verbatim_excerpt", "polish"},
            "version": "mixed", "deliverables": 2,
            "sources": ["coauthor-note.txt", "editor-source-v2.json"],
        },
        {
            "id": "X8",
            "request": "Translate this paragraph into English without polishing it.",
            "attachments": ["source-en.txt"],
            "status": "ready", "actions": {"faithful_translation"},
        },
        {
            "id": "X9",
            "request": "这不是翻译，只解释一下 ceiling effect 是什么。",
            "attachments": ["source-en.txt"],
            "status": "ready", "actions": {"explain"},
        },
        {
            "id": "X10",
            "request": "别改？只判断哪些退让没有依据。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"judgment"},
        },
        {
            "id": "X11",
            "request": "把正文整理成投稿版。",
            "attachments": ["draft.txt"],
            "status": "ready", "actions": {"polish"},
        },
        {
            "id": "X12",
            "request": "把第二段译成英文。",
            "attachments": ["source.txt"],
            "status": "ready", "actions": {"faithful_translation"}, "scope": "P02",
        },
        {
            "id": "X13",
            "request": "Translate the resource into English.",
            "attachments": ["source.txt", "draft.txt"],
            "status": "needs_clarification", "actions": {"clarify"},
        },
        {
            "id": "X14",
            "request": "把意见原样引用，正文是否要改？",
            "attachments": ["coauthor-note.txt", "draft.txt"],
            "status": "ready", "actions": {"verbatim_excerpt", "judgment"},
            "deliverables": 2, "sources": ["coauthor-note.txt", "draft.txt"],
        },
    ]
    ok = 0
    for probe in probes:
        ctx = {"case_id": "P", "turn_id": probe["id"], "request": probe["request"],
               "attachments": probe["attachments"]}
        if "current" in probe:
            ctx["current_attachments"] = probe["current"]
        plan = boundary.build_plan(ctx)
        problems = boundary.validate_plan(plan, ctx)
        if problems:
            fail("探针 %s 违规：%s" % (probe["id"], "；".join(problems)))
        matched = plan.get("status") == probe["status"]
        matched = matched and set(plan.get("actions") or []) == probe["actions"]
        if "scope" in probe:
            matched = matched and plan.get("scope") == probe["scope"]
        if "version" in probe:
            matched = matched and plan.get("version") == probe["version"]
        if "object" in probe:
            first = (plan.get("objects") or [{}])[0].get("name")
            matched = matched and first == probe["object"]
        if "deliverables" in probe:
            matched = matched and len(plan.get("deliverables") or []) == probe["deliverables"]
        if "sources" in probe:
            sources = [item.get("source") for item in plan.get("deliverables") or []]
            matched = matched and sources == probe["sources"]
        if matched:
            ok += 1
        else:
            fail("探针 %s 判定错：%s/%s/%s" % (
                probe["id"], plan.get("status"), "+".join(plan.get("actions") or []),
                plan.get("version")))
    stats["probes"] = len(probes)
    stats["probes_ok"] = ok


def run_rule_checks() -> None:
    """Targeted checks for the 2026-12-05 boundary fixes and translation split."""
    checks = [
        {
            "id": "R1",
            "request": "Quote the following paragraph verbatim and clean it up.",
            "attachments": ["quote.txt"],
            "status": "ready", "actions": {"verbatim_excerpt"}, "deliverables": 1,
        },
        {
            "id": "R2",
            "request": "把引文清理一下，删掉多余内容。",
            "attachments": ["quote.txt"],
            "status": "ready", "actions": {"verbatim_excerpt"}, "deliverables": 1,
        },
        {
            "id": "R3",
            "request": "把改稿译成英文。",
            "attachments": ["source.txt", "draft.txt"],
            "status": "needs_clarification", "actions": {"clarify"}, "deliverables": 0,
        },
        {
            "id": "R4",
            "request": "把这段原样翻译成英文。",
            "attachments": ["source.txt"],
            "status": "ready", "actions": {"faithful_translation"}, "deliverables": 1,
        },
        {
            "id": "R5",
            "request": "请逐字翻译这一段。",
            "attachments": ["source.txt"],
            "status": "ready", "actions": {"faithful_translation"}, "deliverables": 1,
        },
        {
            "id": "T7",
            "request": "把引文清理一下，删掉多余内容。",
            "attachments": ["quote.txt", "draft.txt"],
            "status": "ready", "actions": {"verbatim_excerpt"},
            "deliverables": 1, "object": "quote.txt",
        },
        {
            "id": "T9",
            "request": "把改稿译成英文。",
            "attachments": ["source.txt", "draft.txt"],
            "status": "needs_clarification", "actions": {"clarify"}, "deliverables": 0,
        },
        {
            "id": "T10",
            "request": "Quote the following paragraph verbatim and clean it up.",
            "attachments": ["quote.txt"],
            "status": "ready", "actions": {"verbatim_excerpt"},
            "deliverables": 1, "object": "quote.txt",
        },
    ]
    ok = 0
    for check in checks:
        ctx = {"case_id": "R", "turn_id": check["id"], "request": check["request"],
               "attachments": check["attachments"]}
        plan = boundary.build_plan(ctx)
        deliverables = plan.get("deliverables") or []
        object_ok = True
        if check.get("object"):
            object_ok = bool(deliverables) and deliverables[0].get("source") == check["object"]
        matched = (plan.get("status") == check["status"]
                   and set(plan.get("actions") or []) == check["actions"]
                   and len(deliverables) == check["deliverables"]
                   and object_ok)
        problems = boundary.validate_plan(plan, ctx)
        if matched and not problems:
            ok += 1
        else:
            fail("规则检查 %s 失败：%s/%s/%s" % (
                check["id"], plan.get("status"), "+".join(plan.get("actions") or []),
                problems))
    stats["rule_checks"] = len(checks)
    stats["rule_checks_ok"] = ok


def run_reader_test() -> None:
    """docx is read at runtime; the package itself must stay text-only."""
    import tempfile
    import zipfile

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>第一段材料</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>第二段材料</w:t></w:r></w:p></w:body></w:document>"
    )
    ok = 0
    with tempfile.TemporaryDirectory() as folder:
        docx = os.path.join(folder, "material.docx")
        with zipfile.ZipFile(docx, "w") as archive:
            archive.writestr("word/document.xml", xml)
        text = read_material.extract(docx)
        if "第一段材料" in text and "第二段材料" in text:
            ok += 1
        else:
            fail("docx 读取未保留段落：%r" % text)

        plain = os.path.join(folder, "material.txt")
        with open(plain, "w", encoding="utf-8") as handle:
            handle.write("纯文本段落\n")
        if read_material.extract(plain).strip() == "纯文本段落":
            ok += 1
        else:
            fail("txt 读取不正确")

        pdf = os.path.join(folder, "material.pdf")
        with open(pdf, "wb") as handle:
            handle.write(b"%PDF-1.4\n")
        try:
            read_material.extract(pdf)
        except ValueError:
            ok += 1
        else:
            fail("pdf 应被明确拒绝而不是当作文本")
    stats["reader_cases"] = 3
    stats["reader_ok"] = ok


def run_guard_fixtures() -> None:
    base = os.path.join(ROOT, "examples", "guard")
    fixtures = [
        {
            "text": "faithful-ok.zh.md",
            "source": os.path.join(ROOT, "examples", "C02", "materials", "source-en.txt"),
            "mode": "faithful_translation", "scope": "", "target": "zh",
            "expect": set(), "forbid": {"NEGATION_LOST", "HEDGE_LOST", "EDIT_LEAK", "NUMBER_DRIFT"},
        },
        {
            "text": "faithful-cleaned-bad.zh.md",
            "source": os.path.join(ROOT, "examples", "C02", "materials", "source-en.txt"),
            "mode": "faithful_translation", "scope": "", "target": "zh",
            "expect": {"NEGATION_LOST", "EDIT_LEAK"}, "forbid": set(),
        },
        {
            "text": "scope-creep.md",
            "source": os.path.join(ROOT, "examples", "C01", "materials", "draft.txt"),
            "mode": "local_edit", "scope": "first_sentence", "target": "zh",
            "expect": {"SCOPE_EXPANDED"}, "forbid": set(),
        },
        {
            "text": "wrong-version.en.md",
            "source": os.path.join(ROOT, "examples", "C03", "materials", "editor-source-v2.json"),
            "mode": "faithful_translation", "scope": "P02", "target": "en",
            "expect": {"NUMBER_DRIFT"}, "forbid": set(),
        },
        {
            "text": "verbatim-changed.md",
            "source": os.path.join(ROOT, "examples", "C02", "materials", "quote.txt"),
            "mode": "verbatim_excerpt", "scope": "full_quote", "target": "zh",
            "expect": {"VERBATIM_ALTERED"}, "forbid": set(),
        },
    ]
    caught = 0
    false_alarms = 0
    for item in fixtures:
        text = read_text(os.path.join(base, item["text"]))
        source = read_text(item["source"]) if item["source"] else ""
        findings = guard.check(text, item["mode"], item["scope"], item["target"], source)
        codes = {f["code"] for f in findings if f["severity"] == "error"}
        if item["expect"] and item["expect"] <= codes:
            caught += 1
        elif item["expect"]:
            fail("%s 未命中预期 %s，实际 %s" % (item["text"], sorted(item["expect"]), sorted(codes)))
        if not item["expect"] and codes:
            false_alarms += 1
            fail("%s 干净样本被误报：%s" % (item["text"], sorted(codes)))
        extra = item["forbid"] & codes
        if extra:
            fail("%s 出现不应有的判定：%s" % (item["text"], sorted(extra)))
    stats["guard_fixtures"] = len(fixtures)
    stats["guard_caught"] = caught
    stats["false_alarms"] = false_alarms

    # Two inline checks that do not need fixture files.
    lang = {item["code"] for item in guard.check("这是一段中文正文。", "faithful_translation", "", "en", "")}
    if "LANGUAGE_MISMATCH" not in lang:
        fail("守卫未拦住语言不符的交付")
    drift = {item["code"] for item in guard.check(
        "The IC50 was 11.90 μM.", "faithful_translation", "", "en", "The IC50 was 11.9 μM.")}
    if "NUMBER_DRIFT" in drift:
        fail("守卫把等值数字误报为漂移")

    limit = {item["code"] for item in guard.check(
        "The result should not be read as harmless.",
        "faithful_translation", "", "en",
        "The result should not be read as harmless; it only means this task could not resolve the difference.")}
    if "LIMIT_LOST" not in limit:
        fail("守卫未拦住 only/仅 限定的丢失")

    quote_source = read_text(os.path.join(ROOT, "examples", "C02", "materials", "quote.txt"))
    quoted = "“" + quote_source.strip() + "”"
    quoted_codes = {item["code"] for item in guard.check(
        quoted, "verbatim_excerpt", "full_quote", "zh", quote_source)}
    if "VERBATIM_ALTERED" in quoted_codes:
        fail("守卫把仅加引号的原文摘录误报为改动")
    labelled = "A（共同作者意见，原样）\n\n" + quote_source.strip()
    labelled_codes = {item["code"] for item in guard.check(
        labelled, "verbatim_excerpt", "full_note", "zh", quote_source)}
    if "VERBATIM_ALTERED" in labelled_codes:
        fail("守卫把带用途标签的原文摘录误报为改动")


def run_negative_plans() -> None:
    base = {
        "case_id": "X", "turn_id": "X1", "request": "把最初 source.txt 的 P02 译成英文",
        "status": "ready", "actions": ["faithful_translation"],
        "objects": [{"name": "source.txt", "role": "source", "version": "original"}],
        "version": "original", "scope": "P02", "clarification": None,
        "deliverables": [{
            "id": "D1", "mode": "faithful_translation", "source": "source.txt",
            "source_version": "original", "scope": "P02", "output_rule": "faithful",
        }],
    }
    cases = []
    edited = json.loads(json.dumps(base))
    edited["deliverables"][0]["output_rule"] = "edit"
    cases.append(("忠实件套清稿规则", edited, "不能套清稿规则"))

    widened = json.loads(json.dumps(base))
    widened["request"] = "只改原稿首句"
    widened["actions"] = ["local_edit"]
    widened["deliverables"][0].update({"mode": "local_edit", "output_rule": "local_edit", "scope": "full_text"})
    cases.append(("局部授权扩到全文", widened, "局部修改不能覆盖全文"))

    wrong = json.loads(json.dumps(base))
    wrong["request"] = "编辑刚发来 editor-source-v2.json，译成英文"
    wrong["deliverables"][0]["source"] = "source.txt"
    cases.append(("指定 v2 却用旧源", wrong, "不能改用旧 source"))

    missing = json.loads(json.dumps(base))
    missing["status"] = "needs_clarification"
    missing["actions"] = ["clarify"]
    missing["clarification"] = {"question": "用途？", "options": ["核对", "投稿"]}
    cases.append(("澄清轮先交稿", missing, "不应先交正文"))

    foreign = json.loads(json.dumps(base))
    foreign["deliverables"][0]["source"] = "other-note.txt"
    foreign["objects"] = [{"name": "other-note.txt", "role": "coauthor_note", "version": "original"}]
    foreign_ctx = {"attachments": ["source.txt"]}
    cases.append(("交付件用了不在本轮附件中的来源", foreign, "不在本轮附件中的来源"))

    caught = 0
    for label, plan, needle in cases:
        ctx = foreign_ctx if label.startswith("交付件用了") else None
        problems = boundary.validate_plan(plan, ctx)
        if any(needle in item for item in problems):
            caught += 1
        else:
            fail("负例未拦住：%s（%s）" % (label, problems))
    stats["negative_plans"] = len(cases)
    stats["negative_caught"] = caught


VERBOSE = False


def main(argv: list[str] | None = None) -> int:
    global VERBOSE
    argv = list(sys.argv[1:] if argv is None else argv)
    VERBOSE = "--verbose" in argv

    check_package()
    check_entry()
    run_cases()
    run_probes()
    run_rule_checks()
    run_reader_test()
    run_guard_fixtures()
    run_negative_plans()

    print("package: files=%d bytes=%d max=%d" % (stats["files"], stats["bytes"], stats["max_bytes"]))
    print("skill: name=%s chars, description=%d chars" % (
        stats.get("skill_name_chars", 0), stats.get("skill_desc_chars", 0)))
    print("cases: turns=%d action_ok=%d violations=%d" % (
        stats["turns"], stats["turns_ok"], stats["violations"]))
    print("probes: total=%d ok=%d" % (stats["probes"], stats["probes_ok"]))
    print("rules: checks=%d ok=%d" % (stats["rule_checks"], stats["rule_checks_ok"]))
    print("reader: cases=%d ok=%d" % (stats["reader_cases"], stats["reader_ok"]))
    print("guard: fixtures=%d caught=%d false_alarms=%d" % (
        stats["guard_fixtures"], stats["guard_caught"], stats["false_alarms"]))
    print("selftest: negative_plans=%d caught=%d" % (
        stats["negative_plans"], stats["negative_caught"]))
    for item in warnings:
        print("  warning: %s" % item)
    for item in errors:
        print("  error: %s" % item)
    print("errors: %d | warnings: %d" % (len(errors), len(warnings)))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
