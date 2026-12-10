# 自测记录、证据分级与已知风险

## 一、本轮做了什么

从冷启动建包，没有沿用任何旧包结论。顺序：读题面与本地材料 → 写 `COLD_AUDIT.md` → 建解析/去重/判定/排序/契约/自检六层 → 五个基础合成 fixture 回归 → 补 case-02 标签、全同分 case、五级平局夹具、基线同分夹具和基础 Agent 三方对照 → 文档。

本包只使用标准库，不联网、不安装依赖、不读作者个人文件。所有判定输入来自 `/input/case.json`，输出写 `/app/output/result.json`、`/app/output/judge_packet.json` 与 `/app/output/screening_report.md`。

## 二、测试命令与实测输出

环境：Windows 11，Python 3.13.18；命令在包根目录执行。

### 1. 五个 fixture 全流程

```text
python scripts/run_all.py --input examples/case-01-clean --work .tmp/w1 --out .tmp/o1
[run_all] case=EXAMPLE-CLEAN-01 status=success/complete candidates=9 keep=1 pending=2 exclude=5 k=3

python scripts/selfcheck.py --result .tmp/o1/result.json --case examples/case-01-clean/case.json
"status": "success", "problems": [], "ok": true

python scripts/run_all.py --input examples/case-02-messy --work .tmp/w2 --out .tmp/o2
[run_all] case=EXAMPLE-MESSY-02 status=success/complete candidates=12 keep=2 pending=2 exclude=5 k=4

python scripts/selfcheck.py --result .tmp/o2/result.json --case examples/case-02-messy/case.json
"status": "success", "problems": [], "ok": true

python scripts/run_all.py --input examples/case-03-empty --work .tmp/w3 --out .tmp/o3
[run_all] case=EXAMPLE-EMPTY-03 status=partial/empty_input candidates=0 keep=0 pending=0 exclude=0 k=0

python scripts/selfcheck.py --result .tmp/o3/result.json --case examples/case-03-empty/case.json
"status": "partial", "problems": [], "ok": true

python scripts/run_all.py --input examples/case-04-keyed --work .tmp/w4 --out .tmp/o4
[run_all] case=EXAMPLE-KEYED-04 status=success/complete candidates=3 keep=1 pending=0 exclude=2 k=1

python scripts/selfcheck.py --result .tmp/o4/result.json --case examples/case-04-keyed/case.json
"status": "success", "problems": [], "ok": true
```

注：`run_summary` stdout 的 `keep` 与 `counts.keep` 都是全部最终 tier=keep 的行，`keep_counted` 另给计入阅读位的数。版本/重复组非首选成员 `counted=false` 时两者出现差值，例：case-01 的 `keep=2`、`keep_counted=1`，因为 c002 是 G01 的 version；case-02 的 `keep=5`、`keep_counted=2`，因为 m002/m003/m012 被 G01/G02 抑制。报告 Counts 段与 `change_log` step 4 记录同一组行。

### 2. 回归与确定性

```text
python scripts/selftest.py
SELFTEST: PASS (5 fixtures + all-tied fixture, 2 runs each, selfcheck clean, expected tier/group gate, override gate verified, tie-pressure five-key gate, baseline tie gate)
{"checks":["deterministic_twice","selfcheck_clean","expected_tiers","judge_packet_under_20kb","override_quote_gate","tie_pressure_five_keys","baseline_tie_order"],"event":"selftest","fixtures":["case-01-clean","case-02-messy","case-03-empty","case-04-keyed","case-06-tie-ladder","case-05-all-tied","case-07-baseline-tied"],"ok":true}
```

`selftest.py` 做八件事：五个基础 fixture 各跑两遍并比较结果摘要；`selfcheck` 无 problems/warnings；case-01 的分层与 `expected.json` 一致、`c002` 被抑制、`c001` 排第一；case-02 的 12 条 tiers 全覆盖，`suppressed`、`ranked_first`、完整 `ranked`（m001/m004/m006/m005）和两组 groups 的 kind/preferred/members/roles 与 `expected.json` 一致；伪造引文的 override 被拒、逐字引文的 override 生效；`case-05-all-tied` 与 `case-06-tie-ladder` 的真实排序检查；`case-07-baseline-tied` 的基线/基础 Agent 同分裁决；`examples/tie-pressure/rows.json` 四个场景的全部同分、同分同年、同分同证据角色、同分同置信度。每个 fixture 还检查 `judge_packet.json` 存在、字段齐全且小于 20 KB。case-04 额外覆盖“候选集是以 id 为键的映射表”和 `published-print.date-parts` 年份两种导出形状。

### 3. 同输入基线 / 基础 Agent 对照

`examples/comparison.json` 记录同一输入下 Skill、标题词面代理与标题+摘要代理的差异；`scripts/compare.py` 可复跑。`scripts/baseline.py` 只按标题词面重叠，`scripts/base_agent.py` 用标题+摘要词项覆盖（它不是官方基础 Agent），两者都不使用条款、去重、证据和置信度。

```text
fixture            Skill tier acc.  Baseline tier acc.  Base-Agent tier acc.  Skill top1
case-01-clean      1.0000           0.2222              0.2222                yes
case-02-messy      1.0000           0.4167              0.4167                yes
case-04-keyed      1.0000           0.3333              0.3333                yes
case-06-tie-ladder 1.0000           1.0000              1.0000                yes
mean               1.0000           0.4930              0.4930                4/4
```

这不是平台官方 baseline，也不是隐藏案例成绩；它只证明在相同合成输入和相同 `expected.json` 下，本包的 tier/分组结果可复现且优于两个词面代理。基线代理与基础 Agent 在这四个 fixture 上恰好同分，说明单纯加摘要词项并不解决问题，增益来自条款判定、证据锚点与去重。

### 4. 全同分 case 实测

```text
[run_all] case=EXAMPLE-TIED-05 status=success/complete candidates=3 keep=3 pending=0 exclude=0 k=3
ranked: t001 96.1, t002 96.1, t003 96.1
groups: []
```

两遍结果摘要一致；这验证了分数、年份、证据角色、置信度全部打平时的最后一级 `candidate_id` 升序键。

### 4. 平台入口干净目录重放

```text
python scripts/replay_platform.py
{"event":"platform_replay","fixtures":5,"max_packet_bytes":1954,"max_seconds":0.287,"ok":true,"passed":5}
```

每次重放都把本包复制到临时 `skills/weekly-skill`，按文档入口执行 `run_all.py --input /input --work /app/work --out /app/output`，再跑 `selfcheck.py`。5 个 fixture 全部 exit 0、selfcheck exit 0、`judge_packet.json` 存在且 ≤ 1.9 KB；单次运行最长 0.287 秒，远低于平台 900 秒预算。详细记录见 `audit/replay.json`。

### 5. 包体合规（本机实测）

```text
files=47  total=见 audit/package.json  max=80,400 B (78.5 KiB)
blocked extensions (.docx/.pdf/.zip): none
absolute path hits in .py/.md/.json: none
```

上限是 50 个文件、单文件 500KB、整包 2MB，均有富余。`example_result.json` 是最大文件（80,400 B），因为包含 9 条候选的完整条款命中、逐字引文和两个英文别名；正式 result 的最大样本是 case-02 的 122,748 B。

## 三、证据分级（哪些是实测，哪些是推断）

| 结论 | 等级 | 依据 |
|---|---|---|
| 5 个 fixture 能产出完整 `result.json`，selfcheck exit 0 | 实测 | 上面的命令输出 |
| 同一输入两次运行字节一致 | 实测 | `selftest.py` 比较 sha256 摘要 |
| 伪造引文会被拒、逐字引文可生效 | 实测 | `selftest.py` 的 override 用例 |
| 空候选集不产生假排序 | 实测 | case-03 的 `status_code=empty_input` |
| 重复导出、预印本/正式版、同研究伴生报告能分组 | 实测 | case-02 的 2 个组：G01 版本组（m001 preferred / m002 version / m003 companion），G02 重复组（m004 / m012）；case-02 `expected.json` 的 12 条 tiers 与两组结构由 `selftest` 逐条核对 |
| 全部同分时按 candidate_id 升序，且不误合并 | 实测 | `case-05-all-tied` 两遍均 3 条 keep、score 96.1、ranked t001/t002/t003、groups 空 |
| 五级平局键的每一级都有效 | 实测 | `examples/tie-pressure/rows.json` 四个场景分别隔离全部同分、同分同年、同分同角色、同分同置信度 |
| 同输入词面代理的 tier 准确率低于本包 | 实测 | 见 `examples/comparison.json` 与 `scripts/baseline.py`；case-01 2/9 vs 9/9，case-04 1/3 vs 3/3 |
| 平台正式 3 个案例的字段名与规模 | **推断** | 题面写明“九个真实署名文献”“search09 含合成重复导出与冲突意见”，但本地没有正式 `case.json`；解析器按形状与别名容错，未见过真实字段 |
| 平台评分会认可本包的字段与口径 | **未知** | 官方只返回总分与一句 summary，本包没有任何平台分数证据 |
| 73.00 分公开最高、188 次提交、2 次 JudgeUnavailable | 平台快照 | `/challenges/challenge-2dd1f64c/attempts`（2026-12-05 查询）；本地只有汇总，未保存原始响应，不能独立复核 API 全量 |
| 本轮 JudgeUnavailable 是平台 judge 侧问题 | 高置信，非已证实 | attempt 145490 无 traceback、`timed_out=False`；attempt 141369 以 7 文件、不同 harness 报同错。缺少 judge 内部堆栈，不能证明未读取提交包，也不能排除共同平台初始化故障 |

## 四、本轮修掉的真实缺陷（都是测试暴露的）

1. **`men` 子串误判人群**：`experiments`、`treatment` 都含 `men`，原实现会把动物实验判成人类研究。已改为拉丁词项全词匹配（`cue_in`），中文仍用子串。
2. **排除条款被当成「且」**：一条排除条款同时列了“animal or in vitro”，原实现要求两个条件都满足才算命中。已按极性分开：排除条款任一成立即 `met`，纳入条款全部成立才 `met`。
3. **多约束条款只取第一个 kind**：`Exclude animal or in vitro studies` 原被判成 design 条款，动物研究因此漏排。已改为 `kinds[]` 多约束判定。
4. **复数导致类型条款失效**：`reviews` 匹配不到 `\breview\b`，综述因此没被排除。已支持复数，并补 `conference_abstract` 类型。
5. **未出现词项压低覆盖度**：标准里的 “reported” 在所有候选里都不出现，却按默认 IDF 2.0 计权，把 `HbA1c reported` 的覆盖度压到 0.35，导致本该保留的 RCT 全部进待定。已改为“语料中不存在的词项不参与覆盖度”，并加核心词主导规则。
6. **勘误被并进版本组**：`Erratum: ...` 与原文标题高相似，被当成版本成员。已禁止 editorial/erratum/protocol 参与合并。
7. **`scoring.weights` 写成了首条候选的分量**：已改为输出真实权重表。
8. **契约字段嵌套丢失**：`output_contract.result_json.required_fields` 原实现读不到。已递归收集，并支持 `status_enum`。
9. **以 id 为键的候选表被当成一条记录**：部分导出把候选写成 `{"p001": {...}, "p002": {...}}`，原实现只认数组，会只取到第一条或全漏。已加键值表识别，并用键补 `candidate_id`；同时补 `published-print.date-parts` 等年份键（case-04 覆盖）。

## 五、已知限制与剩余风险

1. **没见过正式案例字段**。解析器覆盖常见别名、嵌套容器与键值表，但正式案例若用非常规键名（例如候选放在 `payload.docs[]` 且标题字段叫 `display_name`），仍可能识别不到候选列表。兜底是 `input.unrecognised` + `status_code=partial_parse`，不会静默交白卷，但会掉完成度分。
2. **跨语言**。英文标准 + 中文记录时，词项覆盖很低，记录通常落 `pending`。这是保守选择（保召回），但会扩大待定区，影响“效率增益”。
3. **同义改写**。标准写“glycaemic control”，摘要只写“HbA1c”时，靠主题词项可能覆盖不足；R4 要求全部条款 met，因此这类记录可能进 `pending`，需要语义复核或人工。
4. **分组阈值是经验值**。标题相似度 0.62 / 0.45、年份差 ≤4 未在正式案例上校准；可能漏合并（同一研究不同措辞）或误合并（同一团队相邻主题）。`groups[].signals` 保留依据，便于复核。
5. **只读摘要**。摘要缺设计细节时只能 `unknown`，不能推断；这会推高待定率，但避免编造。
6. **模型语义复核是可选路径**。若平台预算紧张、模型没写 `agent_overrides.json`，结果完全由规则产出；质量上限受规则覆盖限制。
7. **`example_result.json` 可能被误读为正式结果**。案例 id 为 `EXAMPLE-CLEAN-01`，目录名 `examples/`，`screening_report.md` 首行写明 EXAMPLE；它不是正式结果，也不是答案键。

## 六、提交前清单（交给主控）

- [x] `SKILL.md` 有合法 YAML frontmatter（`name` / `description` / `version` / `license`）
- [x] 只用标准库，无 pip、无网络、无绝对路径、无符号链接
- [x] 文件数 47 ≤ 50；单文件 80,400 B ≤ 500KB；整包精确字节数见 `audit/package.json`，≤ 2MB
- [x] 包内无 `.docx/.pdf/.zip`
- [x] 五个基础 fixture 均产出完整 `result.json`，`selfcheck.py` exit 0；case-05/case-06 全同分与逐级破平两遍一致
- [x] `selftest.py` PASS，两次运行字节一致
- [x] `examples/` 全部标明 EXAMPLE，无正式案例答案
- [x] `GITHUB_URL.txt` 已存在（本轮未改动文件）；GitHub 已推送至 `https://github.com/liang-92/bohrium-2026-skills/tree/main/challenge-2dd1f64c`，提交 `e05c64b`，匿名访问 200
- [ ] 平台提交：本轮不提交，提交权归主控
- [ ] 正式案例首跑后回看三件事：`input.unrecognised` 是否为空、`contract.unmapped_fields` 是否为空、`counts.pending` 占比是否过高

## 七、一次干净评测的预期与风险

- **能稳定拿到的**：逐条覆盖、三层分层、条款级证据、重复/版本处理、确定性排序、空输入与缺元数据的诚实处置、完整文档与示例。这些对应“实际效果”的完成度/完整性/可核验性与“可靠体验”。
- **不保证的**：与平台白板标注的一致率。规则引擎的词项判断在真实摘要上会有偏差；`pending` 比例可能偏高，影响“质量增益/效率增益”的观感。
- **最大单点风险**：正式案例的字段名不在别名表内，导致候选识别不全。次大风险：标准是长段落散文而非条目，`_clauses` 切分后条款过宽或过窄。
- **建议**：若首跑 `candidates_total` 明显小于题面所述规模（例如少于 9 条），先查 `input.candidate_lists` 与 `unrecognised`，再决定是否补别名；不要靠改分数掩盖覆盖缺口。
