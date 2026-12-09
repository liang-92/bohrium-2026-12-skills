# 输出要求

本挑战使用统一外层字段：`case_id`、`result`、`evidence`、`status`、`uncertainties`。

- `case_id`：原样保留输入案例编号。
- `result`：完整讨论正文，等于 `discussion`；不得为空。
- `evidence`：正文每段对应的来源锚点，至少覆盖 findings、limitations、open 和 locked。
- `status`：`success` 或 `partial`；未提供模型草稿时固定为 `partial`，`status_code=draft_missing`。
- `uncertainties`：待核实问题、读取警告、被忽略条目和输入异常的列表，等于 `uncertainty`。

`result` 内保留 `main_result` 的结构化正文、字数、覆盖与校验信息；不得用外层字段替代正文。允许等义结构化字段，但必须能逐项回查到输入路径或材料原句。

未提供 `--draft` 时，确定性渲染只是可继续编辑的骨架，状态必须记 `partial/draft_missing`，不能报 `success`。提供草稿并通过校验时，才可按草稿交付；被拒绝的草稿保留 `rejected_draft.md`，最终正文使用确定性版本。
