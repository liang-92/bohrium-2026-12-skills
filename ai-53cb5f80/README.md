# 语境判别 Skill：怎么用

## 用途

对带候选锚点的科研 Word 原稿，逐候选判断“应修改”还是“应保留”，说明语境功能、可回查依据和处理方向。不改写原文，不扩大候选范围。

## 目录

```text
SKILL.md              入口：判断原则、语境功能分类、判定规则、输出契约
README.md             本文件：安装、调用、输入输出、失败处理
NOTES.md              自测记录、已知风险、待验证项
SUBMISSION.md         任务选择、设计说明、实际效果
COLD_AUDIT.md         建包前的冷启动审计：五个最容易误判的语境边界
M02_P01.md            P01 公开开发材料的运行/阻塞记录（官方 M02）
GITHUB_URL.txt       GitHub 链接文件（当前为占位，未推仓库）
scripts/prepare.py    解析输入，生成上下文包 packet.json
scripts/docx_reader.py 读取 .docx 段落、表格、原生批注、修订痕迹和黄色高亮锚点
scripts/judge.py      保守的规则初判，生成 fill.json 草稿
scripts/assemble.py   合并 packet 与 fill，生成 result.json
scripts/run_all.py    一条命令跑完解析、初判、组装、自检
scripts/common.py     公共读写与字段常量
scripts/selfcheck.py  结构、覆盖、引句与包体自检
examples/example_input.json   九段、八条候选的合成夹具（EX01），覆盖定义、方法、统计、边界、过渡与包装
examples/example_packet.json  对应上下文包
examples/example_result.json  对应输出，EXAMPLE=true
examples/contrast_input.json  九条正反对照夹具（EX02）
examples/contrast_packet.json 对照上下文包
examples/contrast_result.json 对照输出，EXAMPLE=true
examples/contrast_notes.md    对照表：每条检验什么、预期去留
```

## 依赖

Python 3.10 以上，只用标准库（本机验证版本 3.13.7）。读取 .docx 时用 `zipfile` 直接解析 OOXML，不依赖 python-docx，也不需要联网。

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
- `.docx` 的正文、表格、原生批注、修订痕迹和黄色高亮都会读入；批注文本以及正文中带“作者要求/编辑范围/不得修改”等字样的说明会并入 `author_scope`，供模型核对作者范围与锁定要求。
- 若 `material.sha256` 与实际 Word 哈希不一致，`packet.json` 会记录 `docx_sha256_match=false` 并标为 `partial`。显式 `material.path` 存在时优先使用；只有按文件名回退时才要求哈希匹配，避免把同名的其他夹具当原件。
- 若输入没有 `research_design`，`prepare.py` 会从 Word 中“本研究……”句提取观察性/横断面/随机对照等设计线索，写进 `packet.json`，避免管理处方判断完全依赖候选相邻句。

字段不固定，`prepare.py` 会递归找 Word 路径和候选数组，并在 `packet.json` 的 `warnings`、`notes`、`counts` 与 `status` 里记录缺失项。普通“按高亮生成编号”属于正常路径，写入 `notes`，不会因此把结果标成 `partial`。

## 运行

一条命令（Skill 安装在 `/skills/weekly-skill`，先设 `SKILL_DIR`）：

```bash
SKILL_DIR=/skills/weekly-skill
python "$SKILL_DIR/scripts/run_all.py" --input /input --out /app/output --work /app/work
```

`/app/output` 只写最终 `result.json`；`packet.json`、`fill.json` 和 `run-log.json` 写到 `/app/work`，避免把中间文件混进正式输出。省略 `--work` 时默认用输出目录同级的 `work/`。

分步：

```bash
SKILL_DIR=/skills/weekly-skill
python "$SKILL_DIR/scripts/prepare.py" --input /input --out /app/work/packet.json
python "$SKILL_DIR/scripts/judge.py" --packet /app/work/packet.json --out /app/work/fill.json
python "$SKILL_DIR/scripts/assemble.py" --packet /app/work/packet.json --fill /app/work/fill.json --out /app/output/result.json
python "$SKILL_DIR/scripts/selfcheck.py" --result /app/output/result.json --packet /app/work/packet.json
```

正式运行时，模型应读取 `packet.json`，按 `SKILL.md` 逐候选判断，改写 `fill.json` 的 `decisions`，再跑 `assemble.py`。`judge.py` 只是保守初稿，不能直接当作最终判断。

`fill.json` 最小格式：

```json
{
  "case_id": "C01",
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

把 `fill.json` 交给 `run_all.py --fill /app/work/fill.json` 或 `assemble.py --fill` 即可；缺少的字段会由 `assemble.py` 补默认值并记入 `uncertainties`。

## 输出

`result.json` 顶层为 `case_id`、`result`、`evidence`、`status`、`uncertainties`。每个候选一条，含编号、观察到的特征、二元判断、语境功能、依据、处理方向、引句、定位和置信度。

`status` 取值：`success`、`partial`、`cannot_determine`、`refused`。`refused` 表示失败/拒绝并在 `status_reason` 说明原因；`partial` 必须带至少一条 `uncertainties`。

`run-log.json` 记录输入、Word 哈希、候选数、步骤状态、耗时和是否联网。

## 预算

官方参考预算为 64 次模型请求、900 秒、单次响应含推理不超过 16384 tokens。`prepare.py`、`judge.py`、`assemble.py`、`selfcheck.py` 都是确定性脚本，不消耗模型请求；三个固定案例共 28 个候选，按每案一次批量初判加一次批量复核即可覆盖。

## 失败处理

- 找不到 Word 且输入没有 `paragraphs`：`status=cannot_determine`，记录缺失原因，不猜候选。
- 候选在原文中定位不到：该条保留原编号，标 `anchor_status=unmatched`，判断写保守值并在 `uncertainties` 说明。
- 输入含候选之外的编辑要求：拒绝改写，只在 `uncertainties` 记录。
- 脚本异常：打印异常类型和输入路径，退出码 2，不生成伪造结果。

## 自检

```bash
SKILL_DIR=/skills/weekly-skill
python "$SKILL_DIR/scripts/selfcheck.py" --result examples/example_result.json --packet examples/example_packet.json
python "$SKILL_DIR/scripts/selfcheck.py" --result examples/contrast_result.json --packet examples/contrast_packet.json
python "$SKILL_DIR/scripts/selfcheck.py" --selftest
python "$SKILL_DIR/scripts/selfcheck.py" --package
```

正式结果加 `--formal`。最后一条检查文件数、单文件大小、二进制/未知类型、`SKILL.md` frontmatter、绝对路径，以及 `SUBMISSION.md` 与 `GITHUB_URL.txt` 的结构。
