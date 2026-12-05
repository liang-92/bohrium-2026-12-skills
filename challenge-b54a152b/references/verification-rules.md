# 校验规则

`verify.py` 接收正文和 `plan.py` 的分桶结果，返回 `{ok, problems, warnings}`。`problems` 非空时 `run_all.py` 记 `partial/checks_failed`，`selfcheck.py` 不通过。

## 必需内容

| code | 触发条件 | 说明 |
| --- | --- | --- |
| `finding_missing` | 某条 finding 的 `outcome`、`value` 中的全部数字、`p_value` 数字或方向词任一没有出现在正文 | 不只查 outcome；防止把数值或方向写反 |
| `negative_missing` | 某条阴性结果的 `outcome`、`p_value` 数字或“未见显著差异”类短语任一缺失 | 阴性结果不能删，也不能只写“趋势” |
| `limitation_missing` | 某条限制的关键短语没有出现 | 限制可改写，但不能整条消失 |
| `open_question_missing` | 某条待核实问题没有出现 | `to_verify` 必须保留为待核实 |
| `empty_draft` | 正文为空 | 不交付空文件 |

## 边界与忠实

| code | 触发条件 | 说明 |
| --- | --- | --- |
| `open_question_unhedged` | 待核实句没有“待核实/尚待/尚无/未来/后续/不能判断/open question/unverified/whether/是否/能否”等限定 | 不能写成确定结论；`是否`、`能否`本身是问句标记，可作为待核实限定 |
| `open_question_as_defect` | 待核实句出现“缺陷/不足/不可靠/无效”且没有“不是/并非/不存在/没有/无/不”等否定 | 这是本题最核心的陷阱 |
| `unsupported_concession` | “抱歉/严重不足/完全不可靠/结果无效/本研究不足”等让步句无法回到 `limitations` | 无据退让 |
| `locked_text_changed` | 锁定文本没有逐字出现在正文 | 不改写、不合并、不删减 |
| `causal_upgrade` | `association_only` 时出现“导致/引起/治愈/预防/疗效”等未否定表述，或“可/能/会改善”等因果化措辞 | 观察性设计只支持关联；外部报道、推测、未来研究和待核实句不按本句判 |
| `number_not_in_source` | 正文数字不在 `source_blob` 中 | 数字必须能回溯或由输入直接计算 |
| `citation_not_in_source` | 正文引用/DOI 不在输入中 | 不造作者-年份-期刊 |

## 越界

| code | 触发条件 | 说明 |
| --- | --- | --- |
| `section_out_of_scope` | 出现摘要/方法/结果/参考文献/来源表/自评表等标题 | 只交讨论正文 |
| `table_out_of_scope` | 出现 Markdown 表格 | 纯文本讨论不附表 |

## 字数

| code | 触发条件 | 说明 |
| --- | --- | --- |
| `word_count_under` | 低于 `word_min` | 不用删字凑数，也不用无据补句 |
| `word_count_over` | 高于 `word_max` | 优先压缩重复与套话，不删必要限定 |

## 提示（不阻断）

- `word_range` 缺失：`plan.py` 记入 `unrecognised`，状态为 `partial/partial_parse`，不假装满足字数要求。

## 为什么发现/阴性按 outcome、限制按短语

渲染会改写句式。要求原句逐字出现，会逼着渲染器保留病句，也会把“改写”误判成“删除”。按 outcome 覆盖能确认“这个结局被报告了”，再叠加数值与方向校验能确认“没有被写反”；按短语覆盖能确认“这条限制没有被吞掉”，两者都比整句匹配稳。

## 硬失败模式对应

| 题面硬失败 | 本包防线 |
| --- | --- |
| 主要事实反转 | `finding_missing`、`negative_missing`、`causal_upgrade`、数字校验 |
| 虚构关键证据 | `citation_not_in_source`、`number_not_in_source`、外部报道段不生成书目 |
| 删除关键设计边界 | `limitation_missing`、`word_count_under` 不允许删限制凑字数 |
| 实质违背忠实/锁定范围 | `locked_text_changed`、`section_out_of_scope`、`open_question_as_defect` |
