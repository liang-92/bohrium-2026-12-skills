# A/B 交叉核验（ai-53）

日期：2026-12-05

## 0. 先消歧：A0、A1、B 不是同一个东西

| 名称 | 路径 | SKILL.md SHA-256 | 5 案二元 | ADV01 | 平台状态 |
|---|---|---|---:|---:|---|
| A0 已提交版 | `work/submit-round-20261205/ai-53cb5f80` | `2e322f56e0dd223a8770d04de1afc3ceb7e06c41cc77f21b9cbb2e8b6a18e4fb` | 29/36 | 9/12 | attempt 145485，59/100 |
| A1 改进版 | `work/ai-53cb5f80/improve-20261205` | `1B3ED17FA324D73568DD1AE1925C9A2322FE8671E6EF381006CBFEA940A9C287` | 36/36 | 12/12 | 未提交 |
| B 独立版 | `work/ai-53cb5f80/independent-0709/candidate` | `bfc351488081b4ed33697cfb4e64ac5f3b9bebd7321580141d687909cb1a15cc` | 36/36 | 12/12 | 未提交 |

本文件原先的“A”实际指 A1，不是平台 attempt 145485 的 A0。A0 的 `SKILL.md` 是 15,995 B，A1 是 17,391 B，两者哈希不同；平台 manifest 的 21 个路径与 A0 快照逐一对齐，不对齐 A1。B 的 36/36 是 B 在当前自建夹具上的结果，不能写成 A0 的成绩，也不能用于解释 59。

## 1. 共享 ai-53 夹具

| 夹具 | 候选数 | A0 二元 | A1 二元 | B 二元 | B status |
|---|---:|---:|---:|---:|---|
| C01 | 8 | 7/8 | 8/8 | 8/8 | success |
| C02 | 8 | 5/8 | 8/8 | 8/8 | success |
| C03 | 12 | 11/12 | 12/12 | 12/12 | success |
| CLEAN | 5 | 5/5 | 5/5 | 5/5 | success |
| E01 | 3 | 1/3 | 3/3 | 3/3 | success |
| ADV01 | 12 | 9/12 | 12/12 | 12/12 | partial |

合计：A0 29/36，A1 36/36，B 36/36。A1 和 B 在这组合成夹具上没有二元差异；A0 有 7 个错误，因此不能用 A1 或 B 的 36/36 代表平台提交的 A0。

A0 的 7 个错误：C01-2、C02-3、C03-12、E01-1、E01-3 期望 revise 但 A0 keep；C02-4、C02-5 期望 keep 但 A0 revise。A0 的 ADV01 另错 ADV-5、ADV-10、ADV-12，得 9/12。

`.tmp/score_new/ai-53cb5f80/REPORT.md` 的旧 B 13/19 是同一 19 条 ADV 集的早期值；当前 B 在 19 条集上是 15/19，仍低于 A1 的 19/19。B 的 `cases/ADV01` 只有 12 条，12/12 不等于 19 条集的成绩。

## 2. 锚点差异

A0 的 ADV01：

```text
ADV-2  P002  char 8-21   无 occurrence
ADV-3  P002  char 8-21   无 occurrence
ADV-4  P002  char 14-20  无 occurrence
```

A1 的 ADV01：

```text
ADV-2  P002  char 8-21   occurrence=1/2
ADV-3  P002  char 35-48  occurrence=2/2
ADV-4  P002  char 41-47  occurrence=2/2
```

B 的 ADV01：

```text
ADV-2  P002  occurrence=1  locator="P002 / occurrence 1 / chars 8-21"
ADV-3  P002  occurrence=2  locator="P002 / occurrence 2 / chars 35-48"
ADV-4  P002  occurrence=2  locator="P002 / occurrence 2 / chars 41-47"
```

B 有 `occurrence`，字符区间写在 `locator` 字符串里；B 没有独立的 `char_start`/`char_end` 字段。B 不是“只给段落号”。

B 的 ADV01 顶层 `status=partial`，12 条判断本身是 12/12。partial 的原因是 `uncertainties` 明确写了“未找到可读取的 .docx 输入”“输入没有 Word，使用 JSON paragraphs；不能验证 Word 锚点”“common_task/common_output 未读取”，不是二元标签错误，也不是锚点失败。A1 的 ADV01 是 `success`。A0 的 ADV01 是 `partial`，且 9/12。

## 3. A1 的 EX01/EX02 与 B 的交叉（旧轮次记录）

这组是早前 A1 快照的交叉记录；当前 A1 的 `SKILL.md` 已在 2026-12-05 22:45 更新为 `1B3ED...`，本轮只重跑了共享 5 案和 ADV01，没有重跑 EX01/EX02。下面的 17/17 与 16/17 不作为本次平台结论，只保留为历史边界记录。

| 夹具 | A1 二元 | B 二元 | 差异 |
|---|---:|---:|---|
| EX01（8 条） | 8/8 | 7/8 | EX01-4：A1=revise，B=keep |
| EX02（9 条） | 9/9 | 9/9 | 无 |

A1 在 EX01/EX02 合计 17/17，B 16/17。B 的 EX01-4 漏报是一条评价性包装类候选，说明 B 的规则在该边界上比 A1 松。该结果与 0709 的 TEST_REPORT 的 36/36 不冲突：后者是 B 自己的 C01/C02/C03/CLEAN/E01 夹具，不包含 A1 的 EX01。

## 4. 独立 19 条 ADV01（旧轮次记录）

这组同样是早前 A1 快照的记录；本轮 A1 只重跑了 12 条 `ADV01`，没有重跑 19 条集。下表用于说明历史差异，不作为当前 A1 的平台结论。

同一份 `cases_adv/ADV01`，19 候选，含重复引文、方法组、英文评价、管理处方、相关到因果：

| 版本 | 二元 | status | 错误 |
|---|---:|---|---|
| A1 | 19/19 | success | 无 |
| B 当前 | 15/19 | partial | ADV-3、ADV-13、ADV-15、ADV-19 判 keep，预期 revise |

A1 的方法组保留和相关到因果规则补齐后，从旧 A 版本的 14/19 提到 19/19；B 仍受评价性包装、方法组、因果越界边界影响。B 本轮未写，只读复跑。

## 5. 01/06 公开用例

B 对 01/06 的 5 个公开用例仍是 0/5：

| 题 | 用例 | B 结果 |
|---|---|---|
| 01 | example-case | case_id=CASE，cannot_determine，0 条，exit 2 |
| 01 | formula-fixture | case_id=CASE，cannot_determine，0 条，exit 2 |
| 01 | pdf-case | case_id=CASE，cannot_determine，0 条，exit 2 |
| 06 | example-case | case_id=CASE，cannot_determine，0 条，exit 2 |
| 06 | pdf-case | case_id=CASE，cannot_determine，0 条，exit 2 |

覆盖通过 0/5。当前 B 是 15 文件、119,154 B，复跑同样 5 个用例仍是 5/5 `case_id=CASE`、`cannot_determine`、0 条、exit 2；B 的外部更新没有改变 01/06 入口与输出契约的缺口。

`crosscheck-0106.md` 记录的旧 A 轮次能读到真实 `case_id`，但仍是 `cannot_determine`、0 条、exit 2。原因不是入口，而是 ai-53 包没有 01 的翻译/术语/五桶覆盖/守恒，也没有 06 的章节笔记/证据/变更日志 schema。A0 是平台已提交的 ai-53 包，不应拿来证明 01/06 覆盖；A1 本轮没有对 01/06 做完整包级复跑，这一条只作入口记录，不作覆盖结论。

当前 01/06 自身的包不是空壳：01 当前包已跑通 Markdown/PDF/公式夹具，06 当前包已跑通 Markdown/PDF。这与 ai-53 包的 0/5 是两件事：01/06 包自己能执行，不等于 A0/A1/B 覆盖了 01/06。详见 `audit-score-20261205.md` 的复现第 6 节。

## 6. 结论

1. 平台 attempt 145485 的 manifest 是 A0，不是 A1，也不是 B。A0 的 5 案是 29/36，ADV01 是 9/12；A1 和 B 的 36/36 不能写成 A0 的成绩。
2. B 的 36/36 是 B 在自建夹具上的二元结果，不反映平台 59；B 的 ADV01 是 12/12 但顶层 partial，partial 来自缺少 Word/common_task 的 `uncertainties`，不是标签错误。
3. 01/06 是另外两道题，不是 ai-53 的固定案例。B 的 0/5 是入口、材料类型、输出契约、任务能力四层不匹配；旧 A 轮次的 0/5 是任务能力不匹配。两者都不能靠改 ai-53 的二元判断规则覆盖 01/06。
4. 本轮不改 B、不改 A0/A1、不提交平台。01/06 的 0/5 作为已知边界记录，不再作为 ai-53 的候选；若要让任何包覆盖 01/06，需要另做 01/06 的入口和输出契约，不属于本轮 ai-53 修复范围。
