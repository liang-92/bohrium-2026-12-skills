# 输出契约

`out/result.json` 是主结果；`out/rewritten.md` 是整篇完整替换稿（锁定段原样、目标段原位），`out/replacements.md` 和 `out/fidelity-checklist.md` 是同一结果的逐段可读版，不能只交其中一个。

## 1. 顶层结构

```json
{
  "case_id": "C01",
  "result": {
    "paragraphs": [],
    "replacements": [],
    "checklist": [],
    "locked_unchanged": true
  },
  "evidence": [],
  "status": "success",
  "uncertainties": [],
  "issues": [],
  "warnings": [],
  "output_contract": {},
  "contract_coverage": {}
}
```

外层固定字段：

- `case_id`：从输入 `case.json`/`input.json` 读取；`C01_固定案例` 这类写法归一为 `C01`；没有则用目录名。
- `result`：放逐段替换稿、核对表和完整段落；不把结果放进 `evidence`。
- `evidence`：每条改写的原文锚点、替换稿、汇总检查和逐句账本 `sentence_ledger`（原句→新句→改了什么→保留了什么）。`assemble.py` 同时写 `out/evidence/ledger.json` 与 `ledger.md`，两份同源。
- `status`：`success` / `partial` / `cannot_determine` / `refused` / `failed`。
- `uncertainties`：对象数组；blocking 项必须让整体降为 `partial`，没有时为空数组。
- `issues`：会阻断 `success` 的检查项；`warnings`：不阻断但需人工看的提示（`note_repeated`、`case_id_normalized`）。`shallow_edit` 现在属于 `issues`，会直接降 `partial`。

## 2. `result.replacements[]`

```json
{
  "target_id": "E02",
  "paragraph_id": "P0003",
  "original": "编号段原文",
  "replacement": "可直接替换的完整段落",
  "reason": "命中的 AI 特征与改法",
  "unchanged_justified": false,
  "unchanged_reason_code": "",
  "fidelity": {
    "facts": {"status": "kept", "note": "..."},
    "conditions": {"status": "kept", "note": "..."},
    "citations": {"status": "kept", "note": "..."},
    "evidence": {"status": "kept", "note": "..."},
    "claim_strength": {"status": "kept", "note": "..."}
  },
  "guard": {
    "numbers_missing": [], "units_missing": [], "citations_missing": [],
    "negations_missing": [], "plan_markers_lost": [], "plan_markers_added": [],
    "done_markers_added": [],
    "STATUS_DRIFT": {},
    "STRENGTH_DRIFT": {},
    "direction_lost": [], "direction_added": [],
    "causal_added": [], "generalization_added": [],
    "design_terms_lost": [], "stage_sequence_changed": null,
    "stage_terms_lost": [], "stage_terms_added": [],
    "evidence_identity": [], "terminology_shift": [],
    "terminology_lost": []
  }
}
```

`original` 必须等于提取到的原文；`replacement` 不得为空，不得只写“建议修改为”，必须以目标编号（如 `E02`）开头；`target_id` 必须与 `targets.json.targets[].target_id` 一致。原样保留最多 1 段（只允许 C01 E01），且必须写 `unchanged_reason_code`。

## 3. `result.checklist[]`

每项包含 `target_id`、`paragraph_id`、五个 `*` 保真对象（每个有 `status` 和 `note`）。`assemble.py` 从 `replacements[].fidelity` 自动生成，避免两处手写不一致。note 必须写该段的对象、数字、条件或引文；同一 note 不得在 ≥3 处复用。

## 4. 状态判定

- `success`：所有目标有非空替换稿；替换稿以目标编号开头；reason 具体；五个 fidelity 均为 `kept`/`not_applicable` 且 note 具体；数字、单位、引文局部锚、否定、计划态、方向、因果范围、普遍化边界、设计限定、阶段序列、证据身份、术语基准未丢失或新增；`STATUS_DRIFT`/`STRENGTH_DRIFT` 为空；不是 `shallow_edit`；锁定段未改；原样保留 ≤1 段且只允许 C01 E01；无 `issues`；无 blocking `uncertainties`；契约字段全覆盖。
- `partial`：目标数不符、编号标签缺失、编号后正文过短、`original_missing`/`reason_short`/`reason_generic`、blocking 不确定性、上述任一守卫失败（含 `STATUS_DRIFT`/`STRENGTH_DRIFT`）、`shallow_edit`、锁定段变化、契约字段未覆盖等。
- `cannot_determine`：没有 `.docx`、解析失败或无法得到可交付正文；仍写 `result.json` 并退出 0，`status_reason` 说明原因。
- `partial` 也覆盖“有 docx 但没有 `rewrites.json`”：此时 `result.replacements[].replacement` 为空，`issues`/`uncertainties` 写 `rewrites_missing`，不得用近似复制填成 `success`。
- `refused`：调用方明确拒绝改写。
- `failed`：评测侧失败或调用方要求标记失败。

`success` 必须同时满足 `issues=[]`；有 issue 时脚本自动降为 `partial`，不要手写 `success`。

## 5. 契约字段

输入 `case.json`/`input.json` 若有 `output_contract`，逐项映射到输出：

- `result.replacements` → `result.replacements`；
- `result.checklist` → `result.checklist`；
- 其他字段按同名路径查找；
- 找不到的字段写入 `contract_coverage.missing`，状态降为 `partial`。

不要在最终链接或正文中写本机绝对路径；`result.json` 只记录逻辑文件名、段落 ID 和校验结果。

## 6. 人读产物

- `rewritten.md`：整篇完整替换稿。按 `manuscript.json` 的段落顺序拼接，标题、未编号段和锁定段原样，编号段用 `replacements[].replacement` 原位替换；文件开头的短说明之后即为可直接复制的正文。
- `replacements.md`：逐段“原文 → 替换稿 → 理由”，用于逐段核对，不能替代 `rewritten.md`。
- `fidelity-checklist.md`：逐段五项核对表；状态为 `review` 的行必须人工复核。
- `evidence/ledger.json`：逐句账本，`sentences[]` 每项含 `target_id/sentence_index/source/rewrite/change/kept/similarity/status`；`evidence/ledger.md` 是同一账本的人读表格。缺 `rewrites.json` 时 `sentences=[]`，由 `result.status=partial` 和 `rewrites_missing` 说明，不填原文近似复制。
