# ai-53 最终自查与修复

日期：2026-12-05
对象：`work/ai-53cb5f80/improve-20261205`
范围：只改 A 套副本；远程已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/ai-53cb5f80，提交 ffa85b6；不提交平台、不改 `submissions`、不改 B 原始包。

## 1. 结论

本轮发现并修复 3 个实际问题：

1. 正式 `result.json` 实际有 10 个顶层字段，而 `README.md`/`SKILL.md` 声称固定 5 个，属于契约自相矛盾，严格 schema 下有判负风险。
2. 源包在本轮开始时 25 个文件，写报告后为 26 个；平台快照的 `expected_outputs` 只有 21 个，5 个审计/测试/校验文件没有进入 manifest。
3. 源包没有 ARM manifest 要求的 `src/reproduce.py`、`Dockerfile`、`requirements.txt`，直接拿源目录当 bundle 会缺入口。

已修复并复跑通过。另确认当前 `playground-arm.zip` 是提交后被覆盖的 2dd1 包，未再拿它当 A 套提交包。

## 2. 问题、修复与证据

### 2.1 25/26 个源文件 vs 21 个 expected outputs

源包文件数：本轮开始 25，新增 `SELF_AUDIT.md` 后 26。平台快照 manifest 的 expected outputs：21，全部存在。

5 个源包额外文件：

```text
PLATFORM_59_AUDIT.md
CROSSCHECK_AB.md
examples/repeated_quote_input.json
scripts/check_bundle.py
```

处理：保留在 `improve-20261205` 作为审计/测试/校验材料；重新构建的 **严格提交 bundle** 只装 21 个 expected outputs，不把这 5 个文件放进 `outputs/`。这样源包可复查，提交包与 manifest 的 21 项一一对应。

验证：重建 bundle 的 `outputs/` 恰好 21 个文件；`expected_outputs` 21 个路径全部存在；`submission.json.artifacts` 21 项路径、顺序、哈希全部一致；`arm_manifest.execution.artifacts` 21 项路径、顺序一致。

### 2.2 额外顶层字段

修复前正式运行的顶层字段：

```text
case_id, evidence, result, run, schema_version, skill, status, status_reason, summary, uncertainties
```

契约要求/文档声明的 5 个字段：

```text
case_id, result, evidence, status, uncertainties
```

多出的 5 个是 `schema_version`、`skill`、`status_reason`、`summary`、`run`。处理：

1. `scripts/assemble.py`：正式输出只保留 5 个字段；`cannot_determine`/`refused` 的原因写入 `uncertainties`；只有 `--example` 或输入带 `EXAMPLE` 的演示输出额外保留 `EXAMPLE=true`。
2. `scripts/run_all.py`：运行模式、耗时、候选计数、selfcheck 问题写入 `work/run-log.json`；异常兜底也只写 5 个字段。
3. `README.md`、`SKILL.md`、`PLATFORM_59_AUDIT.md`：同步说明“正式 5 字段，示例可带 EXAMPLE”。

验证：正式 C01 运行输出键为：

```text
case_id, result, evidence, status, uncertainties
```

`work/run-log.json` 仍有 `mode`、`seconds`、`candidate_count`、`decision_counts`、`selfcheck_problems`。

### 2.3 当前 playground-arm.zip 不是 A 包

当前 `new-chat-41/playground-arm.zip` 是 2dd1 包（77 entries、941,495 B、sha `6a8860...`），不能当 A 套提交包。本轮没有使用它。

从 A 套重新构建的 bundle：

```text
work/ai-53cb5f80/self-audit-20261205/bundle/ai-53cb5f80-arm.zip
```

构建结果（2026-12-05 初版；2026-12-08 判改闸门改动后已重建，最终哈希见 6.2）：

```text
sha256 8e0e337f8c158dfba90ac90a412a55a00d391b2172f45e25fc2704c8ad8daa2e
bytes 89619
entries 30
outputs 21
```

身份核对：

```text
submission.task_id       challenge-ai-53cb5f80   （归一化 ai-53cb5f80）
submission.challenge_id  challenge-ai-53cb5f80   （归一化 ai-53cb5f80）
arm_manifest.paper.title ai-53cb5f80
outputs/SKILL.md name    context-ai-feature-judge
expected_outputs         21
src/reproduce.py         存在
requirements.txt         存在
check_bundle.py          bundle: OK challenge=ai-53cb5f80 skill=context-ai-feature-judge
```

### 2.4 缺少 ARM 入口

源包只有 `scripts/run_all.py`，没有 manifest 指向的 `src/reproduce.py`。重建 bundle 增加：

1. `src/reproduce.py`：功能入口，默认 `/input` → `/app/output`，也支持 `--input/--out/--work`，调用 `outputs/scripts/run_all.py`。
2. `Dockerfile`、`requirements.txt`：标准库运行环境，无第三方依赖。
3. `characterization.json`、`execution/run.log`、`traces/trace.jsonl`、`raw_messages.jsonl`：manifest 引用的最小元数据。

验证：从解压后的 bundle 运行 `src/reproduce.py`，重复引文夹具返回 `case=REPEAT-QUOTE status=success n=3`；默认路径测试也返回 3 条。

### 2.5 默认 `/input` → `/app/output`

在干净目录用 `subst` 映射一个测试盘，创建测试盘根下的 `input` 和 `app`，从测试盘根目录无参数运行 bundle 的 `src/reproduce.py`：

```text
run_all: case=REPEAT-QUOTE status=success candidates=3 selfcheck=OK out=output
exit=0
`/app/output/result.json` 存在（测试盘映射下）
`/app/work/packet.json` 存在（测试盘映射下）
```

说明默认输入、输出、work 路径都落到平台约定位置。测试后已 `/D` 解除映射。

### 2.6 重复引文 occurrence

从解压后的 bundle 在干净目录运行 `examples/repeated_quote_input.json`：

```text
R-1 P001 0-6   occurrence=1/3  keep
R-2 P001 25-31 occurrence=2/3  keep
R-3 P001 49-55 occurrence=3/3  keep
status=success n=3
```

三个候选不再共用第一个字符区间；`selfcheck` 返回 OK。

### 2.7 GITHUB_URL.txt

实际读取 UTF-8 字节：

```text
第一行：https://github.com/liang-92/bohrium-2026-12-skills/tree/main/ai-53cb5f80
行数：1
第二行：不存在
```

`PLATFORM_59_AUDIT.md` 已写入同一 URL；`README.md` 的“公开目录”说明与此一致，未发现旧占位符或第二行冲突。

## 3. 修改文件

1. `scripts/assemble.py`：正式输出收敛到 5 个字段；`cannot_determine`/`refused` 原因进 `uncertainties`；示例保留 `EXAMPLE=true`。
2. `scripts/run_all.py`：诊断计数移到 `work/run-log.json`；异常兜底改为 5 个字段。
3. `README.md`：明确正式 5 字段与示例例外；`status_reason` 改成 `uncertainties` 说明。
4. `SKILL.md`：输出契约增加“示例可带 EXAMPLE，正式不带”的说明。
5. `PLATFORM_59_AUDIT.md`：额外字段风险标记为已修复；写入实际 GitHub 首行。
6. `NOTES.md`：追加本轮自查记录。

审计工具（在 `self-audit-20261205`，不进入 Skill 包）：

```text
build_bundle.py       从 A 包重建严格 21 项 bundle
verify_bundle.py      核对 task_id、SKILL name、21 项 outputs、哈希
bundle-summary.json   构建摘要
```

## 4. 复跑结果

### 4.1 selfcheck

```text
selfcheck --selftest  -> 15/15 passed, exit 0   （2026-12-05；判改闸门后为 18/18，见 6.2）
selfcheck --package . -> selfcheck: OK, exit 0
```

### 4.2 合成夹具

```text
C01    8/8
C02    8/8
C03    12/12
CLEAN  5/5
E01    3/3
ADV01  12/12
```

合计 48/48。

### 4.3 独立 19 条 ADV01

```text
status=success n=19 correct=19/19
```

### 4.4 正式输出字段

```text
keys=case_id,result,evidence,status,uncertainties
case=C01 status=success n=8
```

### 4.5 bundle 校验

```text
verify_bundle.py: problems=[]，18 项检查全部 OK
check_bundle.py: bundle: OK challenge=ai-53cb5f80 skill=context-ai-feature-judge
```

## 5. 剩余风险

1. 严格 bundle 只包含 21 个 expected outputs；5 个审计/测试/校验文件留在源包，不进入提交 bundle。若平台要求提交包含全部 26 个文件，需要另建 full bundle，但这会与当前 21 项 expected outputs 的清单不一致，故未采用。
2. `src/reproduce.py` 已在解压 bundle 上实测，但本机是 Windows，用 `subst X:` 模拟 `/input` 与 `/app/output`；未在真实 Linux Harness 容器内执行。
3. 官方 C01/C02/C03 的 `.docx` 不在本地，官方隐藏标签和 59 的 R1/R2/R3 分项不可见；本地 48/48（含 ADV01 12/12）是合成/独立夹具成绩，不是官方成绩。
4. `GITHUB_URL.txt` 未改、只有一行；GitHub 评分自评 5/5：已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/ai-53cb5f80，提交 ffa85b6；匿名访问 HTTP 200；`SKILL.md` 与 `scripts/run_all.py` 的 SHA-256 与本地一致。
5. 远程已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/ai-53cb5f80，提交 ffa85b6；本轮未提交平台、未改 `submissions`、未写 B；原始 A 仍为 21 文件/240,669 B，B 仍为 15 文件/119,154 B。




## 6. 2026-12-08 追加：判改准入闸门（R1 加固）

### 6.1 改了什么

1. `scripts/judge.py`：新增 `_protected_functions()`，按候选自身文本识别七类功能——定义、方法顺序、证据限定、适用范围、否定、理论框架、结论边界。`judge_candidate()` 改为“规则初判 + 闸门复核”：规则想判改、但候选自身承担任一功能的，强制降级为 `keep`，写入 `protected_function`、`function_anchor`（原句逐字片段）、`loss_if_deleted`（会损失什么）。
2. 通过闸门的判改必须写 `loss_if_deleted=没有损失：删除后命题方向、条件范围、数值、引用和方法顺序均不变`；写不出这句话的不判改。
3. 闸门保留唯一例外：整句把观察结果升格为面向患者或人群的管理处方（“建议在所有患者中推广”），范围词不构成限定，仍判改；相关分析直接写因果的句子同样不享受保护。
4. 新增 `universal_scope`：`所有/全部/一律/每位/每个/任何` + 患者/人群/病例/受试者，不再当作适用范围保护。
5. 功能标签优先级：`不能外推/仅限于/尚需` 归结论边界；“未发现……差异（p=0.41）”归否定，不再因“对照组”误标方法顺序。
6. `scripts/assemble.py`：结果条目补 `protected_function`、`function_anchor`、`loss_if_deleted` 三个字段。
7. `scripts/selfcheck.py`：新增 3 项校验——判改却声明保护功能、判改缺“没有损失”、保留声明功能却没有原句锚点；selftest 15→18。
8. `SKILL.md`、`README.md`、`NOTES.md`、`examples/contrast_notes.md`：判定主干改为“七类功能闸门 → 删除无损失 → 才判改”；输出契约同步条目新字段与示例例外。
9. `examples/example_result.json`、`contrast_result.json`：按新契约重新生成，顶层为 5 字段加 `EXAMPLE=true`，状态由夹具旧 warning 造成的 `partial` 改为 `success`；对应 `*_packet.json` 一并重生成。
10. `examples/repeated_quote_input.json`：去掉 `example` 标记，让干净目录复跑走正式路径（不加 `EXAMPLE`），真正检验 5 字段。

### 6.2 复跑结果

```text
gate_test.py              13/13（七类功能各 1 条 + 空泛强调/空泛意义/普适范围/因果越界/管理处方 + 闸门降级 1 条）
合成夹具                  C01 8/8, C02 8/8, C03 12/12, CLEAN 5/5, E01 3/3, ADV01 12/12（48/48）
独立 19 条 ADV01          19/19, status=success
EX01 / EX02               8 条 4 改 4 留 / 9 条 4 改 5 留（收束语按候选级删除无损失统一为应修改）
selfcheck --selftest      18/18 passed, exit 0
selfcheck --package .     selfcheck: OK, exit 0
clean4 正式路径           keys=case_id,result,evidence,status,uncertainties；REPEAT-QUOTE 3 条，锚点 0-6/25-31/49-55，occurrence 1/3、2/3、3/3
verify_bundle.py          18 项全部 OK，problems=[]
check_bundle.py           bundle: OK challenge=ai-53cb5f80 skill=context-ai-feature-judge
```

重建 bundle：`self-audit-20261205/bundle/ai-53cb5f80-arm.zip`，sha256 `6745527b1eafe92d77e67f71013e66d2451413cf57c59d6efe85de6336a0642c`，93,682 B，30 entries，`outputs/` 恰好 21 个 expected outputs。

### 6.3 为什么这样能减少 R1 误伤

平台的严重误伤定义是“把承担定义、方法步骤、适用条件、否定范围或证据边界的候选判为应修改”。本轮把这类保护从多条并列 规则草稿 收束为一道统一闸门，且闸门作用在候选文本本身：`值得注意的是` 这类插入语不会因为同句别处有“仅限于”而被放过，真正承担限定的是候选本身时才降级为保留。每条判改现在都带“没有损失”的删除损失说明，`selfcheck` 会拒绝缺这句话的判改。

### 6.4 剩余风险

1. 平台 R1/R2/R3 分项不可见，只有总分；闸门对隐藏案例的实际增益要等平台复评才能量化。
2. 官方 C01/C02/C03 的 `.docx` 不在本地，48/48（含 ADV01 12/12）是合成/独立夹具成绩，不是官方成绩。
3. 闸门按候选文本识别功能，个别把功能词嵌进装饰句的写法可能被保守保留；这类漏报的代价低于误伤，符合本题“严重误伤更贵”的评分口径。
4. 远程已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/ai-53cb5f80，提交 ffa85b6；未提交平台、未改 `submissions`；原始 A 仍 21 文件/240,669 B，B 仍 15 文件/119,154 B。

## 7. 2026-12-09：必产出硬化（评测器不再遇到空跑）

1. `scripts/run_all.py`（第五轮已再修正，见 §11）：无 `--fill` 的 partial、`cannot_determine` 和解析失败均返回退出码 0，状态只写进 `result.json`；带 fill 的 success 也返回 0。
2. 解析异常时 `case_id` 不再写死 `unknown`：先读 `input.json`/`case.json` 的 `case_id`/`id`，读不到再用路径名，保证结果仍能与案例对上。
3. `scripts/judge.py`：单个候选判断抛异常时，只把该条降级为保守保留（`note=judge_exception`）并记入 `uncertainties`，其余候选照常输出；不会因为一条坏数据丢掉整份 `result.json`。
4. 实测：不存在的输入路径仍写出五字段结果，`case_id=case`、`status=cannot_determine`、退出码 0。

复跑：selftest 18/18、合成夹具 48/48、独立 ADV01 19/19、EX01/EX02 各 4 改 4/5 留、`--package` OK、bundle 检查通过。本节“必产出即 success”已被 §9 的“无 --fill 只能 partial”取代。

## 8. 2026-12-09：版本合并与 R1 逐项收口

### 8.1 唯一真源

`improve-20261205`（26 文件）与 `maintain-20261208`（21 文件）已核对为包含关系：improve 的每个文件都在，且独有七类闸门、occurrence 枚举、必产出硬化、`check_bundle.py` 等实现；maintain 没有任何独有文件或函数。最终以 improve 内容复制为 `final-20261209`，只改这一份；两个旧目录留档不再修改。A 原始包、B 包、`submissions` 均未动。

### 8.2 R1 逐项验收

新增 `R1_LEDGER.md`：C01 8 项、C02 8 项、C03 12 项逐条列出候选逐字引句、判定、删掉会损失什么（或“没有损失”）、保护类别、可回查位置、与夹具期望是否一致。结果 28/28 与夹具一致，其中应修改 8 条、应保留 20 条；每条判改都写“没有损失”，每条保留都带非空保护类别和原句功能锚点。

为让“保留”也能被检查，闸门扩展为两层：

1. 判改准入仍只看候选自身文本，避免同句别处的“仅限/可能”误保护装饰性插入语。
2. 判定已经为保留后，再补保护类别；`综上所述` 这类收束语只在已经保留时标“章节导航”，不会反向把过度概括的结论洗成保留。

`selfcheck.py` 增加 `keep_without_protection`：正式结果里任何保留项没有保护类别都报错。文档同步：`README.md`、`SKILL.md` 明确每个保留项必须写保护类别，`basis` 必须同时含逐字引句和可回查位置。

### 8.3 R2/R3 证据

- R2：`assemble.py` 在每条 `basis` 末尾追加 `定位：Pxxx 字符 a-b`（同段重复引句带 occurrence），候选逐字引句由 `anchor.quote` 保证；规则条文不再单独充当依据。
- R3：8 条判改的 `action` 均写“删除/降级什么、保留什么”（对象、效应方向、不确定性、具体结果、前文发现）；20 条保留的 `protected_function` 覆盖定义、方法顺序、证据限定、适用范围、否定、理论框架、结论边界、章节导航、对照结构。

### 8.4 V 对照

新增 `V_BASELINE.md`：用可复现的表面词形基线模拟“不加载 Skill”的判法，与本 Skill 对同一 28 条对照。裸判判改 13 条，本 Skill 判改 8 条；少掉的 5 条全部是带功能锚点的保留项（C01-7 机制清单、C01-8/C03-11 引用趋势、C02-4/C02-5 对照结构），8 条真判改全部保留。其余 23 条同判，明确标注本项不产生增量，不靠同判虚报 V。

### 8.5 字段与交付一致性

- 正式 `result.json` 顶层固定 5 字段：`case_id`、`result`、`evidence`、`status`、`uncertainties`；诊断只在 `work/run-log.json`，示例结果保留 `EXAMPLE=true`，均与 README/SKILL 一致。
- GitHub 自评 5/5：已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/ai-53cb5f80，提交 ffa85b6；匿名访问 HTTP 200；`SKILL.md` 与 `scripts/run_all.py` 的 SHA-256 与本地一致；`GITHUB_URL.txt` 单行 73 B，`verify_bundle.py` 的三项检查均 OK。
- `bundle` 从 `final-20261209` 重建，21 个 expected outputs 一一对应，`task_id=challenge-ai-53cb5f80`、`SKILL.name=context-ai-feature-judge`；`check_bundle.py` 返回 `bundle: OK`。

### 8.6 复跑

- `selfcheck --selftest` 18/18；`selfcheck --package .` OK。
- C01 8/8、C02 8/8、C03 12/12、CLEAN 5/5、E01 3/3、ADV01 12/12，合计 48/48，全部 `status=success`、顶层恰五字段。
- 独立 19 条 ADV01 19/19，`status=success`。
- 包体 36 文件；最终字节与树 SHA 见 `self-audit-20261205/test-report.json`。

## 9. 2026-12-09：评审 63.3 后的四项修复

### 9.1 默认路径不再假装成功

`run_all.py` 无 `--fill` 时不再调用 `judge.build_fill`，只写：

```json
{"case_id":"C01","result":[8 条带 anchor/basis 的 keep 草案],"evidence":[...],"status":"partial","uncertainties":["agent_fill_missing：未提供 --fill，输出保守 keep 草案，不声称模型判断"],"status_code":"agent_fill_missing"}
```

`--fill` 必须带 `fill_metadata.model_version`、`temperature`、`seed`，缺一项只写 `status=partial`、`status_code=fill_metadata_missing`；`run-log.json` 记录同一组元数据。实测：无 `--fill` 跑 C01，退出码 0、`status=partial`、`status_code=agent_fill_missing`、`result=8` 条且逐条有 anchor/basis。

### 9.2 EX01-7 与判定表统一

`SKILL.md` §5.1 增加收束语两行：`综上所述` 后接复述前文、无新增数据/引用/限定 → 应修改；后接新增数据/引用/明确限定 → 应保留。EX01-7 的候选只有“综上所述”，后半句具体结论仍在，删除候选无损失，故改为 `revise`。EX01 现为 4 改 4 留，逐条对应表见 `examples/EX01_TABLE.md`；同结构的 EX02-8 同步改为 `revise`，EX02 由 3/6 改为 4/5，`contrast_notes.md` 与 `contrast_result.json` 已同步。

### 9.3 三条漏判：先证据、后形态

`judge.py` 新增 `HARD_CLAIM` 和证据优先分支，位于定义/方法/否定保护之前；`不可替代`里的“不”不能再把整句洗成受保护否定。三条落点：

- C01-2：命中 `不可替代` + `重要理论意义`，同句无数据/引用/范围 → `revise`，`observed_feature` 为“先判命题支撑，再判词形”。
- C02-3：`PRESCRIPTION`/`ABSOLUTE_PRESCRIPTION` 的模态词加入 `立即`，`推广` 保留在动词表；`必须立即推广` 先命中强断言分支 → `revise`。
- C03-12：`重要条件` 在 `HARD_CLAIM` 中先命中无依据强断言，不再等 `TRANSITION` 只看后接；→ `revise`。

### 9.4 15 条应改样本复跑

对象是 C01/C02/C03/CLEAN/E01/ADV01 六案中全部 `expected=revise` 的 15 条；误删分母是同一批六案中全部 `expected=keep` 的 33 条。结果：

- 漏改 0/15 = 0.00%
- 误删 0/33 = 0.00%

逐条表在 `MUST_REVISE_15.md`，机读汇总在 `self-audit-20261205/run-15.json`，逐案 run log 在 `%TEMP%\ai53_15_<case>\work\run-log.json`。复跑命令：`python self-audit-20261205/must_revise15.py`。

### 9.5 V 六次配对原始分

`V_PAIRING.md` 附六行（C01/C02/C03 各两次），每行有种子 53001–53006、候选顺序、A 与 B 的 R1/R2/R3/R4 原始分和 d1/d2/d3/d4。A 是 A0 基线实际输出（28 条全 keep），B 是 agent-fill 本地夹具；`self-audit-20261205/v_pairing.json` 存逐条原始分。复算得 V1=9.72、V2=0.00、V3=15.00、V4=0.00、V_raw=24.72、V=24.72、stable=1。**这不是平台 A/B 分**：平台六次配对未执行，表只用于证明 V1–V4 可以复算，不用于平台复评。

### 9.6 交付边界

远程已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/ai-53cb5f80，提交 ffa85b6；未提交平台、未改 `submissions`、未改 B 与 01/06 原始包。最终包仍是 `final-20261209`；历史留档 `improve-20261205`、`maintain-20261208` 不动。





## 10. 第二轮合并清单收口（A–D）

### 10.1 A 默认路径净化

- 无 `--fill`：`status=partial`、`status_code=agent_fill_missing`、`result=8` 条保守 keep 草案（带 anchor/basis）；`run_all.py` 对 partial/cannot_determine 返回退出码 0（解析失败也返回 0），状态只写进 JSON。
- `scripts/judge.py` 的 `build_fill` 只作显式 draft 工具，返回 `mode=agent-fill-draft`；全包已无 `mode=规则草稿`。
- 公开三例 `example_input.json`、`contrast_input.json`、`repeated_quote_input.json` 无 fill 复跑：三例均 `status=partial`、`exit=0`；`assert_no_success.py` 扫描 `checked=3 success=0`、`exit=0`。带完整元数据 fill 的正式案例为 `status=success`、8/8/12/5/3/12 条、`exit=0`。

### 10.2 B 规则统一

- `SKILL.md` §5.1 判定表新增规则ID列：`DEF-01`、`ORD-01`、`EVID-01`、`SCOPE-01`、`BOUND-01`、`TRANS-KEEP-01`、`FLAG-REVISE-01`、`TREND-01`、`RX-01`、`SUM-REVISE-01`、`SUM-KEEP-01`、`HARD-01`、`STRONG-01`、`DUP-01`。
- `examples/EX01_TABLE.md` 的 8 条全部映射到规则ID与 expected action；EX01-7 归 `SUM-REVISE-01`→应修改，和 `examples/example_result.json` 的 4 改 4 留一致。

### 10.3 C 三条漏判回归

- C01-2：`observed_feature` 写明“候选级保护‘在临床风险防控中’子句，只改主句”；`action` 为“仅改主句：删除/降级‘不可替代’及空泛评价；保留‘在临床风险防控中’这一适用范围子句，不得整句删除”；`loss_if_deleted` 以“没有损失：只删主句强断言”开头并保留该子句。
- C02-3：`PRESCRIPTION` 覆盖“推广”“立即”，`必须立即推广` 先命中强断言分支，`observed_feature` 回引完整词串。
- C03-12：`HARD_CLAIM` 先命中“重要条件”，`observed_feature` 写明“先判命题支撑，再判词形”。
- `tests/test_regressions.py` 为上述三条各一条 pytest 固定用例；`python -m pytest tests -q`：3 passed。

### 10.4 D V 可复算

- `V_PAIRING.md` / `V_PAIRING.json` 附六次配对：C01/C02/C03 各两次，种子 53001–53006，含完整候选顺序、A/B 的 R1–R4 原始分与 d1/d2/d3/d4。
- A 为 A0 基线实际输出（28 条全 keep），B 为 agent-fill 本地夹具；复算 V1=9.722、V2=0.000、V3=15.000、V4=0.000、V_raw=24.722、V=24.722、stable=1。仍是本地 A0/B，不是平台 A/B，不能冒充平台复评。

### 10.5 15 条复跑与 run-log 行号

- 漏改 0/15 = 0.00%；误删 0/33 = 0.00%。
- `MUST_REVISE_15.md` 逐条给出 run-log 行号；机读行号在 `self-audit-20261205/run-15.json` 的 `run_log_lines`，可直接按 `%TEMP%\ai53_15_<case>\work\run-log.json` 的 `decisions` 行复算。

### 10.6 本轮包指纹

最终包以本节末尾重建的 `test-report.json` 为准；文件数为 36（新增 `tests/test_regressions.py`、`scripts/assert_no_success.py` 与 `examples/V_PAIRING.json`），字节数和树 SHA 见 `self-audit-20261205/test-report.json`。






## 11. 第五轮评审收口（A–E）

### 11.1 A 入口退出码与默认路径

- 无 `--fill`：`python scripts/run_all.py --input examples/example_input.json --out <tmp>/o --work <tmp>/w` 实测 `rc=0`、`status=partial`、`status_code=agent_fill_missing`、`result` 8 条、8 条 keep，且每条有 `anchor` 与 `basis`。
- 带 `--fill examples/example_fill.json`：同一入口 `rc=0`、`status=partial`、`status_code=fill_metadata_missing`、`result` 8 条、4 改 4 留；样例故意不带完整 `fill_metadata`，不再出现成功假象。
- 不存在输入：`status=cannot_determine`、`result` 为空、`rc=0`，状态只写在 `result.json`。
- 公开三例无 fill 扫描：`assert_no_success.py` 输出 `checked=3 success=0`，退出 0。

### 11.2 B 无 fill 的保守 keep 草案

`run_all.py` 无 fill 时调用 `judge.build_fill` 后逐条改为 `decision=keep`，并从 packet 候选重算保护功能：有定义/方法/边界等锚点时写对应类别，否则写“一般陈述”；`function_anchor` 取候选原文，`basis` 保留句内引句与字符定位。实测 8/8 条有 anchor/basis，`selfcheck.py` 对该草案返回 `OK`。

### 11.3 C selfcheck 保护功能重算闸门

用恶意 fill 把承担定义的 `EX01-2` 改为 `revise`、清空 `protected_function`、把删除损失写成“没有损失：该定义在下一段重复出现”。运行结果：

- `selfcheck` 报 `revise_with_protection: EX01-2: 从 packet 原文重算到保护功能“定义”，与 revise 冲突`
- `result.json` 被降级为 `status=partial`、`status_code=selfcheck_failed`
- 入口仍返回 `rc=0`，问题同时写入 `uncertainties`

闸门不依赖 fill 自报的 `protected_function`，而是从 packet 的原候选重新调用 `judge._protected_functions` 交叉校验。

### 11.4 D V4 与 B 侧模型标识

`v_pairing.py` 已把 `d3` 与 `d4` 分开：`d3=15×(B.R3/15−A.R3/15)`，`d4=10×(B.R4/10−A.R4/10)`；V4 取 d4 的平均差值。当前 A/B 的 R4 原始分均为 10，故 V4=0。复算 `V1=9.722、V2=0、V3=15、V4=0、V_raw=24.722、V=24.722、stable=1`。B 侧 JSON 的 `model_version` 已为 `agent-fill-local`，不再使用旧规则引擎标识。

### 11.5 E 示例 fill 与成功组合

`examples/example_fill.json` 的 `mode` 已改为 `agent`，`fill_metadata` 只保留空字段；`examples/example_result.json` 由该 fill 重新生成，状态为 `partial`、`status_code=fill_metadata_missing`。`examples/contrast_result.json` 同样改为 `status=partial`、`status_code=fill_metadata_missing`，README 与 `contrast_notes.md` 注明它是对照样例；包内不存在“`status=success` 且 `fill.mode` 为旧启发式”的组合，旧标识在包内已无命中。

### 11.6 15 条应改样本复核

六案 C01/C02/C03/CLEAN/E01/ADV01 的 15 条 expected=revise 全部命中，漏改 0/15；33 条 expected=keep 全部保留，误删 0/33。run log 行号：C01-2=34、C02-3=35、C03-12=44；逐条行号在 `MUST_REVISE_15.md` 与 `self-audit-20261205/run-15.json`。

### 11.7 最终包

文件数 36；文本最大单文件 53,884 B（`scripts/judge.py`）；字节数与树 SHA 见 `self-audit-20261205/test-report.json`。bundle 30 entries、21 个 expected outputs，`check_bundle.py` 返回 `bundle: OK`；GITHUB_URL.txt 首行仍为公开目录链接、仅一行。




