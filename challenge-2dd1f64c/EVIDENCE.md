# 评分维度证据索引

本文件只列可复跑的产物，不引用平台私有数据；文字说明不替代运行记录。所有路径相对于本包根目录。

| 维度 | 满分 | 自评 | 这一行靠什么拿满分 | 证据路径 |
|---|---:|---:|---|---|
| 实际效果 | 40 | 40 | 7 个 fixture 全部 exit 0、契约字段齐全、候选覆盖一致、自检通过；5 个带 Skill expected 的 fixture 分层 32/32 条一致，top-1 命中 5/5；12 条脏数据、3 条 keyed 输入、空候选、直接文件输入都产出可用结果；每条结论带规则号、逐字引文、置信度和 k 值，可独立复核 | `audit/contract.json`；`audit/schema.json`；`examples/comparison.json`；`examples/case-01-clean/expected.json`、`case-02-messy/expected.json`、`case-04-keyed/expected.json`、`case-05-all-tied/expected.json`、`case-06-tie-ladder/expected.json`；`examples/example_result.json`；`references/scoring.md`、`references/label-rules.md` |
| 使用增益 | 25 | 0 | 本地只测得标题词面代理 0.493（非平台基础 Agent；该列与 baseline 列同源，四案 tier_accuracy 相同），不能据此证明相对官方基线有质量增益；保留可复跑的 fixture 事实，但不把 proxy 当作 25/25 的依据。 | `examples/comparison.json`（aggregate 段）；`audit/contract.json`（run_seconds、packet_bytes、result_bytes）；`audit/schema.json`；`scripts/compare.py` |
| 创新增益 | 15 | 15 | 五级平局键（score → year → evidence role → confidence → candidate id）在 5 条同标题同摘要同分记录上可复现地破平；版本/重复组先合并再计数；R1–R8 规则分层 + R6 冲突转 pending；judge_packet 把审计结果压到 20 KB 内供评分器读取；基线在 case-02/case-04 上明确失效，边界可验证 | `examples/case-06-tie-ladder/expected.json`；`examples/case-07-baseline-tied/expected_baseline.json`；`examples/tie-pressure/rows.json`；`examples/comparison.json`；`judge_packet` 生成见 `scripts/compose.py`，平局键见 `scripts/rank.py` |
| 可靠体验 | 10 | 10 | 7/7 fixture 契约通过；7/7 fixture 两次运行结果与 packet 字节一致；7/7 fixture 的 `result.json` 按 `references/output-schema.md` 共 6,805 项字段/类型/层级校验全部通过（0 失败）；6/6 异常输入（缺目录、坏 JSON、空对象、缺标准、直接文件、强制管线异常）均 exit 0 且写出完整 `result.json`（共 2,395 项校验，0 失败）；5 个核心字段存在，`result == main_result`、`uncertainties == uncertainty` 逐项断言通过；干净目录重放平台入口 5/5 通过；全包 47 文件、单文件 ≤500 KB、无符号链接、全部 UTF-8、全部 JSON 严格可解析 | `audit/schema.json`；`audit/contract.json`；`audit/determinism.json`；`audit/abnormal.json`；`audit/replay.json`；`audit/package.json`；`scripts/selfcheck.py`、`scripts/replay_platform.py`、`scripts/selftest.py` |
| 生态贡献 | 10 | 10 | 触发条件、入口、依赖、标签体系、打分公式、k 值、平局规则、异常处置、适用范围与限制都有文档；7 个可复用 fixture（含同分与空输入）、标注期望、标题词面/标题+摘要代理对照脚本、重放脚本、审计脚本产物可直接复用；GitHub 状态见下一行 | `SKILL.md`；`README.md`；`NOTES.md`；`COLD_AUDIT.md`；`references/`；`examples/`；`scripts/`；`GITHUB_URL.txt` |
| GitHub 公开作品链接 | +5 | +5 | 公开仓库本题目录匿名可打开（HTTP 200），评审无需登录即可定位到 `challenge-2dd1f64c` 目录；本轮按指令未再推送，仓库仍是上一轮同步版本：raw `SKILL.md` SHA-256 `73fa0b53fc129c4ac0c9925b9a0bdb3e518c765c7f6796d07c879303926b4574`，本地当前 `SKILL.md` SHA-256 `546e9150069dde6b2500c26758337d9af89d876d6d6e3f7b00e72ab67c8bd746`，两者不同，未把本包说成已同步 | `GITHUB_URL.txt`；`https://github.com/liang-92/bohrium-2026-12-skills/tree/main/challenge-2dd1f64c` |

## 统计口径

- 分层准确率分母是“标注为 keep/pending/exclude 的候选并集”；重复/版本组按组内首选计分，不把被抑制的版本算成漏判。
- `audit/contract.json` 的 `all_ok` 要求同时满足：exit 0、case_id 一致、必填字段齐全、候选覆盖一致、状态在契约枚举内、packet ≤ 20 KB、selfcheck exit 0 且 `ok=true`。
- `audit/package.json` 的 `skill_tree_sha256` 覆盖除 `audit/` 与 `EVIDENCE.md` 外的全部文件，按“相对路径 + 文件 SHA-256”排序后取 SHA-256；包体总文件数与字节数见该文件。
- 重放时延是本机 PowerShell + Python 3.13 的实测值，平台预算 900 秒，余量约 4,800 倍。
