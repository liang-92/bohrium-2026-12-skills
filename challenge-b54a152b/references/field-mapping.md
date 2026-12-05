# 字段映射

`parse_case.py` 不要求固定 schema。它在根节点及 `case` / `input` / `task` / `scenario_input` / `scenario` 等常见包装层中按别名查找，先精确匹配，再做深度不超过 3 的 BFS。

## 记录与提纲

| 语义 | 别名 |
| --- | --- |
| 研究记录 | `research_record`, `study_record`, `record`, `research_notes`, `study`, `research`, `data_record`, `研究记录` |
| 讨论提纲 | `outline`, `discussion_outline`, `outline_items`, `talking_points`, `discussion_points`, `points`, `argument_outline`, `提纲`, `讨论提纲` |
| 文体/写作要求 | `style`, `style_requirements`, `writing_requirements`, `requirements`, `scope`, `format`, `genre_requirements`, `文体要求`, `写作要求` |
| 锁定文本 | `locked_text`, `locked_sentences`, `must_keep`, `verbatim_text`, `fixed_text`, `preserved_text`, `锁定文本`, `保留文本` |

官方 `input.json` 另有两个字段：`task` 是任务文字（含字数），`materials` 是相对材料路径列表，例如 `materials/evidence.json`、`materials/outline.md`。`parse_case.py` 会把 `task` 当作字数回退，并读取 `materials` 中实际存在的 JSON / Markdown；路径越界或文件缺失只记入 `unrecognised`，不猜内容。

## 记录内部字段

| 语义 | 别名 |
| --- | --- |
| 研究问题 | `research_question`, `question`, `aim`, `objective` |
| 设计 | `design`, `study_design`, `design_type` |
| 人群 | `population`, `participants`, `sample`, `subjects`, `study_population` |
| 样本量 | `sample_size`, `n`, `n_participants`, `sample_n` |
| 场所 | `setting`, `site`, `centers`, `single_center` |
| 干预/暴露 | `intervention`, `exposure`, `treatment`, `arm` |
| 对照 | `comparator`, `control`, `control_group`, `comparison` |
| 观察期 | `duration`, `follow_up`, `followup`, `study_period` |
| 结局定义 | `outcomes`, `endpoints`, `outcome_definitions` |
| 发现 | `findings`, `key_findings`, `primary_findings`, `results`, `observations`, `main_results`, `result_items`, `主要发现`, `结果` |
| 阴性结果 | `negative_findings`, `negative_results`, `null_results`, `non_significant`, `non_significant_results`, `阴性结果`, `阴性` |
| 限制 | `limitations`, `limitations_and_mitigations`, `caveats`, `constraints`, `study_limitations`, `weaknesses`, `局限`, `限制` |

## 提纲条目的状态

| 输入写法 | 内部桶 | 正文处理 |
| --- | --- | --- |
| `to_verify`, `to-verify`, `tbd`, `unverified`, `pending`, `open_question`, `needs_verification`, `待核实`, `尚待核实`, `待验证`, `未核实` | `open` | 写成待核实问题，明确“不作为本研究的缺陷” |
| `author_speculation`, `speculation`, `speculative`, `hypothesis`, `author_hypothesis`, `作者推测`, `推测`, `假设` | `speculation` | 标为作者推测，写“仅作为假设保留” |
| `external_report`, `external`, `reported_elsewhere`, `literature_report`, `media_report`, `外部报道`, `文献报道` | `external` | 标为外部报道，不生成书目信息 |
| `verified`, `established`, `fact`, `confirmed`, `finding`, `已证实`, `已核实`, `研究事实` | `verified` | 只有带证据且与记录重叠时才并入 finding；否则降级 open |
| `future`, `future_work`, `recommendation`, `suggestion`, `future_direction`, `未来`, `建议`, `后续研究` | `future` | 写成未来方向 |
| `limitation`, `caveat`, `限制`, `局限` | `limitation` | 并入真实限制 |
| `unclassified`, `unknown`, `other`, `未分类` | 忽略 | 不写入正文；记入 `ignored` |

## 字数

`style.min_words` / `style.max_words`、`word_min` / `word_max`、`600-800`、`600—800字`、`{"min": 600, "max": 800}` 均可识别。JSON 里没有字数时，依次读根节点 `task` / `instruction`，再读 `task.md` / `task.txt` / `output-requirements.md` 中的 `350—500字`、`不少于600字`、`不超过800字` 作为回退。缺失时状态为 `partial/partial_parse`，正文照写但不假装满足字数要求。

## 输出契约

顶层 `output_contract` 可以是对象或字符串列表。常见目标字段：

`discussion`, `discussion_text`, `draft`, `article`, `content`, `body`, `text`, `word_count`, `source_map`, `limitations`, `uncertainty`, `status`, `case_id`。

未知字段保留在 `main_result`，并写入 `output_contract.unmapped_fields`。
