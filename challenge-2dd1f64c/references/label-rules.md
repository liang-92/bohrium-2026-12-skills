# 分层规则与边界案例

本文件是 `scripts/judgment.py` 规则表的文字版本。代码与文档冲突时以代码为准，并在 `NOTES.md` 记一条待修。

## 三层定义

| 层 | 含义 | 进入阅读顺序 | 计入保留数 |
|---|---|---|---|
| `keep` | 纳入条款全部满足，且没有未解决项 | 是 | 是（同一工作的非首选版本除外） |
| `pending` | 证据不足、条款未解决或意见冲突，需要人看一眼 | 是（排在 keep 之后） | 否 |
| `exclude` | 明确违反纳入硬约束，或明确命中排除条款，或不是研究报告 | 否 | 否 |

`relevance` 是给外部读者的粗标签：`direct`（保留）、`indirect`（待定且主题覆盖 ≥ 0.30）、`irrelevant`（排除）、`undetermined`（待定且几乎读不出主题）。

## 规则表

| 规则 | 触发条件 | 结果 | 说明 |
|---|---|---|---|
| R8 | 类型为 editorial / erratum / protocol，或标题含 retract | exclude | 勘误与社论不是研究报告；protocol 没有结果 |
| R1 | 任一 exclusion 条款 `met` | exclude | 排除条款是「或」：动物、细胞、综述、会议摘要任一成立即排除 |
| R2 | 任一 inclusion 硬约束 `not_met` | exclude | 只认记录里明确写出的设计、人群、年份、样本量、类型 |
| R6 | 评审意见冲突，或多数意见与规则结论不同 | pending | 不静默覆盖规则，也不静默采纳意见；升级人工 |
| R3 | 无摘要 | pending | 召回保护：看不见不等于不相关 |
| R4 | 全部 inclusion `met`，且无 `unknown` | keep | 条款为空时不适用 |
| R5 | 有 inclusion 条款但存在 `unknown` | pending | 写明缺哪条、需要读什么 |
| R7 | 案例完全没有纳排标准 | keep / pending | 按研究问题覆盖度 0.55 分界，并在状态里标注降级 |

## 条件判定

- `met`：记录里有明确值满足条款（年份在窗口内、设计命中、人群命中、类型命中、样本量达标），或主题条款的核心词项在标题/摘要中有覆盖。
- `not_met`：记录里有明确值**违反**条款（年份出窗、设计不符、动物而非人、类型不符、样本量不足）。
- `unknown`：记录里没有可判定的值。缺年份、缺摘要、只写“observational”而不写具体设计，都算 `unknown`。

`unknown` 不允许按常识补全。例如摘要只写“we enrolled patients”不能推断为 RCT；标题写“cohort”但摘要说“cross-sectional”时，以摘要的设计描述为准并标 `unknown` 冲突。

## 边界案例

### 1. 缺摘要

- 处置：`pending`（R3），置信度封顶 0.55，`review_question` 要求取回摘要或读全文。
- 不处置为 `exclude`：摘要是筛选证据，不是纳入条件本身。

### 2. 预印本与正式版

- 同标题、共享作者、一个是 `10.1101/10.21203/10.48550/...` 或类型为 preprint → 一个 `version` 组。
- 首选规则：正式发表 > 非预印本 > 元数据更全 > 原始顺序。
- 非首选成员 `counted=false`，不占阅读位，不重复计入保留数，但仍逐条列出。

### 3. 同一研究多篇报道

- 同注册号（NCT/ISRCTN/ChiCTR 等）→ `same_study`。
- 同一第一作者 + `secondary analysis / post hoc / follow-up / substudy` + 标题相似 → `same_study`，角色 `companion`。
- 首选通常是主报告；伴生报告保留可查，不单独占位。

### 4. 综述与原始研究

- 默认不合并。综述若被排除条款点名 → R1；未被点名时保留为独立记录，`evidence_role=review`，排序在原始研究之后（平局键中的角色序）。
- 综述可作为背景证据，但不能替代原始研究回答“干预是否有效”。

### 5. 会议摘要与社论

- 会议摘要：若排除条款含 conference abstract → R1；否则按摘要质量判断，通常 `pending`。
- 社论/评论：R8 排除；即使标题含关键词也不进入排序。

### 6. 标注冲突

- 两位评审一 keep 一 exclude：`annotation.state=conflict`，强制 `pending`，置信度封顶 0.45。
- 三位评审 keep/exclude/maybe：无多数，同样 `pending`。
- 多数意见与规则结论不同：`pending`，`reason` 同时写出规则结论与多数意见，便于复核者判断谁对。

### 7. 空候选集

- `status=partial`、`status_code=empty_input`；三层均为空；不生成任何候选行；`uncertainty` 写“没有可筛选记录”。
- 不把空集当作“全部排除”，也不补造文献。

### 8. 没有纳排标准

- `status_code=missing_criteria`；只按研究问题覆盖度分层，阈值 0.55；所有结果标注“降级模式”，提示补标准后重跑。

### 9. 契约字段不认识

- 映射到 `main_result`，`field_status` 记 `unmapped_fallback`，`status_code` 升为 `complete_with_unmapped_fields`。
- 不猜测字段含义去编造一个同名结构。

## 与评分口径的对应

| 评分点 | 本包的证据 |
|---|---|
| 逐条相关性判断 | `candidates[]` 覆盖全部输入，每条有 `tier` / `relevance` |
| 标签与标准一致 | `criteria_hits[]` 落到条款编号与 `met/not_met/unknown` |
| 排序把相关文献放前面 | `main_result.ranked` + `k_ids` + 固定公式 |
| 元数据准确 | 只回显输入字段，缺项进 `metadata_gaps`，不补造 |
| 覆盖与召回 | `counts.candidates_total` = `judged`；缺摘要进 pending 而非排除 |
| 重复与版本 | `main_result.groups[]` + `counted=false` |
| 可核验 | `evidence[]` 的 `quote` 全部经 `quote_in` 回查；`anchor` 指到句子 |
| 可复算 | `selftest.py` 断言两次运行字节一致；`determinism.digest` |
