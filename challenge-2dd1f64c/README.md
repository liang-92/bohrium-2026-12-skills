# 文献筛选与智能排序 Skill

把候选文献集变成一份可复核的筛选单：逐条相关性判断、三层分层（保留 / 待定 / 排除）、重复与版本合并、固定公式排序、逐条证据锚点与置信度。

平台运行方式：评测器把本目录装到 `/skills/weekly-skill`，读取 `/input/case.json` 与 `/input/task.md`，最终结果写 `/app/output/result.json` 和一个面向评分器的 `/app/output/judge_packet.json`。

## 快速开始

```bash
# 平台入口：一条命令跑完（自动定位本目录，先结果、后自检，非零退出不会丢结果）
bash /skills/weekly-skill/run.sh

# 等价的手动两步（任选）
python3 scripts/run_all.py --input /input --work /app/work --out /app/output
python3 scripts/selfcheck.py --result /app/output/result.json --case /input/case.json

# 回归：5 个基础 fixture 各跑两遍，另跑全同分、基线同分和 tie-pressure 五级键
python3 scripts/selftest.py

# 干净目录重放平台入口（5 个 fixture）
python3 scripts/replay_platform.py

# Skill / 标题词面 / 标题+摘要代理三方对照（后者不是官方基础 Agent）
python3 scripts/compare.py
```

没有 `python3` 时把命令里的 `python3` 换成 `python`（`run.sh` 会自动切换）。只依赖标准库，不需要安装任何包，不联网。`--input` 既接受 `/input` 目录，也接受 `/input/case.json` 文件。

## 产物

| 文件 | 内容 |
|---|---|
| `/app/output/result.json` | 契约字段 + 逐条判断 + 证据 + 不确定性 + 变更记录；含 `result`/`uncertainties` 英文别名，二者与 `main_result`/`uncertainty` 逐字段相等 |
| `/app/output/judge_packet.json` | 评分器视图：分层 id、完整阅读顺序、计数、组、证据覆盖、自检（≤20 KB） |
| `/app/output/screening_report.md` | 人读版报告：计数、top-k、待复核、排除理由、版本组 |
| `/app/work/judgments.json` | 中间判定（条款命中、分组、排序），便于复核 |
| `/app/work/selfcheck.json` | 本次自检的 problems / warnings 快照 |
| `/app/work/agent_overrides.json` | 可选，模型语义复核结论（需 verbatim 引文） |

## 目录

```
SKILL.md                    触发条件、执行步骤、规则表、异常处理
README.md                   本文件
EVIDENCE.md                 评分维度逐行证据索引（指向可复跑产物）
NOTES.md                    自测记录、已知限制、提交清单
COLD_AUDIT.md               建包前的冷启动审计（五个最容易做错的点）
GITHUB_URL.txt              GitHub 公开作品链接
run.sh                      平台一键入口（定位目录、python3/python、结果优先）
audit/
  schema.json               7 个 fixture 按 references/output-schema.md 的逐字段校验、输入哈希、两次结果哈希、expected 对比与平局键
  package.json              文件数/字节/类型/UTF-8/JSON/符号链接/树指纹
  contract.json             7 个 fixture 的契约字段、case_id、覆盖、自检、时延
  determinism.json          同一输入两次运行的结果与 packet 哈希
  abnormal.json             缺输入、坏 JSON、空候选、缺标准、直接文件、管线异常的落盘结果
references/
  label-rules.md            R1–R8、边界案例、与评分口径的对应
  scoring.md                公式、置信度、平局键、k、算例
  output-schema.md          result.json 字段说明
scripts/
  common.py                 读写、归一化、词项、引文回查、全词匹配
  parse_case.py             形状容错的案例解析（候选/标准/标注/契约）
  dedupe.py                 DOI、注册号、标题+作者、预印本、二次分析分组
  facets.py                 条款约束、词项覆盖、证据句选择
  judgment.py               R1–R8 判定、置信度、语义复核 override 门
  rank.py                   打分、平局键、k
  compose.py                契约映射与结果组装
  run_all.py                一键入口（骨架落盘、异常兜底、judge_packet）
  selfcheck.py              交付前结构/覆盖/引文/排序检查
  selftest.py               5 fixture × 两遍 + 全同分 + 基线同分 + tie-pressure 五级键
  baseline.py               title-only 基线（默认可解析 JSON 输出）
  base_agent.py             标题+摘要词项代理（非官方基础 Agent），无条款/去重/证据
  compare.py                Skill / 标题词面 / 标题+摘要代理对照，生成 comparison.json
  replay_platform.py        干净目录重放平台入口并校验 result/selfcheck/judge_packet
examples/
  case-01-clean/            合成案例 + expected.json（干净集，9 条）
  case-02-messy/            合成案例 + expected.json（12 条 tiers/groups 标签）
  case-03-empty/            合成案例（空候选集）
  case-04-keyed/            合成案例 + expected.json（以 id 为键的候选表，3 条）
  case-05-all-tied/         全同分 case + expected.json（验证候选 id 平局键）
  case-06-tie-ladder/       分数全同、年份/角色/ID 逐级破平（端到端平局夹具）
  case-07-baseline-tied/    基线同分夹具 + expected_baseline.json（年份/ID 破平）
  tie-pressure/rows.json    全部同分 / 同分同年 / 同分同角色 / 同分同置信度
  comparison.json           Skill / 标题词面 / 标题+摘要代理的可复跑对照（JSON）
  example_result.json       case-01 的示例输出，标明 EXAMPLE
  example_screening_report.md  case-01 的人读版示例报告
```

`examples/` 全部是合成数据：作者为 Example / Sample，DOI 在 `10.5555/ex.*` 下，案例名为 `EXAMPLE-*`。它们不是正式案例，也不是答案。

## 输入假设

- `case.json` 是对象；候选列表可以嵌在任意层（`candidates`、`records`、`papers`、`case.input.records` 等）。
- 纳排标准可以是数组、字符串或 `{inclusion, exclusion}`；中英文均可。
- `output_contract` 可在顶层，也可在 `output_contract.result_json.required_fields`。
- 字段名不认识时会写进 `input.unrecognised`，不静默丢弃。
- 打分使用五项等权 0.20；`score_components` 可直接复算，不引用未披露的标定权重。

## 已知限制

1. 只读标题与摘要，不读全文；摘要缺失的记录进 `pending`。
2. 词项匹配对同义改写与跨语言覆盖有限；这类记录默认 `pending`，由语义复核或人工处理。
3. 年份、样本量、设计类型只取记录中的显式表述，不用外部常识补齐。
4. 分组阈值（标题相似度 0.62 / 0.45、年份差 ≤4）是经验值，边界案例可能漏合并或误合并；`main_result.groups[].signals` 给出依据，便于复核。
5. 不宣称召回率、准确率或人工复核；`uncertainty` 是待办清单，不是已完成的工作。

## 维护

- 版本：`schema_version=1.0.1`（Skill frontmatter `1.1.0`，脚本输出 schema 同步）。
- 改规则时同步改 `references/label-rules.md` 与 `references/scoring.md`，并跑 `selftest.py`。
- 新增基础 fixture 时在 `selftest.py` 的 `FIXTURES` 里登记，并写 `expected.json`；专用同分 fixture 在 `selftest.py` 的 tie gate 中显式调用。
