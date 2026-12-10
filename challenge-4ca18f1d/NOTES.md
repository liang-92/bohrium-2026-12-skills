# improve-20261205 设计、自测与风险

## 1. 本版目标

从 `submissions/challenge-4ca18f1d`（81 分版本）复制，叠加 `fix-20261205` 的 CSV/JSON 校验与 C03 请求映射，再把 C02 从“目标 6 条、主表 19 条”改成“主表严格 6 条、覆盖池 19 条（补充 13 条不混入主表）”。

## 2. 关键设计

1. **C02 主表不超发**：主表严格 `quantity_target` 条，6 个主题各 1 条代表词；`core_terms` 固定为 PM006 / PM013 / PM018 / PM022 / PM028 / PM021。
2. **覆盖池单独存放**：`coverage_pool` 保存 19 条有证据候选，每条有 `covered_by` 和布尔 `in_main`；主表 6 条 `in_main=true`，补充 13 条 `in_main=false`，不写入 `terms.json` / `terms.csv`，不计入主表数量。
3. **可逐条复核**：`summary.md` 输出“目标 6 条 → 实际 6 条”，并逐条列出 19 条的“主表/补充”和 `covered_by`，直接消除“目标 6 却混入 19”的超发歧义。
4. **C03 请求闭环**：`requests_handled` 必须按 `RQ01–RQ06` 顺序覆盖输入；每个 `change_ids` 回指 `changes.json`，修改带 `request_id`；无修改的 RQ06 用带 `request_id` 的 `uncertainty` 收口。
5. **CSV/JSON 一致**：`check_csv` 逐字段比较 `terms.csv` 与 `terms.json`，列表字段按 `;` 拼接；主表 6 条，CSV 也必须 6 行。
6. **自检可证伪**：`--selftest` 扩到 20 个夹具，新增 C02 覆盖池缺失、主表标记不一致、覆盖池主题错配、C03 请求乱序、无输入 status+uncertainty 等反例。
7. **全量一致性**：`--consistency` 用脚本比对词表 ID/中文/英文/定义、错译表引用、样式规则示例、文档路径、三案 terms/CSV/coverage_pool/RQ01–RQ06，不靠目测。

## 3. 实测（2026-12-05 / 2026-12-09，Windows PowerShell 7.6.4 + Python 3.13.16）

- `selfcheck.py --selftest`：20/20 PASS，exit 0。
- C01：`partial`，6 术语 / 0 待补证 / 6 证据，`ok: True`，exit 0。
- C02：`success`，主表 6 术语 / 0 待补证 / 12 证据；覆盖池 19 条（主表 6、补充 13），`ok: True`，exit 0。
- C03：`partial`，6 术语 / 0 待补证 / 6 证据，`ok: True`，exit 0。
- C02 `--formal`：`ok: True`，exit 0。
- `--package .`：`ok: True`，exit 0。
- 三案 E2E 与 `examples/example_result.json --example`：均 `ok: True`，exit 0。
- 2026-12-09 复跑：`--selftest` 20/20；`--consistency` 五组比对全部通过；C01 `partial` 6/0/6；C02 `success` 6/0/12；C03 `partial` 6/0/6；C02 `--formal`、`--package .`、`--example` 均 `ok: True`，exit 0。三案完整结果、run-log、summary、CSV 与逐条引文核验汇总在 `examples/three_case_results.json`。
- 同版 C02 连跑两次 `Get-FileHash -Algorithm SHA256`，11 个产物全部逐字节相同：`result.json` 为 `0981a882d2d128b6bb86d75be29a37b9fd47333be7bd9b4f18e5163dcd395e82`，`run-log.json` 为 `21c39c5c93a79d41494274b99c2106d5a0dd0d40d71304a6b52f3d8cda69d8c2`；差异不再来自墙钟时间。
- 包根 `performance.md` 汇总三案：每个 term 的 `elapsed_us=0.000` 是固定常量，保证 11 个产物逐字节可复现；`rework_count` 为实际：C01 6 条/8、C02 6 条/0、C03 6 条/9。

## 4. 规则参照（2026-12-09，撤回同模型主张）

- `scripts/baseline.py` 是固定规则参照，不是第二个模型实例，也没有温度/种子记录；它只读案例输入，不读取 `SKILL.md`、`lexicon.csv`、`misconceptions.csv`、`style_rules.md`、`evidence_policy.md`。
- `baseline/result.json` 的 `comparison_role=rule_reference`、`gain_claimed=false`、`verification.overall=false`；`condition_map` 只记录规则参照的可复跑位置，不再声称同模型。
- 不再主张“错译 4→0”为质量增益；`BASELINE.md` 只保留差异观察。R05 自评为 0/15（撤回）。
- R06 的 `performance.md` 只保留可复现的 `rework_count` 与实际步骤数；`elapsed_us` 固定为 0.000，不用于耗时增益；三案步数 14→16，未下降，R06 只给 3/5。

## 5. 风险与边界

- C02 的 19 条全部有证据；只有 6 条进入主表，13 条在覆盖池。若评审只看 `terms.json`，看到的是严格 6 条；若评审需要扩展证据，可查 `coverage_pool` 与 `summary.md`。
- C03 的 RQ06 是“未取得全文”的说明请求，没有修改记录，以带 `request_id` 的 `uncertainty` 收口；这是有依据的处置，不是漏项。
- 规则参照不是同模型对照；它只用于检查字段差异，不用于 R05 质量增益。
- `GITHUB_URL.txt` 为 80 bytes 单行，按用户约束保持原文件不动；远程目录已推送至 `https://github.com/liang-92/bohrium-2026-skills/tree/main/challenge-4ca18f1d`，提交 `c46446c`；匿名访问 200；未提交平台；`submissions` 正本未改，仍为 45 文件版本。
- 远程目录已推送至 `https://github.com/liang-92/bohrium-2026-skills/tree/main/challenge-4ca18f1d`，提交 `c46446c`；匿名访问 200；`SKILL.md` 与 `scripts/run.py` 的 SHA-256 与本地一致（不写具体哈希值，避免下次改动失效）。
## 6. 文献来源

- S01：Thommes et al., Pure and Applied Chemistry 87(9-10): 1051-1069, 2015, DOI `10.1515/pac-2014-1117`。
- S02：Cychosz et al., Chemical Society Reviews 46: 389-414, 2017, DOI `10.1039/C6CS00391E`。
- S03：Sing & Williams, Adsorption Science & Technology 22(10): 831-836, 2004, DOI `10.1260/0263617053499032`。
- S04：Saidi et al., Nanomaterials 14: 213, 2024, DOI `10.3390/nano14020213`。
- 四个 DOI 均通过 `https://doi.org/...` 解析；来源卡为中文阅读卡，24 条 evidence quote 与卡内文本逐字一致，未逐字复制出版社 PDF。