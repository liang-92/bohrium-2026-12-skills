# 语境判别 Skill：怎么用

## 用途

对带候选锚点的科研 Word 原稿，逐候选判断“应修改”还是“应保留”，说明语境功能、可回查依据和处理方向。不改写原文，不扩大候选范围。

## 判定口径

判“应修改”有两道前置：先检查被修饰命题有没有数据、引用、范围或方法支撑；没有证据的“不可替代/重要条件/必须推广”等强断言先判改，再看词形。命题有支撑后，只有该候选在原句中不承担定义、方法顺序、证据限定、适用范围、否定、理论框架、结论边界、章节导航、对照结构之一，且能写出“删掉没有损失”，才判改。

`judge.py` 在规则初判之后强制执行这道闸门：规则想判改、但候选自身带保护功能的条目，会被降级为保留并补 `protected_function`、`function_anchor`、`loss_if_deleted`。每个保留项都必须标明所保护的功能类别，不能留空。`selfcheck.py` 对“判改却声明保护功能”“判改缺‘没有损失’说明”“保留项声明功能却没有原句锚点”“保留项没有保护类别”直接报错。

## 目录

```text
SKILL.md              入口：判断原则、语境功能分类、判定规则、输出契约
README.md             本文件：安装、调用、输入输出、失败处理
NOTES.md              自测记录、已知风险、待验证项
SUBMISSION.md         任务选择、设计说明、实际效果
COLD_AUDIT.md         建包前的冷启动审计：五个最容易误判的语境边界
CROSSCHECK_AB.md      A/B 在共享夹具、EX01/EX02 和 01/06 公开用例上的交叉核验
M02_P01.md            P01 公开开发材料的运行/阻塞记录（官方 M02）
GITHUB_URL.txt       公开仓库链接（首行，已写入）
scripts/prepare.py    解析输入，生成上下文包 packet.json
scripts/docx_reader.py 读取 .docx 段落、表格、原生批注、修订痕迹和黄色高亮锚点
scripts/judge.py      规则初判，生成测试/示例用 fill.json 草稿，不进入默认成功路径
scripts/assemble.py   合并 packet 与 fill，生成 result.json
scripts/run_all.py    一条命令跑解析、组装、自检；无 --fill 输出保守 keep 草案、status=partial、退出 0
scripts/check_bundle.py 提交前核对 ARM zip 的 task_id/挑战 id/SKILL 名称，防止错包
scripts/common.py     公共读写与字段常量
scripts/selfcheck.py  结构、覆盖、引句与包体自检
scripts/assert_no_success.py 扫描 result.json，断言没有 status=success
tests/test_regressions.py     C01-2、C02-3、C03-12 三条 pytest 固定用例
examples/example_input.json   九段、八条候选的合成夹具（EX01），覆盖定义、方法、统计、边界、过渡与包装
examples/example_packet.json  对应上下文包
examples/example_fill.json    EX01 的示例填充（故意缺完整 fill_metadata，演示 partial 路径）
examples/example_result.json  对应输出，EXAMPLE=true
examples/EX01_TABLE.md        EX01 八条与 SKILL.md 判定表的逐行对应
examples/contrast_input.json  九条正反对照夹具（EX02）
examples/contrast_packet.json 对照上下文包
examples/contrast_result.json 对照输出，EXAMPLE=true、status=partial（对照样例不带 fill_metadata）
examples/contrast_notes.md    对照表：每条检验什么、预期去留
examples/repeated_quote_input.json  同一段三次“值得注意的是”的重复锚点夹具（输入，无预制结果）
MUST_REVISE_15.md     15 条应改样本复跑：漏改 0/15、误删 0/33
V_PAIRING.md          六次本地代理配对的 R1–R4 原始分、种子与顺序
V_PAIRING.json        同上，机读原始分（可复算 V1–V4）
examples/V_PAIRING.json 同源副本，便于按 examples/ 路径核对
```

## 依赖

Python 3.10 以上。主流程只用标准库（本机验证版本 3.13.7）；`tests/test_regressions.py` 需要 pytest（本地验证 9.2.0）。读取 .docx 时用 `zipfile` 直接解析 OOXML，不依赖 python-docx，也不需要联网。

## 输入

支持四种形态：

1. 官方固定案例目录：`input.json` + `material.path` 指向的 `.docx`；`candidate_groups` 表示一组多序数只算一个候选，`common_task`/`common_output` 读入 `task_instruction`/`output_requirements`，`instruction` 读入 `input_instruction`。
2. 案例目录：含 `input.json` 或 `case.json`，以及 `.docx`。
3. 单个 JSON：内部用 `material`、`docx`、`files`、`materials` 等字段指向 Word，或直接给 `paragraphs` 与 `candidates`。
4. 单个 `.docx`：候选由黄色高亮 run 推断，编号按出现顺序生成。

官方输入的关键约定：

- `case_id` 优先取 `input.json` 的 `case_id`，其次取文件名或父目录的 C01/P01 标签。
- `material.path` 可以相对 `input.json`、`resources` 或 `/app` 解析；`prepare.py` 会沿父目录逐级尝试，再按文件名回退。
- `candidate_groups` 的 `id` 是最终候选编号；组内 `members` 只用于定位和说明，不单独输出。
- 同一段内同一引句出现多次时，`prepare.py` 按出现顺序写入 `occurrence`/`occurrence_total`；显式给出 `occurrence` 时以该序号为准，不会把第二条候选锚到第一条的字符区间。
- `.docx` 的正文、表格、原生批注、修订痕迹和黄色高亮都会读入；批注文本以及正文中带“作者要求/编辑范围/不得修改”等字样的说明会并入 `author_scope`，供模型核对作者范围与锁定要求。
- 若 `material.sha256` 与实际 Word 哈希不一致，`packet.json` 会记录 `docx_sha256_match=false` 并标为 `partial`。显式 `material.path` 存在时优先使用；只有按文件名回退时才要求哈希匹配，避免把同名的其他夹具当原件。
- 若输入没有 `research_design`，`prepare.py` 会从 Word 中“本研究……”句提取观察性/横断面/随机对照等设计线索，写进 `packet.json`，避免管理处方判断完全依赖候选相邻句。

字段不固定，`prepare.py` 会递归找 Word 路径和候选数组，并在 `packet.json` 的 `warnings`、`notes`、`counts` 与 `status` 里记录缺失项。普通“按高亮生成编号”属于正常路径，写入 `notes`，不会因此把结果标成 `partial`。

## 运行

一条命令（平台默认读 `/input`，写 `/app/output/result.json`）：

```bash
SKILL_DIR=/skills/weekly-skill
python "$SKILL_DIR/scripts/run_all.py"
```

显式参数等价写法：

```bash
python "$SKILL_DIR/scripts/run_all.py" --input /input --out /app/output --work /app/work
```

`/app/output` 只写最终 `result.json`；`packet.json`、`fill.json` 和 `run-log.json` 写到 `/app/work`，避免把中间文件混进正式输出。本地省略 `--out` 时写 `output/`，省略 `--work` 时用输出目录同级的 `work/`。

提交前先核对 ARM 包，避免把别的题包当成 ai-53：

```bash
python "$SKILL_DIR/scripts/check_bundle.py" --bundle /path/to/playground-arm.zip
```

校验 `submission.json.task_id`、`challenge_id`、`arm_manifest.paper.title`、`outputs/SKILL.md` 的 `name` 和 `outputs/scripts/run_all.py`；任一不匹配返回非零。

分步：

```bash
SKILL_DIR=/skills/weekly-skill
python "$SKILL_DIR/scripts/prepare.py" --input /input --out /app/work/packet.json
python "$SKILL_DIR/scripts/judge.py" --packet /app/work/packet.json --out /app/work/fill.json
python "$SKILL_DIR/scripts/assemble.py" --packet /app/work/packet.json --fill /app/work/fill.json --out /app/output/result.json
python "$SKILL_DIR/scripts/selfcheck.py" --result /app/output/result.json --packet /app/work/packet.json
```

正式运行时，模型应读取 `packet.json`，按 `SKILL.md` 逐候选判断，改写 `fill.json` 的 `decisions`，再跑 `assemble.py`。`judge.py` 只是规则初稿，不能直接当作最终判断；无 `--fill` 时 `run_all.py` 不会调用它冒充成功。

`fill.json` 最小格式必须带 `fill_metadata`，否则 `run_all.py` 把结果降为 `status=partial`、`status_code=fill_metadata_missing`：

```json
{
  "case_id": "C01",
  "fill_metadata": {
    "model_version": "实际判断所用模型",
    "temperature": 0,
    "seed": 20261209
  },
  "decisions": [
    {
      "candidate_id": "C01-1",
      "decision": "keep",
      "observed_feature": "候选是术语定义，后文沿用该术语",
      "context_function": "术语定义；位于引言第二段，为后文提供语义基准",
      "basis": "P002：候选“……”；所在句“……”，定义对象和分类范围不可删除。",
      "action": "保留定义词、定义对象和分类范围。",
      "confidence": "high"
    }
  ]
}
```

把 `fill.json` 交给 `run_all.py --fill /app/work/fill.json` 或 `assemble.py --fill` 即可；缺少的字段会由 `assemble.py` 补默认值并记入 `uncertainties`。没有 `--fill` 时输出 `status=partial`、`status_code=agent_fill_missing` 和带 anchor/basis 的保守 keep 草案，退出码 0，绝不出现 `success`。

## 输出

`result.json` 正式输出顶层固定为 `case_id`、`result`、`evidence`、`status`、`uncertainties` 五个字段。每个候选一条，含编号、观察到的特征、二元判断、语境功能、依据、处理方向、保护功能（`protected_function`）、功能锚点（`function_anchor`）、删除损失（`loss_if_deleted`）、引句、定位和置信度。示例/演示运行额外带 `EXAMPLE=true`，不进入正式输出。

`status` 取值：`success`、`partial`、`cannot_determine`、`refused`。`refused` 或 `cannot_determine` 的原因写入 `uncertainties`；`partial` 必须带至少一条 `uncertainties`。无 `--fill` 或 `--fill` 缺 `fill_metadata` 时，`result.json` 额外带 `status_code`（`agent_fill_missing` 或 `fill_metadata_missing`），正式成功路径仍只保留五个字段。运行模式、耗时、候选计数、填充模型版本/温度/种子和诊断信息在 `work/run-log.json`，不放进成功路径的 `result.json`。

`run-log.json` 记录输入、Word 哈希、候选数、步骤状态、耗时、是否联网，以及 `fill_metadata.model_version`、`temperature`、`seed`；无 `--fill` 时记 `mode=agent_fill_missing` 和 `status_code=agent_fill_missing`。

## 预算

官方参考预算为 64 次模型请求、900 秒、单次响应含推理不超过 16384 tokens。`prepare.py`、`judge.py`、`assemble.py`、`selfcheck.py` 都是确定性脚本，不消耗模型请求；三个固定案例共 28 个候选，按每案一次批量初判加一次批量复核即可覆盖。

## 失败处理

- 无 `--fill`：`status=partial`、`status_code=agent_fill_missing`，输出带 anchor/basis 的保守 keep 草案；不冒充模型判断，退出码 0。
- `--fill` 缺 `model_version`/`temperature`/`seed`：结果降为 `status=partial`、`status_code=fill_metadata_missing`，由 `uncertainties` 说明；退出码 0。
- 找不到 Word 且输入没有 `paragraphs`：`status=cannot_determine`，记录缺失原因，不猜候选；`result.json` 照常写出。
- 候选在原文中定位不到：该条保留原编号，标 `anchor_status=unmatched`，判断写保守值并在 `uncertainties` 说明。
- 输入含候选之外的编辑要求：拒绝改写，只在 `uncertainties` 记录。
- 脚本异常或输入不可读：仍写出五字段降级 `result.json`，`case_id` 从输入或路径推导，退出码 0；只有连 `result.json` 都无法写入时才返回非零。评测器不会因为非零退出码丢掉已生成的结果。

## 自检

```bash
SKILL_DIR=/skills/weekly-skill
python "$SKILL_DIR/scripts/selfcheck.py" --result examples/example_result.json --packet examples/example_packet.json
python "$SKILL_DIR/scripts/selfcheck.py" --result examples/contrast_result.json --packet examples/contrast_packet.json
python "$SKILL_DIR/scripts/selfcheck.py" --selftest
python "$SKILL_DIR/scripts/selfcheck.py" --package .
```

正式结果加 `--formal`。最后一条检查文件数、单文件大小、二进制/未知类型、`SKILL.md` frontmatter、绝对路径，以及 `SUBMISSION.md` 与 `GITHUB_URL.txt` 的结构。



