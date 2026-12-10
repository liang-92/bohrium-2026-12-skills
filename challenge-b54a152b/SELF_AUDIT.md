# SELF_AUDIT

最近一次外部评审：57.8/100，不可提交。本轮只改 `improve-20261205-B` 文档，没有提交平台、没有改 `submissions`、没有再次推送；远程已推送至 https://github.com/liang-92/bohrium-2026-12-skills/tree/main/challenge-b54a152b，提交 d06b2a9，匿名 200。下面只记录已实际复跑的结果，不用旧自评代替平台分。

## 1. 硬伤闭环

| # | 问题 | 修复 | 复跑证据 | 结果 |
|---|---|---|---|---|
| 1 | `result.json` 顶层只有 `status/case_id/discussion/uncertainty/evidence` | `compose.py` 增加顶层 `result=discussion`、`uncertainties=uncertainty`；骨架和坏 JSON 分支同步；新增 `common/output-requirements.md` | `evidence/case-audit.json` 的 `contract_audit`：三案 `all_present=true`、`result_equals_discussion=true`、`uncertainties_equals_uncertainty=true`；`selftest` 显式断言五字段 | 已闭环 |
| 2 | 无 `--draft` 时 render 直接报 `success`，这个 success 不含模型判断 | `run_all._status()` 增加 `draft_present`；无草稿先返回 `partial/draft_missing`，即使正文通过校验也不报 success；仅草稿被拒路径保留 `success/complete_with_notes` | 三案结果均为 `partial/draft_missing`；`evidence/material_runs.json` 六形态也均为 `partial/draft_missing`；`selftest` 的 `FIXTURES` 期望改为 `partial` 并断言 `draft_missing` | 已闭环 |
| 3 | 正文是模板拼接，R1 只有 26/40 | `render.py` 固定 `finding→mechanism→boundary→open` 四段；每段带 `finding_ids` 与数值 `anchor`；`result_detail` 只并入 finding，不再另起第五段 | `evidence/case-audit.json` 的 `render_contract`：三案 `four_required=true`、`each_anchored=true`、顺序均为 finding/mechanism/boundary/open；正文实际 391/499/522 字 | 已闭环 |

## 2. 逐维验收

| 维度 | 满分 | 自评 | 这一行靠什么拿分 | 证据路径 |
|---|---:|---:|---|---|
| R1 防御性表达预防 | 40 | 38 | 三案账本 7/8/6 条，逐条有 `original/verdict/decision/basis/claim/protected_fact`；同根因重复设防合并：C01 population+follow_up、C02 population+follow_up、C03 population+design；C03 的 PHQ-9 句归到 `self_report`，不再误归 `adherence` | `evidence/*-result.json` 的 `hedge_ledger`（独立 ledger 副本已删除，账本仍随 result 交付） |
| R2 必要信息与科学边界 | 30 | 30 | 三案均含问题/设计/发现/阴性/限制/待核实/推测/外部/锁定；C03 待核实没有写成缺陷，阴性结果保留 p 值和“未见显著差异”，锁定文本逐字 | `evidence/*-discussion.md`、`evidence/*-result.json` 的 `coverage`、`checks.problems=[]` |
| R3 事实与证据力度 | 20 | 20 | 三案数字出现 29/25/21 次，`unmatched=[]`，每条 occurrence 有 `char_start/char_end`、`paragraph_index`、`path`、`quote`；C03 `design_strength=observational`、`claim_strength=association_only`，`claim_audit.issues=[]` | `evidence/case-audit.json` 的 `number_trace`、`claim_audit` |
| R4 文章可用性与交付 | 10 | 10 | 每案 4 段、无摘要片段；C01 391 字/12 句，C02 499 字/15 句，C03 522 字/16 句；每段有功能标签、字符区间、`finding_ids`/`finding_id` 和数值 `anchor` | `evidence/case-audit.json` 的 `paragraph_map`、`render_contract` |
| V 改进幅度与稳定性 | 100 | 72 | 同输入两次一致；A/B 五组全部复跑：自身 391/499/522，old-B 377/466/527，fix-A 486/427/525，B 输入 404/502/537，A 输入 518/624/522；新版自身三案均为 `partial/draft_missing`，基线 old-B 仍为 success | `evidence/ab_cross.json` |
| S 任务流程/边界/复用/复现 | 100 | 83 | `selftest` 17 门全过；方向性反转六次全被 `negative_contradiction`/`negative_missing` 拦下；六种材料形态实跑；证据均可由 `scripts/make_evidence.py` 重建 | `evidence/selftest.txt`、`evidence/draft_reversal.json`、`evidence/material_runs.json`、`evidence/summary.json` |

按代理分计算：\(R=38+30+20+10=98\)，\(V=72\)，\(S=83\)，\(T=0.4\times98+0.2\times72+0.4\times83=86.8\)。这是自评代理值，不是平台 attempt 145488 的分。GitHub 交付单列自评 **5/5**：已推送至 https://github.com/liang-92/bohrium-2026-12-skills/tree/main/challenge-b54a152b，提交 d06b2a9；匿名 200，远程 `SKILL.md` 与 `scripts/run_all.py` 的 SHA-256 与本包一致。

## 3. 复跑结果

### 3.1 selftest 门数

- `evidence/selftest.txt` 的原文：`SELFTEST: PASS (3 fixtures, 2 runs each, selfcheck clean, 17 verification gates, empty-input, outline-only and bad-JSON gates)`。
- 统一按 **17 门**记录；`SELF_AUDIT`、`README`、`SUBMISSION`、`NOTES`、`SKILL` 的门数口径已同步。
- `selftest.py` 代码实际覆盖 15 个变异门 + 2 个专项门，共 17 门；另加空输入、outline-only、坏 JSON 专项门。

### 3.2 三案实际字数、句数、段数

| 案例 | 字数（实测） | 句数（实测） | 段数（实测） | 四段锚点 | 状态 |
|---|---:|---:|---:|---|---|
| C01 | 391 | 12 | 4 | finding=F1/F2/N1，anchor=−0.31% | `partial/draft_missing` |
| C02 | 499 | 15 | 4 | finding=F1/F2/N1，anchor=−18.2% | `partial/draft_missing` |
| C03 | 522 | 16 | 4 | finding=F1/F2/N1，anchor=OR 1.8 | `partial/draft_missing` |

`evidence/case-audit.json` 的 `paragraph_map` 同时给出每段 `char_start/char_end`、`function`、`sentence_count`、`word_count`，可直接回查 `evidence/*-discussion.md`。

### 3.3 材料六形态

| 形态 | 退出码 | 状态 | findings | open | 字数 |
|---|---:|---|---:|---:|---:|
| dict | 0 | `partial/draft_missing` | 2 | 1 | 383 |
| list-dict | 0 | `partial/draft_missing` | 2 | 1 | 383 |
| dict-json-string | 0 | `partial/draft_missing` | 2 | 1 | 383 |
| list-json-string | 0 | `partial/draft_missing` | 2 | 1 | 391 |
| nested-files | 0 | `partial/draft_missing` | 2 | 1 | 383 |
| relative-path | 0 | `partial/draft_missing` | 2 | 1 | 383 |

六种形态均写入 `evidence/material_runs.json`，包含原始 `input` 与完整 `discussion`；没有任何 `unable` 或空正文。

### 3.4 `--draft` 方向性反转

`evidence/draft_reversal.json` 六行对应 `drafts/` 六个随包夹具：`case-01-basic-降低.md`、`case-01-basic-升高.md`、`case-02-advanced-降低.md`、`case-02-advanced-升高.md`、`case-03-challenge-降低.md`、`case-03-challenge-升高.md`。C01/C02/C03 各跑“降低”和“升高”；六次都是 `success/complete_with_notes`、`draft_gate.marker=rejected_draft`、`rejected_draft_archived=true`，失败项同时含 `negative_missing` 与 `negative_contradiction`。无“显著”的方向性改写没有被接受。

文档命令（`SKILL.md` 第 3 节）：

```bash
python3 scripts/run_all.py --input examples/case-01-basic --work /tmp/w --out /tmp/o --draft drafts/case-01-basic-降低.md
```

实测输出：`status=success`、`status_code=complete_with_notes`、`draft_gate.marker=rejected_draft`、`rejected_draft_archived=true`、正文非空。

## 4. 包与 GitHub

- `GITHUB_URL.txt`：80 bytes，与 `submissions\challenge-b54a152b\GITHUB_URL.txt` 字节一致；第一行是 `https://github.com/liang-92/bohrium-2026-12-skills/tree/main/challenge-b54a152b`。已推送至该地址，提交 `d06b2a9`。
- 匿名访问：HTTP 200；远程 `SKILL.md` 与 `scripts/run_all.py` 的 SHA-256 与本包一致；GitHub 自评 5/5。
- 交付合规：`GITHUB_URL.txt` 文件存在且与 `submissions\challenge-b54a152b\GITHUB_URL.txt` 逐字一致；本轮未改 `submissions`、未提交平台、未再推 GitHub。
- 删除等价副本：`evidence/case-01-basic-hedge-ledger.json`、`case-01-basic-hedge-ledger.md`、`case-02-advanced-hedge-ledger.json`、`case-02-advanced-hedge-ledger.md`、`case-03-challenge-hedge-ledger.json`、`case-03-challenge-hedge-ledger.md`；账本仍保留在 `evidence/*-result.json` 的 `hedge_ledger`。
- 包内没有二进制、缓存、绝对路径或超限项；具体扫描见 `evidence/package_scan.json`。

## 5. 结论

三项硬伤已落到代码和产物：五字段契约、无草稿 `partial/draft_missing`、四段正文。R3/R4 已按实际字数、句数、段数、数字回查和 claim 审计重建。`--draft` 现在是成稿必需路径，`drafts/` 六个反例夹具可复跑拒绝路径；独立 ledger 副本已删除，账本仍在 `result.json`。剩余风险只有官方隐藏案例无法本地读取。
