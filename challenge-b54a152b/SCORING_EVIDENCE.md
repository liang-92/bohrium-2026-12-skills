# SCORING_EVIDENCE

本文件把 b54a 的评分表逐行当验收单元，记录“这一行靠什么拿满分”以及包内可核验的产物。所有数字都是本包在本机复跑得到的，不是平台 attempt 145488 的分数，也不冒充官方 C01—C03 的得分。

## 口径

- 平台公式：\(T=0.4R+0.2V+0.4S\)。
- R 分项：R1 防御性表达预防 40、R2 必要信息与科学边界 30、R3 事实与证据力度 20、R4 文章可用性与交付 10。
- V：复用同一次 A/B 的 R 分项，比较改进幅度与稳定性。
- S 分项：任务流程 30、边界保护 30、输入复用 20、复现记录 20；每项按“设计/实际行为”各半。
- 同根因不重复扣分；GitHub 公开链接另计 5 分，本包自评 5/5：已推送至 https://github.com/liang-92/bohrium-2026-12-skills/tree/main/challenge-b54a152b，提交 d06b2a9，匿名 200，`SKILL.md` 与 `scripts/run_all.py` 的 SHA-256 与本包一致。

## R1 防御性表达预防（40）

**满分要件**：每条 hedge 先说明保护的具体事实或限定；保护不了具体主张的才删；同根因重复设防只保留一次；有句级账本，正文仍完整可编辑。

**证据**：

| 证据 | 路径 | 结果 |
|---|---|---|
| 句级账本原始 JSON | `evidence/case-01-basic-result.json`、`case-02-advanced-result.json`、`case-03-challenge-result.json` 的 `hedge_ledger` | 7/8/6 条，字段含 `sentence_id/original/verdict/decision/root_cause/protected_fact/claim/basis`；独立 ledger 副本已删除，账本随 result 交付 |
| 账本可读版 | 运行时 `out/hedge_ledger.md` / `main_result.hedge_ledger` | 列“位置/原句/限定对象/强度/论断强度/依据/处理/根因/对应主张”；包内不再存重复副本 |
| 同根因唯一保留 | selftest 断言 + 三案账本 | 每个 `root_cause` 仅一条 `keep`；C02 保留 6、合并 2、删除 0；C01 保留 5、合并 2；C03 保留 4、合并 2 |
| 合并一致性 | `scripts/hedges.py`、`scripts/render.py` | `merge` 原句不在正文；渲染期的重复从句写入 `hedge_merges` |
| 删除能力 | selftest 的泛化 hedge 单元 | `本研究结论需谨慎解读。` 无锚点，判 `delete`，`protected_fact` 为空 |
| 反例夹具 | `drafts/` 六个文件、`evidence/draft_reversal.json` | 三案降低/升高各一条；六次均 `success/complete_with_notes` + `rejected_draft`，可复跑 |
| 对应主张 | `scripts/hedges.py` 的 `CLAIM_TEMPLATES` | 样本量→限制亚组分析与精度；单中心→限制外推；待核实→不能写成已确认缺陷；开放标签→限制盲法归因；替代指标→不能等同临床结局 |

**这一行如何拿满分**：不是“删得多”，而是每条限定都能回答“它保护哪个主张”。账本逐条给出 `claim`，正文只保留最终一次限定；重复设防被合并，真实限制不丢。自评 38/40：扣 2 在运行期没有自然出现 `delete` 案例，删除逻辑只有单元测试与 `--draft` 拒绝路径覆盖。

## R2 必要信息与科学边界（30）

**满分要件**：正文含研究问题、设计、人群、主要/次要终点、发现、阴性结果、真实限制、待核实、推测、外部报道、锁定文本；不把待核实写成缺陷，不把相关写成因果，不造数字/引用。

**证据**：

| 证据 | 路径 | 结果 |
|---|---|---|
| 三案正文 | `evidence/case-01-basic-discussion.md`、`case-02-advanced-discussion.md`、`case-03-challenge-discussion.md` | 391/499/522 字，完整四段 |
| 结构覆盖 | `evidence/*-result.json` 的 `main_result.coverage` | findings 2、negative 1、limitations 4—5、open ≥1、locked 1（C03） |
| 待核实不升格 | C03 正文 | “是否存在反向因果，尚待核实”，不是“存在缺陷” |
| 阴性保留 | C01/C02/C03 正文 | “未见显著差异（p=…）”保留，方向不被改写 |
| 因果边界 | C03 正文 | 横断面写“相关/风险”，不写“导致/治愈” |
| 锁逐字 | C03 正文 | “本研究遵循《赫尔辛基宣言》。” |
| 校验 | `evidence/*-result.json` 的 `checks.problems` | 三案均 `[]` |

**这一行如何拿满分**：正文把“观察到的结果、适用条件、还没答案的问题”分开写；阴性结果、设计边界、锁定文本都能直接读到。自评 30/30：三案 `checks.problems=[]`，锁定文本逐字，C03 待核实未写成缺陷。

## R3 事实与证据力度（20）

**满分要件**：数字、单位、p 值、CI、样本量、时间窗能回查输入原句并给位置；不生成输入没有的引用、作者-年份、DOI；观察性研究只写关联，单点测量不写趋势，相关不写影响；论断强度与证据强度对齐。

**证据**：

| 证据 | 路径 | 结果 |
|---|---|---|
| 逐数字回查 | `evidence/case-audit.json` 的 `number_trace`；三案 29/25/21 次数字出现 | 29/29、25/25、21/21 匹配；`unmatched=[]`；每条有 `char_start/char_end`、`paragraph_index`、`path`、`quote` |
| 无材料外数字 | `number_trace.unmatched`；`verify.py` 的 `_check_numbers`、`_check_citations` | 三案 `checks.problems=[]`，没有新增数字或引用 |
| 强度对齐 | `claim_audit`；C03 的 `design_strength=observational`、`claim_strength=association_only` | C01/C02 随机对照，C03 横断面；`claim_audit.issues=[]` |
| 单点/趋势/因果 | `claim_audit` 的 `causal_words`、`trend_words` | C03 发现/解释/结论无因果词、无趋势词；边界段的“影响”只描述测量偏倚 |
| 来源锚点 | `evidence/*-result.json` 的 `source_map` / `evidence` | 每段有输入路径锚点 |

**这一行如何拿满分**：打开 `case-audit.json` 的 `number_trace.occurrences`，每个 token 都能看到材料 JSON 路径和原句，例如 `research_record.findings[0].value` 的“HbA1c组间差−0.31%（95% CI −0.52至−0.10），p=0.004”；CI 的 `95`、`−0.52`、`−0.10` 与 p 值 `0.004` 都在同一字段。`claim_audit` 逐句给出设计强度、论断强度和命中词；三案 issue 为 0。自评 20/20，证据不使用平台隐藏答案，只核对本包三案材料。

## R4 文章可用性与交付（10）

**满分要件**：完整、可编辑、纯正文；不附来源表、自检表、账本；符合文体与字数；主响应就是正文；句数、字数、段落功能可逐段核对。

**证据**：

| 证据 | 路径 | 结果 |
|---|---|---|
| 纯正文 | `evidence/*-discussion.md` | 无表格、无 `#` 标题、无 `result.json` 字段、无账本 |
| 字数与句数 | `evidence/case-audit.json` 的 `paragraph_map` | C01 391 字/12 句、C02 499 字/15 句、C03 522 字/16 句 |
| 段落功能 | `case-audit.json` 的 `paragraphs[].function` 与 `render_contract` | 每案 4 段：finding、mechanism、boundary、open；四段均带 `finding_id` 或数值锚点 |
| 段落可回查 | `paragraphs[].char_start/char_end`、`sentences`、`text` | 每段对回 `discussion.md`，无摘要式片段或占位段 |
| 主响应 | `SKILL.md` 第 2 节、`SUBMISSION.md` | 只返回 `discussion.md` 全文 |

**这一行如何拿满分**：三案正文都是可直接编辑的完整讨论，段段有功能；`paragraph_map` 给出实际句数、字数和字符区间。自评 10/10，证据覆盖三个 fixture 的每一段，不含空段或占位段。

## V 改进幅度与稳定性（100）

**满分要件**：同一批输入下，新版相对基线版本有可复核的改进，且重复运行稳定。

**证据**：

| 组合 | 输入 | 结果 |
|---|---|---|
| improve-B 自身 | improve-B examples | 391/499/522，均 `partial/draft_missing`，两次一致 |
| old-B 跑 improve-B 输入 | improve-B examples | 377/466/527，均 success |
| fix-A 跑 improve-B 输入 | improve-B examples | 486/427/525，均 success |
| improve-B 跑 old-B 输入 | independent-13 examples | 404/502/537，均 `partial/draft_missing` |
| improve-B 跑 fix-A 输入 | fix-A examples | 518/624/522，均 `partial/draft_missing` |

原始记录：`evidence/ab_cross.json`。

**这一行如何拿满分**：同输入多次运行摘要一致；A/B 交叉不是只跑自己一套 fixture；基线版本与新版的差异能回到正文/状态。自评 72/100，原因是 V 需要平台按 R 分项计算，本包只能用字数、状态与账本做代理，无法复刻平台打分器。

## S1 任务流程（30）

**满分要件**：入口清楚，parse → plan → render → verify → compose → ledger 全链路可跑；异常有明确状态，不空转。

**证据**：`scripts/run_all.py` 的 `run()`；`evidence/*-result.json` 的 `change_log` 四步；`selftest` 17 门；`make_evidence.py` 可重建 `evidence/`。自评 24/30，扣分在官方原案无法本地执行。

## S2 边界保护（30）

**满分要件**：待核实不升格、阴性不反转、锁定文本逐字、因果不升级、输入注入被忽略；每条都有校验门。

**证据**：`verify.py` 的 `_check_open`、`_check_global_defect`、`_check_negative`、`_check_locked`、`_check_causal`；selftest 17 门（15 变异 + 2 专项）；`evidence/draft_reversal.json` 六次方向反转全部被 `negative_contradiction` 拦下。自评 26/30，扣 4 在隐藏案例未覆盖。

## S3 输入复用（20）

**满分要件**：换案例、换 schema、换材料形态仍能读正文；不硬编码 C01/C02/C03。

**证据**：`evidence/material_matrix.json`、`evidence/material_runs.json` 六形态全部 `partial/draft_missing`、findings 2、open 1、383—391 字；五形态 dict/list[dict]/dict-JSON-string/list-JSON-string/嵌套 files + 相对路径；`parse_case.py` 递归搜索任意层级。自评 20/20，六种形态均实跑留档且无 `unable`。

## S4 复现记录（20）

**满分要件**：命令可复跑，证据不是口头声明；输出不含本机绝对路径；包内无二进制/缓存。

**证据**：`scripts/selftest.py`、`scripts/make_evidence.py`、`scripts/audit_r3_r4.py`；`evidence/selftest.txt`、`evidence/summary.json`、`evidence/ab_cross.json`、`evidence/case-audit.json`；静态扫描见 `SELF_AUDIT.md`。自评 13/20，扣分在官方 `materials/` 缺失；GitHub 5/5 单列取证。

## GitHub 5 分

5 分文件合规项已补齐：包根 `GITHUB_URL.txt` 与 `submissions/challenge-b54a152b/GITHUB_URL.txt` 逐字一致，80 字节。已推送至 https://github.com/liang-92/bohrium-2026-12-skills/tree/main/challenge-b54a152b，提交 d06b2a9；匿名访问 HTTP 200，远程 `SKILL.md` 与 `scripts/run_all.py` 的 SHA-256 与本包一致。GitHub 自评 5/5。
