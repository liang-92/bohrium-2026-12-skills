---
name: ai-e194e609-fidelity-rewrite
version: 1.1.0
description: 保真改写 Word 学术稿中带 E 编号且黄色高亮的段落（固定案例 E01—E08，P01 到 E09），只改这些段，逐段交付可直接替换稿、五项保真核对表和 result.json；保留事实、数字、条件、否定、引文落点、证据关系、设计限定、阶段顺序、证据身份、术语基准与论断力度。
---

# 保真改写：AI 特征如何改得更好

## 什么时候用

当用户给出一份 Word 学术稿，要求“去 AI 味”“改写得更像人写的”“保留事实只改表达”，并且稿中有 `E01`—`E08`（P01 到 `E09`）编号段落（通常黄色高亮）时使用。不要把它用于：

- 没有编号范围的整篇润色；
- 需要补实验、补数据、补引文的“改写”；
- 仅做格式排版、翻译或降重。

本 Skill 的边界是：**只改编号正文段；黄色高亮用于定位，缺失时按编号处理并记 `highlight_missing`；未编号段落只读**。固定案例 C01/C02/C03 各有 E01—E08 八处；公开开发案例 P01 是九处；`case.json` 可用 `expected_targets` 声明该案期望数。目标数与 `expected_targets` 不符时输出 `partial`，不要凑段或丢段。

## 输入

平台通常挂载：

```text
/input/                 # 一个 .docx；可选 case.json / input.json
```

也接受本地目录：

```text
<input-dir>/case.docx
<input-dir>/case.json     # 可选：case_id、source、expected_targets、output_contract
<input-dir>/input.json    # 可选：同上，兼容平台
```

DOCX 内只需要正文段落、文本 run 和 `w:highlight`（或 `w:shd` 黄色底纹）。作品包不包含 `.docx`、`.pdf`、`.zip`。

`input.json` 里的 `docx` 可以是相对路径，也可以是 `docx_base64`/`docx_b64`/`word_base64` 的 base64 或 data URI；脚本解码到临时 `.docx`，不写回输入目录；未给 `source` 时来源标记固定为 `decoded.docx`。`case.json` 与 `input.json` 同时存在时按字段合并，`case.json` 优先；`input.json` 的案例字段可放顶层或 `case` 对象里。

## 工作流

以下命令默认 `SKILL_DIR=/skills/weekly-skill`、`INPUT_DIR=/input`、`WORK_DIR=/app/work`、`OUT_DIR=/app/output`。本地运行时先在包根目录设置目录变量：

```bash
export SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
export INPUT_DIR="${INPUT_DIR:-/input}"
export WORK_DIR="${WORK_DIR:-/app/work}"
export OUT_DIR="${OUT_DIR:-/app/output}"
```

本地包根目录运行时，把第一行改为 `export SKILL_DIR="$PWD"`。PowerShell 本地用 `$SKILL_DIR="$PWD"`，`$INPUT_DIR` 等变量用同样方式设置；Harness 的 Linux 命令仍用上面的 `export`。

### 1. 提取目标与锁定段

```bash
python "$SKILL_DIR/scripts/extract_docx.py" --input "$INPUT_DIR" --work "$WORK_DIR"
```

产出：

- `work/manuscript.json`：全部正文段落；
- `work/targets.json`：`targets[]`、`locked[]`、`uncertainties[]`；
- `work/rewrite-plan.md`：逐段改写计划，含原文和编号。

先读 `rewrite-plan.md`。确认：目标数是否为 `expected_targets`（默认 8，公开 P01 为 9）；锁定段是否确实是未编号段；`uncertainties` 是否有高亮缺失、目标数不符或多编号。任何 `blocking=true` 的项都要先处理，不能带着它宣称成功。

### 1b. 诊断 AI 特征

```bash
python "$SKILL_DIR/scripts/diagnose.py" --work "$WORK_DIR"
```

产出 `work/diagnosis.json` 和 `work/diagnosis.md`，逐段标出空泛元话语、名词化套壳、模糊限定、抽象表态、被动/无主句、连接词堆叠、超长句和四字串重复。诊断只给候选，不自动改写；改写时只动这些表面特征，不碰事实、数字、引文和限定。

### 2. 逐段改写

一次只处理一个目标段，按 `references/rewrite-prompt.md` 的模板和“改写手法”写：先删元话语、还原动词、拆超长句、合并重复，再补必要衔接；手法只动句法，不补事实。结果写入 `work/rewrites.json`：

```json
{
  "case_id": "C01",
  "targets": [
    {
      "target_id": "E01",
      "paragraph_id": "P0002",
      "original": "原文完整段落",
      "replacement": "完整替换段",
      "reason": "拆句并删空泛连接词；保留拟开展状态",
      "unchanged_justified": false,
      "fidelity": {
        "facts": {"status": "kept", "note": "保留对象、阶段和未验证状态"},
        "conditions": {"status": "kept", "note": "保留适用条件与比较基准"},
        "citations": {"status": "not_applicable", "note": "本段没有引文"},
        "evidence": {"status": "kept", "note": "仍为方案，不是已观察结果"},
        "claim_strength": {"status": "kept", "note": "保留拟开展/待验证的力度"}
      }
    }
  ]
}
```

硬规则：

- `original` 必须逐字来自原文；`replacement` 是完整段落，不是 diff、不是“建议改为”，且必须以目标编号（如 `E01`）开头，不能删编号标签。
- 保留数字、单位、样本量、分组、时间窗、剂量、比较基准、否定/限定词。数字必须和单位绑定，`8 m/s` 不能写成 `8` 或 `8 m`，`42例` 不能写成 `42`，`12周` 不能写成 `12`。
- 保留 `[n]`、作者年份和引文落点；不能把引文移到更强的主张上。引文前后 16 字内的实词锚要留在同一分句。
- 观察/解释/方案/构造示例/已发现结果不得互换；计划不能写成已完成，相关不能写成因果。改写前后检查整个计划态类别是否还在（`计划开展`→`拟开展` 可接受，但不能全部消失），以及`已完成/已验证`有没有被凭空加上；`导致`由因果检查单独看。
- 原文没有计划态时，不能新增 `拟/计划/将/待` 等计划词；原文没有的普遍化限定（`所有/普遍/始终`）也不能新增。
- 方向不能改反：`提高/增加/上升/正相关` 与 `降低/减少/下降/负相关` 至少保留原极性；原文没有的因果连接（`导致/引起/由于`）不能新增；原文的“部分/在…条件下”不能改成“所有/普遍/始终”。
- 术语、缩写、变量名、组名、量表名和定义句按 `references/terminology.md` 原样保留；拿不准就保留原词并把不确定写进 `uncertainties`。高风险术语表还会检查零模型/对照样方、种子质量/种子大小、存活率/存活、检测限/验收值等不可互换的比较基准。
- 研究设计限定不能删：`单中心/多中心/单点/非随机/随机/单臂/回顾性/前瞻性/横断面/体外/动物/小样本/便利样本/盲法/队列/病例对照` 等词，原文有、改后没有就报 `design_terms_lost`，不能靠“样本”这种更泛的词吞掉边界。
- 有明确阶段链时（`先概念验证、再中试、后现场`），阶段名集合和顺序都要保留；新增阶段、删阶段或把“先中试、再概念验证”写反，报 `stage_terms_*`/`stage_sequence_changed`。
- 证据身份不能换：`已有研究/据报道/文献[n]/前人研究` 是他人证据，`本研究/本文/我们/本报告` 是本研究结果；两侧互换或新增一侧，报 `evidence_identity`。
- 同一段出现两个及以上目标编号时，不自动拆分；整段转入 `locked` 并在 `uncertainties` 写 `multi_target`（blocking），同时让 `target_count_short` 暴露缺口。
- 近似复制不能冒充改写：`shallow_edit` 现在直接进入 `issues`，不再只是 warning；0.97 以上且内容词有变化，或 0.92—0.97 且句数/连接词不变、只换同义词，都会降 `partial`。
- 只改目标段，不碰标题、图注、参考文献、未编号段。
- 原样保留最多 1 段，只允许 C01 E01；`unchanged_justified=true` 时必须写 `unchanged_reason_code`。
- 同一 note 不得在 ≥3 处复用；每条 note 要写该段的对象、数字、条件或引文，不能写“保留原意”这类模板句。

### 3. 装配与硬校验

```bash
python "$SKILL_DIR/scripts/run.py" --input "$INPUT_DIR" --work "$WORK_DIR" --out "$OUT_DIR"
```

第一次运行若输出 `NEED_REWRITES`，说明提取完成、等待 `work/rewrites.json`；写入后重跑。成功时输出：

- `out/result.json`：外层 `case_id/result/evidence/status/uncertainties`；
- `out/replacements.md`：逐段“原文 → 替换稿 → 理由”，可直接复制替换；
- `out/fidelity-checklist.md`：逐段五项核对表。

再跑一次独立校验：

```bash
python "$SKILL_DIR/scripts/selfcheck.py" --result "$OUT_DIR/result.json" --targets "$WORK_DIR/targets.json"
```

只有 `SUMMARY ... fail=0` 且 `result.status=success` 才可宣称通过；`partial` 要如实报告，不能把结构自检通过当成案例成功。`selfcheck.py --selftest` 是工具自测，不是案例通过证明。

### 4. 交付前人工复核

按 `references/fidelity-checklist.md` 逐项看：

1. 每个目标是否有非空替换稿；
2. 五个 fidelity 是否 `kept`/`not_applicable` 且 note 具体；
3. 数字、引文、否定是否守恒；
4. 未编号段是否逐字未变；
5. `uncertainties` 是否把无法判断的地方说清楚。

## 输出契约

完整字段见 `references/output-contract.md`。最小要求：

```json
{
  "case_id": "C01",
  "result": {"paragraphs": [], "replacements": [], "checklist": []},
  "evidence": [],
  "status": "success",
  "uncertainties": [],
  "issues": [],
  "warnings": []
}
```

- `status=success` 仅当所有目标有替换稿、reason 具体、五项保真通过、数字/单位/引文/否定/计划态/方向/因果/普遍化/设计限定/阶段序列/证据身份/术语基准均守恒、不是 `shallow_edit`、无 `issues`、无 blocking `uncertainties`、锁定段未改、契约字段全部映射。
- 目标数不符、编号标签缺失、编号后正文过短、`original_missing`/`reason_short`/`reason_generic`、blocking 不确定性、数字/单位/引文/否定/计划态/方向/因果/普遍化守卫失败、设计限定/阶段顺序/证据身份/术语基准失败、`shallow_edit`、锁定段变化、契约缺失，一律 `partial`。
- 输入无法解析或没有可交付替换稿，`cannot_determine`（命令退出码 2）；调用方明确拒绝时 `refused`；评测侧失败可记 `failed`。
- `warnings` 不降级，但必须在人工复核中看：`note_repeated`（模板 note 复用）、`case_id_normalized`（编号写法归一）。`shallow_edit` 已按 `issues` 处理，不再放在 warning 里。

## 异常处理

| 情况 | 处理 |
|---|---|
| 找不到 `.docx` | 写 `cannot_determine` 的 result.json，退出码 2；不要编造原文 |
| 目标数与 `expected_targets` 不符（默认 8，P01 9） | `partial`，少于写 `target_count_short`、多于写 `target_count_long`/`target_count_over`（blocking）；不要凑段或丢段 |
| 编号有、黄色高亮缺失 | 按编号处理，`uncertainties` 写 `highlight_missing`（blocking），整体 `partial` |
| 黄色高亮、无编号 | 只读，记录 `highlighted_without_id`（info），不改写 |
| 同一段两个编号 | 不自动拆分，`uncertainties` 写 `multi_target`（blocking），转人工 |
| 表格单元格里有编号段 | 支持读取；若同时有表格外同编号，按 `multi_target` 处理 |
| 原文有歧义/引文只有编号 | 保真 note 写清，整体降为 `partial`，在 `uncertainties` 说明歧义 |
| 输出目录不可写 | 报错，不伪称成功 |

## 运行条件

- Python 3.8+，仅标准库；不联网，不调用外部 API，不依赖第三方包。
- 改写由调用方/Harness 的模型完成；本 Skill 不绑定模型版本，也不设随机种子；装配与自检只依赖输入 JSON，结果确定。
- 单案 8 段逐段改写，C01—C03 共 24 次模型请求，P01 9 次；脚本本身不调用模型，参考预算 64 次以内。
- 输入 `.docx` 只在运行时读取，不写入提交包；提交包内只有文本文件。
- 换案例时清空 `WORK_DIR` 和 `OUT_DIR` 里的旧文件；脚本不会自动删除旧 `rewrites.json`，否则可能把上一案替换稿带进新案。
- 同一输入和 `rewrites.json` 生成相同 JSON；结果不含时间戳和绝对路径。
- 固定案例 C01/C02/C03 各 8 个目标；P01 为 9 个，由 `case.expected_targets=9` 和 `max_targets=9` 支持。

## 文件

- `scripts/common.py`：数字/单位/引文/否定/计划态/方向/因果/普遍化/局部引文锚抽取，以及设计限定、阶段序列、证据身份、术语基准和浅层近似复制判定；
- `scripts/diagnose.py`：AI 特征诊断，只标候选，不自动改写；
- `scripts/extract_docx.py`：标准库 DOCX 解析、目标/锁定段、同段多编号、诊断与计划生成；
- `scripts/assemble.py`：逐段装配、核对表、守恒守卫、状态与契约镜像；
- `scripts/selfcheck.py`：结果硬校验 + 20 个 mutation 自测；
- `scripts/make_fixture_docx.py`：运行时生成 11 段 docx，用于提取回归（另有同段多编号自测夹具）；
- `scripts/run.py`：extract → diagnose → rewrites → assemble → selfcheck 入口；
- `config.json`：目标正则、最多目标数、期望目标数、原样保留上限、语言/体裁/语气、单位/引文守卫开关；
- `README.md`：快速开始、产物和运行条件；
- `SUBMISSION.md`：好任务/好作品/好效果说明；`GITHUB_URL.txt`：仓库入口；
- `examples/C01`、`C02`、`C03`：三套合成夹具，不是真实案例结果；
- `runs/P01/`：公开开发案例运行记录（材料缺失时如实记录）；
- `references/`：编辑边界、核对表、术语保真、输出契约、DOCX 解析、提示模板。
