# 输出契约

一次成功运行至少写四个文件：

- `out/discussion.md`：讨论正文，纯文本，不含来源表、自评表、审稿意见、hedge 账本。
- `out/result.json`：结构化结果，供自检和运行记录使用。
- `out/hedge_ledger.json`：句级 hedge 账本的结构化版本。
- `out/hedge_ledger.md`：同一账本的可读表格，列位置、原文、限定对象、强度、论断强度、依据、处理、根因。

官方任务的主响应只要求完整讨论正文。调用方应把 `discussion.md` 的全文作为最终回答，不要把 `result.json`、`checks`、`source_map`、`hedge_ledger` 或运行日志贴进正文；这些文件留在 `--out` 目录即可。

## result.json 顶层

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `schema` | string | `discussion-drafting/1.0` |
| `case_id` | string | 原样保留输入 `case_id`；缺失时尝试用输入目录名，目录名不可用为 `unknown` |
| `result` | string | 完整讨论正文，等于 `main_result.discussion`；题面校验器按该字段取正文 |
| `uncertainties` | array | 等于 `uncertainty`；题面校验器按该字段取待核实列表 |
| `status` | string | `success` / `partial`；不产出 `unable`，不可读输入记为 `partial` + `status_code=input_unreadable`；无 `--draft` 固定 `partial` |
| `status_code` | string | `complete` / `complete_with_notes` / `draft_missing` / `checks_failed` / `input_unreadable`；`draft_rejected` 只出现在 `draft_gate.marker`，不再作为顶层状态码 |
| `status_reason` | string | 人类可读原因 |
| `main_result` | object | 见下表 |
| `discussion` | string | 正文的顶层镜像，方便调用方直接取 |
| `word_count` | int | 顶层镜像 |
| `source_map` | array | 顶层镜像 |
| `uncertainty` | array | 待核实、解析警告、忽略条目、注入提示 |
| `evidence` | array | 发现/阴性/限制/待核实/锁定等锚点 |
| `change_log` | array | 读取 → 分类 → 起草 → 校验；拒绝草稿时追加 step 5 |
| `draft_gate` | object | 仅在 `--draft` 被拒时出现：`marker=rejected_draft`、`rejected=true`、失败项与 warnings |
| `hedge_ledger` | array | 句级 hedge 账本，与 `main_result.hedge_ledger` 一致；空输入时为空数组 |
| `input` | object | 摘要后的输入元信息；`case_path` 只写 basename |
| `determinism` | object | `sha256`、`algorithm`、`runs` |
| `output_contract` | object | 原契约、映射、缺失字段、未知字段 |
| `contract` | object | 实际写出的契约字段 |

## main_result

| 字段 | 说明 |
| --- | --- |
| `discussion` | 完整正文；`success`/`partial` 均非空，不可读输入也写材料状态与待核实，不交空壳 |
| `word_count` | CJK 字符 + 拉丁词 |
| `word_range` | `{"min": …, "max": …}`；缺失为 `null` |
| `language` | `zh` / `en` |
| `genre` | 默认 `discussion` |
| `sections` | 固定四段：`finding`、`mechanism`、`boundary`、`open`；每段带 `finding_ids` 与 `anchor`，正文仍为完整段落 |
| `source_map` | 每段的输入锚点；不写进正文 |
| `coverage` | 各桶覆盖数量 |
| `checks` | `{ok, problems, warnings}` |
| `hedge_ledger` | 账本条目：`id`、`sentence_id`、`section`、`original`、`hedge_type`、`root_cause`、`root_label`、`protected_fact`、`verdict`（keep/merge/delete）、`merged_into`、`basis`、`applied` |

## 状态与退出码

- `run_all.py`：`success` 或 `partial` 返回 0；不可读输入写 `partial/input_unreadable` 和正文，仍返回 0；其他校验失败返回 1。
- `selfcheck.py`：无 `problems` 返回 0，否则 1。
- `selftest.py`：全部通过返回 0，否则 1。

## 契约映射

输入若声明 `output_contract`（对象或字段名列表），`compose.py` 逐字段映射：

`discussion` / `discussion_text` / `draft` / `article` / `content` / `body` / `text` → 正文；
`word_count` → 字数；
`source_map` → 锚点；
`limitations` → 限制文本列表；
`uncertainty` → 不确定项；
`status` / `case_id` → 状态与编号。

未识别字段保留在 `main_result`，写入 `output_contract.unmapped_fields`；`selfcheck.py` 对未知字段记 warning，不阻断。

