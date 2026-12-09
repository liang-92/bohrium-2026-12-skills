# -*- coding: utf-8 -*-
"""Single-pass entry: extract -> diagnose -> assemble -> verify -> selfcheck.

One invocation must leave a readable ``result.json``.  The model does the
rewriting inside the same run (writes ``work/rewrites.json``), then calls this
entry once.  There is no "wait for rewrites" second phase and no exit-2
failure mode: every branch writes ``result.json`` with status ``success``,
``partial`` or ``cannot_determine``.  Exit code 0 means a result was written;
exit code 1 means even the structured failure could not be written.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import common  # noqa: E402
    _COMMON_IMPORT_ERROR = None
except Exception as _common_exc:  # keep the entry able to write a structured failure
    common = None
    _COMMON_IMPORT_ERROR = _common_exc

for _stream in (sys.stdout, sys.stderr):
    _reconfigure = getattr(_stream, "reconfigure", None)
    if _reconfigure:
        try:
            _reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
STRICT = False
ARGS_OUT = ""
REQUIRED_SCRIPTS = ("common.py", "extract_docx.py", "diagnose.py",
                    "assemble.py", "verify.py", "selfcheck.py")
SCRIPT_TIMEOUT_SECONDS = 140


def _script_exe() -> str:
    """Return an existing Python executable; never return a dead sys.executable."""
    candidates = [sys.executable, shutil.which("python3"), shutil.which("python"),
                  "python3", "python"]
    seen = set()
    for candidate in candidates:
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        found = candidate if os.path.isfile(candidate) else shutil.which(candidate)
        if found and os.path.isfile(found):
            return found
    return "python3"


def _ensure_dir(path: str, fallback: str, required: bool = False) -> str:
    """Return a writable directory; repair a file at the requested path.

    ``required=True`` is used for the platform output directory.  It never
    redirects to ``work/output``: ``common.ensure_output_dir`` writes a valid
    placeholder ``result.json`` at the exact path, repairs a file/dir/ACL/read-
    only result where possible, and only raises when the path is a true
    read-only mount.
    """
    if required and common is not None and hasattr(common, "ensure_output_dir"):
        return common.ensure_output_dir(path)
    if common is not None and hasattr(common, "ensure_writable_dir"):
        try:
            return common.ensure_writable_dir(path)
        except Exception as exc:
            print("WARN directory %s is not writable: %s" % (path, exc))
            if required:
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        backup = "%s.invalid-%d" % (path, os.getpid())
                        n = 1
                        while os.path.exists(backup):
                            n += 1
                            backup = "%s.invalid-%d-%d" % (path, os.getpid(), n)
                        os.replace(path, backup)
                        os.makedirs(path, exist_ok=True)
                        probe = os.path.join(path, ".write-test-%d" % os.getpid())
                        with open(probe, "w", encoding="utf-8") as fh:
                            fh.write("ok")
                        os.remove(probe)
                        print("WARN repaired output directory %s (old -> %s)" % (path, backup))
                        return path
                except Exception:
                    pass
                raise
    else:
        try:
            if os.path.exists(path) and not os.path.isdir(path):
                backup = "%s.invalid-%d" % (path, os.getpid())
                os.replace(path, backup)
                print("WARN moved invalid output path %s -> %s" % (path, backup))
            os.makedirs(path, exist_ok=True)
            probe = os.path.join(path, ".write-test-%d" % os.getpid())
            with open(probe, "w", encoding="utf-8") as fh:
                fh.write("ok")
            os.remove(probe)
            return path
        except Exception as exc:
            print("WARN directory %s is not writable: %s" % (path, exc))
            if required:
                raise
    try:
        return common.ensure_writable_dir(fallback) if common is not None else _fallback_dir(fallback)
    except Exception:
        # The top-level ``main`` try owns the last-resort temp directory; this
        # helper must not create one outside that guard.
        raise


def _fallback_dir(path: str) -> str:
    if os.path.exists(path) and not os.path.isdir(path):
        os.replace(path, "%s.invalid-%d" % (path, os.getpid()))
    os.makedirs(path, exist_ok=True)
    probe = os.path.join(path, ".write-test-%d" % os.getpid())
    with open(probe, "w", encoding="utf-8") as fh:
        fh.write("ok")
    os.remove(probe)
    return path


def _write_json(path: str, payload) -> None:
    if common is not None:
        try:
            common.write_json(path, payload)
            return
        except Exception as exc:
            print("WARN common.write_json failed at %s: %s; retrying directly" % (path, exc))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def _write_text(path: str, text: str) -> None:
    if common is not None:
        try:
            common.write_text(path, text)
            return
        except Exception as exc:
            print("WARN common.write_text failed at %s: %s; retrying directly" % (path, exc))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def run_script(name, args, log_path=None):
    """Run a sibling script with fallbacks for a missing script or dead alias."""
    script = os.path.join(HERE, name)
    if not os.path.isfile(script):
        print("MISSING_SCRIPT %s" % script)
        return 127
    cmd = [_script_exe(), "-B", script] + [str(a) for a in args]
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    if log_path:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
        except Exception as exc:
            print("WARN cannot prepare log %s: %s; continuing without log" % (log_path, exc))
            return run_script(name, args, None)
        try:
            start = os.path.getsize(log_path)
        except OSError:
            start = 0
        try:
            with open(log_path, "a", encoding="utf-8", errors="replace") as log:
                log.write("\n$ %s\n" % os.path.basename(script))
                log.flush()
                proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, env=env,
                                      timeout=SCRIPT_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            print("SUBPROCESS_TIMEOUT %s: %ss" % (name, SCRIPT_TIMEOUT_SECONDS))
            return 124
        except Exception as exc:
            print("SUBPROCESS_ERROR %s: %s" % (name, exc))
            return 127
        print("%s rc=%d" % (name, proc.returncode))
        if proc.returncode != 0:
            try:
                with open(log_path, "rb") as log:
                    current = log.read()[start:].decode("utf-8", "replace")
                print("\n".join(current.splitlines()[-20:]))
            except OSError:
                pass
        return proc.returncode
    try:
        proc = subprocess.run(cmd, text=True, encoding="utf-8", errors="replace", env=env,
                              timeout=SCRIPT_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        print("SUBPROCESS_TIMEOUT %s: %ss" % (name, SCRIPT_TIMEOUT_SECONDS))
        return 124
    except Exception as exc:
        print("SUBPROCESS_ERROR %s: %s" % (name, exc))
        return 127
    if proc.stdout:
        print(proc.stdout, end="" if proc.stdout.endswith("\n") else "\n")
    if proc.stderr:
        print(proc.stderr, end="" if proc.stderr.endswith("\n") else "\n", file=sys.stderr)
    return proc.returncode


def seed_example(work, case_dir):
    """Copy only the case source (no pre-made targets or rewrites)."""
    if not case_dir:
        return ""
    os.makedirs(work, exist_ok=True)
    for name in ("manuscript.json",):
        src = os.path.join(case_dir, name)
        if os.path.isfile(src):
            shutil.copyfile(src, os.path.join(work, name))
    case = os.path.join(case_dir, "case.json")
    return case if os.path.isfile(case) else ""


def example_dir(name: str):
    base = os.path.join(SKILL, "examples")
    candidate = os.path.join(base, name)
    if os.path.isdir(candidate):
        return candidate
    return None


def _as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _case_doc_for(case_path: str, input_dir: str) -> dict:
    candidates = []
    if case_path:
        candidates.append(case_path)
    if common is not None and input_dir:
        found = common.find_case_file(input_dir)
        if found:
            candidates.append(found)
    for path in candidates:
        if not path or not os.path.isfile(path):
            continue
        doc = _as_dict(common.read_json(path, {}) if common is not None else {})
        nested = _as_dict(doc.get("case"))
        if nested:
            merged = dict(nested)
            for key, value in doc.items():
                if key != "case":
                    merged.setdefault(key, value)
            doc = merged
        if doc:
            return doc
    return {}


def _case_id_for(case_path: str, input_dir: str) -> str:
    doc = _case_doc_for(case_path, input_dir)
    if common is not None:
        return common.normalize_case_id(
            doc.get("case_id") or doc.get("caseId") or doc.get("id") or
            doc.get("case") or doc.get("name") or "unknown")
    return str(doc.get("case_id") or doc.get("id") or "unknown")


def write_cannot_determine(out: str, reason: str, case_id: str = "unknown",
                           code: str = "extract_error", item: str = "输入无法解析",
                           next_action: str = "确认 .docx 正文与编号后，在同一次运行内重跑") -> str:
    result = {
        "case_id": case_id,
        "status": "cannot_determine",
        "status_reason": reason,
        "result": {"case_id": case_id, "paragraphs": [], "replacements": [], "checklist": []},
        "evidence": [],
        "uncertainties": [{"code": code, "item": item, "why": reason,
                           "next": next_action, "blocking": True}],
        "issues": [],
        "warnings": [],
        "checklist": [],
        "manuscript_text": "",
        "contract_coverage": {"declared": [], "mapped": {}, "missing": []},
    }
    wanted = str(out or "")
    if not wanted:
        print("RUN cannot write structured result: empty output path")
        return ""
    try:
        # Keep the result at the exact platform path.  There is deliberately
        # no system-temp fallback: the evaluator only reads <OUT_DIR>/result.json.
        target = common.ensure_output_dir(wanted) if common is not None else _ensure_dir(
            wanted, "", required=True)
        result_path = os.path.join(target, "result.json")
        _write_json(result_path, result)
        for name, text in (
                ("replacements.md", "# 无可替换目标\n"),
                ("fidelity-checklist.md", "# 无可核对目标\n"),
                ("rewritten.md",
                 "# 完整替换稿\n\n> %s\n\n（没有可交付正文）\n" % reason)):
            try:
                _write_text(os.path.join(target, name), text)
            except Exception as exc:
                print("WARN cannot write %s: %s" % (name, exc))
        return result_path
    except Exception as exc:
        print("RUN cannot write structured result at %s: %s" % (wanted, exc))
        return ""


def _is_under(path: str, parent: str) -> bool:
    try:
        path_abs = os.path.abspath(path)
        parent_abs = os.path.abspath(parent)
        return os.path.commonpath([path_abs, parent_abs]) == parent_abs
    except Exception:
        return False


def _reset_log(log_path):
    """Start every run with a stable, timestamp-free log."""
    if not log_path:
        return
    try:
        with open(log_path, "w", encoding="utf-8", errors="replace") as fh:
            fh.write("# deterministic run log\n")
    except Exception as exc:
        print("WARN cannot reset log %s: %s" % (log_path, exc))


def _log_line(log_path, text):
    if not log_path:
        return
    try:
        with open(log_path, "a", encoding="utf-8", errors="replace") as fh:
            fh.write(text + "\n")
    except Exception as exc:
        print("WARN cannot append log %s: %s" % (log_path, exc))


def _resolve_rewrites(value: str, case_id: str) -> str:
    """Accept a file, or a fixture directory laid out as <dir>/<case>/rewrites.json."""
    if not value:
        return ""
    if os.path.isdir(value):
        candidate = os.path.join(value, case_id, "rewrites.json")
        return candidate if os.path.isfile(candidate) else ""
    return value if os.path.isfile(value) else ""


def _ensure_example_docx(name: str, work: str) -> str:
    """Build a runtime .docx for a package example (no binary in the bundle)."""
    docx_dir = os.path.join(work, "_docx")
    docx = os.path.join(docx_dir, "%s.docx" % name)
    if os.path.isfile(docx):
        return docx_dir
    rc = run_script("make_fixture_docx.py", ["--case", name, "--out", docx])
    if rc == 0 and os.path.isfile(docx):
        return docx_dir
    return ""


def run_one(input_dir: str, work: str, out: str, case_path: str,
            rewrites_path: str = "") -> int:
    work = _ensure_dir(work, os.path.join(tempfile.gettempdir(), "fidelity-work"))
    out = _ensure_dir(out, "", required=True)
    log_path = os.path.join(out, "run.log")
    _reset_log(log_path)
    _log_line(log_path, "\n=== RUN ===")
    case_id = _case_id_for(case_path, input_dir)

    if not os.path.isfile(os.path.join(work, "targets.json")):
        rc = run_script("extract_docx.py", ["--input", input_dir, "--work", work], log_path)
        if rc != 0:
            reason = ""
            if common is not None:
                reason = common.text(common.as_dict(
                    common.read_json(os.path.join(work, "extract-error.json"), {})).get("reason"))
            reason = reason or "extract_docx.py 返回 %d" % rc
            print("RUN cannot_determine: %s" % reason)
            path = write_cannot_determine(out, reason, case_id)
            return 0 if path else 1

    targets_path = os.path.join(work, "targets.json")
    targets = []
    if common is not None:
        targets = common.as_list(common.as_dict(common.read_json(targets_path, {})).get("targets"))
    if not os.path.isfile(targets_path) or not targets:
        reason = "未识别到可改写目标，未生成 targets.json"
        if common is not None:
            reason = common.text(common.as_dict(
                common.read_json(os.path.join(work, "extract-error.json"), {})).get("reason")) or reason
        print("RUN cannot_determine: %s" % reason)
        path = write_cannot_determine(out, reason, case_id,
                                      code="no_targets", item="没有可改写目标",
                                      next_action="确认黄色高亮和 E01—E08 编号是否在正文段内")
        return 0 if path else 1

    if not os.path.isfile(os.path.join(work, "diagnosis.json")):
        run_script("diagnose.py", ["--work", work], log_path)

    target_rewrites = os.path.join(work, "rewrites.json")
    resolved = _resolve_rewrites(rewrites_path, case_id)
    if resolved and os.path.abspath(resolved) != os.path.abspath(target_rewrites):
        try:
            shutil.copyfile(resolved, target_rewrites)
        except Exception as exc:
            print("WARN cannot import rewrites %s: %s" % (resolved, exc))
    if not os.path.isfile(target_rewrites):
        # Do NOT synthesize a near-copy and call it success.  assemble.py
        # writes status=partial with code=rewrites_missing and explains what
        # is missing; the output directory still gets a readable result.json.
        print("RUN rewrites.json missing: assemble will emit status=partial")

    rc = run_script("assemble.py", ["--work", work, "--out", out,
                                    "--case", case_path, "--input", input_dir], log_path)
    result = os.path.join(out, "result.json")
    if not os.path.isfile(result):
        reason = "assemble.py 返回 %d，未产生可读 result.json" % rc
        print("RUN cannot_determine: %s" % reason)
        path = write_cannot_determine(out, reason, case_id,
                                      code="assemble_error", item="装配未产出结果",
                                      next_action="查看 out/run.log 中的 assemble.py 输出")
        return 0 if path else 1
    if rc != 0:
        print("WARN assemble.py rc=%d，但 result.json 已存在；保留结果继续校验" % rc)

    status = ""
    if common is not None:
        status = common.text(common.as_dict(common.read_json(result, {})).get("status"))
    codes = []
    if common is not None:
        codes = [common.text(i.get("code")) for i in common.as_list(
            common.as_dict(common.read_json(result, {})).get("issues"))]
    if status == "partial" and "rewrites_missing" in codes:
        # No fake rewrite was generated.  Verify/selfcheck would only restate
        # the missing replacements; record that they were intentionally skipped.
        try:
            _write_json(os.path.join(out, "verification.json"), {
                "status": status,
                "verify_rc": None,
                "selfcheck_rc": None,
                "skipped": "rewrites_missing",
                "note": "入口已写 partial result.json；未生成替换稿，未运行会必然失败的校验。",
            })
        except Exception as exc:
            print("WARN cannot write verification.json: %s" % exc)
        print("RUN partial: %s" % result)
        return 0

    verify_rc = selfcheck_rc = None
    if os.path.isfile(targets_path):
        verify_rc = run_script("verify.py", ["--result", result, "--targets", targets_path], log_path)
        selfcheck_rc = run_script("selfcheck.py", ["--result", result, "--targets", targets_path], log_path)
        status = ""
        if common is not None:
            status = common.text(common.as_dict(common.read_json(result, {})).get("status"))
        try:
            _write_json(os.path.join(out, "verification.json"), {
                "status": status,
                "verify_rc": verify_rc,
                "selfcheck_rc": selfcheck_rc,
                "note": "单遍运行：result.json 已写出即视为完成；校验退出码只记录，不改变入口退出码。",
            })
        except Exception as exc:
            print("WARN cannot write verification.json: %s" % exc)
    print("RUN complete: %s" % result)
    return 0


def _write_missing_example(out: str, name: str) -> int:
    reason = "examples/%s 缺失，无法运行该案例" % name
    print("WARN %s" % reason)
    path = write_cannot_determine(out, reason, name, code="missing_examples",
                                  item="示例目录缺失", next_action="恢复 examples/%s 后重跑" % name)
    return 0 if path else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=os.environ.get("INPUT_DIR") or "/input")
    ap.add_argument("--work", default=os.environ.get("WORK_DIR") or "/app/work")
    ap.add_argument("--out", default=os.environ.get("OUT_DIR") or "/app/output")
    ap.add_argument("--case", default="")
    ap.add_argument("--example", nargs="?", const="C01", default=None)
    ap.add_argument("--all-examples", action="store_true")
    ap.add_argument("--rewrites", default="",
                    help="rewrites.json 或 <dir>/<case>/rewrites.json 夹具目录；同一次运行内传入")
    ap.add_argument("--strict", action="store_true",
                    help="默认写入 result.json 后 rc=0；加此开关时非 success 返回 1")
    args = ap.parse_args(argv)
    global STRICT, ARGS_OUT
    STRICT = bool(args.strict)
    ARGS_OUT = args.out

    try:
        # Output is normalized first: if work is on a broken/read-only path,
        # the platform output must still receive a structured result.
        args.out = _ensure_dir(args.out, "", required=True)
        args.work = _ensure_dir(args.work, os.path.join(tempfile.gettempdir(), "fidelity-work"))
        missing = [name for name in REQUIRED_SCRIPTS if not os.path.isfile(os.path.join(HERE, name))]
        if _COMMON_IMPORT_ERROR is not None or missing:
            reason = "运行脚本安装不完整"
            if _COMMON_IMPORT_ERROR is not None:
                reason += "：common.py 导入失败（%s）" % _COMMON_IMPORT_ERROR
            if missing:
                reason += "：缺少 " + ", ".join(missing)
            path = write_cannot_determine(args.out, reason, code="incomplete_install",
                                          item="运行脚本不完整",
                                          next_action="恢复 scripts 目录下的全部 .py 后重跑")
            print("RUN cannot_determine: %s" % reason)
            return 0 if path else 1

        if args.all_examples:
            rc = 0
            for name in ("C01", "C02", "C03"):
                print("=== EXAMPLE %s ===" % name)
                cdir = example_dir(name)
                w = os.path.join(args.work, name)
                o = os.path.join(args.out, name)
                if not cdir:
                    rc = _write_missing_example(o, name) or rc
                    continue
                try:
                    cp = seed_example(w, cdir)
                    input_dir = _ensure_example_docx(name, w) or cdir
                    rewrites = _resolve_rewrites(args.rewrites, name)
                    rc = run_one(input_dir, w, o, cp, rewrites) or rc
                except Exception as exc:
                    print("RUN example %s runtime_error: %s" % (name, exc))
                    path = write_cannot_determine(o, "examples/%s 运行时异常: %s" % (name, exc),
                                                  name, code="example_error",
                                                  item="示例运行异常",
                                                  next_action="查看 out/run.log 并修复示例文件")
                    rc = (0 if path else 1) or rc
            return rc

        if args.example:
            case_dir = example_dir(args.example)
            if not case_dir:
                return _write_missing_example(args.out, args.example)
            case_path = seed_example(args.work, case_dir)
            input_dir = _ensure_example_docx(args.example, args.work) or case_dir
            rewrites = _resolve_rewrites(args.rewrites, args.example)
            print("RUN example %s -> %s" % (args.example, input_dir))
            return run_one(input_dir, args.work, args.out, case_path, rewrites)

        case_path = args.case
        if not case_path and common is not None:
            candidate = common.find_case_file(args.input)
            case_path = candidate or ""
        rewrites = _resolve_rewrites(args.rewrites, _case_id_for(case_path, args.input))
        return run_one(args.input, args.work, args.out, case_path, rewrites)
    except Exception as exc:  # noqa: BLE001 - no traceback on the platform entry
        print("RUN runtime_error: %s" % exc)
        # Always write the structured result at the exact platform output path.
        # There is no temporary-directory fallback: a different path would be
        # invisible to the evaluator.
        try:
            result_path = write_cannot_determine(
                args.out, "运行时异常: %s" % exc,
                code="runtime_error", item="入口运行时异常",
                next_action="查看 out/run.log 或终端错误")
        except Exception:
            result_path = ""
            print("RUN failed to write result.json at the requested output path", file=sys.stderr)
        if result_path and _is_under(result_path, args.out):
            return 0
        return 1


def _strict_status_rc(rc: int) -> int:
    """--strict is a test switch: result.json still exists, but non-success fails."""
    if not STRICT or rc != 0 or not ARGS_OUT:
        return rc
    statuses = []
    for root, _dirs, files in os.walk(ARGS_OUT):
        if "result.json" in files:
            path = os.path.join(root, "result.json")
            try:
                with open(path, encoding="utf-8") as fh:
                    statuses.append(str(json.load(fh).get("status", "")))
            except Exception:
                statuses.append("")
    if not statuses or any(item != "success" for item in statuses):
        print("RUN strict: status=%s -> rc=1" % ",".join(statuses or ["missing"]))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_strict_status_rc(main()))
