# 合成夹具说明

`C01/`、`C02/`、`C03/` 是三套离线夹具，按固定案例的主题各写 8 个编号目标；它们不是真实案例结果，也不是公开 P01 的替代品。这些 JSON 只是原文与案例元信息，不是固定案例的预制答案，也不进入正式评测输入；评审不需要运行它们即可加载 Skill。

C01 目录另有 `rewrites.json`，标注 `EXAMPLE`，只用于包内自检与入口演示；C02/C03 仍只有两个 JSON。

- `case.json`：案例元信息与输出契约；
- `manuscript.json`：11 个合成正文段落，其中 E01—E08 为目标、其余 3 段锁定。

提交包不含任何 `targets.json`；C01 的 `rewrites.json` 是标注 `EXAMPLE` 的最小自检样例，不是官方答案；C02/C03 没有 `rewrites.json`。`targets.json` 由 `extract_docx.py` 在运行时生成；缺少 `rewrites.json` 时入口写 `status=partial` 和 `rewrites_missing`，不会生成近似复制稿。包外三案夹具只用 `--rewrites <dir>` 做对照回归。

三案刻意覆盖不同风险：

- C01 风电方案：计划/未验证状态、8 m/s 单位、[1] 引文、单中心非随机、r/p 数值；E01 做等义轻改，保留三个风场、12 个月、计划态和未验证状态。
- C02 生态论文：4/30/12/6 设计参数、r=0.31/p=0.04、[2] 引文、零模型阴性结果、机制解释力度。
- C03 英文语码转换：直接引语、24/96/3/0.81 设计参数、[3] 引文、plan/pending 状态、may/do not establish 的因果边界。

运行：

```bash
python3 scripts/run.py --all-examples --work "$WORK_DIR" --out "$OUT_DIR"
python3 scripts/run.py --all-examples --rewrites <包外真实改写目录> --work "$WORK_DIR" --out "$OUT_DIR"
python3 scripts/run.py --example C01 --work "$WORK_DIR" --out "$OUT_DIR"
python3 scripts/selfcheck.py --selftest --fixtures <包外真实改写目录>
```

默认三案未显式注入 `rewrites.json` 时写 `partial` 和 `rewrites_missing`、退出 0；C01 用内置 `EXAMPLE` 或包外三案夹具显式注入后写 `success`。不要把夹具里的“三个风场”“某研究”当成真实案例事实；真实提交必须用平台提供的 Word 重新提取、重新写。夹具内不含 `.docx`；需要测试提取链路时用 `scripts/make_fixture_docx.py` 在临时目录生成。
