# 输出契约

一次成功运行至少写两个文件：

- `out/discussion.md`：讨论正文，纯文本，不含来源表、自评表、审稿意见。
- `out/result.json`：结构化结果，供自检和运行记录使用。

官方任务的主响应只要求完整讨论正文。调用方应把 `discussion.md` 的全文作为最终回答，不要把 `result.json`、`checks`、`source_map` 或运行日志贴进正文；这些文件留在 `--out` 目录即可。

## result.json 顶层

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `schema` | string | `discussion-drafting/1.0` |
| `case_id` | string | 原样保留输入 `case_id`；缺失时尝试用输入目录名，目录名不可用为 `unknown` |
| `status` | string | `success` / `partial` / `unable` |
| `status_code` | string | `complete` / `complete_with_notes` / `checks_failed` / `draft_rejected` / `partial_parse` / `no_findings` / `input_error` / `input_unreadable` |
| `status_reason` | string | 人类可读原因 |
| `main_result` | object | 见下表 |
| `discussion` | string | 正文的顶层镜像，方便调用方直接取 |
| `word_count` | int | 顶层镜像 |
| `source_map` | array | 顶层镜像 |
| `uncertainty` | array | 待核实、解析警告、忽略条目、注入提示 |
| `evidence` | array | 发现/阴性/限制/待核实/锁定等锚点 |
| `change_log` | array | 读取 → 分类 → 起草 → 校验 |
| `input` | object | 摘要后的输入元信息；`case_path` 只写 basename |
| `determinism` | object | `sha256`、`algorithm`、`runs` |
| `output_contract` | object | 原契约、映射、缺失字段、未知字段 |
| `contract` | object | 实际写出的契约字段 |

## main_result

| 字段 | 说明 |
| --- | --- |
| `discussion` | 完整正文；`success`/`partial` 非空，`unable` 为空 |
| `word_count` | CJK 字符 + 拉丁词 |
| `word_range` | `{"min": …, "max": …}`；缺失为 `null` |
| `language` | `zh` / `en` |
| `genre` | 默认 `discussion` |
| `sections` | 段落结构，`kind` + `text` + `sources` |
| `source_map` | 每段的输入锚点；不写进正文 |
| `coverage` | 各桶覆盖数量 |
| `checks` | `{ok, problems, warnings}` |

## 状态与退出码

- `run_all.py`：`success` 或 `partial` 返回 0；无法读取输入返回 2；其他 `unable` 返回 1。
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

