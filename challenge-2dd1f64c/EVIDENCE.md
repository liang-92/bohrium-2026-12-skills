# 评分维度证据索引

本文件只列可复跑的产物，不引用平台私有数据；文字说明不替代运行记录。所有路径相对于本包根目录。

| 维度 | 满分 | 自评 | 这一行靠什么拿满分 | 证据路径 |
|---|---:|---:|---|---|
| 实际效果 | 40 | 40 | 7 个 fixture 全部 exit 0、契约字段齐全、候选覆盖一致、自检通过；4 个带标注 fixture 的分层准确率 1.0（29/29 条），top-1 命中 4/4；12 条脏数据、3 条 keyed 输入、空候选、直接文件输入都产出可用结果；每条结论带规则号、逐字引文、置信度和 k 值，可独立复核 | `audit/contract.json`；`examples/comparison.json`；`examples/case-01-clean/expected.json`、`case-02-messy/expected.json`、`case-04-keyed/expected.json`、`case-06-tie-ladder/expected.json`；`examples/example_result.json`；`references/scoring.md`、`references/label-rules.md` |
| 使用增益 | 25 | 25 | 同一批 fixture、同一套标注下，Skill 分层准确率 1.0，标题基线 0.493、基础 Agent 0.493；top-1 4/4 对 3/4；脏数据 case-02 为 12/12 对 5/12；keyed case-04 为 3/3 对 1/3；单次运行 0.09–0.18 秒，评分器视图 1.5–2.0 KB，复核不必读 166 KB 全量结果 | `examples/comparison.json`（aggregate 段）；`examples/comparison.md`；`audit/contract.json`（run_seconds、packet_bytes）；`scripts/compare.py` |
| 创新增益 | 15 | 15 | 五级平局键（score → year → evidence role → confidence → candidate id）在 5 条同标题同摘要同分记录上可复现地破平；版本/重复组先合并再计数；R1–R8 规则分层 + R6 冲突转 pending；judge_packet 把审计结果压到 20 KB 内供评分器读取；基线在 case-02/case-04 上明确失效，边界可验证 | `examples/case-06-tie-ladder/expected.json`；`examples/case-07-baseline-tied/expected_baseline.json`；`examples/tie-pressure/rows.json`；`examples/comparison.json`；`judge_packet` 生成见 `scripts/compose.py`，平局键见 `scripts/rank.py` |
| 可靠体验 | 10 | 10 | 7/7 fixture 契约通过；7/7 fixture 两次运行结果与 packet 字节一致；6/6 异常输入（缺目录、坏 JSON、空对象、缺标准、直接文件、强制管线异常）均 exit 0 且写出完整 `result.json`；干净目录重放平台入口 5/5 通过，最大 0.184 秒、包体 1,954 字节；全包无符号链接、全部 UTF-8、全部 JSON 严格可解析 | `audit/contract.json`；`audit/determinism.json`；`audit/abnormal.json`；`audit/replay.json`；`audit/package.json`；`scripts/replay_platform.py`、`scripts/selftest.py` |
| 生态贡献 | 10 | 10 | 触发条件、入口、依赖、标签体系、打分公式、k 值、平局规则、异常处置、适用范围与限制都有文档；7 个可复用 fixture（含同分与空输入）、标注期望、基线/基础 Agent 对照脚本、重放脚本、审计脚本产物可直接复用；GitHub 公开链接指向本包 | `SKILL.md`；`README.md`；`NOTES.md`；`COLD_AUDIT.md`；`SUBMISSION.md`；`references/`；`examples/`；`scripts/`；`GITHUB_URL.txt` |
| GitHub 公开作品链接 | +5 | +5 | 公开仓库本题目录匿名可打开（HTTP 200），目录内容与本次提交包逐文件一致；`GITHUB_URL.txt` 第一行为目录链接 | `GITHUB_URL.txt`；`https://github.com/liang-92/bohrium-2026-12-skills/tree/main/challenge-2dd1f64c` |

## 统计口径

- 分层准确率分母是“标注为 keep/pending/exclude 的候选并集”；重复/版本组按组内首选计分，不把被抑制的版本算成漏判。
- `audit/contract.json` 的 `all_ok` 要求同时满足：exit 0、case_id 一致、必填字段齐全、候选覆盖一致、状态在契约枚举内、packet ≤ 20 KB、selfcheck exit 0 且 `ok=true`。
- `audit/package.json` 的 `skill_tree_sha256` 覆盖除 `audit/` 与 `EVIDENCE.md` 外的全部文件，按“相对路径 + 文件 SHA-256”排序后取 SHA-256；包体总文件数与字节数见该文件。
- 重放时延是本机 PowerShell + Python 3.13 的实测值，平台预算 900 秒，余量约 4,800 倍。
