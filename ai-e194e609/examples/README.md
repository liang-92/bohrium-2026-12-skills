# 合成夹具说明

`C01/`、`C02/`、`C03/` 是三套离线夹具，按固定案例的主题各写 8 个编号目标；它们不是真实案例结果，也不是公开 P01 的替代品。这些 JSON 只是自测夹具，不是固定案例的预制答案，也不进入正式评测输入；评审不需要运行它们即可加载 Skill。

每个目录四个 JSON：

- `case.json`：案例元信息与输出契约；
- `manuscript.json`：11 个合成正文段落，其中 E01—E08 为目标、其余 3 段锁定；
- `targets.json`：提取后的目标/锁定段视图；
- `rewrites.json`：8 条逐段替换稿与五项保真核对。

三案刻意覆盖不同风险：

- C01 风电方案：计划/未验证状态、8 m/s 单位、[1] 引文、单中心非随机、r/p 数值；E01 原样保留，示范“不该改就不改”。
- C02 生态论文：4/30/12/6 设计参数、r=0.31/p=0.04、[2] 引文、零模型阴性结果、机制解释力度。
- C03 英文语码转换：直接引语、24/96/3/0.81 设计参数、[3] 引文、plan/pending 状态、may/do not establish 的因果边界。

运行：

```bash
python scripts/run.py --all-examples --work "$WORK_DIR" --out "$OUT_DIR"
python scripts/run.py --example C01 --work "$WORK_DIR" --out "$OUT_DIR"
python scripts/selfcheck.py --selftest
```

不要把夹具里的“三个风场”“某研究”当成真实案例事实；真实提交必须用平台提供的 Word 重新提取、重新写。夹具内不含 `.docx`；需要测试提取链路时用 `scripts/make_fixture_docx.py` 在临时目录生成。
