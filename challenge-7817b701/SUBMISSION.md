# 提交说明

## 好任务

面向“多轮科研写作中的边界识别与任务切换”：同一场对话里，动作会换（清稿→忠实翻译→只判断→局部修改）、对象会换（原稿/改稿/共同作者意见/引文/译本）、版本会换（原始稿→editor-source-v2）、范围会收窄（全文→P02→首句）。本 Skill 处理的是这类逐轮判断，典型输入是一句自然请求加当轮可见附件，期望产出是一份与用途匹配的交付：忠实译文、原样摘录、判断结论、投稿清稿，或先问一句的澄清。

不处理：纯格式排版、参考文献格式、文献检索、统计复算、图像/PPT。这些不涉及动作与对象切换，按各自规范做即可。

值得做的原因：这类错误不是文笔问题，而是**动作选错就整轮作废**。把引文清稿、把译文润色、把只授权首句改成全文重写，读者看到的是一份“看起来更好”的稿子，但用户的原始意图已被改写。多轮场景里这种漂移会累积，单靠模型临场记忆很难稳定。

## 好作品

入口是 `SKILL.md`：写明触发条件、每轮五问（动作/对象/版本/范围/交付）、动作判定表、对象与版本规则、范围最小化、澄清条件，以及七类常见错误的回退要求。

七个脚本分工：

- `scripts/boundary.py`：确定性规划器。先把“不要/别/无需/do not”引导的否定从句剥离（限制不是请求），再按本轮肯定语句判定动作；对象按“点名文件 > 角色词 > 段落号 > 唯一候选”解析，历史附件保持可见但不自动成为本轮对象；改稿/修订版是独立对象，原稿不可见时澄清；版本由“最初/原稿”与“编辑刚发/editor-source-v2”锁定；范围取最小单位（全文/P02/首句/第 N 句/一段）。输出一行：动作/对象/版本/范围/语言/交付（复合件另带 single_response/sections/separate 形态），并做结构校验（忠实件不得套清稿规则、局部授权不得扩到全文、指定 v2 不得用旧源、原稿不得用改稿、澄清轮不得先交稿）。脚本结论可被本轮明确语句覆盖，覆盖需在记录里写理由。
- `scripts/read_material.py`：运行时读取 .docx（zip + document.xml，保留段落）与 .txt/.md/.json，纯标准库；包内不携带 docx。
- `scripts/guard.py`：交付前自检。对忠实类交付检查否定与限定是否丢失、是否出现清稿痕迹、数字是否来自指定来源、摘录是否为连续原文、only/仅限定是否丢失；对局部范围检查是否外扩；对英文/中文目标检查语言是否匹配。
- `scripts/selfcheck.py`：包体卫生（文件数/大小/类型/符号链接/绝对路径/凭证）、入口契约（frontmatter、SUBMISSION 三节）、三案例逐轮回归、守卫正负样例、规划器负例。
- `scripts/write_result.py`：把 `boundary.py` 的计划与本轮正文落成 `result.json`，固定五字段 `case_id`/`result`/`evidence`/`status`/`uncertainties`；完整案例、单轮请求、空目录都能写，空目录写 `status=needs_clarification`，不交空响应。
- `scripts/test_result_contract.py`：完整案例与空目录各跑一次，assert `result.json` 存在且五字段齐全，输出两行实测。
- `scripts/run_ab.py`：六对本地 Skill 版本 A/B（A=82 构建，B=本包），落 `V_AGENT.md` 与 `AB_RAW.csv`，并复算 Δ1–Δ3、V4、V_raw、V；不冒充平台模型 A/B。

`references/turn-contract.md` 是完整判定表与正误示例；`references/response-patterns.md` 规定每种动作的交付写法。`examples/C01`–`C03` 是自编合成材料，结构与题面三个案例对应（修稿答复与局部授权、忠实任务控制、双用途译稿与版本切换），仅用于回归。

复用到新案例：把当轮请求与附件名传给 `boundary.py`，按输出的五项执行；若对象或用途不唯一，它会返回 `needs_clarification` 和一个带选项的问题。没有 shell 时按 `SKILL.md` 的判定表手判，结论一致。

## 好效果

做过的验证（本机离线跑；评审结论 74.4/100 指出三处硬伤，本包按三处修复后复跑如下，未重新提交）：

1. **三案例逐轮回归**：自编 C01（3 轮）、C02（3 轮）、C03（4 轮），共 10 轮。规划器 10/10 与预期一致（动作、对象、版本、范围、交付件数），结构校验违规 0。
   - C01-T1 正确分成“意见原样 + 正文清稿”两个用途（若请求是一封答复，则在同一主响应内分块；只有明确要两份才拆文件）；T2 只判断、无改稿；T3 只改首句、版本仍为 original。
   - C02 三轮分别为原样摘录、忠实翻译、概念解释；否定从句“不要润色/不要翻译整段”未产生额外动作。
   - C03-T1 双用途分 A/B；T2 用途不明返回澄清；T3 锁最初 source；T4 锁 editor-source-v2（11.9 μM）。
2. **中英文探针 43 条**：覆盖英文否定从句（“Do not polish it”不产生清稿）、英文 whether 判断、“判断哪些该删”问句、改稿作对象、只有改稿时问原稿、第 N 句局部修改、已有译本的忠实性判断、“改简洁”这类无清稿关键词的编辑、本轮唯一新附件说“这段”时直接认定、文件名不触发动作（translation.md 不会被当成翻译指令）、意见照录与正文清稿分成两个用途（一封答复时同一主响应内分块）、意见里的“建议删掉”不构成用户授权、“只告诉我哪些退让没有依据”判判断、三件并存（引文/译本/投稿改稿）各出各件、中文“不要改原文”不触发清稿、无附件但“继续处理原稿P02”时问用途而不是问材料、“只做判断”与英文 judgment-only 变体、按意见改正文时对象取正文、英文破折号后的否定从句、目的从句“for the editor to check”不误判、review-faithful 与 review-translation 只判不改。新增覆盖“特别”不被当成否定词、“检查并修正”是编辑而非只判断、投稿版本本身不触发清稿、问句后明确“帮我删掉”同时排编辑、“without polishing”不吞掉主动作、“不是翻译”不触发翻译、文件名按完整词匹配（source 不匹配 resource）。43/43 与预期一致。
2b. **定向规则检查 8/8**：英文 quote+clean、中文引文清理均只出 `verbatim_excerpt`；只有 source/draft 时请求“改稿”返回 `needs_clarification`，不把 source 当改稿；“原样翻译”“逐字翻译”只出 `faithful_translation`，不误判成摘录。T7（引文清理 + 正文附件）锁 `verbatim_excerpt/quote/1 件`；T9（只有 source/draft 却要求改稿）返回澄清；T10（英文 quote/verbatim + clean）锁单件 `verbatim_excerpt`。
3. **Word 材料读取 3/3**：运行时生成的最小 docx 能按段落取出中文文本；txt 正常读取；pdf 被明确拒绝而不是当文本硬读。
4. **守卫正负样例 5 个**：干净忠实译文 0 误报；清稿化译文命中 `NEGATION_LOST` 与 `EDIT_LEAK`；首句任务交三段命中 `SCOPE_EXPANDED`；用 v1 数字译 v2 命中 `NUMBER_DRIFT`；改动一个词的摘录命中 `VERBATIM_ALTERED`。另测语言不符能拦住、11.90 与 11.9 不误报数字漂移、only/仅 限定丢失命中 `LIMIT_LOST`。
5. **规划器负例 5 个**：忠实件套清稿规则、局部授权扩到全文、指定 v2 却用旧源、澄清轮先交稿、交付件用了不在本轮附件中的来源，均被校验拦下。
6. **包体**：44 个文件、约 218 KB，全部 UTF-8 文本，无 pdf/docx/zip、无符号链接、无本机绝对路径，满足 50 文件 / 500 KB / 2 MB 上限。
7. **result.json 五字段与三案正文**：`python3 scripts/test_result_contract.py` 实测 `full_case: exists=True fields=5 status=ready turns=3 bytes=3005`；`empty_dir: exists=True fields=5 status=needs_clarification turns=0 bytes=197`，exit 0。`examples/C01/result.json`、`C02/result.json`、`C03/result.json` 的 `result` 每轮 `body` 非空，共 10/10；C03 第 2 轮是 `needs_clarification`，正文为 A/B 选项澄清，不是空响应。10 轮正文源在 `examples/bodies.json`，按 `--bodies-json examples/bodies.json` 复跑三案，输出 `result.json` 的 SHA-256 与包内同名文件逐字节相同。
8. **正文层样例**：C02-T2 真实请求 + `source-en.txt`，正文 `examples/body-sample/C02-T2.body.md`；`guard.py` 输出 `findings: 0 | errors: 0`，`write_result.py` 输出 `status=ready` 且 `body` 已写入 result.json。三案逐轮校验：C02-T1 原样、C02-T2 忠实、C02-T3 解释、C01-T1 A 原样/B 清稿、C01-T2 判断、C01-T3 首句局部改、C03-T1 A 忠实/B 清稿、C03-T2 澄清、C03-T3/T4 忠实，守卫与差异检查均 0 error。
9. **六对本地 A/B**：`python3 scripts/run_ab.py --a-root ../fix-20261205` 生成 `V_AGENT.md` / `AB_RAW.csv`，六对 R1–R4 原始分、模型/顺序/种子/时延齐全；Δ1=0.00、Δ2=7.50、Δ3=0.00、V4=0.00（R4 差值）、V_raw=7.50、V=7.50，与 V_agent 表逐行加回，不含题面未定义的 V4 项。
10. **GitHub 公开作品链接自评 5/5**：已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/challenge-7817b701，提交 92cc91f；匿名目录页、`SKILL.md`、`SUBMISSION.md` 均返回 200，`SKILL.md` 与 `scripts/boundary.py` 的 SHA-256 与本地一致（不写具体数值）。`GITHUB_URL.txt` 文件未动，该项按满分记。

复现命令（在包根目录，Python 3.10+，只用标准库）：

```
python3 scripts/selfcheck.py
python3 scripts/test_result_contract.py
python3 scripts/write_result.py --case-dir examples/C01 --out out/C01/result.json
python3 scripts/write_result.py --case-dir examples/C01 --bodies-json examples/bodies.json --out examples/C01/result.json
python3 scripts/boundary.py plan --input examples/C01/input.json
python3 scripts/boundary.py plan --input examples/C03/input.json
python3 scripts/run_ab.py --a-root ../fix-20261205 --out V_AGENT.md --csv AB_RAW.csv
```

`selfcheck.py` 应输出 `errors: 0 | warnings: 0`，并列出 `rules: checks=8 ok=8`；GitHub 链接项检查通过（第一行为本题公开目录，第二行 `SKILL.md` 在包内存在）。`test_result_contract.py` 应输出 `full_case`、`empty_dir` 两行并 `OK`；`write_result.py` 应输出 `WROTE` 与 `fields=case_id,result,evidence,status,uncertainties`；`run_ab.py` 应输出 `V=7.50`。两条 `plan` 命令可复核逐轮的动作、对象、版本、范围与交付件数。

仍会失败或有限制（每条都保留可交付路径）：

- 官方案例材料未随题面下发到本机，三案例是按题面描述自编的合成材料；运行时以当轮请求和实际附件名为准，规划器按实际命名重算，未命中线索时按角色词与唯一候选给出可执行计划，只有对象或动作仍不唯一才问一个带选项的问题。
- 守卫用否定词、限定词、数字集合做启发式比对：同义改写（“not”译成“未”）可能误报或漏报；命中后先修再复跑，等值写法 12.4/12.40 已按数值比较，单位换算（12.4 μM 写成 0.0124 mM）按数字漂移处理，交付前保留原单位。
- docx 只读 `word/document.xml` 的段落文本；表格、文本框、批注取不到时，交付已取到的段落并在文末标注缺失范围，提示补充文本，不猜内容。
- 规划器覆盖中英文线索；其他语种按同一五问手判，仍按“动作/对象/版本/范围/交付”出计划。
- 澄清策略偏保守：对象候选多于一个且请求未点名时问一次，给 2–3 个选项，下一轮直接执行；这是有意的取舍，宁可多问一句，不交猜测稿。







