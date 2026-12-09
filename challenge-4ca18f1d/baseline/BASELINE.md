# 规则参照记录（2026-12-09，不再作为同模型对照）

## 1. 这份记录是什么

`scripts/baseline.py` 是一个**固定的规则参照**，不是同一个模型实例，也不是同模型、同温度、同种子的基础 Agent 运行。它只读案例输入，用固定通用规则产出，用来暴露 Skill 资源在字段、证据和维护流程上的差异；**不用于主张 R05 质量增益**。

评审结论指出的问题成立：`llm=none` 的自建脚本不能冒充同模型基线。本版已撤回“错译 4→0 是模型增益”的主张；`baseline/result.json` 的 `comparison_role=rule_reference`、`gain_claimed=false`、`verification.overall=false` 明确记录这一点。

## 2. 条件位置（只证明可复跑，不证明同模型）

| 条件 | 脚本位置 | 结果字段 | 实际值 |
|---|---|---|---|
| 同一输入 | `scripts/baseline.py:28`（`SAME_INPUTS`）；`:145`（`read_case_inputs`） | `baseline/result.json#/input_hashes` | 8/6/8 个输入文件 SHA-256 |
| 模型 ID | `scripts/baseline.py:26`（`MODEL_ID`） | `#/conditions/same_model`、`#/conditions/model_role` | `bilingual-termbase-offline-v1` / `rule_reference` |
| 工具 | `scripts/baseline.py:27`（`TOOL_ID`） | `#/conditions/same_tools` | `python-stdlib` |
| 预算 | `scripts/baseline.py:24–25`（`MAX_STEPS` / `MAX_SECONDS`） | `#/budget_used` | 40 步 / 1200 秒 |
| 不加载 Skill | `scripts/baseline.py:29`（`SKILL_DISABLED`） | `#/conditions/skill_disabled` | 三案 `skill_loaded=false` |

`baseline/result.json#/verification/overall` 为 `false`，因为 `same_model_instance=false`。这不是失败，而是本记录的真实定位：规则参照。

## 3. 规则参照方法

- **C01**：只做结构检查——空定义、空证据、完全相同的英文；不核对领域语义，不合并近义词，不补证。
- **C02**：抽取全部“中文（英文）”括注对，再加 6 个主题名；主题名用通用词典逐词翻译；不合并同义词、不按目标裁剪、不写精确定位、不逐字核验引文。
- **C03**：只做通用定义一致性检查（“体积”对 `pore diameter` 时改为 `pore volume`）和 DOI 相同判断；没有领域合并、孔宽边界、补证和维护请求状态机。

这些规则是固定的、事先写明的，没有针对结果反复调参。基线表里保留了噪声项，便于复核。

## 4. 差异观察（不是增益结论）

下表只记录两组产物在同一输入上的字段差异。它不满足“同模型、同温度、同种子”的对照条件，不能换算成 R05 的百分比增益。

### C01

| 指标 | 规则参照 | Skill |
|---|---:|---:|
| 术语条目数 | 7 | 5 |
| 与领域真值不符的英文 | 2 | 0 |
| 待补证数 | 0 | 1 |
| 问题数 | 3 | 4 |
| 修改记录 | 0 | 7 |
| 可回查证据 | 0 | 5 |

### C02

| 指标 | 规则参照 | Skill |
|---|---:|---:|
| 输出条目数 | 21（15 条来源词对 + 6 条主题名） | 6 条主表 |
| 覆盖池 | 0 | 19 条（补充 13） |
| 与领域真值不符的英文 | 1 | 0 |
| 待补证数 | 0 | 0 |
| 重复词形 | 1 | 0 |
| 目标 6 条 | 未达到（21 条） | 达到（6 条，每主题 1 条） |
| 可回查证据 | 0 | 12 |

### C03

| 指标 | 规则参照 | Skill |
|---|---:|---:|
| 术语条目数 | 7 | 6 |
| 与领域真值不符的英文 | 1 | 0 |
| 待补证数 | 0 | 0 |
| 维护响应 | 2/6（RQ01、RQ03） | 6/6（RQ01–RQ06） |
| 修改记录 | 2 | 9 |
| 未核实条目 | 1（回滞环无证据） | 0 |
| 未取得全文说明 | 无 | `uncertainty.request_id=RQ06` |

## 5. 边界

- 这不是第二个模型实例；没有模型版本、温度、种子的独立运行记录，不能用于 R05 增益主张。
- 如果评审要求 R05，需要在同一输入上另跑一个不加载 Skill 的同模型实例，记录模型版本、温度、种子；当前包没有该记录。
- 规则参照的“与领域真值不符”使用 `baseline.py` 中固定的对照表；对照表只用于观察，不参与规则生成。
- 旧版 C02 CSV 已移除；C02 规则参照术语已完整保存在 `baseline/result.json#/baseline/C02/terms`。
