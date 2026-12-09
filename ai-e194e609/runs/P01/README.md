# P01 公开开发案例运行记录

结构化记录见 `attempt-log.json`（输入、配置、命令、返回码、`result=null`、`evidence`、`uncertainties`、`missing`、未运行步骤与原因）。下面是人读版本。

## 状态

未运行。材料缺失，不伪造运行结果。

## M02 字段对照

| 字段 | 记录 |
|---|---|
| 输入 | `P01_公开开发案例.docx`（教育学期刊稿）；期望 SHA-256 `a82d8c8c997433c4412b75629ae0f5e670176261899b09e1a215f74537dc939f`；未获得 |
| 配置 | `language=auto`、`genre=academic`、段首编号正则、`max_targets=9`、`expected_targets=9` |
| 过程 | `playground task download --challenge-id ai-e194e609 --out task-ai` 返回码 1；`challenge.json` 与 `task.md` 下载成功，`datasets/` 为空；`playground data pull --dataset paper2arm-task-ai-e194e609-34be03f4 --version 1` 返回 400 `COMMAND_FAILED`；`bohr auth status` 显示 `logged_in=false`、`vouch_session.status=missing`；`bohr dataset get paper2arm-task-ai-e194e609-34be03f4` 返回 401 `AccessKey is required` |
| 结果 | `null`（未运行，不伪造替换稿或 result.json） |
| 证据 | `challenge.json` 22 KB、`task.md` 20,298 bytes；`datasets/` 为空；错误为无 SDK Vouch 会话；`bohr dataset get` 401 |
| 缺失 | P01 的 `.docx` 原稿与 `input.json` |
| 状态 | `cannot_determine`；`completion=blocked_before_extract` |

## 已尝试的获取路径

1. `work/ai-e194e609/material_full/datasets`：目录存在但为空，没有 P01 的 `.docx` 或 `case.json`。
2. `playground task download --challenge-id ai-e194e609 --out task-ai`：`challenge.json` 和 `task.md` 可下载，`dataset` 需要 `bohr login`，当前环境未登录（`bohr auth status` 为 `logged_in=false`，`vouch_session.status=missing`），`bohr dataset get paper2arm-task-ai-e194e609-34be03f4` 返回 401 `AccessKey is required`，下载失败。
3. `playground data pull --dataset paper2arm-task-ai-e194e609-34be03f4 --version 1`：返回 400 `COMMAND_FAILED`，仍是无 SDK Vouch 会话，未产生任何 dataset 文件。
4. 本地搜索 `P01`、`公开开发案例`：只找到审查报告中的转述，没有原稿文件。

## 未运行的原因

M02 要求用公开开发案例 P01 的真实材料跑“提取 → 改写 → 装配 → 自检”，并输出运行记录。当前没有 P01 原稿，无法诚实产出 9 处改写、逐段核对表和 `result.json`；用合成夹具冒充会违反“不把示例输出冒充正式案例结果”。

## 材料到位后的复现命令

```bash
python3 scripts/run.py --input "<P01目录>" --work "<work>" --out "<out>"
python3 scripts/selfcheck.py --result "<out>/result.json" --targets "<work>/targets.json"
```

预期：`EXTRACT targets=9`（题面 P01 为 9 处；以实际提取为准）、`ASSEMBLE success`、`SUMMARY fail=0`。若目标数不是 9，按实际提取结果记录，不凑段。

## 需要主控提供

- P01 的 `.docx` 原稿，或包含原稿的案例目录；
- P01 的 `case.json`（若有 `case_id`、`output_contract`）；
- 平台对 P01 的预期目标数（题面为 9）和评分口径（若与 C01—C03 不同）。

