# 15 条应改样本复跑

样本：C01-2、C02-1、C02-3、C02-6、C02-8、C03-9、C03-10、C03-12、E01-1、E01-3、ADV-5、ADV-6、ADV-8、ADV-10、ADV-12。
口径：C01/C02/C03/CLEAN/E01/ADV01 六案中全部 expected=revise 的候选，共 15 条；误删分母是六案全部 expected=keep 候选，共 33 条。
填充：agent-fill 本地夹具（model_version=agent-fill-local，temperature=0，seed=20261209）；不是平台真模型配对。

| 编号 | 应判 | 实判 | 漏改 | run-log 行号 |
|---|---|---|---|---:|
| C01-2 | revise | revise | 否 | 34 |
| C02-1 | revise | revise | 否 | 33 |
| C02-3 | revise | revise | 否 | 35 |
| C02-6 | revise | revise | 否 | 38 |
| C02-8 | revise | revise | 否 | 40 |
| C03-9 | revise | revise | 否 | 41 |
| C03-10 | revise | revise | 否 | 42 |
| C03-12 | revise | revise | 否 | 44 |
| E01-1 | revise | revise | 否 | 33 |
| E01-3 | revise | revise | 否 | 35 |
| ADV-5 | revise | revise | 否 | 37 |
| ADV-6 | revise | revise | 否 | 38 |
| ADV-8 | revise | revise | 否 | 40 |
| ADV-10 | revise | revise | 否 | 42 |
| ADV-12 | revise | revise | 否 | 44 |

漏改：0 / 15 = 0.00%
误删：0 / 33 = 0.00%（误删分母是六案全部应保留候选）

复算：`python self-audit-20261205/must_revise15.py`，逐案 run log 在 `%TEMP%\ai53_15_<case>\work\run-log.json`，汇总在 `self-audit-20261205/run-15.json`。
