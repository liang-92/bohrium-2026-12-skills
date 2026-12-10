# 自测记录与已知风险

## 官网口径（2026-12 单题页）

- 提交入口是 `/app/submission/SKILL.md`；包安装到 `/skills/weekly-skill`，运行时输入在 `/input/...`，输出写到 `/app/output/result.json`。
- 最终输出目录只保留一个 `result.json`；`packet.json`、`fill.json`、`run-log.json` 放 `/app/work`，不要混进输出目录。
- 只收文本：最多 50 个 UTF-8 文本文件，单文件不超过 500 KB，整包不超过 2 MB；不得有二进制、符号链接或绝对路径。
- 模型参考预算：64 次请求、900 秒、单次响应含推理不超过 16384 tokens。
- M01 要交可用 Skill 与真实效果；M02 要交 P01 公开开发案例的实际运行记录；`SUBMISSION.md` 必须有“好任务 / 好作品 / 好效果”三块。
- `GITHUB_URL.txt` 首行写 GitHub 链接；缺失或无效只影响该 5 分项，不阻断其他项。输入缺失或无法安全完成时必须说明缺项和影响，不得编造。

## 构建环境

Windows，Python 3.13.7，仅标准库，无联网。所有测试在本地临时目录运行，未提交平台；远程仓库已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/ai-53cb5f80，提交 ffa85b6。题目录未提供 `case.json`，字段以 `task.md` 和官方 C01/C02/C03 的 `input.json` 实测为准，不假设字段。

## 已做过的验证

1. 合成夹具 `examples/example_input.json`（案例编号 EX01）：9 段、8 个候选，覆盖定义、方法顺序、统计结果、证据限定、否定范围、过渡、评价性包装和共识铺垫。
2. `python scripts/run_all.py --input examples/example_input.json --fill examples/example_fill.json --example --out <tmp>`：退出码 0，8/8 候选有判断，4 条应修改、4 条应保留，结果写入 `examples/example_result.json`，带 `EXAMPLE=true`、`status=partial`、`status_code=fill_metadata_missing`。不带 `--fill` 时写 `status=partial`、`status_code=agent_fill_missing` 和保守 keep 草案，退出 0，不冒充成功。
3. `python scripts/selfcheck.py`：`selfcheck: OK`，字段、覆盖、编号、引句逐字核对全部通过。
4. `python scripts/selfcheck.py --selftest`：18/18 夹具通过，含缺字段、未知编号、重复编号、引句不匹配、basis 缺逐字引句、case_id 不一致、越界改写、状态与不确定性不符、decision_zh 不一致、缺 action、重复锚点、判改却声明保护功能、判改缺删除损失说明、保留声明功能但缺原句锚点等反例。
5. `python scripts/selfcheck.py --package`：文件数、单文件大小、二进制/未知类型、`SKILL.md` frontmatter、绝对路径检查通过。
6. 合成 `.docx`（含黄色 `w:highlight` 与原生批注）：`run_all.py` 返回 `status=success`，高亮候选与组候选字符区间、段落号正确。
7. 降级路径：无高亮的 `.docx` 返回 `cannot_determine`、0 候选、字段齐全；不存在的输入路径返回 `cannot_determine`，写出 `result.json` 后退出码 0（状态只写进 JSON），不抛未处理异常。
8. 对照夹具 `examples/contrast_input.json`（案例编号 EX02）：9 条候选，覆盖无出处趋势、定义、方法顺序、统计、范围边界、空泛评价、管理处方、冗余收束和阴性结果；运行结果 4 条应修改、5 条应保留，`selfcheck.py` 对该结果返回 OK。
9. 编号保真：输入 `C03-01`、`C03-02` 原样保留，不再折叠成 `C03-1`；段落引用 `para-3` 能解析到 `P003`。
10. 输入优先级：JSON 自带 `paragraphs` 时不再被同目录的无关 `.docx` 覆盖；只有显式引用 Word 或没有段落文本时才读同目录 Word。
11. 官方结构夹具：`case_id=C01`、`material.path=materials/C01_固定案例.docx`、`candidate_groups` 含 5 个序数成员、`common_task`/`common_output` 相对路径、Word 原生批注 1 条。4 段、7 个高亮、1 个组，解析为 3 个候选（C01-1、C01-2、C01-3），组只输出一次；批注进入 `author_scope`；`docx_sha256_match=true`；`status=success`。
12. 无候选清单、仅黄色高亮的 C02 形态合成输入：7 个高亮生成 C02-1 至 C02-7，“按高亮生成编号”只写入 `notes`，`status=success`，不再因提示性 warning 误标 `partial`。
13. 候选组去重：同一自然段内 5 个序数高亮由 `candidate_groups` 合并为 1 条；高亮区间落在组跨度内时被过滤，不额外生成 5 条。
14. 包体：36 个文件（字节数与树 SHA 见 `self-audit-20261205/test-report.json`；本轮新增 `examples/V_PAIRING.json` 与第五轮修复后重新统计），无二进制、无未知扩展名、无绝对路径；`SKILL.md` frontmatter 的 `name`/`description` 检查通过。`COLD_AUDIT.md` 记录建包前的五个语境边界，不含官方答案。
15. 材料解析：显式 `material.path` 仍优先；按文件名回退时会校验 `material.sha256`，哈希不符的同名夹具不再被当作原件。官方 C01/C02/C03 输入在缺少 Word 时降到 `cannot_determine`，不输出 P000 伪锚点；只有输入自带 `paragraphs` 时才允许无 Word 的文本夹具继续判。

## 判断规则的回归记录

合成夹具里有一句“值得注意的是，该结果具有重要的理论意义和现实意义。”最初被规则按“理论”关键词判为应保留，属于典型漏报。已改为：出现“具有……意义/价值、填补空白、广阔前景”等评价，且同句没有数字、引用、适用范围、方法或统计信息时，判应修改。复跑后该条改为应修改，其余条目不变。

第二轮对抗又暴露三处误判，已修：

1. “平台经济的快速发展”曾因句中含“算法”被当成方法步骤。方法判断已拆成“顺序词”和“操作动词”两组，并要求方法段或操作线索，主题词如“算法、实验、样本”不再单独触发。
2. “值得注意的是，该研究具有重要的临床意义和广阔的应用前景”曾因“临床”命中适用范围而保留。`SCOPE` 已收窄为“临床适用/实践/试验/人群/样本/指南/剂量/研究/场景”，裸“临床”不再命中。
3. “必须将影像组学纳入所有患者的常规管理”曾因“纳入”被当成方法步骤。管理处方规则已前置，`PRESCRIPTION` 只保留管理、筛查、用药、治疗、防控等动作，“必须采用双人编码”这类方法要求不再误伤。

第三轮加固（输入与包体层）：

1. `case_id` 优先取文件名中的 `C01`/`P01` 标签，避免输入顶层 `id` 是题目编号时污染案例编号；含空格或中文的编号会被规范化。
2. 候选引句允许首尾多出引号、句号等边缘标点，定位后输出仍取原稿切片，保证 `basis` 里的引句逐字可回查。
3. 绝对路径检查从只认 Windows 用户目录扩展到任意盘符路径、macOS 与 Linux 的用户目录，并避开检查器自身源码里的规则字符串。
4. `--package` 增加 `SUBMISSION.md` 三短语、`GITHUB_URL.txt` 首行/第二行/编码/BOM/换行检查。
5. 共识与趋势断言前置到否定保护之前，避免“大量研究表明……不可替代”因“不可”被误判为否定边界而漏报。
6. `DEFINITION` 去掉裸“即”（避免“即使”被当定义），`NEGATION` 去掉单字“不/无”（避免几乎每句都命中否定保护）。
7. `selfcheck.py` 新增“basis 必须含 anchor.quote 逐字引句”与“result.case_id 必须等于 packet.case_id”的校验，当时自测反例合计 12 项，后续扩到 14 项。
8. 候选自带的段落提示可能错位；定位先在提示段内做，失败后回退全篇逐段精确匹配，避免整条误判为 `unmatched`。
9. `THEORY` 收窄为“理论框架/模型/命题/机制”等，避免“理论意义”被当成理论框架；`GENERIC_SIGNIFICANCE` 支持“填补……空白”的长间隔，并要求评价后没有具体对象才判改。
10. `PRESCRIPTION` 排除“相应/响应/适应/对应”中的“应”，要求句中存在患者、人群、生态等管理对象，并只在观察性设计或出现“所有/常规/一律”绝对范围时判改；新增“首次/率先”无依据声明的判改分支。
11. JSON 段落支持 `section`、`bookmarks` 与标题继承；`locator` 支持“paragraph 7 / chars 0-25”这类写法。
12. 新增纳入/排除标准、统计显著性、带单位数值结果的保护分支，避免被空泛评价规则误伤；标题识别支持数字后的空格写法。

第四轮加固（官网口径与 Word 结构）：

1. 按官网公开的 C01/C02/C03 `input.json` 复核字段：`case_id`、`material.path`、`candidate_groups`、`common_task`/`common_output`。`prepare.py` 先按 `input.json`、`resources`、`/app` 等逐级父目录解析 `material.path`，失败再按文件名回退。
2. `candidate_groups` 改为“组只输出一次”：组内 `members` 用于定位和说明，不再逐个生成候选；高亮落在组跨度内时被过滤，避免 C01 从 8 条膨胀到 12 条、C03 从 12 条膨胀到 17 条。
3. `.docx` 解析新增 `word/comments.xml` 与 `w:commentRangeStart`/`w:commentReference`，原生批注进入 `paragraph.comments` 和 `packet.author_scope`，判断上下文也读取批注文本。
4. 新增 `material.sha256` 与实读 Word 哈希的比对；不一致时 `packet.status=partial` 并写入 `docx_sha256_match=false`。
5. 高亮候选编号从两位补零改为不补零（`C01-1` 而非 `C01-01`），与题面示例和官方 `candidate_groups` 的 `C01-8`/`C03-12` 对齐；显式输入的 `C03-01` 仍逐字保留。
6. “候选清单缺失，按黄色高亮生成候选编号”从 `warnings` 移到 `notes`，不再把正常的 C02 高亮路径误标为 `partial`。
7. `--package` 新增 `SKILL.md` frontmatter、未知文本扩展名检查；`GITHUB_URL.txt` 第二行改为“可选相对路径”，不再强制必须是 `SKILL.md`。
8. `selfcheck --selftest` 增加 `decision_zh` 不一致、缺 `action` 两个反例，合计 14 项。
9. `SCOPE` 去掉裸“随访/样本量”，避免把“随机分组，随访 12 周”误判为临床适用范围；方法判断新增 `METHOD_STRONG`，让随机分组、随访、纳入/排除等方法动作能正确归为方法细节。
10. 候选组判断单独成支：组内有实质内容时保留序数层级，只有去掉序数后几乎不剩信息时才按装饰性枚举判改。
11. 新增修订痕迹计数（`w:ins`/`w:del`）和正文“作者要求/编辑范围”提取；`research_design` 为空时从“本研究……”句提取设计线索。

第五轮审计（官网字段反查后的边界修正）：

1. 共识、趋势、新颖性判断改为看候选本身是否携带触发词，不再让同一句里的“越来越多的研究”把“近年来……”候选误标成共识；示例 EX01-1/EX02-1 的特征描述已与候选对齐。
2. 候选组先按 `members` 在所有段落中找覆盖最多的段落，允许组锚点在前一段、成员在后一段；成员缺失或只找到一部分时，`packet.status` 置 `partial` 并写明比例，不再静默按完整组输出。
3. 原始候选清单与 `candidate_groups` 同时存在时，除按组 ID 去重外，也按组跨度过滤组内成员，避免同一成员重复编号。
4. Word 批注部件改为先读 `word/_rels/document.xml.rels` 的 comments 关系，找不到再回退 `word/comments.xml`，兼容 `comments1.xml` 一类命名。
5. 增加“必须/应当 + 所有/全部/常规 + 患者/人群”这类绝对范围处方识别，同时保留“纳入标准/流程图”等方法语义；`必须将影像组学纳入所有患者` 现在判 `revise`，不再被“纳入”误判为方法细节。
6. `w:highlight` 只认 `yellow`/`darkYellow`，不再把绿色等其他用途的高亮当成候选锚点；黄色 `w:shd` 底纹仍保留。
7. `packet.json` 新增 `input_instruction`，保留官方 `input.json` 里“读取正文、表格及原生批注”的本地指令；`common_task`/`common_output` 仍分别落到 `task_instruction`/`output_requirements`，引用存在但读不到时加 warning 并把状态降为 `partial`。
8. `assemble.py` 不再只看 `uncertainties`：候选 `anchor_status!=matched` 会补一条可回查缺口；`packet.status=partial` 但没有 warning 时也会补缺口并保持 `partial`，避免把未定位的候选包装成 `success`。
9. 新增 C01 计数夹具：9 段、12 个黄色高亮（7 个独立候选 + 1 个 5 序数候选组），组只输出一次后得到 8 个候选，`status=success`，3 条应修改、5 条应保留；验证组 ID 保留、独立候选重编号不补零。

## 第六轮（平台 59 复核与重复锚点）

1. 平台 attempt 145485 的 `bundle_response.metadata.manifest` 是 A 套：`provenance.challenge_id=ai-53cb5f80`，21 个 `expected_outputs` 逐项对应 A 的 `SKILL.md`、`COLD_AUDIT.md`、`scripts/*.py` 和两个示例夹具。当前本地 `playground-arm.zip` 已被另一个 2dd1 包覆盖（77 条目/941,495 B，sha `6a8860...`），与快照的 55 条目/822,447 B、sha `59bb6a...` 不一致；第一次复核误把当前 zip 当提交包，现已按快照 manifest 纠正。59 是 A 的真实平台分，不是错包分。
2. 本地 A 的 8/8/12/5/3 来自 0709 的合成夹具（C01/C02/C03/CLEAN/E01），不是官方隐藏案例；`a-on-b-*-work/run-log.json` 记录的 docx 均为合成 `*_合成案例.docx`，哈希也不是官方 C01 的 `2d5128...`。官方 Word 未在本地提供。
3. 重复引句缺陷已修：`_attach_candidate` 不再只 `find` 第一个位置，而是枚举段落内全部 occurrence；同一段第二条“值得注意的是”现在锚到第 2 个字符区间。`assemble`/`judge` 的 anchor 新增 `occurrence`/`occurrence_total`/带“第 n 次出现”的 locator；`selfcheck` 新增 `duplicate_anchor_span` 与 `occurrence_mismatch` 检查。
4. `examples/repeated_quote_input.json`：同一段三次“值得注意的是”，运行后 `R-1/R-2/R-3` 分别锚到 `0-6 / 25-31 / 49-55`，`occurrence=1/3,2/3,3/3`，selfcheck OK。
5. `run_all.py` 增加平台默认路径：无参数时优先读 `/input`，输出 `/app/output/result.json`，中间文件写 `/app/work`；显式 `--input/--out/--work` 仍优先。解决从 `/app/submission` 启动时相对 `output/` 写不到正式目录的问题。
6. `scripts/check_bundle.py` 对当前本地 `playground-arm.zip`（提交后已被 2dd1 覆盖）实测返回 4 个问题（`task_id/challenge_id/paper.title/SKILL.name` 均为 2dd1）；这只证明当前文件不是 A 包，不能证明平台 attempt 145485 的包身份。平台快照的 `bundle_response.metadata.manifest` 仍是 A；正确包应四项全部为 ai-53。该检查器只读 zip，不联网、不上传。
7. 判断规则回归：ADV01（12 条）12/12；0709 合成夹具 C01 8/8、C02 8/8、C03 12/12、CLEAN 5/5、E01 3/3；独立 19 条 ADV01 从旧 A 14/19 提到 19/19。新增管理处方（“建议在所有患者中推广”）、英文空泛评价（vital role/promising）、对照结构（一方面/另一方面）、过度概括收束（“重要条件”）和相关→因果越界（“相关分析表明……导致……必然……”）的处理；候选组含方法动作时优先保留。
8. B 当前包在 2026-12-05 18:41 已被外部更新为 15 文件/119,154 B（`SKILL.md` SHA-256 `bfc35148...`）；本轮没有写 B。用当前 B 复跑 01/06 仍为 0/5，入口、材料、输出契约和任务能力四层不匹配，详见 `CROSSCHECK_AB.md`。

## 已知风险

1. 官方固定案例的 `input.json` 字段名已按官网公开的 C01/C02/C03 结构复核，并用结构夹具跑通；但官网公开数据集没有提供任何 `.docx`，真实 Word 的样式、批注和高亮仍可能带来解析差异，需要在正式环境中复核一次。
2. `.docx` 高亮支持 `w:highlight` 的 `yellow`/`darkYellow` 和黄色系 `w:shd` 底纹，也会继承字符样式的 highlight；绿色等其他颜色不再当作候选。主题色、条件格式、文本框内高亮和编号列表中的高亮未覆盖；若候选清单自带文本和段落号，则以清单为准。
3. `judge.py` 是关键词规则初判，只能作为草稿。正式运行时必须由模型按 `SKILL.md` 逐条覆盖；直接把初判当最终结果，会在定义句、限定句和评价句上出现系统性偏差。
4. 当前示例是合成夹具，不是官方 P01/C01/C02/C03 原文，不得当作官方参考答案。P01 的公开数据集只有 6 个元数据文件，没有 P01 `input.json` 和 Word；`M02_P01.md` 如实记录为 `blocked_missing_material`，没有伪造 P01 结果。
5. 输入自带 `paragraphs` 且候选能匹配时，文本夹具正常返回 `success`；不再因为“没有 .docx”把合成夹具误标为 `partial`。正式案例有 Word 且哈希匹配时同样为 `success`。
6. 单文件均小于 500 KB，整包小于 2 MB，文件数 25，低于 50；新增文档时仍需复查。
7. `GITHUB_URL.txt` 首行已写公开链接；远程仓库已推送至 https://github.com/liang-92/bohrium-2026-skills/tree/main/ai-53cb5f80，提交 ffa85b6；本轮只改文档、不改提交包，平台提交前仍须复核链接可访问。
8. 官方要求不要提交预制答案或正式测试输出；包内 `examples/*_result.json` 是合成夹具的预期结果，均带 `EXAMPLE=true`，不是官方固定案例答案。若评审对此有更严格解释，可删除这两个文件并将自测改为运行时生成。

## 待验证

拿到官方 P01/C01/C02/C03 的 Word 原件后，用 `run_all.py` 各跑一次，核对：候选编号是否与 Word 高亮和 `candidate_groups` 一一对应、引句能否逐字回查、`status` 是否为 `success`、`result` 条数是否等于官方候选数（C01 8、C02 8、C03 12），以及 Word 原生批注是否被正确并入 `author_scope`。公开数据集目前没有这些 `.docx`，所以这项仍未完成，不能写成已验证。





第五轮加固（R1 判改准入闸门，2026-12-08）

1. `judge.py` 新增七类功能闸门 `_protected_functions()`：定义、方法顺序、证据限定、适用范围、否定、理论框架、结论边界。闸门只看候选自身文本，不看整句，避免句内某处的限定词保护一个装饰性短语。
2. `judge_candidate()` 改为“规则初判 + 闸门复核”：规则想判改、但候选自身承担七类功能的，强制降级为 `keep`，写入 `protected_function`、`function_anchor`（原句逐字片段）和 `loss_if_deleted`（会损失什么）。
3. 通过闸门的判改必须写 `loss_if_deleted=没有损失：删除后命题方向、条件范围、数值、引用和方法顺序均不变`；写不出这句话的条目不判改。
4. 闸门只保留一个例外：整句把观察结果升格为面向患者或人群的管理处方（如“建议在所有患者中推广”），范围词不构成限定，仍判改。
5. 功能标签优先级：结论边界（外推/限于/尚需）优先于否定；“未发现……差异（p=0.41）”这类阴性结果标否定，不标方法顺序。
6. `universal_scope`：`所有/全部/一律/每位/每个/任何` + 患者/人群/病例/受试者，不再当作适用范围保护，避免“所有患者都适用”这类普适断言被误保留。
7. `assemble.py` 补 `protected_function`/`function_anchor`/`loss_if_deleted` 三个条目字段；`selfcheck.py` 新增 3 项校验，selftest 15→18。
8. 两个静态示例结果按新契约重新生成：顶层固定 5 字段加 `EXAMPLE=true`，状态由夹具旧 warning 造成的 `partial` 改为 `success`。




