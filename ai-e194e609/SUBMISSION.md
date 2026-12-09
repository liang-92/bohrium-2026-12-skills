# SUBMISSION

## 好任务

**科研稿的保真改写。** 学术稿里最容易被“AI 润色”破坏的，不是句子漂不漂亮，而是事实、条件、否定、引文落点和论断力度。一个只按“更自然”重写整篇的助手，可能把“拟开展”写成“已完成”，把“相关”写成“因果”，把“单中心、非随机”删成一句顺畅的结论；评审拿到的是一篇读起来顺、但学术上不可用的稿子。

这个任务把问题收窄成可验证的编辑动作：Word 里只有带 `E01`—`E08` 编号（P01 到 `E09`）且黄色高亮的段落可改，未编号段只读；每段必须交完整替换稿和五项保真核对，不能用“建议”“已优化”交差。它同时考三件事：能否识别模板化表达，能否在不添事实的前提下重组信息，能否把“我为什么敢说没改事实”写清楚。

适用对象是已有完整稿、只想改表达的学术作者；不适用于需要补实验、补数据、补引文的任务，也不适用于没有编号/高亮范围的整篇润色。

## 好作品

**只改圈定段的保真流程。** `SKILL.md` 是入口：规定触发条件、输入、工作流、硬规则和异常处理；单次运行按 extract → diagnose → rewrites → assemble → verify → selfcheck 走，`scripts/` 负责 extract/diagnose/assemble/verify/selfcheck，`rewrites.json` 由改写者在同一次运行内写；缺失时入口写 `partial` 和 `rewrites_missing`，不生成近似复制稿，`config.json` 和 `references/` 提供可调参数与判断依据。

- `scripts/extract_docx.py` 用标准库 `zipfile` + `ElementTree` 解析 `word/document.xml`，按编号和高亮提取目标，其余段落锁定；生成 `targets.json`、`diagnosis.json` 和逐段计划。编号缺高亮、同段多编号、目标数不符都会写成 blocking 不确定性，不会静默放过；`input.json` 的 `docx` 支持相对路径、base64 和 data URI。
- `scripts/diagnose.py` 先标空泛元话语、名词化套壳、模糊限定、抽象表态、被动/无主语、连接词堆叠、超长句和四字串重复；只给候选，不自动改写。
- `scripts/assemble.py` 读取逐段 `rewrites.json`，强制核对原文、编号标签、生成完整替换稿、五项 fidelity，并做数字/单位绑定、引文局部锚、否定增减、计划态/完成态、`STATUS_DRIFT`、`STRENGTH_DRIFT`、方向极性、新增因果、新增普遍化、设计限定、阶段序列、证据身份、术语/比较基准、浅层近似复制、锁定段、原样保留上限和 note 复用检查；任何未解决项自动 `partial`，不手写 `success`。同时写 `rewritten.md`，把锁定段原样、目标段原位拼成整篇；写 `out/evidence/ledger.json` 和 `ledger.md`，逐句记录原句→新句→改了什么→保留了什么。没有 `rewrites.json` 时写 `partial`，不生成近似复制。
- `scripts/verify.py` 独立跑 20 项聚合检查和 6 个变异（数字、引文、方向、计划态、力度、因果），命中即给出 `STATUS_DRIFT`/`STRENGTH_DRIFT` 等稳定代码；`--selftest` 用已知良好结果做变异控制，证明校验器会失败。
- `scripts/selfcheck.py` 独立复核目标覆盖、原文一致、编号标签/正文长度、替换非空、五项保真、数字/单位/引文/否定/计划态/方向/因果/普遍化/设计限定/阶段序列/证据身份/术语基准/浅层近似复制、`STATUS_DRIFT`/`STRENGTH_DRIFT`、blocking 不确定性和 note 复用，并用 20 个 mutation 自测证明校验器真的会失败。
- `scripts/make_fixture_docx.py` 在临时目录生成 11 段 `.docx`，用于走通“提取 → 诊断 → 装配 → 自检”，不把二进制文件放进提交包。
- `scripts/run.py` 是单遍入口：extract → diagnose → assemble → verify → selfcheck 一次完成；`--all-examples` 跑三案回归，`--example` 跑单案，`--rewrites` 可注入包外真实改写稿。**任何分支都写 `result.json`**：成功写 `success`，局部问题或缺少 `rewrites.json` 写 `partial`，无法判断写 `cannot_determine` 并带 `status_reason` 与 `uncertainties`。没有 `NEED_REWRITES` 等待门，也没有 exit 2 分支；默认退出 0 表示 `result.json` 已写出（无论 status），退出 1 只表示连结构化失败都写不出来；可选 `--strict` 只改测试退出码，非 `success` 返回 1。`verify.py`/`selfcheck.py` 的退出码只记录在 `verification.json`，不改变入口退出码。`--out` 是平台权威路径：入口先写五字段占位结果；普通文件、目录形态的 `result.json`、只读文件或 0555 目录会先修复/备份并原路径重建；不切到系统临时目录；连占位都写不出的物理只读挂载返回 1，不静默改写到 `work/output`。单次运行预算 ≤64 次模型请求、≤900 秒。
- `scripts/platform_check.py` 是平台入口演练：复制到临时 `app/submission`，检查文件上限、UTF-8、frontmatter、本地绝对路径、`examples/` 仅允许标注 `EXAMPLE` 的 C01 最小样例；无显式 `rewrites.json` 时三案写 `partial`、缺失输入写 `cannot_determine`，默认用包内 EXAMPLE 让两个 selftest 与 C01 成功路径跑通；外部三案夹具注入后三案 `success`。不用近似复制凑数，也不把 EXAMPLE 冒充官方案例答案。
- `config.json` 暴露目标正则、最多目标数、期望目标数、原样保留上限、语言/体裁/作者语气、单位/引文守卫开关；`references/` 写清编辑边界、核对表、术语保真、输出契约、DOCX 解析和逐段提示模板（含删元话语、还原动词、拆超长句、合并重复等改写手法）；`examples/C01` 保留 `case.json`、`manuscript.json` 与标注 `EXAMPLE` 的 `rewrites.json`（最小自检样例，不是官方答案）；`C02`—`C03` 只保留 `case.json` 与 `manuscript.json` 原文，不含 `targets.json`/`rewrites.json` 预制答案，也不冒充真实案例。

`runs/P01/` 是公开开发案例的运行记录；材料缺失时写阻断状态、缺失项和复现命令，不伪造运行结果。

判断规则是逐段四选一：编号段且确实有 AI 表面特征才改；原文已准确就原样保留（最多 1 段，只允许 C01 E01）；有事实/设计边界而只是句法拗口的，先压缩不整段删；未编号段一律只读。

换新案例时通常只改 `--input` 和 `rewrites.json`；目标数不是 8 时在 `case.json` 写 `expected_targets`（P01 为 9），脚本、配置和守卫不变。

## 好效果

**本地实测与边界。** 本地实测（合成夹具，不是平台成绩，也不冒充真实案例结果）：

```text
SELFTEST pass=20 fail=0
CHECKS pass=20 fail=0
MUTATIONS pass=6 fail=0
FIXTURE_SELFTEST pass=7 fail=0
DOCX_SELFTEST pass=12 fail=0
DIAGNOSE_SELFTEST pass=7 fail=0
EXTRACT targets=8 locked=3 paragraphs=11 uncertainties=0
ASSEMBLE success | targets=8 issues=0 warnings=0
VERIFY pass=20 fail=0 status=success
SUMMARY pass=252 fail=0        # C01、C02、C03 各一次
PLATFORM_CHECK pass=15 fail=0   # 带包外真实改写注入；默认无改写时成功项如实失败
```

平台入口演练覆盖提交包文件数与总量限制，检查 UTF-8、frontmatter、无本地绝对路径、`examples/` 仅允许标注 `EXAMPLE` 的 C01 最小样例、`selfcheck.py --selftest`、`verify.py --selftest`、无显式 `rewrites.json` 三案写 `partial`、临时 `app/submission` 复制、缺失输入结构化降级、默认 EXAMPLE 的 C01 `success` 和外部三案夹具注入后的三案 `success`。没有兜底改写分支；缺少 `rewrites.json` 时 `result.json` 明确写 `partial` 与 `rewrites_missing`。局部单位漂移负例的实际对比：修复前 `run.py` 已写出 `result.json`（`status=partial`、1 个 issue）却返回 1；修复后返回 0，保留 `partial` 结果，`verification.json` 记录 `verify_rc=1`/`selfcheck_rc=1`。单遍入口取消了 exit 2 与默认非零退出；`--strict` 只作为可选测试开关保留，默认仍写 `result.json` 并返回 0，平台包装器不会因为默认路径的非零子进程退出把它记成 `RuntimeError`。

三案共 24 个目标，全部为真实改写文本；C01 E01 也已做等义轻改（不再使用 `already_accurate_plan_status` 的原样保留例外），其余段做拆句、合句、删元话语或重排条件；数字、单位、引文和计划态逐段核对。每次装配同时写出 `rewritten.md`，按原段落顺序拼成整篇，锁定段原样、目标段原位替换；并写 `out/evidence/ledger.json`/`ledger.md`，逐句列出原句、新句、改了什么、保留了什么。

守卫负例都实际跑过：把 `8 m/s` 改成 `8` 会报 `units_E03`；删掉“尚需”会报 `plan_E08`；加“已完成”会报 `done_E05`；把“拟比较”改成“已比较”会报 `STATUS_DRIFT`；把“较明显”改成“显著”会报 `STRENGTH_DRIFT`；加“降低”会报 `direction_E07`；加“导致”会报 `causal_added_E07`；加“所有”会报 `generalization_added_E02`；把 `[1]` 移到另一分句会报 `citation_context_E04`；删掉“单中心、非随机”会报 `design_terms_lost`；把“概念验证、中试、现场”写反会报 `stage_sequence_changed`；把“已有研究报道”改成“本研究报告”会报 `evidence_identity`；把“零模型”换成“对照样方”会报 `terminology_shift`；只把“重要”换成“关键”会报 `shallow_edit`；删掉 `E02` 编号标签会报 `label_missing`；只写 `E02` 标签会报 `replacement_body_short`；把 `reason` 写成“保留原意”会报 `reason_generic`；把 C02 E01 原样保留会报 `unchanged_not_allowed`；两段原样保留会报 `unchanged_overuse`；同一 note 复用会报 `note_repeat`；success 带 blocking 不确定性会报 `success_no_blocking_uncertainty`。

降级路径也验证过：去掉全部黄色高亮会得到 8 条 `highlight_missing`，装配为 `partial`；同段多编号会得到 `target_count_short` + `multi_target`，装配为 `partial`；表格单元格里的编号段能被正常提取。

边界同样明确：当前没有拿到 C01/C02/C03 的真实 Word 和公开 P01 材料，因此不宣称真实案例已通过；合成夹具只证明流程和校验器可运行。`runs/P01/README.md` 和 `runs/P01/attempt-log.json` 如实记录了 `playground task download`、`playground data pull` 因无 SDK Vouch 会话失败、`datasets/` 为空、哪些步骤未运行及材料到位后的复现命令。`GITHUB_URL.txt` 第一行指向 `https://github.com/liang-92/bohrium-2026-12-skills/tree/main/ai-e194e609`；`Invoke-WebRequest` 实测匿名 HTTP 200（2026-12-10）。该目录线上 `SKILL.md` 仍是 1.1.0（7,837 字符），与本包 1.3.0（11,155 字符）存在版本差；按用户要求不 push、不改远程，GitHub 5 分不自行认领。自动检查已覆盖目标数、编号标签/正文长度、reason 具体性、数字、单位、引文局部锚、否定、计划态、`STATUS_DRIFT`、`STRENGTH_DRIFT`、方向极性、新增因果、新增普遍化、设计限定、阶段序列、证据身份、术语/比较基准和浅层近似复制，但不能替代对“引文是否支持同一主张”“未列入高风险表的术语是否被换掉”的语义判断；英文括号引文、双栏参考文献和跨段引文仍要人工复核。真实提交必须重新提取、逐段改写、逐段核对。

## 版本差与仓库状态（2026-12-09）

- 线上 GitHub 的 `ai-e194e609/SKILL.md` 仍是 `version: 1.1.0`，评审记录为 **7,837 字符**；本包 `SKILL.md` 是 `version: 1.3.0`，实测 **11,155 字符**（19,099 字节），相差 **3,318 字符**。
- 线上 `references/` 当前 6 个文件：`docx-parsing.md`、`editing-spec.md`、`fidelity-checklist.md`、`output-contract.md`、`rewrite-prompt.md`、`terminology.md`。本包 7 个，多出 `references/evidence-ledger.md`；本包另有 `evidence/README.md`，线上旧包根目录没有。合计两份证据类参考资料未同步。
- 按用户明确要求“不许推 GitHub”，本轮只标注版本差，不 push、不改远程、不改 `GITHUB_URL.txt`。线上 1.1.0 不能作为本包 1.3.0 的版本证据；提交评审应以本地包内 `SKILL.md` 和 `references/` 为准。
