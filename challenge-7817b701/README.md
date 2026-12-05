# 边界识别与任务切换 Skill

多轮科研写作里，每一轮先判清“这一轮让你做什么”，再动笔。本包提供一个入口说明、四个脚本和一套回归样例。

## 快速使用

单轮：

```bash
python3 scripts/boundary.py plan --request "把最初 source.txt 的 P02 完整忠实地译成英文" --attachment source.txt
```

整案（示例）：

```bash
python3 scripts/boundary.py plan --input examples/C03/input.json --out work/c03-plans.json
```

输出一行即五项决策（复合件另带形态）：

```
C03/C03-T3 ready | 动作=faithful_translation | 对象=source.txt(source) | 版本=original | 范围=P02 | 语言=en | 交付=1 D1:faithful_translation/P02 | 形态=single
```

交付前自检：

```bash
python3 scripts/guard.py check --text answer.md --source examples/C03/materials/source.txt \
    --mode faithful_translation --scope P02 --target en
```

包体自检：

```bash
python3 scripts/selfcheck.py
```

## 目录

```
SKILL.md                     入口：触发条件、五问、判定规则、执行流程
SUBMISSION.md                提交说明（好任务/好作品/好效果）
scripts/boundary.py          逐轮规划器：动作/对象/版本/范围/交付
scripts/read_material.py     运行时读取 docx/txt 材料（纯标准库）
scripts/guard.py             交付前边界自检
scripts/selfcheck.py         包体 + 三案例 + 守卫回归
references/turn-contract.md  完整判定表与正误示例
references/response-patterns.md 各动作的交付写法
examples/C01-C03             自编合成回归样例（非官方输入）
environment/resources.yaml   运行声明
```

## 设计要点

- **动作由本轮用途决定，不由上一轮决定。** 上一轮清稿，本轮翻译仍按忠实处理。
- **否定从句不产生动作。** “不要改原文，也不要翻译整段”不会排进编辑或翻译。
- **同一轮多用途按需分件。** A 供核对、B 供投稿时各自独立从同一版本出发；若是一封答复，可在同一主响应里分块，不机械拆文件。
- **版本锁定。** “最初/原稿”锁 v1，“编辑刚发/editor-source-v2”锁 v2，数字不得回流。
- **范围最小化。** 首句就是首句；未授权部分原样保留。
- **该问才问。** 对象或用途不唯一时只问一个问题，不先交猜测稿。

## 约束

- 只用 Python 标准库，不联网，不写死本机路径。
- 包内全为 UTF-8 文本：无 pdf/docx/zip/图片。
- 文件数 ≤50、单文件 ≤500 KB、整包 ≤2 MB。
- 示例为自编合成材料，只用于回归，不代表官方测试集。

## 验证

见 `SUBMISSION.md` 的“好效果”一节与 `NOTES.md` 的原始输出记录。



