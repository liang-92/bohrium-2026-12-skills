# 保真改写 Skill

`ai-e194e609` 的离线交付包：读取 Word 中带 `E` 编号且黄色高亮（或黄色底纹）的段落（固定案例 E01—E08，P01 到 E09），只改这些段，产出逐段可直接替换稿、五项保真核对表和统一 `result.json`。

## 快速开始

以下命令在包根目录执行；Harness 中包挂在 `/skills/weekly-skill`，先设置 `SKILL_DIR/INPUT_DIR/WORK_DIR/OUT_DIR`（见 `SKILL.md`），再把 `scripts/` 换成 `"$SKILL_DIR/scripts/"`。PowerShell 用 `$SKILL_DIR="..."`、`$INPUT_DIR="..."`、`$WORK_DIR="..."`、`$OUT_DIR="..."` 设置，命令里的变量名保持不变。

```bash
python scripts/extract_docx.py --input "$INPUT_DIR" --work "$WORK_DIR"
# 按 work/rewrite-plan.md 和 work/diagnosis.md 写 work/rewrites.json
python scripts/run.py --input "$INPUT_DIR" --work "$WORK_DIR" --out "$OUT_DIR"
python scripts/selfcheck.py --result "$OUT_DIR/result.json" --targets "$WORK_DIR/targets.json"
```

没有真实 Word 时先跑三套合成夹具：

```bash
python scripts/run.py --all-examples --work "$WORK_DIR" --out "$OUT_DIR"
python scripts/selfcheck.py --selftest
python scripts/make_fixture_docx.py --selftest
```

## 产物

```text
work/manuscript.json          # 正文段落
work/targets.json             # 目标 + 锁定段 + 不确定性
work/rewrite-plan.md          # 逐段改写计划
work/diagnosis.json/.md       # AI 特征诊断
work/rewrites.json            # 你写入的逐段替换稿
out/result.json               # 主结果，外层契约齐全
out/replacements.md           # 可复制替换稿
out/fidelity-checklist.md     # 逐段保真核对表
```

## 设计要点

- 范围内：编号正文段；高亮用于定位，缺失时按编号处理并记 `highlight_missing`（blocking）；固定案例 8 段，P01 9 段，由 `case.expected_targets` 声明；范围外一律只读。P01 材料未取得时由 `runs/P01/` 如实记录阻断，不宣称已运行。
- 保真优先：事实、数字、单位、条件、否定、引文落点、证据关系、论断力度逐项核对。
- 不是同义词替换：删元话语、还原动词、拆句/合句/重排信息，让主张、证据和限制关系显式；近似复制会报 `shallow_edit` 并降 `partial`。
- 计划态锁定：拟/计划/待/尚未/进行中不能写成已完成；原文没有计划态也不能新增；相关不能写成因果。
- 单位绑定：`8 m/s`、`42例`、`12周`、`24名` 不能只留数字；中文计数单位和英文单位都由 `common.measures` 检查。
- 引文局部锚：`[n]` 前后 16 字内的实词要留在同一分句，不能把引文移到更强的主张上。
- 方向与边界：提高/降低不能改反，原文没有的因果不能新增，部分/条件下不能改成所有/普遍；设计限定（单中心/非随机等）、阶段顺序、证据身份（他人证据/本研究）和术语/比较基准另有独立守卫。
- 诚实降级：目标数不符、编号标签缺失/正文过短、reason 过短/通用、高亮缺失、多编号、绑定失败时输出 `partial`；无 docx 输出 `cannot_determine` 并退出码 2，不伪造成功。

## 运行条件

Python 3.8+，仅标准库；不联网；输入 `.docx` 只在运行时读取，提交包内只有文本文件。详细规则见 `SKILL.md` 与 `references/`。
