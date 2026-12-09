# 保真改写 Skill

`ai-e194e609` 的离线交付包：读取 Word 中带 `E` 编号且黄色高亮（或黄色底纹）的段落（固定案例 E01—E08，P01 到 E09），只改这些段，产出逐段可直接替换稿、五项保真核对表、完整 `rewritten.md` 和统一 `result.json`。

## 快速开始

以下命令在包根目录执行；Harness 中包挂在 `/skills/weekly-skill`，先设置 `SKILL_DIR/INPUT_DIR/WORK_DIR/OUT_DIR`（见 `SKILL.md`），再把 `scripts/` 换成 `"$SKILL_DIR/scripts/"`。PowerShell 用 `$SKILL_DIR="..."`、`$INPUT_DIR="..."`、`$WORK_DIR="..."`、`$OUT_DIR="..."` 设置，命令里的变量名保持不变。

```bash
python3 scripts/extract_docx.py --input "$INPUT_DIR" --work "$WORK_DIR"
# 读 work/rewrite-plan.md 与 work/diagnosis.md，在同一次运行内写 work/rewrites.json
python3 scripts/run.py --input "$INPUT_DIR" --work "$WORK_DIR" --out "$OUT_DIR"
python3 scripts/verify.py --result "$OUT_DIR/result.json" --targets "$WORK_DIR/targets.json"
python3 scripts/selfcheck.py --result "$OUT_DIR/result.json" --targets "$WORK_DIR/targets.json"
```

`run.py` 是单遍入口：提取、诊断、装配、校验一次完成，任何分支都写 `result.json`。没有 `NEED_REWRITES` 等待门，也没有 exit 2 分支；退出 0 表示 `result.json` 已写出（`success`/`partial`/`cannot_determine` 都可能），退出 1 只表示连结构化失败都写不出来。`verify.py`/`selfcheck.py` 的退出码只记录在 `verification.json`。`$OUT_DIR` 是平台权威输出路径；入口先写五字段占位结果，普通文件、目录形态的 `result.json`、只读文件或 0555 目录都会先修复/备份/原路径重建，不会把平台结果静默改到 `work/output`。测试开关 `--strict` 不改变写法，只在所有结果均为 `success` 时返回 0；`partial`/`cannot_determine` 返回 1，默认不加该开关仍返回 0。

改写优先与入口在同一次运行内完成：先写 `work/rewrites.json`，再调用一次 `run.py`；不要分两轮平台运行。若入口被提前调用、`rewrites.json` 缺失，入口写 `status=partial` 并说明 `rewrites_missing`，**不生成近似复制稿**；`--rewrites` 只用于把外部真实改写稿注入同一次运行。

没有真实 Word 时先跑三套合成夹具（C01 自带标注 `EXAMPLE` 的最小改写，C02/C03 只含原文；默认入口仍写出 `partial`，显式 `--rewrites` 注入后才检查 `success`）：

```bash
python3 scripts/run.py --all-examples --work "$WORK_DIR" --out "$OUT_DIR"
python3 scripts/run.py --all-examples --rewrites <包外真实改写目录> --work "$WORK_DIR" --out "$OUT_DIR"
python3 scripts/verify.py --selftest --fixtures <包外真实改写目录>
python3 scripts/selfcheck.py --selftest --fixtures <包外真实改写目录>
python3 scripts/make_fixture_docx.py --selftest
```

平台入口演练（复制到临时 `app/submission`，从不同工作目录跑；不带外部改写时成功项会如实失败）：

```bash
python3 scripts/platform_check.py --out /tmp/platform-check --rewrites <包外真实改写目录>
```

## 产物

```text
work/manuscript.json          # 正文段落
work/targets.json             # 目标 + 锁定段 + 不确定性
work/rewrite-plan.md          # 逐段改写计划
work/diagnosis.json/.md       # AI 特征诊断
work/rewrites.json            # 你写入的逐段替换稿
out/result.json               # 主结果，外层契约齐全
out/rewritten.md              # 整篇完整替换稿，可直接复制
out/replacements.md           # 逐段可复制替换稿
out/fidelity-checklist.md     # 逐段保真核对表
out/evidence/ledger.json      # 逐句账本：原句/新句/改了什么/保留了什么
out/evidence/ledger.md        # 同账本的人读表格
```

## 设计要点

- 范围内：编号正文段；高亮用于定位，缺失时按编号处理并记 `highlight_missing`（blocking）；固定案例 8 段，P01 9 段，由 `case.expected_targets` 声明；范围外一律只读。P01 材料未取得时由 `runs/P01/` 如实记录阻断，不宣称已运行。
- 保真优先：事实、数字、单位、条件、否定、引文落点、证据关系、论断力度逐项核对。
- 不是同义词替换：删元话语、还原动词、拆句/合句/重排信息，让主张、证据和限制关系显式；近似复制会报 `shallow_edit` 并降 `partial`；没有真实改写稿时直接写 `partial`，不生成近似复制。
- 计划态锁定：拟/计划/待/尚未/进行中不能写成已完成；原文没有计划态也不能新增；相关不能写成因果。`STATUS_DRIFT` 专门拦“完成态新增”（`拟比较→已比较`、`拟于→已实施`）；纯粹的“计划态消失”仍由 `plan_markers_lost` 报，二者都会降为 `partial`。
- 力度锁定：`较明显/倾向/可能/提示` 不能升级为 `显著/明显/证实/证明/表明`；`STRENGTH_DRIFT` 命中即 `partial`，否定形式（不显著/未证实）不算强词。
- 双重校验：`verify.py` 跑 20 项聚合检查 + 6 个变异（数字、引文、方向、计划态、力度、因果），`selfcheck.py` 再逐目标做硬校验；`verify.py --selftest` 和 `selfcheck.py --selftest` 都必须全过（需要包外真实改写夹具）。
- 完整交付：除逐段 `replacements.md` 外，另写 `rewritten.md` 和逐句 `evidence/ledger.md`，按原段落顺序拼成整篇，锁定段原样、目标段原位替换。
- 单位绑定：`8 m/s`、`42例`、`12周`、`24名` 不能只留数字；中文计数单位和英文单位都由 `common.measures` 检查。
- 引文局部锚：`[n]` 前后 16 字内的实词要留在同一分句，不能把引文移到更强的主张上。
- 方向与边界：提高/降低不能改反，原文没有的因果不能新增，部分/条件下不能改成所有/普遍；设计限定（单中心/非随机等）、阶段顺序、证据身份（他人证据/本研究）和术语/比较基准另有独立守卫。
- 诚实降级：目标数不符、编号标签缺失/正文过短、reason 过短/通用、高亮缺失、多编号、绑定失败、没有 `rewrites.json` 时输出 `partial`；无 docx 输出 `cannot_determine` 并写出可读的 `result.json`，退出 0，不伪造成功。

## 运行条件

Python 3.8+，仅标准库；不联网；输入 `.docx` 只在运行时读取，提交包内只有文本文件。详细规则见 `SKILL.md` 与 `references/`。

