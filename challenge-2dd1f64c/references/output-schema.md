# 输出契约：result.json

`result.json` 同时满足两件事：平台 `output_contract` 的字段要求，以及本 Skill 自己的审计字段。契约字段由 `compose.py` 按名称映射；映射结果写在 `contract.field_status`，未识别字段落到 `main_result` 并记 `unmapped_fallback`。

## 顶层

| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `schema` | string | 是 | 固定 `literature-screening/result` |
| `schema_version` | string | 是 | 本包为 `1.0.1` |
| `case_id` | string | 是 | 原样保留输入标识 |
| `status` | string | 是 | 契约枚举内：`success` / `partial` / `unable`（按 case 的 `status_enum` 适配） |
| `status_code` | string | 是 | 内部状态：`complete`、`complete_with_notes`、`empty_input`、`missing_criteria`、`metadata_poor`、`partial_parse`、`input_unreadable` 等 |
| `status_reason` | string | 是 | 一句话说明为什么是这个状态 |
| `main_result` | object | 是 | 主结果，见下 |
| `result` | object | 是 | `main_result` 的英文别名；必须与 `main_result` 逐字段相等，不得另造内容 |
| `candidates` | array | 是 | 逐条判断，覆盖全部输入 |
| `evidence` | array | 是 | 可回查引文与锚点 |
| `uncertainty` | array | 是 | 待复核、缺失、降级、空输入 |
| `uncertainties` | array | 是 | `uncertainty` 的英文别名；必须与 `uncertainty` 逐项相等 |
| `change_log` | array | 是 | 处理步骤（不含时间戳，保证可复现） |
| `input` | object | 是 | 输入键、任务文件、候选列表位置、声明的问题、未识别项 |
| `determinism` | object | 是 | `digest`：case_id + k + (id, tier, score) 的 sha256 |
| `output_contract` | object/null | 是 | 原样回显 case 的契约 |
| `contract` | object | 是 | `required_fields`、`status_enum`、`field_status`、`unmapped_fields` |

当前顶层键共 17 个：`schema`、`schema_version`、`case_id`、`status`、`status_code`、`status_reason`、`main_result`、`result`、`candidates`、`evidence`、`uncertainty`、`uncertainties`、`change_log`、`input`、`determinism`、`output_contract`、`contract`。

评审最小读取集为五个字段：`case_id`、`status`、`main_result`、`evidence`、`uncertainty`。`result` 与 `uncertainties` 是兼容别名；`selfcheck.py` 断言 `result == main_result`、`uncertainties == uncertainty`，并输出 `top_level_fields`、`core_fields_present`、`aliases` 三项证据。

## judge_packet.json

`result.json` 是完整审计记录；`judge_packet.json` 是给自动评分器的小视图，目标 ≤20 KB，不含摘要正文与引文原文。字段：

| 字段 | 说明 |
|---|---|
| `schema` / `schema_version` | 固定 `literature-screening/judge-packet` / `1.0.1` |
| `case_id` / `status` / `status_code` | 与 `result.json` 一致 |
| `counts` | 候选总数、三层计数、抑制数、缺摘要数、k、beyond_k |
| `tiers` | `keep` / `pending` / `exclude` 的 candidate_id 清单 |
| `ranked` | 完整阅读顺序：`rank`、`candidate_id`、`score`、`tier` |
| `k` / `k_ids` | 截止位与截止名单 |
| `groups` | 组 id、kind、preferred、成员 id |
| `evidence` | 证据条数与有引文的候选数 |
| `uncertainty` | 待复核条数 |
| `determinism.digest` | 与 `result.json.determinism.digest` 相同 |
| `selfcheck` | `ok`、`problems`、`warnings` |
| `files` | `result.json` 与 `screening_report.md` 的相对文件名 |

## main_result

```json
{
  "research_question": "…",
  "summary": "Screened 9 candidate records against 6 criteria: …",
  "tiers": {
    "keep": [{"candidate_id": "c001", "score": 93.94, "rank": 1}],
    "pending": [{"candidate_id": "c003", "score": 77.27, "rank": 2, "review_question": "…"}],
    "exclude": [{"candidate_id": "c004", "rule": "R2", "reason": "…"}]
  },
  "ranked": [{"rank": 1, "candidate_id": "c001", "score": 93.94, "tier": "keep", "title": "…"}],
  "k": 3,
  "k_ids": ["c001", "c003", "c008"],
  "beyond_k": 0,
  "groups": [],
  "criteria": [],
  "queries": [],
  "counts": {},
  "scoring": {"weights": {"criteria": 0.20, "topic": 0.20, "evidence": 0.20, "metadata": 0.20, "recency": 0.20}, "formula": "…", "tie_break": "…", "k_rule": "…", "rounding": "two decimals"}
}
```

`counts` 字段：`candidates_total`、`judged`、`keep`、`keep_counted`、`pending`、`excluded`、`version_or_duplicate_suppressed`、`missing_abstract`、`missing_year`、`annotation_conflicts`、`k`、`beyond_k`。`keep` 统计所有最终 tier 为 `keep` 的行；`keep_counted` 只统计 `group.counted=true` 的行，因此版本/重复组中的非首选成员会让两者出现差值；该差值必须能在 `change_log` 第 4 步和 `screening_report.md` 的组行中逐条回查。

## candidates[]

```json
{
  "candidate_id": "c001",
  "title": "…",
  "year": 2021,
  "venue": "…",
  "first_author": "Example",
  "doi": "10.5555/ex.001",
  "publication_type": "journal_article",
  "tier": "keep",
  "relevance": "direct",
  "score": 93.94,
  "rank": 1,
  "rank_in_tier": 1,
  "rule": "R4",
  "rule_text": "all inclusion criteria are met and none is unresolved",
  "reason": "all 4 inclusion criteria met",
  "confidence": 0.79,
  "confidence_basis": ["verbatim quote verified for I1, I2, I4", "reviewer opinions: unanimous"],
  "review_question": "",
  "criteria_hits": [
    {
      "criterion_id": "I1",
      "polarity": "inclusion",
      "kind": "species",
      "condition": "met",
      "basis": "constraint",
      "coverage": 1.0,
      "matched_terms": ["adult", "diabet", "type"],
      "quote": "84 adults with type 2 diabetes were assigned…",
      "quote_verified": true,
      "constraint": {"species": {"kind": "species", "wanted": ["human"], "found": "human"}},
      "note": "explicit constraint from record metadata"
    }
  ],
  "criteria_summary": {"inclusion_total": 4, "inclusion_met": 4, "inclusion_failed": 0, "inclusion_unknown": 0, "exclusion_total": 2, "exclusion_met": 0},
  "metadata_gaps": [],
  "evidence_role": "journal_article",
  "annotation": {"labels": {"reviewer_1": "keep", "reviewer_2": "keep"}, "state": "unanimous", "majority": "keep"},
  "group": {"group_id": "G01", "kind": "version", "role": "preferred", "preferred_id": "c001", "counted": true},
  "source_index": 0,
  "counted": true,
  "score_components": {"criteria": 1.0, "topic": 0.83, "evidence": 0.85, "metadata": 1.0, "recency": 1.0},
  "score_penalty": 0.0
}
```

若走了语义复核，额外有 `rule_tier`（规则原判）与 `override`（`tier`、`quote`、`source`）。

## evidence[]

```json
{
  "id": "E0001",
  "candidate_id": "c001",
  "criterion_id": "I1",
  "condition": "met",
  "anchor": "c001 / abstract / sentence 1",
  "location": {"candidate_id": "c001", "field": "abstract", "sentence": 1, "sentence_total": 3, "anchor": "…"},
  "quote": "84 adults with type 2 diabetes were assigned…",
  "note": "keep | text coverage 1.00 with core term | coverage 1.00"
}
```

`quote` 必须在 `candidate.title` 或 `candidate.abstract` 中逐字存在（大小写与空白归一化后）。`selfcheck.py` 会用输入 case 重新回查；找不到即 `problems`。

## uncertainty[]

```json
{"candidate_id": "c003", "type": "needs_review", "reason": "reviewer opinions conflict", "question": "Two reviewers disagree…", "action": "read full text or ask a second reviewer"}
```

`type`：`needs_review`、`missing_metadata`、`version_group`、`missing_criteria`、`empty_input`、`note`。

## contract.field_status

```json
{"field": "screening_table", "mapped_to": "screeningtable", "status": "mapped"}
```

`status` 为 `mapped` 或 `unmapped_fallback`。交卷前检查 `unmapped_fields` 是否为空；不为空时在正文说明哪些字段被映射到 `main_result`。

## 约束

- 不写绝对路径；`selfcheck.py` 会扫描所有字符串。
- 不写时间戳、随机数、环境信息；重复运行必须字节一致。
- 不写平台分数、召回率、准确率或人工复核记录；没有实测就不写。
- `case_id` 与契约字段必须原样保留，不改名、不嵌套。
- `year`、`score`、`rank`、`rank_in_tier`、`source_index`、`group` 在元数据缺失、候选被排除或版本组成员被抑制时为 `null`；字段仍然存在，类型按“值或 `null`”校验。`uncertainty[].candidate_id` 对空输入/缺标准类全局问题同样为 `null`。
