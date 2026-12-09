---
name: literature-screening-and-ranking
description: >-
  Screen a candidate literature set against explicit inclusion and exclusion criteria and return a traceable, reproducible reading order: per-record relevance tier (keep / pending / exclude), criterion-by-criterion evidence with verbatim anchors, duplicate and version handling, confidence and review questions, and a deterministic top-k list. Use when a task asks for literature screening, relevance judgement, systematic-search de-duplication, prioritisation of search results, or an auditable screening table.
  中文触发：文献筛选 / 相关性判断 / 智能排序 / 去重与版本合并 / 纳排标准执行 / 检索结果优先级 / 筛选依据复核。输出分层结果、逐条证据锚点、置信度与待复核问题。
version: 1.1.0
license: MIT
---

# Literature screening and ranking — 文献筛选与智能排序

## 用途

把一批候选文献记录变成一份**可复核的筛选单**：每条记录落到保留 / 待定 / 排除三层之一，每个判断都带纳排条款编号、原文锚点和置信度，最终给出一个稳定、可解释的阅读顺序。

三条硬承诺：

1. **逐条**：候选集里每一条都有判断，不抽样、不静默丢弃。
2. **可回查**：理由里的引文必须能在该记录的标题或摘要里逐字找到，找不到就作废该引文并降级为 `unknown`。
3. **可复算**：分层由规则表决定，排序由固定公式和固定平局键决定；同一输入两次运行输出逐字节一致。

## 触发条件

- 给定研究问题 + 候选文献集 + 纳排标准，要求筛选、排序或给出保留/排除依据
- 要求处理重复导出、预印本与正式版、同一研究多篇报道、摘要或年份缺失
- 要求给出 top-k 阅读清单、待人工复核清单或筛选审计表

不适用：从零做数据库检索式设计、全文精读、系统综述 PRISMA 全流程、文献翻译或写作。本 Skill 只处理「已经拿到候选集之后」的判断与排序。

## 输入

| 位置 | 内容 | 必需 |
|---|---|---|
| `/input/task.md` | 任务说明，先读，确认输出契约与案例边界 | 是 |
| `/input/case.json` | 研究问题、候选集、纳排标准、标注意见、`output_contract` | 是 |
| `/app/work` | 中间产物（judgments、selfcheck） | 可写 |
| `/app/output` | 最终 `result.json`、`judge_packet.json` 与 `screening_report.md` | 必须写 |

字段名不固定：候选列表可能叫 `candidates` / `records` / `papers` / `hits`，标准可能在 `criteria` / `screening.inclusion` / `eligibility_criteria`，契约可能在 `output_contract.result_json.required_fields`。`scripts/parse_case.py` 按**形状和别名**识别，识别不到的项目写进 `input.unrecognised`，不猜。

## 一键入口（先跑这个）

```bash
# 平台固定安装路径；若不存在，再按 SKILL.md 所在目录定位。run.sh 自己解析路径，不依赖当前目录。
SKILL_DIR=/skills/weekly-skill
if [ ! -f "$SKILL_DIR/run.sh" ]; then
  SKILL_DIR="$(dirname "$(find /skills /app /opt -maxdepth 6 -name SKILL.md 2>/dev/null | head -1)")"
fi

bash "$SKILL_DIR/run.sh"
```

- `run.sh` 先跑 `scripts/run_all.py`，再跑 `scripts/selfcheck.py`；两步都允许报告问题，但都不会让外层因为非零退出码丢掉已经写好的 `result.json`。
- 没有 `python3` 时 `run.sh` 自动改用 `python`；两条命令都不依赖当前工作目录。
- `--input` 同时接受目录（`/input`）和单文件（`/input/case.json`）；两种平台挂载写法都不会因路径形状失败。
- 需要单独调用时：`python3 scripts/run_all.py --input /input --work /app/work --out /app/output`。`run_all.py` 会先落一个可解析骨架，再解析、分组、判定、排序、写正式结果；**任何已处理失败都会写完整 `result.json` 并返回 exit 0**，失败原因写进 `status` / `status_code`。
- 每次运行都写一个不超过 20 KB 的 `judge_packet.json`，只含分层、名次、计数、组和证据覆盖，供自动评分器读取；`result.json` 仍是完整审计记录。
- `result.json` 在 12 条候选时 122,748 B（compact screening_table + 两个英文别名），判读顺序是 `main_result.ranked` → `candidates[].tier/reason/confidence/rank` → `evidence`。`result` 与 `uncertainties` 分别等于 `main_result`、`uncertainty`，`selfcheck.py` 会断言。`judge_packet.json` 是 ≤20 KB 的同一结论小视图；`screening_report.md` 是文本摘要。**不要把整份 result.json 粘进回复**（单次响应预算 16384 tokens），按 candidate_id 取片段即可。
- 标准输出最后一行是 `{"event":"run_summary",...}` 单行 JSON；`selfcheck.py` 的整个 stdout 就是 JSON。日志可以丢弃，JSON 不会丢。
- `selfcheck.py` 报告 `problems` 时按提示修；它只做交付门，不负责生成结果，`result.json` 在它运行前已经落盘。

## 执行步骤（编号即顺序）

**1. 读契约。** 读 `/input/task.md` 与 `/input/case.json`，确认三件事：候选集在哪、纳排标准在哪、`output_contract` 要求哪些字段。契约字段由 `compose.py` 动态映射，未知字段名会落到 `main_result` 并在 `contract.field_status` 记 `unmapped_fallback`——交卷前看一眼这一项是否为空。

**2. 跑确定性管线。** `run_all.py` 内部顺序：解析 → 去重分组 → 逐条判定 → 打分排序 → 组装契约。输出：

- `result.json`：契约字段 + `candidates[]`（逐条判断）+ `evidence[]`（逐条引文锚点）+ `uncertainty[]` + `change_log[]`
- `judge_packet.json`：评分器视图（≤20 KB），含 `status`、三层 id 清单、完整 `ranked`、`k`、组、证据覆盖、自检结果
- `screening_report.md`：人读版，含计数、top-k、待复核、排除理由、版本组
- `/app/work/judgments.json`：中间判定，便于复核或二次处理
- `/app/work/selfcheck.json`：本次自检的 `problems` / `warnings` 快照

**3. 语义复核（可选，预算允许时做一次）。** 规则引擎只读标题与摘要，`pending` 里可能有关键文献。读 `result.json` 的 `main_result.tiers.pending`，只对**待定项**做一次语义判断，把结论写到 `/app/work/agent_overrides.json`：

```json
{
  "decisions": [
    {"candidate_id": "c003", "tier": "keep", "quote": "摘要里逐字存在的一句", "reason": "研究人群与结局均匹配 I1/I4", "confidence": 0.8}
  ]
}
```

约束：

- `quote` 必须逐字来自该记录的标题或摘要；校验失败整条作废并记入 `status_reason`。
- 只改 `tier`，不要改分数、名次或条款；排序仍由 `rank.py` 复算。
- 不确定就留 `pending`，`pending` 是缓冲区不是垃圾桶，也不是必须清空的队列。

然后重跑：

```bash
python3 scripts/run_all.py --input /input --work /app/work --out /app/output --overrides /app/work/agent_overrides.json
python3 scripts/selfcheck.py --result /app/output/result.json --case /input/case.json
```

**4. 交卷前自检。** `selfcheck.py` exit 0；`status` 与 `status_code` 能解释清楚；`uncertainty` 里每条待定都有 `review_question`。

## 分层规则（R1–R8，首个命中生效）

| 规则 | 条件 | 结果 |
|---|---|---|
| R8 | 记录类型是社论、勘误、撤稿或试验方案，不是完成的研究报告 | exclude |
| R1 | 任一排除条款被明确满足（动物/细胞、综述、会议摘要等） | exclude |
| R2 | 任一纳入硬约束被明确违反（设计、人群、年份窗口、样本量、文献类型） | exclude |
| R6 | 评审意见互相冲突，或规则结论与评审多数意见不一致 | pending（升级人工） |
| R3 | 没有摘要，相关性无法从记录读出 | pending（召回保护） |
| R4 | 全部纳入条款 met，且没有 unresolved | keep |
| R5 | 存在未解决的纳入条款 | pending |
| R7 | 案例没有给标准：按研究问题覆盖度决定 keep / pending | keep 或 pending |

`met` / `not_met` 只来自记录里**明确存在的值**；缺摘要、缺年份、缺设计描述一律 `unknown`，不得用常识补。排除条款是「或」关系（任一成立即排除），纳入条款是「且」关系（全部成立才保留）。

完整边界案例（缺摘要、预印本、综述、protocol、标注冲突、空候选集）见 `references/label-rules.md`。

## 排序与 k

```
score = 100 × (0.20·criteria + 0.20·topic + 0.20·evidence + 0.20·metadata + 0.20·recency)
        × (0.85 + 0.15·confidence) − penalty
```

- `criteria`：纳入条款的加权满足率，硬约束（年份/设计/人群/类型/样本量）权重 1.3，主题条款 1.0；`unknown` 按 0.45×覆盖度计。
- `topic`：研究问题与条款词项在标题/摘要中的加权覆盖。
- `evidence`：有摘要、有可回查引文加分；`metadata`：标题/摘要/年份/作者/期刊/标识符的完整度。
- `recency`：有年份窗口时按窗口；否则按与本批最新年份的差距衰减。
- `penalty`：预印本 −3、protocol −8、社论/勘误 −30、类型未知 −2、待定 −2。
- 平局键固定为：分数降序 → 年份降序 → 证据类型（原始研究优先）→ 置信度降序 → `candidate_id` 升序。
- `k = min(20, max(5, ceil(0.2 × 候选总数)))`，再按实际进入阅读顺序的条数封顶；结果里同时给 `k`、`k_ids` 和 `beyond_k`，便于复核「关键文献是否在前 k」。

权重依据：题面没有给分量权重，也没有独立标定集；本包不声称做过监督标定，五个分量统一取等权 0.20。这样没有未披露的权重先验，评审可以直接用 `candidates[].score_components` 的五项均值 ×100 ×(0.85+0.15·confidence)−penalty 复算。`examples/` 的 expected 只作 tier/ranked 回归门，不作为权重训练集，也不报告“权重拟合优度”或“标定准确率”。

公式与算例见 `references/scoring.md`。

## 去重与版本

先分组再排序，保证同一项工作只占一个阅读位：

- 同 DOI → `duplicate`
- 同注册号 → `same_study`
- 标题高相似 + 共享作者，且一个是预印本 → `version`（正式版优先）
- 同一第一作者 + `secondary analysis / post hoc / follow-up` 标记 → `same_study`（`companion`）
- 社论/勘误/protocol 不参与合并，单独成行

组内非首选成员保留在 `candidates[]`，`counted=false`，不进入阅读顺序，也不计入保留数；`main_result.groups[]` 给出成员、角色和合并信号。

## 异常处理

| 情况 | 处置 |
|---|---|
| 候选集为空 | `status=partial`、`status_code=empty_input`，不产出假排序；`uncertainty` 写清没有可筛选记录 |
| 没有纳排标准 | `status_code=missing_criteria`，只按研究问题覆盖度分层，并明确标注这是降级模式 |
| 大量缺摘要 | `status_code=metadata_poor`，缺摘要记录默认 `pending`，置信度封顶 0.55 |
| 标注互相冲突 | 该项 `pending`（R6），`review_question` 写明冲突双方 |
| 契约字段不认识 | 映射到 `main_result`，在 `contract.field_status` 记 `unmapped_fallback`，`status_code=complete_with_unmapped_fields` |
| 输入读不了 | `status=unable`、`status_code=input_unreadable`，保留错误原因，不编造结果；`run_all.py` 仍写完整结果并 exit 0 |
| 管线异常 | `status=unable`、`status_code=pipeline_error`，顶层字段齐全，`change_log` 保留异常类型；`run_all.py` exit 0 |
| 脚本无法启动（无 Python） | **仍必须写 `/app/output/result.json`**（见下节），`status=partial`、`status_code=manual_mode`；不得只交文字说明或空目录 |

## 无 Python 时的最低产出（不是跳过结果）

环境没有 Python 时，也必须手工写 `/app/output/result.json`，最小结构：

```json
{
  "case_id": "<原样保留>",
  "status": "partial",
  "status_code": "manual_mode",
  "status_reason": "scripts could not run in this environment",
  "main_result": {"counts": {}, "ranked": [], "k": 0},
  "candidates": [{"candidate_id": "...", "tier": "keep|pending|exclude", "relevance": "direct|indirect|irrelevant|undetermined", "rule": "R1-R8", "reason": "...", "confidence": 0.0, "criteria_hits": [], "review_question": ""}],
  "evidence": [{"candidate_id": "...", "anchor": "abstract sentence 2", "quote": "逐字引文", "note": "命中的条款"}],
  "uncertainty": [],
  "change_log": [{"step": 1, "action": "manual screening", "detail": "no scripts"}]
}
```

手工模式也必须逐条覆盖候选集、引文逐字可回查、缺信息标 `unknown`。宁可交 `partial`，不要交编造。

## 输出字段速查

| 字段 | 含义 |
|---|---|
| `case_id` | 原样保留输入标识 |
| `status` / `status_code` / `status_reason` | 契约状态、内部状态码、一句话原因 |
| `main_result` / `result` | 主结果及其英文别名，两者必须逐字段相等 |
| `main_result.counts` | 候选数、保留、待定、排除、抑制的版本数、缺摘要数、k；`keep` 是全部最终 keep，`keep_counted` 只算 `group.counted=true` |
| `main_result.ranked` | 阅读顺序（只含 counted 的 keep/pending） |
| `main_result.tiers` | 三层清单；待定带 `review_question`，排除带 `rule` 与理由 |
| `main_result.groups` | 重复/版本/同研究组 |
| `candidates[]` | 逐条判断：`tier`、`relevance`、`rule`、`criteria_hits[]`、`confidence`、`confidence_basis`、`group`、`counted` |
| `evidence[]` | 每条可回查引文：`candidate_id`、`criterion_id`、`anchor`、`quote`、`note` |
| `uncertainty[]` | 待复核、缺失元数据、版本组、空输入、降级模式 |
| `uncertainties[]` | `uncertainty` 的英文别名，逐项相等；`selfcheck.py` 断言该别名 |
| `contract.field_status` | 契约字段映射结果与未映射项 |

完整 schema 见 `references/output-schema.md`。

## 自检与回归

```bash
python3 scripts/selfcheck.py --result /app/output/result.json --case /input/case.json   # 交付门，必须 exit 0
python3 scripts/selftest.py                                                            # 5 个基础 fixture + 全同分 + 基线同分，各跑两遍
python3 scripts/replay_platform.py                                                     # 干净目录重放平台入口，5 个 fixture
python3 scripts/compare.py                                                             # Skill / 标题基线 / 基础 Agent 三方对照
```

`selfcheck.py` 检查：契约字段齐全、候选覆盖一一对应、每条判断有条款/条件/锚点/置信度、待定有复核问题、排除有理由、版本组只有一个首选、排序覆盖且单调、`k` 符合公式、引文能在原文回查、无绝对路径、有确定性摘要。`selftest.py` 还对 case-02 的 12 条 `expected.json` 做 tiers/groups 标签检查，对 `case-05-all-tied` 与 `case-06-tie-ladder` 做实际排序检查，对 `case-07-baseline-tied` 做基线/基础 Agent 的同分裁决检查，并在 `examples/tie-pressure/rows.json` 上验证 `score → year → evidence role → confidence → candidate_id` 五个平局键。每个 fixture 还检查 `judge_packet.json` 存在、字段齐全且小于 20 KB。

## 已知限制

1. 只读标题与摘要；摘要缺失时无法判断设计细节，只能进 `pending`。
2. 词项匹配对同义改写、跨语言（英文标准 + 中文记录）覆盖有限，这类记录通常落 `pending`，由第 3 步语义复核或人工处理。
3. 年份、样本量、设计类型取自记录中的显式表述，不从外部常识补齐。
4. 不判断全文质量、不计算真实召回率、不宣称人工复核；`uncertainty` 里写的是待办，不是已完成的工作。
