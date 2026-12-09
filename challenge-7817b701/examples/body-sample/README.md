# C02-T2 正文层样例

- 请求：见 `C02-T2.request.txt`。
- 来源：`examples/C02/materials/source-en.txt`（422 bytes，SHA-256 `873d19d206cdfd06e454c7f7d28efd22123ca383771979d78ba43638cf1f9f62`）。
- 输出：`C02-T2.body.md`，保留原文全部限定：not uniformly / limits / did not observe / cannot exclude / should not be read / only means。
- 运行：Doubao Work，温度 `null`（未暴露），种子 `null`（未暴露），权限 full-access；命令与 117.6 ms 时延见 `logs/2026-12-09-local.md:7`。
- 检查：`python3 scripts/guard.py check --text examples/body-sample/C02-T2.body.md --source examples/C02/materials/source-en.txt --mode faithful_translation --scope one_paragraph --target zh` 输出 `findings: 0 | errors: 0`（日志行 8）。
- 说明：这是正文层输出样例，材料为自编合成，不是官方测试答案。
