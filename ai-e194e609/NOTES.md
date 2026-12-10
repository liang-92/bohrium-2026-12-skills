# NOTES：设计、测试与已知限制

## 设计取舍

1. **编号优先、高亮辅助**：固定案例的编号是稳定标识；目标数按 `case.expected_targets`（C01—C03 为 8，P01 为 9）；若高亮缺失仍按编号处理并记 `highlight_missing`（blocking），避免漏段。
2. **只改编号段**：锁定段只记录原文，不进入替换；防止误改标题、图注和未编号正文。
3. **逐段而非全文重写**：每段带 `paragraph_id`/`target_id`，可定位回 Word，避免“整篇润色”让评审无法核对。
4. **五项保真不是装饰**：`facts`/`conditions`/`citations`/`evidence`/`claim_strength` 分别对应技术含义、证据与论断；note 必须写该段的对象、数字、条件或引文，不能写“已核对”。
5. **守恒检查覆盖到底**：编号标签/正文长度、reason 具体性、数字和单位绑定、引文局部锚（前后 16 字实词）、否定增减、计划态/完成态、`STATUS_DRIFT`、`STRENGTH_DRIFT`、方向极性、新增因果、新增普遍化、设计限定、阶段序列、证据身份、术语/比较基准、浅层近似复制、锁定段、原样保留上限和 note 复用都做成可执行断言；语义是否完全等价仍需人读 note。
6. **状态诚实**：`success` 由实际 issues 和 blocking 不确定性决定，不手写；无法判断就 `partial`，无 docx 就 `cannot_determine`，退出 0（`result.json` 已写出）。入口是单遍运行：没有 `NEED_REWRITES` 等待门，也没有 exit 2；`verify.py`/`selfcheck.py` 的退出码只记录在 `verification.json`。`shallow_edit` 已从 warning 提升为 issue，不再让近似复制混过成功状态。`STATUS_DRIFT` 把计划态丢失/完成态新增合并成一个稳定阻断码；`STRENGTH_DRIFT` 专门拦“较明显→显著、可能→证实”这类力度升级，否定形式不误报。
7. **整篇交付**：装配完成后写 `out/rewritten.md`，按 `manuscript.json` 的段落顺序拼成整篇，锁定段原样、目标段原位替换；`replacements.md` 仍保留逐段核对视图，不能拿 diff 代替整篇。
8. **输入入口兼容**：`input.json` 的 `docx` 可为相对路径、base64 或 data URI；base64 解码到临时 `.docx`，不写回输入目录。
9. **改写手法可操作**：`references/rewrite-prompt.md` 给出删元话语、还原动词、拆超长句、合并重复、重排条件等手法，避免只做同义词替换或标点调整。
10. **语义边界用窄词表**：设计限定、阶段链、证据身份和术语冲突各自维护小型高风险词表；只回答“这个边界有没有被换掉”，不做开放式语义判断。宁可降 `partial` 让人复核，不静默接受。
11. **多编号不猜**：同一段出现两个目标编号时整段只读，既报 `multi_target`，也保留 `target_count_short`，避免把第二个编号误当正文或悄悄拆段。

## 已执行的测试

全部在本机 Python 3.13 标准库环境执行，命令与结果：

```text
python3 scripts/selfcheck.py --selftest
SELFTEST pass=20 fail=0

python3 scripts/verify.py --selftest
CHECKS pass=20 fail=0
MUTATIONS pass=6 fail=0

python3 scripts/make_fixture_docx.py --selftest
FIXTURE_SELFTEST pass=7 fail=0

python3 scripts/extract_docx.py --selftest
DOCX_SELFTEST pass=12 fail=0

python3 scripts/diagnose.py --selftest
DIAGNOSE_SELFTEST pass=7 fail=0

python3 scripts/run.py --all-examples --rewrites <包外真实改写> --work ... --out ...
ASSEMBLE success | targets=8 issues=0 warnings=0   # C01/C02/C03 各一次
VERIFY pass=20 fail=0 status=success
SUMMARY pass=252 fail=0                           # 每案

python3 scripts/run.py --all-examples --work ... --out ...
ASSEMBLE partial | issues=1 rewrites_missing       # 三案各一次，rc=0
result.json 五字段齐全，rewritten.md / replacements.md / fidelity-checklist.md / evidence/ledger.* 均写出

python3 scripts/extract_docx.py --input ... --work ...
EXTRACT targets=8 locked=3 paragraphs=11 uncertainties=0

python3 scripts/run.py --example C01 --work ... --out ...
RUN complete: .../out/result.json
```

另外用 `make_fixture_docx.py` 生成的夹具 docx 做了 base64 解码测试：`common.find_docx(..., {"docx_base64": ...})` 返回临时 `.docx`，首字节为 `PK`。

三案共 24 个目标全部做真实改写；C01 E01 也改为等义轻改（不再使用 `already_accurate_plan_status`），其余段做拆句、合句、删元话语或重排条件。每次装配同时写 `out/evidence/ledger.json`/`ledger.md`，逐句列原句、新句、改了什么、保留了什么。

守卫负例与降级路径：

```text
unit_lost          -> units_E03
plan_lost          -> plan_E08
done_added         -> done_E05
status_drift       -> 拟比较→已比较 -> STATUS_DRIFT -> ASSEMBLE partial
strength_drift     -> 较明显→显著 -> STRENGTH_DRIFT -> ASSEMBLE partial
direction_added    -> direction_E07
causal_added       -> causal_added_E07
generalization_added -> generalization_added_E02
citation_moved     -> citation_context_E04
design_lost        -> design_E02
stage_reordered    -> stage_E06
evidence_identity  -> evidence_identity_E03
term_shift         -> terminology_E05
shallow_synonym    -> shallow_E07
label_missing      -> 去掉 E02 标签 -> label_missing -> ASSEMBLE partial
label_only         -> 只写 E02 标签 -> replacement_body_short -> ASSEMBLE partial
reason_generic     -> reason 写成“保留原意” -> reason_generic -> ASSEMBLE partial
unchanged_all      -> selfcheck `unchanged_count` / assemble `unchanged_overuse`
unchanged_not_allowed -> C02 E01 强制原样保留 -> ASSEMBLE partial
note_repeat        -> note_repeat
blocking_unc       -> success_no_blocking_uncertainty
strip_highlight    -> 8 × highlight_missing blocking -> ASSEMBLE partial
multi_target       -> target_count_short + multi_target blocking -> ASSEMBLE partial
table target       -> EXTRACT targets=8（表格单元格可读）
case_id 归一化      -> C01_固定案例 -> C01，warning=case_id_normalized
```

`verify.py --selftest` 的 6 个变异逐个命中：数字 `E02`、引文 `E04`、方向 `E03`、计划态 `E05`（`STATUS_DRIFT`）、力度 `E01`（`STRENGTH_DRIFT`）、因果 `E01`；结果为 `MUTATIONS pass=6 fail=0`。装配层对同样的两个新变异也会输出 `ASSEMBLE partial` 并列出 `STATUS_DRIFT`/`STRENGTH_DRIFT`。

这些是**合成夹具和自测**，不是 C01/C02/C03 真实案例通过。

## 复核问题修复核验

用 `work/ai-e194e609/review/` 下的独立脚本复跑；本轮为了不改正本，临时把脚本的 `PKG` 指向 `work/ai-e194e609/fix-20261205`，未改复核报告正文，也未改 `submissions/ai-e194e609`：

```text
clean_strict      success  issues=[]  selfcheck=[252,0]
clean_paraphrase  success  issues=[]  selfcheck=[252,0]
ADV 25/25 pass, GAP 0, FAIL 0
```

对应关系：A4 由 `design_terms_lost` 捕获；A9 由 `shallow_edit` 捕获；A11 由同段多编号扫描捕获；A17/A18 由 `stage_sequence_changed` 捕获；A19 由 `terminology_shift` 捕获；A20 由 `evidence_identity` 捕获。三套合成示例共 24 段，最大 difflib 相似度为 0.8454（C02 E02/E06），全部 ≤0.85；C01 E01 为 0.7292、E02 为 0.7925，三案均 `success`、`issues=0`、`warnings=0`。

## 提交链接状态

`GITHUB_URL.txt` 第一行指向 `https://github.com/liang-92/bohrium-2026-12-skills/tree/main/ai-e194e609`；已推送至该仓库 `ai-e194e609`，提交 `3c94058`；2026-12-10 匿名 HTTP 200，线上 `SKILL.md` 与 `scripts/run.py` 的 SHA-256 与本地一致。GitHub 项自评 **5/5**。`GITHUB_URL.txt` 保持原值，本轮未改。

## 当前限制

- 没有拿到固定案例的真实 `.docx` 和公开 P01 材料，未宣称真实案例已通过；`runs/P01/` 只记录材料获取失败。
- 只识别正文段落，不读取页眉、页脚、脚注、批注和文本框；表格单元格里的段落会读取；`w:ins` 文本按正文读取，`w:delText` 不读取。
- 只识别 `w:highlight` 和黄色 `w:shd` 底纹；其他底纹颜色不当作目标。
- 自动检查是 token/分句级，不能证明语义完全等价；设计/阶段/证据/术语守卫只覆盖内置高风险词表，未列入的术语仍可能被同义替换，英文括号引文、双栏参考文献和跨段引文锚仍需人读。
- `STATUS_DRIFT` 和 `STRENGTH_DRIFT` 也是窄词表：未列出的完成动词（如某些双字动词）或未列出的力度词仍可能漏过；反过来，只有确实新增完成态/强力度才报，纯计划措辞改写（`计划于`→`安排在`）不误报，留给旧 `plan_markers_lost` 人工复核。
- 同一 note 复用的判定是“完全相同且 ≥3 处”，近似模板句仍可能漏过。
- `targets.json` 的 `locked` 与最终结果锁定段由 `selfcheck.py` 逐段比较；`assemble.py` 只检查替换是否落在锁定段。
- P01 仍无真实材料：`playground data pull --dataset paper2arm-task-ai-e194e609-34be03f4 --version 1` 在无 Vouch 会话下失败，未用合成数据冒充。

## 后续改进

- 拿到真实 C01/C02/C03 和 P01 后，逐案重新提取、改写并记录实际通过率；P01 必须先取得官方 dataset，不能拿合成教育学期刊稿顶替；
- 若真实稿的编号在页眉/脚注/文本框，扩展解析器，但输出仍只针对编号段；
- 增加英文括号引文 `(Author, Year)` 的分句锚和双栏参考文献去重；
- 扩展现有高风险术语表，并把 case.json 的 `protected_terms` 接入 `common.terminology_issues`；当前表只覆盖固定案例和对抗控制出现过的词。

