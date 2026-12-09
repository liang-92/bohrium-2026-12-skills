# evidence

本目录只放说明，不放任何固定案例的预制答案。

运行时 `assemble.py` 会在 `$OUT_DIR/evidence/` 下写：

- `ledger.json`：逐句账本，字段为 `target_id`、`sentence_index`、`source`、`rewrite`、`change`、`kept`、`similarity`、`status`；
- `ledger.md`：同一账本的人读表格。

同时 `result.json` 的 `evidence[]` 保存每个目标的原文锚点、替换稿、汇总检查和 `sentence_ledger`。审阅时先看 `result.status`，再看 `out/evidence/ledger.md` 的 `review` 行；账本为空且 `status=partial` 时，表示本次没有生成替换稿，原因在 `uncertainties` 的 `rewrites_missing`。
