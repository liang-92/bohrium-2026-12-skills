# discussion-drafting

从研究记录和讨论提纲起草一篇可继续编辑的科研论文讨论正文。保留真实限制、阴性结果和锁定文本，把待核实问题保留为待核实，不写无据退让，不把观察性关联升级成因果。

## 快速开始

```bash
cd /path/to/challenge-b54a152b

python scripts/run_all.py \
  --input examples/case-01-basic \
  --work /path/to/work \
  --out /path/to/out \
  --draft drafts/case-01-basic-降低.md

python scripts/selfcheck.py \
  --result /path/to/out/result.json \
  --input examples/case-01-basic
```

输出：

- `/path/to/out/discussion.md`：讨论正文。
- `/path/to/out/result.json`：顶层 `case_id`、`result`、`evidence`、`status`、`uncertainties`；`result` 等于正文，`uncertainties` 等于待核实列表。
- `/path/to/out/hedge_ledger.json`、`hedge_ledger.md`：句级 hedge 账本，逐条记录位置、原句、限定对象、强度、论断强度、依据、处理（保留/合并/删除）、根因与对应主张；账本不写入正文。

三案一次跑完：

```bash
python scripts/selftest.py
```

期望输出：`SELFTEST: PASS (3 fixtures, 2 runs each, selfcheck clean, 17 verification gates, empty-input, outline-only and bad-JSON gates)`。

selftest 还覆盖 `materials` 的 dict、list[dict]、dict-JSON-string、list-JSON-string、嵌套 `files` 五形态与相对路径材料，六种形态都读到 2 个 finding、383—391 字、`partial/draft_missing`；C01/C02/C03 的“较对照降低/升高”六次 `--draft` 都被 `negative_contradiction`/`negative_missing` 拒绝，最终仍写确定性正文、状态 `success/complete_with_notes`。三案字数区间直接按官方 350—500、350—500、500—700，当前为 391/499/522，无 `--draft` 时均为 `partial/draft_missing`，正文四段且每段带 `finding_id` 或数值锚点；账本 7/8/6 条。每个案例的最终成稿必须带 `--draft`；`drafts/` 六个反例夹具用于复跑拒绝路径。每案还核对五字段契约、merge/delete 原文不在正文、同一根因只保留一条 keep。

## 输入

目录下放 `input.json` 或 `case.json`。最小结构：

```json
{
  "case_id": "C01",
  "research_record": {
    "research_question": "……",
    "design": "randomized controlled trial",
    "population": "……",
    "sample_size": 84,
    "intervention": "……",
    "comparator": "……",
    "duration": "12 weeks",
    "outcomes": "主要终点为……",
    "findings": [
      {"outcome": "……", "direction": "decrease", "value": "……", "p_value": "0.004"}
    ],
    "negative_findings": ["次要终点无显著差异"],
    "limitations": ["单中心", "样本量 84 例"]
  },
  "outline": [
    {"text": "长期结局是否改善", "source_status": "to_verify", "question": "长期结局是否改善"},
    {"text": "机制尚不清楚", "source_status": "author_speculation"}
  ],
  "style": {"language": "zh", "genre": "discussion", "min_words": 350, "max_words": 500}
}
```

字段名不固定，`parse_case.py` 会按别名和形状查找；完整别名见 `references/field-mapping.md`。

## 三套示例

| 目录 | 场景 | 覆盖点 |
| --- | --- | --- |
| `examples/case-01-basic` | 12 周 RCT，84 名成人 T2D | 发现、阴性结果、4 条限制、1 个待核实 |
| `examples/case-02-advanced` | 24 周开放标签 RCT，60 名 NAFLD 成人 | 推测、外部报道、锁定伦理声明、5 条限制 |
| `examples/case-03-challenge` | 横断面调查，312 名社区成人 | `to_verify` 写成缺陷的陷阱、输入注入、锁定文本、关联非因果 |

三套都是合成数据，不含真实文献、作者-年份或 DOI。每个案例目录只放 `input.json`，不附带预制正文或结果文件；运行后正文和 `result.json` 写入调用方指定的 `--out`，避免把示例答案当成正式答案提交。

平台公开的官方 `C01`—`C03/input.json` 使用 `task` + `materials` 引用材料，字数分别为 350—500、350—500、500—700；本包支持这种形状，也支持材料内联、dict/list[dict]、JSON 字符串和嵌套 `files`。只要读到材料或提纲就生成正文；材料完全缺失时写 `partial/input_unreadable` 的材料状态正文，不补写。

## 目录

```text
SKILL.md                     Skill 说明与执行流程
SUBMISSION.md                好任务 / 好作品 / 好效果
COLD_AUDIT.md                五个最容易做错的点
README.md                    本文件
NOTES.md                     设计决策、状态语义、已知限制
references/                  字段、校验、输出契约
scripts/                     common / parse_case / plan / render / hedges / verify / compose / run_all / selfcheck / selftest / make_evidence
examples/                    三套合成案例
evidence/                    三案正文、result、账本、材料矩阵、selftest 记录
```

## 不做什么

- 不写摘要、方法、结果、参考文献、来源表、自评表。
- 不把待核实问题写成已存在缺陷。
- 不加没有限制条目支撑的道歉或退让。
- 不把外部报道、作者推测写成研究证据。
- 不造数字、引用、作者-年份、DOI。
- 不联网、不读包外文件、不调用平台 API。
