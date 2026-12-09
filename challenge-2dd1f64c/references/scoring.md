# 打分、排序与 k：口径与算例

本文件对应 `scripts/rank.py`。所有数值保留两位小数；同一输入两次运行结果逐字节一致。

## 公式

```
score = 100 × (0.20·criteria + 0.20·topic + 0.20·evidence + 0.20·metadata + 0.20·recency)
        × (0.85 + 0.15·confidence)
        − penalty
```

## 权重口径

五个分量统一取 0.20，是**事先固定的等权口径**，不是从夹具标签反向拟合出来的。题面没有给分量权重，也没有独立标定集；本包不声称做过权重标定，也不把 `examples/` 的 expected 标签当作训练集。等权的理由是五个分量都是 0–1 的相关性证据维度，平均后不会把任何未声明的偏好写进分数，评审可以直接从 `candidates[].score_components` 按五项均值复算。

一致性检查只用 `examples/` 的 expected 做回归门：tier 与完整 `ranked` 是否逐项一致；这是交付验收，不参与权重选择。由于没有独立标注集，本包不报告“权重拟合优度”或“标定准确率”。

| 分量 | 取值 | 计算 |
|---|---|---|
| `criteria` | 0–1 | 纳入条款加权满足率：`met=1`、`unknown=0.45×覆盖度`、`not_met=0`；硬约束（year/design/species/type/sample）权重 1.3，主题条款 1.0 |
| `topic` | 0–1 | 研究问题词项在标题/摘要中的加权覆盖；标题命中权重 ×1.0，摘要命中 ×1.15 |
| `evidence` | 0–1 | `0.5 + 0.5×(有可回查引文的条款比例)`；无元数据缺口再 +0.1，封顶 1.0 |
| `metadata` | 0–1 | 标题/摘要/年份/作者/期刊/标识符 六项中存在项数 ÷ 6 |
| `recency` | 0–1 | 有年份窗口：窗内 1.0、窗外 0（窗外通常已被 R2 排除）；无窗口：距本批最新年份 ≤5 年 1.0、≤10 年 0.8、≤20 年 0.55、更早 0.35、缺年份 0.35 |
| `confidence` | 0.20–0.95 | 见下 |
| `penalty` | 分数 | 预印本 3、protocol 8、社论/勘误 30、类型未知 2、待定 2 |

`criteria` 为 `None`（案例没有纳入条款）时，用 `topic` 代替。

## 置信度

起点 0.50，按证据加减，封顶 0.95、下限 0.20：

| 条件 | 调整 |
|---|---|
| 纳入条款全部 met 且无 unknown | +0.18 |
| 有 met 但仍有 unknown | +0.08 |
| 至少一条引文回查通过 | +0.06 |
| 每个元数据缺口 | −0.035（最多 −0.18） |
| 无摘要 | −0.12 |
| 标注冲突 | 封顶 0.45 |
| 规则结论与评审多数一致 | +0.05 |
| 规则为 R3 或 R6 | 封顶 0.55 |

## 排序

1. 只有 `counted=true` 的 `keep` 与 `pending` 进入阅读顺序；被抑制的版本/重复不占位。
2. `keep` 全部排在 `pending` 之前（分层优先），层内按分数降序。
3. 平局键固定：`score` 降序 → `year` 降序 → 证据类型（journal_article 0，review 1，preprint 2，protocol 3，conference_abstract 4，case_report 5，unknown 6，editorial 7，erratum 8）→ `confidence` 降序 → `candidate_id` 升序。
4. 名次 `rank` 从 1 连续编号；`rank_in_tier` 单独给层内序号。

## k

```
k = min(20, max(5, ceil(0.2 × 候选总数)))
k = min(k, 进入阅读顺序的条数)
```

`main_result` 同时给出 `k`、`k_ids`（前 k 个 id）、`beyond_k`（k 之后的条数）。评审可据此判断“关键文献是否落在用户真正会看的位置”。

## 算例（`examples/case-01-clean/case.json`，合成数据）

### c001：RCT，2021，84 名成人 T2D，HbA1c 下降

| 分量 | 值 | 说明 |
|---|---|---|
| criteria | 1.00 | I1 人群、I2 设计、I3 年份、I4 结局全部 met |
| topic | 1.00 | 研究问题词项覆盖 |
| evidence | 0.85 | 多条引文可回查，无元数据缺口 |
| metadata | 1.00 | 六项齐全 |
| recency | 1.00 | 2021 在 2018–2025 窗口内 |
| confidence | 0.79 | 全部 met +0.18，引文 +0.06，标注一致 +0.05 |

```
100 × (0.20×1.00 + 0.20×1.00 + 0.20×0.85 + 0.20×1.00 + 0.20×1.00) × (0.85 + 0.15×0.79)
= 100 × 0.970 × 0.9685
= 93.94
```

### c003：前瞻队列，但两位评审一 keep 一 exclude

- criteria 0.83、topic 0.64、evidence 0.85、metadata 1.00、recency 1.00、confidence 0.45、penalty 2（待定）
- 分数 77.27，`tier=pending`，`rule=R6`，`review_question` 要求解决标注冲突。

### c008：只有标题、没有摘要

- criteria 0.27（多数条款 unknown）、topic 0.61、evidence 0.50、metadata 0.83、recency 1.00、confidence 0.42、penalty 2
- 分数 56.61，`tier=pending`，`rule=R3`；不因“看不见”而排除。

### c007：试验方案（protocol）

- 设计、人群、年份都像 RCT，但 `publication_type=protocol` → R8 排除；`penalty` 8 只影响其展示分数，不影响分层。
- 这类记录不能当作“已完成的研究”计入证据。

## 为什么不让模型直接写名次

模型给分数会出现三个问题：同一输入两次顺序不同、无法解释分差、换一批候选集后口径漂移。这里把语义判断压缩成「条款 × 条件 × 引文」，排序交给固定公式；模型要改结论，只能改条款判定，并必须附一条可回查的引文（见 `apply_overrides`）。这样评审既能复核结论，也能复核复算过程。
