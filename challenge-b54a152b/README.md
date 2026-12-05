# discussion-drafting

从研究记录和讨论提纲起草一篇可继续编辑的科研论文讨论正文。保留真实限制、阴性结果和锁定文本，把待核实问题保留为待核实，不写无据退让，不把观察性关联升级成因果。

## 快速开始

```bash
cd /path/to/challenge-b54a152b

python scripts/run_all.py \
  --input examples/case-01-basic \
  --work /path/to/work \
  --out /path/to/out

python scripts/selfcheck.py \
  --result /path/to/out/result.json \
  --input examples/case-01-basic
```

输出：

- `/path/to/out/discussion.md`：讨论正文。
- `/path/to/out/result.json`：`case_id`、`status`、`discussion`、`word_count`、`source_map`、`uncertainty`、`checks`。

三案一次跑完：

```bash
python scripts/selftest.py
```

期望输出：`SELFTEST: PASS (3 fixtures, 2 runs each, selfcheck clean, 16 mutation gates, empty-input, outline-only and bad-JSON gates)`。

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
  "style": {"language": "zh", "genre": "discussion", "min_words": 480, "max_words": 780}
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

平台公开的官方 `C01`—`C03/input.json` 使用 `task` + `materials` 引用材料，字数分别为 350—500、350—500、500—700；本包支持这种形状，但公开数据集缺少 `materials/`，材料缺失时返回 `unable`，不补写。

## 目录

```text
SKILL.md                     Skill 说明与执行流程
SUBMISSION.md                好任务 / 好作品 / 好效果
COLD_AUDIT.md                五个最容易做错的点
README.md                    本文件
NOTES.md                     设计决策、状态语义、已知限制
references/                  字段、校验、输出契约
scripts/                     common / parse_case / plan / render / verify / compose / run_all / selfcheck / selftest
examples/                    三套合成案例
```

## 不做什么

- 不写摘要、方法、结果、参考文献、来源表、自评表。
- 不把待核实问题写成已存在缺陷。
- 不加没有限制条目支撑的道歉或退让。
- 不把外部报道、作者推测写成研究证据。
- 不造数字、引用、作者-年份、DOI。
- 不联网、不读包外文件、不调用平台 API。
