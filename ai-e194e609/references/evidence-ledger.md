# 逐句保真账本

`out/evidence/ledger.json` 和 `out/evidence/ledger.md` 由 `assemble.py` 在每次运行时写出，并同时嵌入 `result.json` 的 `evidence[]`。它不是预制答案，而是对本次真实替换稿的逐句复核记录。

## 结构

```json
{
  "case_id": "C01",
  "count": 2,
  "sentences": [
    {
      "target_id": "E01",
      "sentence_index": 1,
      "source": "E01 本研究拟比较两种采样方案，相关结果待补充。",
      "rewrite": "E01 本研究拟比较两种采样方案；相关结果待补充。",
      "change": "拆分为两句，把计划与待补充结果分开；理由：保留拟比较和待补充状态。",
      "kept": ["计划态：拟、待补充", "证据/完成状态"],
      "similarity": 0.782,
      "status": "review"
    }
  ]
}
```

## 字段含义

- `source`：原文中的一句，逐字保留；只用于对照，不回写正文。
- `rewrite`：替换稿中与之对应的句子；拆分/合并时，额外的新句以空 `source` 单列。
- `change`：句法操作，写“删元话语/合句/拆句/重排条件/原样保留”中的实际动作，不写“已优化”这类空话。
- `kept`：该句实际保留的数字、单位、引文、计划态、方向、证据身份、设计限定、论断力度；由 `common._kept_items` 现场计算。
- `similarity`：`difflib` 字符相似度，只用于发现近似复制，不作为质量分。
- `status`：`kept` 或 `review`；`review` 必须人工看，不能当成 `success`。

## 与 `result.evidence[]` 的关系

`result.evidence[]` 每个目标一条，包含 `original_quote`、`replacement_quote`、汇总 `checks` 和 `sentence_ledger`。`ledger.json` 把所有目标的 `sentence_ledger` 摊平成一张逐句表，便于评审逐行核对；两份内容同源，不会出现两套口径。

缺少 `rewrites.json` 时，`ledger.json` 的 `sentences` 为空，`result.status=partial`，`uncertainties.code=rewrites_missing`；不会用原文近似复制填表。
