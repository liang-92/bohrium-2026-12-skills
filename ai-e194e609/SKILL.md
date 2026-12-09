---
name: ai-e194e609-fidelity-rewrite
version: 1.3.0
description: 保真改写 Word 学术稿中带 E 编号且黄色高亮的段落（固定案例 E01—E08，P01 到 E09），只改这些段，逐段交付可直接替换稿、五项保真核对表、完整 rewritten.md 和 result.json；保留事实、数字、条件、否定、引文落点、证据关系、设计限定、阶段顺序、证据身份、术语基准与论断力度。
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
python3 "$SKILL_DIR/scripts/extract_docx.py" --input "$INPUT_DIR" --work "$WORK_DIR"
```

产出：

- `work/manuscript.json`：全部正文段落；
- `work/targets.json`：`targets[]`、`locked[]`、`uncertainties[]`；
- `work/rewrite-plan.md`：逐段改写计划，含原文和编号。

先读 `rewrite-plan.md`。确认：目标数是否为 `expected_targets`（默认 8，公开 P01 为 9）；锁定段是否确实是未编号段；`uncertainties` 是否有高亮缺失、目标数不符或多编号。任何 `blocking=true` 的项都要先处理，不能带着它宣称成功。

### 1b. 诊断 AI 特征

```bash
python3 "$SKILL_DIR/scripts/diagnose.py" --work "$WORK_DIR"
```

产出 `work/diagnosis.json` 和 `work/diagnosis.md`，逐段标出空泛元话语、名词化套壳、模糊限定、抽象表态、被动/无主句、连接词堆叠、超长句和四字串重复。诊断只给候选，不自动改写；改写时只动这些表面特征，不碰事实、数字、引文和限定。

### 2. 逐段改写（同一次运行内完成）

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
- 观察/解释/方案/构造示例/已发现结果不得互换；计划不能写成已完成，相关不能写成因果。改写前后检查整个计划态类别是否还在（`计划开展`→`拟开展` 可接受，但不能全部消失），以及`已完成/已验证`有没有被凭空加上；`导致`由因果检查单独看。新增的 `STATUS_DRIFT` 门把“完成态新增”按独立阻断项报告（如 `拟比较`→`已比较`、`拟于`→`已实施`）；纯粹的“计划态消失”仍由 `plan_markers_lost` 报告，二者都会降为 `partial`。
- 论断力度只能持平或下调，不能升级：`较明显/较为明显/倾向/可能/提示` 改成 `显著/明显/证实/证明/表明` 时，`STRENGTH_DRIFT` 直接阻断；原文已有的强词不算新增，`不显著/未证实/不支持` 等否定形式不算强词。
- 完整稿输出：`out/rewritten.md` 必须是从标题到末尾的整篇正文，锁定段原样、编号段原位替换；不能只交 `replacements.md` 的逐段 diff。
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

### 3. 装配与硬校验（单遍入口）

```bash
python3 "$SKILL_DIR/scripts/run.py" --input "$INPUT_DIR" --work "$WORK_DIR" --out "$OUT_DIR"
```

**一次调用完成全部步骤，不分两轮。** 入口先检查 `work/targets.json`（缺则自动提取）、`work/diagnosis.json`（缺则自动诊断），然后装配 `work/rewrites.json`、跑校验并写结果。优先在调用入口前把逐段改写写入 `work/rewrites.json`；若 `rewrites.json` 缺失，入口**不会**生成近似复制稿，而是写出 `status=partial` 的 `result.json`，在 `issues`/`uncertainties` 写 `rewrites_missing` 并说明缺什么。`--rewrites` 只用于注入同一次运行内的真实改写稿（文件或 `<dir>/<case>/rewrites.json` 夹具目录），不是第二次运行。

成功时输出：

- `out/result.json`：外层 `case_id/result/evidence/status/uncertainties`；
- `out/rewritten.md`：从标题到末尾的完整替换稿，锁定段原样、目标段原位替换，可直接整篇复制；
- `out/replacements.md`：逐段“原文 → 替换稿 → 理由”，便于逐段核对；
- `out/fidelity-checklist.md`：逐段五项核对表；
- `out/evidence/ledger.json` 与 `out/evidence/ledger.md`：逐句账本，列出原句、新句、改了什么、保留了什么、相似度；
- `out/verification.json` 与 `out/run.log`：校验退出码和全部子步骤输出，便于复核。

入口没有 `NEED_REWRITES` 等待门，也没有 exit 2 分支。**每条分支都写 `result.json`**：可交付写 `success`，局部问题写 `partial`，输入不可解析写 `cannot_determine` 并带 `status_reason`；没有 `rewrites.json` 时写 `partial`，绝不把原文换几个词冒充改写。默认退出码：0 = 已写出可读 `result.json`（无论 status 是什么），1 = 连结构化失败都写不出来。可选的 `--strict` 只改变测试退出码，不改变写法：所有结果均 `success` 返回 0，`partial`/`cannot_determine` 返回 1。`verify.py`/`selfcheck.py` 的退出码只记录在 `verification.json`，不改变入口退出码。

再跑一次独立校验（可选，结果只用于复核；`verify.py`/`selfcheck.py` 的 `--selftest` 默认从包内 `examples/C01/rewrites.json`（`EXAMPLE`）派生，无需包外夹具；有真实夹具时可再传 `--fixtures`）：


```bash
python3 "$SKILL_DIR/scripts/verify.py" --result "$OUT_DIR/result.json" --targets "$WORK_DIR/targets.json"
python3 "$SKILL_DIR/scripts/selfcheck.py" --result "$OUT_DIR/result.json" --targets "$WORK_DIR/targets.json"
python3 "$SKILL_DIR/scripts/verify.py" --selftest
python3 "$SKILL_DIR/scripts/selfcheck.py" --selftest
```

`verify.py` 固定跑 20 项聚合检查和 6 个变异（数字、引文、方向、计划态、力度、因果）；`verify.py --selftest` 应输出 `CHECKS pass=20 fail=0` 与 `MUTATIONS pass=6 fail=0`。`selfcheck.py` 是更细的逐目标硬校验，二者都通过才可宣称通过；`partial` 要如实报告，不能把结构自检通过当成案例成功。`selfcheck.py --selftest` 仍是 20 项工具自测，不是案例通过证明。

平台入口演练：

```bash
python3 "$SKILL_DIR/scripts/platform_check.py" --out /tmp/platform-check --rewrites "<包外真实改写夹具>"
```

它会把整个包复制到临时 `app/submission`，从另一个工作目录检查文件上限、UTF-8、frontmatter、本地绝对路径、`examples/` 仅允许标注 `EXAMPLE` 的 C01 最小样例，并检查无显式 `rewrites.json` 时三案都写 `partial`、缺失输入写 `cannot_determine`。默认不带 `--rewrites` 时，两个 selftest 和 `fixture_success` 使用包内 `examples/C01/rewrites.json`（`EXAMPLE`）完成，不再出现 `skipped`；显式传入包外三案夹具时改为三案 `success`。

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

- `status=success` 仅当所有目标有替换稿、reason 具体、五项保真通过、数字/单位/引文/否定/计划态/方向/因果/普遍化/设计限定/阶段序列/证据身份/术语基准均守恒、`STATUS_DRIFT`/`STRENGTH_DRIFT` 均为空、不是 `shallow_edit`、无 `issues`、无 blocking `uncertainties`、锁定段未改、契约字段全部映射。
- 目标数不符、编号标签缺失、编号后正文过短、`original_missing`/`reason_short`/`reason_generic`、blocking 不确定性、数字/单位/引文/否定/计划态/方向/因果/普遍化守卫失败、`STATUS_DRIFT`/`STRENGTH_DRIFT` 命中、设计限定/阶段顺序/证据身份/术语基准失败、`shallow_edit`、锁定段变化、契约缺失，一律 `partial`。
- 输入无法解析或没有可交付替换稿，`cannot_determine`（写 `result.json`，入口默认退出 0；`--strict` 时非 success 返回 1）；**有 docx 但没有 `rewrites.json` 时 `partial`**，说明 `rewrites_missing`，不写近似复制；调用方明确拒绝时 `refused`；评测侧失败可记 `failed`。
- `warnings` 不降级，但必须在人工复核中看：`note_repeated`（模板 note 复用）、`case_id_normalized`（编号写法归一）。`shallow_edit` 已按 `issues` 处理，不再放在 warning 里。

## 异常处理

| 情况 | 处理 |
|---|---|
| 找不到 `.docx` | 写 `cannot_determine` 的 `result.json` 并默认退出 0；不要编造原文 |
| 同一次运行内没有 `rewrites.json` | 写 `status=partial` 的 `result.json`，`issues`/`uncertainties` 写 `rewrites_missing` 并默认退出 0；绝不生成近似复制稿，也绝不跨平台运行等待 |
| 目标数与 `expected_targets` 不符（默认 8，P01 9） | `partial`，少于写 `target_count_short`、多于写 `target_count_long`/`target_count_over`（blocking）；不要凑段或丢段 |
| 编号有、黄色高亮缺失 | 按编号处理，`uncertainties` 写 `highlight_missing`（blocking），整体 `partial` |
| 黄色高亮、无编号 | 只读，记录 `highlighted_without_id`（info），不改写 |
| 同一段两个编号 | 不自动拆分，`uncertainties` 写 `multi_target`（blocking），转人工 |
| 表格单元格里有编号段 | 支持读取；若同时有表格外同编号，按 `multi_target` 处理 |
| 原文有歧义/引文只有编号 | 保真 note 写清，整体降为 `partial`，在 `uncertainties` 说明歧义 |
| 输出目录不可写 | `common.ensure_output_dir()` 先写五字段占位 `result.json`；若 `$OUT_DIR` 是普通文件、`result.json` 是目录/只读文件、目录是 0555，先修 mode/备份 `.invalid-<pid>`/原路径重建，平台仍读 `$OUT_DIR/result.json`；不切到系统临时目录；物理只读挂载连占位都写不出时保留原路径状态并返回 1 |

## 运行条件

- Python 3.8+，仅标准库；不联网，不调用外部 API，不依赖第三方包。
- 改写由调用方/Harness 的模型完成；本 Skill 不绑定模型版本，也不设随机种子；装配与自检只依赖输入 JSON，结果确定。
- **单次运行预算：≤64 次模型请求、≤900 秒。** 8 段改写应在一次读取 `rewrite-plan.md` 后集中写入 `work/rewrites.json`，不要逐段反复调用脚本或模型；extract/diagnose/assemble/verify/selfcheck 都是本地标准库脚本，不消耗模型请求。
- 输入 `.docx` 只在运行时读取，不写入提交包；提交包内只有文本文件。
- 换案例时清空 `WORK_DIR` 和 `OUT_DIR` 里的旧文件；脚本不会自动删除旧 `rewrites.json`，否则可能把上一案替换稿带进新案。
- 同一输入和 `rewrites.json` 生成相同 JSON；结果不含时间戳和绝对路径。
- 固定案例 C01/C02/C03 各 8 个目标；P01 为 9 个，由 `case.expected_targets=9` 和 `max_targets=9` 支持。
- `examples/C01` 保留 `case.json`、`manuscript.json` 与标注 `EXAMPLE` 的 `rewrites.json`；`C02`—`C03` 只保留 `case.json` 与 `manuscript.json` 原文，不含 `targets.json`/`rewrites.json`。本包不带 `targets.json`；本地三案回归夹具仍放在包外。

## 文件

- `scripts/common.py`：数字/单位/引文/否定/计划态/方向/因果/普遍化/局部引文锚抽取，以及设计限定、阶段序列、证据身份、术语基准和浅层近似复制判定；
- `scripts/diagnose.py`：AI 特征诊断，只标候选，不自动改写；
- `scripts/extract_docx.py`：标准库 DOCX 解析、目标/锁定段、同段多编号、诊断与计划生成；
- `scripts/assemble.py`：逐段装配、核对表、完整 `rewritten.md`、逐句账本 `evidence/ledger.json`、守恒守卫、状态与契约镜像；缺 `rewrites.json` 时写 `partial`，不生成近似复制；
- `scripts/verify.py`：20 项聚合校验 + 6 个变异（含 `STATUS_DRIFT`/`STRENGTH_DRIFT`）；
- `scripts/selfcheck.py`：结果硬校验 + 20 个 mutation 自测；
- `scripts/make_fixture_docx.py`：运行时生成 11 段 docx，用于提取回归（另有同段多编号自测夹具）；
- `scripts/run.py`：单遍入口，extract → diagnose → assemble → verify → selfcheck 一次完成，任何分支都写 `result.json`；
- `evidence/README.md`：运行时逐句账本的位置和字段说明，不含案例答案；
- `config.json`：目标正则、最多目标数、期望目标数、原样保留上限、语言/体裁/语气、单位/引文守卫开关；
- `README.md`：快速开始、产物和运行条件；
- `SUBMISSION.md`：好任务/好作品/好效果说明；`GITHUB_URL.txt`：仓库入口；
- `examples/C01`：含 `case.json`、`manuscript.json` 与标注 `EXAMPLE` 的最小 `rewrites.json`；`C02`、`C03` 只含 `case.json` 与 `manuscript.json` 原文，不含预制答案；
- `runs/P01/`：公开开发案例运行记录（材料缺失时如实记录）；
- `references/`：编辑边界、核对表、术语保真、输出契约、DOCX 解析、提示模板。

