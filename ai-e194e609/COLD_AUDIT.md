# COLD_AUDIT — ai-e194e609 保真改写

这题不是“润色全文”，而是在 Word 里按编号做固定案例八处、P01 九处可替换改写。最容易做错的五个点：

1. 改了未编号段落。Word 里带编号的正文段属于编辑范围；黄色高亮用于定位，缺失时按编号处理并记 `highlight_missing`；未编号段落是只读上下文。常见错误是把相邻的解释段一起顺句、改标题、改图注或把编号标签删掉。
2. 事实、数字、条件、否定被改漂移。样本量、剂量、时间窗、比较基准、分组方向、显著性、概率值、温度、比例和“未开展/待验证/仅在……条件下”都是保真对象；不能为了通顺把“可能”改成“表明”，把“未发现”改成“没有差异”，把计划写成已完成。
3. 引文归属或证据力度变了。`[n]`、作者年份、引文所在句、引文支持的是哪一个命题，都不能换位；不能把相关写成因果，不能把单中心/非随机/构造示例升级成普遍结论。
4. 只做同义词替换，没有重组信息。把“值得注意的是”换成“需要指出的是”、把“此外”换成“同时”，没有拆句、重排因果链、压缩重复或把抽象表态落到具体命题，R3 不会因为“换了词”给高分。
5. 交付不是逐段可直接替换稿，或核对表缺项。必须按 E01—E08（P01 到 E09）原文顺序给出完整替换文本，并逐项写事实、条件、引文落点、证据关系、论断力度；只写“已核对/已保留”空话、漏段、把改写稿写成分析说明，都会丢 R4/S 分。

额外的三案陷阱：

- C01 风电检测：区分概念方案、拟验证事项、待冻结验收值；E01 已清楚时可以原样保留，但必须说明理由，不能为了“有改动”虚构已验证数据。
- C02 生态论文：保留各性状方向、种子质量例外、零模型比较和机制解释力度；不能把“趋势/可能”写成“证明”。
- C03 语码转换：区分参与者自述与互动序列、研究方案与构造示例，核对英文引文归属和外推边界；不能把示例当发现。

本包的应对：只提取编号/高亮目标，锁定段逐字保留；改写计划、保真核对表、自动校验和 `verify.py`/`selfcheck.py` 都以“目标覆盖 + 编号标签/正文完整 + 锁定段零改动 + 事实/数字/单位/引文/否定/计划态/方向/因果/普遍化/设计限定/阶段序列/证据身份/术语基准/非近似复制 + `STATUS_DRIFT`/`STRENGTH_DRIFT`”为硬门槛；同段多编号整段转人工；术语既按 `references/terminology.md` 人工核对，也被内置高风险词表自动拦截。

## 输出契约（按题面）

外层至少：

```json
{
  "case_id": "C01",
  "result": {"paragraphs": [], "replacements": [], "checklist": []},
  "evidence": [],
  "status": "success",
  "uncertainties": []
}
```

- `status` 取 `success` / `partial` / `cannot_determine` / `refused` / `failed`；只有全部目标覆盖、reason 具体、五项保真通过、无 issues、无 blocking 不确定性、锁定段未改、契约字段齐全时才写 `success`。
- `result` 放逐段完整替换稿和保真核对表；`evidence` 放每条改写的原文锚点、替换稿和检查结果；`uncertainties` 写无法判断的地方，blocking 项必须让整体降为 `partial`。
- 另交 `rewritten.md`（整篇完整替换稿，锁定段原样）、`replacements.md`（逐段可直接替换）和 `fidelity-checklist.md`（逐段五项核对），方便人工复核；`rewritten.md` 不能只拼目标段 diff。

## 平台入口与运行时故障（2026-12-05 补齐）

之前的 COLD_AUDIT 只审内容和质量，没有覆盖平台入口；本节补上 `/app/submission` → `/skills/weekly-skill` 的运行时约束。

- 入口：`SKILL.md` 是 `/app/submission` 下的平台入口，安装到 `/skills/weekly-skill`；默认输入 `/input`、工作目录 `/app/work`、输出目录 `/app/output`。平台读取的第一交付物是 `$OUT_DIR/result.json`，同时生成 `rewritten.md`、`replacements.md`、`fidelity-checklist.md`、`verification.json` 和 `run.log`。
- 输出目录：`$OUT_DIR`（默认 `/app/output`）是权威路径，不再把平台结果静默写到 `work/output`。`common.ensure_output_dir()` 在入口一开始就写五字段占位 `result.json`；如果 `$OUT_DIR` 是普通文件、`result.json` 是目录或只读文件、目录是 0555，先修 mode/重命名 `.invalid-<pid>`/在原路径重建，平台仍读 `$OUT_DIR/result.json`。不切到系统临时目录；如果连占位都写不出，保留原路径状态并返回 1，由平台记录不可写边界。
- 子进程：`run.py` 只把真实存在的解释器传给子进程，顺序为 `sys.executable` → `python3` → `python`，统一加 `-B` 和 UTF-8 环境；`subprocess.run` 的 `OSError`、缺失脚本和日志打开失败都返回 127，由入口写结构化 `cannot_determine`，不向平台抛 traceback。
- 异常处理：`main()` 把 work/out 目录创建、脚本完整性检查和主流程都放在同一个 `try` 内；`common.py` 导入失败、缺脚本、坏/无 `.docx`、无目标、同一次运行内无 `rewrites.json`、写文件失败和示例缺失都有结构化结果。入口是单遍运行，没有 `NEED_REWRITES` 等待门，也没有 exit 2；缺 `rewrites.json` 时写 `status=partial` 与 `rewrites_missing`，不生成近似复制稿。默认只要有效 `result.json` 已写出就退出 0；可选 `--strict` 仅用于测试，`partial`/`cannot_determine` 时返回 1，不改变写法。
- 复跑：`python3 scripts/platform_check.py --out ... --rewrites <包外真实改写目录>` 为 15/15；C01/C02/C03 无改写时均 `partial`，外部真实改写为 `success`；普通文件 work/out、`result.json` 为目录、只读 `result.json` 均能在原输出路径生成结果；真实只读目录先尝试原路径修复/重建，不再写 `work/output`。

## 文件类型与体积限制

- 提交包只收文本类文件：`.md`、`.txt`、`.json`、`.yaml/.yml`、`.toml`、`.csv`、`.tex`、`.py`、`.sh`、`.js`、`.html`、`.css`、`.svg` 和 `LICENSE`。
- 出现 `.pdf`、`.docx`、`.pptx`、`.png` 等二进制/图片文件，整包按 0 分处理；不能把题面 Word 原稿打进提交包。
- 单文件 ≤ 500 KB，整包 ≤ 2 MB，总文件数 ≤ 50；不得有符号链接、不得访问互联网、不得包含密钥或凭证。
- 本包用 `scripts/make_fixture_docx.py` 在运行时临时生成 `.docx`，提交包内不含任何二进制文件。

## 本地材料状态

当前 `work/ai-e194e609/material_full/datasets` 为空：C01/C02/C03 的 Word 原稿和 P01 公开开发案例都没有下载成功。`playground task download` 与 `playground data pull --dataset paper2arm-task-ai-e194e609-34be03f4 --version 1` 都因无 SDK Vouch 会话失败。因此本地只能用三套合成夹具验证流程和校验器，不能宣称真实案例已通过；`runs/P01/` 记录失败原因，等主控补材料后再跑真实案例。

