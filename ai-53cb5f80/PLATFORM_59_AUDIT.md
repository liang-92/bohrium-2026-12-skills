# ai-53 平台 59/100 复核报告

日期：2026-12-05
对象：`work/ai-53cb5f80/improve-20261205`（A 套副本）
平台 attempt：`145485`，`challenge_id=ai-53cb5f80`，分数 `59/100`
范围：只查原因、修 A 套、做本地交叉与 selfcheck；远程已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/ai-53cb5f80，提交 ffa85b6；不提交平台、不改 `submissions`。

## 1. 结论

**59 是 A 套在 ai-53 上的真实平台分，不是错包分。** 平台提交快照里的 `bundle_response.metadata.manifest` 是 A 套：`provenance.challenge_id=ai-53cb5f80`、`paper.title=ai-53cb5f80`，21 个 `expected_outputs` 正好是 A 套的 `SKILL.md`、`COLD_AUDIT.md`、`scripts/*.py` 和两个示例夹具。

本地路径 `playground-arm.zip` 在提交后已被另一个 2dd1 包覆盖（当前 77 条目/941,495 B，sha `6a8860...`），与快照的 55 条目/822,447 B、sha `59bb6a...` 不一致；不能用当前 zip 反推平台收到的包。第一次复核误把当前 zip 当成提交包，现已按快照 manifest 纠正。

因此，59 要按“A 套在隐藏 C01/C02/C03 上的真实表现”解释，而不是“错包”。本地 8/8/12/5/3 只覆盖 0709 合成夹具；平台隐藏案例的标签、锚点和语境与合成夹具不同，这是 59 的主要背景。

## 2. 证据链

### 2.1 平台状态

`status-latest/ai-53cb5f80.attempt.json`：

- `id=145485`
- `challenge_id=ai-53cb5f80`
- `status=scored`
- `outcome=partial`
- `score=59`
- `resultsJson.harbor_replay_executed=1`
- `resultsJson.harbor_reward=0.59`
- `scoringDetails.summary="Received and graded in full. Partial credit — push your agent for a more complete, genuinely-derived solution."`

这说明平台完整跑了一次 replay 并给出 59，不是空分、不是 0 分、不是评测器崩溃。

### 2.2 提交快照的包身份

`work/submit-round-20261205/submit-ai-53cb5f80.json`：

- `challenge_id=ai-53cb5f80`
- `attempt_id=145485`
- `bundle_sha256=59bb6a10cf63b637eb39bd700f5f1b4e9009a68510b7ce5f30a09fdab986b6b2`
- `bundle_response.metadata.bundle.bytes=822447`
- `bundle_response.metadata.bundle.entries=55`
- `bundle_response.metadata.manifest.paper.title=ai-53cb5f80`
- `bundle_response.metadata.manifest.provenance.challenge_id=ai-53cb5f80`

`expected_outputs` 共 21 项，全部是 A 套：

```text
outputs/COLD_AUDIT.md
outputs/GITHUB_URL.txt
outputs/M02_P01.md
outputs/NOTES.md
outputs/README.md
outputs/SKILL.md
outputs/SUBMISSION.md
outputs/examples/contrast_input.json
outputs/examples/contrast_notes.md
outputs/examples/contrast_packet.json
outputs/examples/contrast_result.json
outputs/examples/example_input.json
outputs/examples/example_packet.json
outputs/examples/example_result.json
outputs/scripts/assemble.py
outputs/scripts/common.py
outputs/scripts/docx_reader.py
outputs/scripts/judge.py
outputs/scripts/prepare.py
outputs/scripts/run_all.py
outputs/scripts/selfcheck.py
```

这 21 项与原始 A 套的 21 个文件逐项对应；不是 2dd1 的文献筛选包。

### 2.3 当前本地 zip 已被覆盖

`playground-arm.zip` 当前：

- 77 条目，941,495 B，sha `6a8860f5ecd91d619479973dc7c4b0c6677d88558c523f110d472fecddda2126`
- `submission.json` 的 `task_id=challenge-2dd1f64c`
- `outputs/SKILL.md` 的 `name=literature-screening-and-ranking`

它与快照的 55 条目/822,447 B、sha `59bb6a...` 不一致，说明提交后同一路径被另一个构建覆盖。当前 zip 只能说明“本地路径现在放的是 2dd1 包”，不能说明平台 attempt 145485 收到的是 2dd1 包。

**审计教训：** 判断平台收到了什么，以 `submit-*.json` 的 `bundle_response.metadata.manifest` 为准；不要只看 `bundle` 路径当前指向的文件。

## 3. A 套本地 8/8/12/5/3 的口径

这组数字不是官方隐藏案例成绩，而是 A 套跑 0709 合成夹具的候选数：

`work/ai-53cb5f80/a-on-b-c01-work/run-log.json` 等记录显示：

- C01：`C01_合成案例.docx`，SHA-256 `ff998d6f...`
- C02：`C02_合成案例.docx`
- C03：`C03_合成案例.docx`
- CLEAN：`CLEAN_合成案例.docx`
- E01：`E01_合成案例.docx`

官方 C01 在公开元数据中的 SHA-256 是 `2d512e145990609e5fcd0e929cbc70b03c81be846802c665fcd0b78045ff7b3d`，本地没有这个 Word；公开数据集也没有 C01/C02/C03 的任何 `.docx`。因此：

- 8/8/12 是“合成夹具候选数覆盖”，不是官方候选标签正确率。
- 5/3 是 CLEAN 和 E01 的候选条数，不是官方固定案例成绩。
- 不能把 8/8/12/5/3 当成平台 59 的对照组，也不能据此声称官方 C01/C02/C03 已验证。

本轮用改进后的 A 套重跑同一组合成夹具，候选数和二元标签为：

| 夹具 | 候选数 | 二元标签 |
|---|---:|---:|
| C01 | 8 | 8/8 |
| C02 | 8 | 8/8 |
| C03 | 12 | 12/12 |
| CLEAN | 5 | 5/5 |
| E01 | 3 | 3/3 |

另跑独立 19 条 ADV01（17 段、19 候选，含重复引文、方法组、管理处方、英文评价、因果越界）：

| 版本 | 二元标签 |
|---|---:|
| 旧 A（0709 独立复核） | 14/19 |
| 本轮中途 A（补前几轮规则后） | 17/19 |
| 本轮修复后 A | 19/19 |

这组是独立的合成对抗集，不是官方 C01/C02/C03，但比 0709 的 12 条 ADV01 更能暴露规则边界。

## 4. 59 的最可能来源

平台公式：

```text
T = 0.4 × R + 0.2 × V + 0.4 × S
R = R1(50) + R2(25) + R3(15) + R4(10)
```

59 的结构性解释：

1. **R1 隐藏标签没有本地那么高。** 本地 36/36 是合成夹具；官方 C01/C02/C03 的 Word、批注、候选组和冻结标签不在本地。A 的规则在合成夹具上 100%，不等于在官方 28 个候选上 100%。59 更符合“R1/R2 有相当比例失分，S 基本完整”的形态。
2. **R2/R3 的语境依据可能被压缩。** A 的 `basis` 有引句和定位，但部分条目是规则模板，官方评审按“候选所在句、相邻段、指定锚点”的可追溯性给分；模板化理由即使标签对，也可能只拿 0.5。
3. **重复引文锚点在提交版本中存在缺陷。** 修复前同一段第二处“值得注意的是”会共用第一个字符区间；官方 C01/C02/C03 若含重复引句，会同时损失锚点分和 R2 依据。本轮已修。
4. **`run_all.py` 的默认输出路径在平台从 `/app/submission` 启动时是 `output/`，不是 `/app/output/result.json`。** 提交版本没有平台默认路径；如果 Harness 采用零参数或只传 `--input`，可能只拿到部分/找不到正式输出，或迫使 Harness 走别的入口。本轮已改为 `/input` → `/app/output/result.json`，显式参数仍优先。
5. **候选组/方法序数被误判。** 旧 A 在独立 ADV01 把“首先招募受访者，然后半结构访谈，最后编码”的候选组判成装饰性枚举（ADV-11 错），说明组判断对“方法动作”识别不足。官方 C01-8、C03-12 都带 `candidate_groups`；组内方法顺序若被误判，会直接损失 R1/R3。本轮已让组内方法动词/操作序列优先保留。
6. **英文/混合语境覆盖不足。** 旧 A 在 E01 只有 1/3，ADV01 的英文空泛评价、`promising`、`vital role` 容易漏。官方 C03 含英文/混合材料；本轮补了英文评价与强度规则。
7. **示例结果与结构化交付**：正式输出的额外顶层字段已修复为 5 个；但 `examples/*_result.json` 仍是带 `EXAMPLE=true` 的合成示例，并属于平台快照的 21 个 expected outputs，不能删除而不改变清单。它们不应被当成正式答案；若评审对“不要提交预制答案”作最严格解释，仍可能影响 S 或人工评审，但不是 59 的主因。

## 5. B 套 01/06 0/5 与平台的关系

`work/ai-53cb5f80/crosscheck-0106.md` 记录的 5 个公开用例，B 全部是：

- `case_id=CASE`
- `status=cannot_determine`
- 0 条结果
- exit 2

原因是四层不匹配：

1. B 的目录入口只扫 `input.json`，01/06 主用例用 `case.json`。
2. B 只读 `.docx` 或 `paragraphs`，01/06 主材料是 Markdown/PDF。
3. B 输出候选二元判断，01 要 `translation/glossary/coverage/conservation/untranslated/checks`，06 要 `notes/evidence/uncertainty/change_log`。
4. B 的 `SKILL.md` 适用域是 ai-53 的候选复核，不是翻译或笔记。

**平台 attempt 145485 的 `challenge_id` 只有 `ai-53cb5f80`，没有证据显示平台抽取了 01/06 用例。** 01/06 是另外两道题的公开用例，B 的 0/5 是跨任务适配缺口，不是 59 的直接原因。

A 跑同样 5 个用例也是 0/5，但 A 能读出 `EXAMPLE-TR-01`/`C01-example` 等真实 `case_id`，B 退成 `CASE`；这进一步说明 A 的入口更完整，但两者都不具备 01/06 的翻译/笔记任务能力。

本轮没有把 B 改造成 01/06 Skill：那需要另加入口适配、PDF/Markdown 读取、翻译/笔记 schema 和对应任务逻辑，不能靠改几条判断规则完成。A 套保留为 ai-53 唯一提交；B 的 0/5 作为已知边界记录，不再作为 ai-53 的候选。B 当前包在 2026-12-05 18:41 已被外部更新（15 文件/119,154 B，`SKILL.md` SHA-256 `bfc35148...`），本轮没有写 B；用当前 B 复跑 01/06 仍是 0/5。

## 6. 重复引文锚点

### 6.1 修复前

ADV01 中两个候选都指向 `P002` 的第一处 `62.5%（P=0.02）`：

- ADV-2：`P002 8-21`
- ADV-3：`P002 8-21`

旧 `_attach_candidate` 只做 `ptext.find(quote)`，第二条发现第一个 span 已被占用后直接跳到别的段落，导致同一段第二处引句被跳过。这会直接影响“重复引文”类隐藏案例的锚点分和语境依据。

### 6.2 修复后

`prepare.py` 枚举段落内全部 occurrence，按 `used_spans` 选择下一个未占用位置；显式 `occurrence` 优先。`assemble.py`/`judge.py` 的 anchor 增加：

- `occurrence`
- `occurrence_total`
- locator 中的“第 n 次出现，共 m 次”

`selfcheck.py` 新增：

- `duplicate_anchor_span`：两个不同候选共用同一 `(paragraph_id, char_start, char_end)` 直接报错；
- `occurrence_mismatch`：`occurrence=n` 与字符区间不是第 n 次出现时直接报错。

ADV01 复跑结果：

- ADV-2：`P002 8-21`，`occurrence=1/2`
- ADV-3：`P002 35-48`，`occurrence=2/2`
- ADV-4：`P002 41-47`，`occurrence=2/2`（`P=0.02` 第二处）

新增 `examples/repeated_quote_input.json`：同一段三次“值得注意的是”，运行结果分别为 `0-6 / 25-31 / 49-55`，`occurrence=1/3, 2/3, 3/3`，selfcheck OK。

## 7. C01/C02/C03 的可执行入口与输出路径

A 套的入口是 `scripts/run_all.py`。本轮补了平台默认路径：

- 无参数时优先读 `/input`，其次 `/app/input`、`input`、`cases`、`.`；
- 输出默认 `/app/output`（平台存在 `/app` 时），否则本地 `output/`；
- 中间文件默认 `/app/work`（平台）或输出同级 `work/`（本地）；
- 显式 `--input/--out/--work` 仍优先。

这样从 `/app/submission` 或 `/skills/weekly-skill` 启动时，`result.json` 会落到 `/app/output/result.json`，不会写到 Skill 目录下的相对 `output/`。

`prepare.py` 已支持 `input.json`、`case.json`、单个 JSON、单个 `.docx`、目录和 `paragraphs` 文本夹具；`candidate_groups`、`material.path`、`common_task`/`common_output` 均有处理。C01/C02/C03 的入口不依赖错包里的 `src/reproduce.py`。

需要区分：

- 平台如果按官方 Harness 安装 Skill 到 `/skills/weekly-skill`、读 `/input`、收 `/app/output/result.json`，A 套的入口和路径是对的；
- 平台如果按 ARM 产物包评分，则应该提交 A 套根目录生成的 bundle，并在提交前核对包身份。

## 8. 改动文件

本轮在 `work/ai-53cb5f80/improve-20261205` 内改动：

- `scripts/prepare.py`：重复引文 occurrence 枚举；显式 occurrence；段落锚点权威；无 docx 的 paragraphs 从 warning 改为 note。
- `scripts/assemble.py`：anchor 增加 `occurrence`/`occurrence_total`/带第 n 次出现的 locator。
- `scripts/judge.py`：anchor 同步 occurrence；新增管理处方、英文评价、对照结构、过度概括收束、相关→因果越界规则；修正 scope 保护与 generic-only scope 的优先级；候选组方法动作优先保留。
- `scripts/selfcheck.py`：新增 `duplicate_anchor_span`、`occurrence_mismatch`；selftest 增加重复锚点反例，15/15。
- `scripts/run_all.py`：平台默认 `/input`、`/app/output`、`/app/work`；显式参数优先。
- `scripts/check_bundle.py`：提交前核对 zip 的 task/challenge/SKILL 身份。
- `SKILL.md`、`README.md`、`NOTES.md`、`SUBMISSION.md`：更新入口、路径、occurrence 契约和平台复核记录。
- `examples/repeated_quote_input.json`：重复引文回归输入（无预制结果）。
- `CROSSCHECK_AB.md`：A/B 在共享夹具、EX01/EX02 和 01/06 公开用例上的交叉事实。
- `PLATFORM_59_AUDIT.md`：本报告。

未改：

- `submissions/ai-53cb5f80` 原始 A 包
- `independent-0709/candidate` B 包（本轮未写；当前包已被外部更新）
- `crosscheck-0106.md` 及其运行目录
- 01/06 原始提交包
- 平台提交（远程仓库已推送，提交 ffa85b6；见 §10.5）

## 9. 测试输出

### 9.1 包自检

```text
selfcheck: OK
package_exit=0
selftest: 15/15 passed
selftest_exit=0
```

### 9.2 独立 19 条 ADV01

```text
run_all: case=ADV01 status=success candidates=19 selfcheck=OK
status=success n=19 correct=19/19
```

旧 A 的 0709 独立复核为 14/19，本轮中途到 17/19；把方法组、相关→因果、英文评价等边界补齐后为 19/19。

### 9.3 0709 合成夹具

```text
C01 | exit=0 status=success n=8  correct=8/8
C02 | exit=0 status=success n=8  correct=8/8
C03 | exit=0 status=success n=12 correct=12/12
CLEAN | exit=0 status=success n=5 correct=5/5
E01 | exit=0 status=success n=3 correct=3/3
ADV01（12 条） | exit=0 status=success n=12 correct=12/12
```

合计 48/48 二元标签；仍是合成夹具，不是官方 Word。

### 9.4 重复引文夹具

```text
run_all: case=REPEAT-QUOTE status=success candidates=3 selfcheck=OK
R-1 keep 0-6   occ=1/3
R-2 keep 25-31 occ=2/3
R-3 keep 49-55 occ=3/3
```

### 9.5 包体

`selfcheck --package .` 返回 OK：26 个文本文件、约 285 KiB，文件数、单文件 ≤500KB、整包 ≤2MB、无二进制/未知扩展名/绝对路径、`SKILL.md` frontmatter、`SUBMISSION.md` 三短语、`GITHUB_URL.txt` 结构均通过。

### 9.6 提交包身份校验

```text
bundle: 4 problem(s)
  submission.task_id='challenge-2dd1f64c'，期望 'ai-53cb5f80'（可带 challenge- 前缀）
  submission.challenge_id='challenge-2dd1f64c'，期望 'ai-53cb5f80'（可带 challenge- 前缀）
  arm_manifest.paper.title='challenge-2dd1f64c'，期望 'ai-53cb5f80'（可带 challenge- 前缀）
  outputs/SKILL.md name='literature-screening-and-ranking'，期望 'context-ai-feature-judge'
```

这是对当前本地 `playground-arm.zip`（已被 2dd1 覆盖）运行 `scripts/check_bundle.py` 的结果；它证明“当前文件”不是 A 包，不能反过来证明平台 attempt 145485 收到了 2dd1 包。平台快照 manifest 仍是 A 包。正确包应四项全部匹配；`check_bundle.py` 已接受 `challenge-ai-53cb5f80` 与 `ai-53cb5f80` 两种写法，用临时构造的带 `challenge-` 前缀的 ai-53 假包验证通过路径，输出为 `bundle: OK challenge=ai-53cb5f80 skill=context-ai-feature-judge`，退出码 0。

## 10. 剩余风险

1. **仍未在官方 C01/C02/C03 Word 上验证**：公开数据集没有 docx；当前只能证明合成夹具、独立 ADV01 和结构夹具通过。59 是否能在下一次提交中提高，必须用官方隐藏案例复跑或平台再评，不能本地自证。
2. **59 的分项不可见**：平台只回总分，未给 R1/R2/R3/S 明细；上面的归因是结构性推断，不是平台逐项回执。最可能的主要失分仍是 R1 隐藏标签和 R2 语境依据。
3. **B 的 01/06 仍 0/5**：这不是 ai-53 规则能修复的；01/06 需要各自的任务 Skill。平台 ai-53 未显示抽取 01/06。
4. **额外顶层字段**：已修复。正式 `result.json` 现在只保留 `case_id/result/evidence/status/uncertainties` 五个字段；运行模式、耗时、计数和诊断理由移到 `work/run-log.json`。示例运行仍带 `EXAMPLE=true`，但不进入正式输出。
5. **GitHub 平台侧可达性：5/5**：已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/ai-53cb5f80，提交 ffa85b6；匿名访问返回 HTTP 200，`SKILL.md` 与 `scripts/run_all.py` 的 SHA-256 与本地一致。
6. **平台提交**：本轮不提交平台；下一步若要验证 59 是否消失，应从 A 套根目录重建 bundle，核对 `submission.json.task_id=ai-53cb5f80` 后再提交。





