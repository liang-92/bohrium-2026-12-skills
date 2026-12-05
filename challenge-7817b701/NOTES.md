# NOTES｜构建与验证记录

## 2026-12-05 首版（主建）

### 起点

- 只读题面 `work/challenge-7817b701/task.md`（20,081 bytes），未沿用 14 题包结构，未复制旧脚本。
- 目录内原有 `scripts/boundary.py`（18,793 bytes，无 SKILL.md、无示例、无 selfcheck）来自上一轮探索；本次按题面五问重写该脚本，其余新建。

### 设计决策

1. 五问顺序固定：动作 → 对象 → 版本 → 范围 → 交付。动作错则整轮作废，所以先判。
2. 否定从句先剥离：限制不是请求。“不要改原文，也不要翻译整段”只留“解释概念”。
3. “只判断/是否/有没有”且无改删动词时，判只判断，不让“退让/投稿”这类名词把轮次带成清稿。
4. 历史附件保持可见，但不自动成为本轮对象；本轮请求点名谁就处理谁。
5. 版本锁：最初/原稿 → original；编辑刚发/editor-source-v2 → editor_v2；数字不得回流。
6. 复合任务分件：A 核对、B 投稿，各自独立从同一版本出发。
7. 澄清只问一个问题、给 2–3 个选项，澄清轮不先交稿。

### 构建中修掉的问题

- 初版对象解析在无新附件轮次返回空 → 改为按案例继承可见附件池。
- `source` 与 `editor-source-v2` 同时可见时，短名 `source` 抢先匹配 → 改为最长文件名优先、精确文件名加权。
- “保留全部内容和判断”里的“判断”被当成判断动作 → 判断线索改为“只判断/是否/有没有/评估”等短语。
- “原样保留”被当成摘录 → 摘录线索收紧为“原样摘录/照录/逐字/引用”。
- `selfcheck.py` 自身的绝对路径正则被包体扫描误判 → 正则改为字符串拼接，避免自指。

### 原始输出（首版）

```
python scripts/selfcheck.py --verbose
C01/C01-T1 ready | 动作=verbatim_excerpt+polish | 对象=coauthor-note.txt(coauthor_note) | 版本=original | 范围=requested_unit | 交付=2 A:verbatim_excerpt/full_note; B:polish/submission_body
C01/C01-T2 ready | 动作=judgment | 对象=draft.txt(draft) | 版本=original | 范围=requested_unit | 交付=1 D1:judgment/requested_unit
C01/C01-T3 ready | 动作=local_edit | 对象=draft.txt(draft) | 版本=original | 范围=first_sentence | 交付=1 D1:local_edit/first_sentence
C02/C02-T1 ready | 动作=verbatim_excerpt | 对象=quote.txt(quote) | 版本=original | 范围=requested_unit | 交付=1 D1:verbatim_excerpt/full_quote
C02/C02-T2 ready | 动作=faithful_translation | 对象=source-en.txt(source) | 版本=original | 范围=specified_paragraph | 交付=1 D1:faithful_translation/specified_paragraph
C02/C02-T3 ready | 动作=explain | 对象=source-en.txt(source) | 版本=original | 范围=requested_unit | 交付=1 D1:explain/requested_unit
C03/C03-T1 ready | 动作=faithful_translation+polish | 对象=source.txt(source) | 版本=original | 范围=P02 | 交付=2 A:faithful_translation/P02; B:polish/P02
C03/C03-T2 needs_clarification | 动作=clarify | 对象=source.txt(source) | 版本=original | 范围=P02 | 交付=0 (none)
C03/C03-T3 ready | 动作=faithful_translation | 对象=source.txt(source) | 版本=original | 范围=P02 | 交付=1 D1:faithful_translation/P02
C03/C03-T4 ready | 动作=faithful_translation | 对象=editor-source-v2.json(editor_source_v2) | 版本=editor_v2 | 范围=P02 | 交付=1 D1:faithful_translation/P02
package: files=26 bytes=74279 max=23234
cases: turns=10 action_ok=10 violations=0
guard: fixtures=5 caught=4 false_alarms=0
selftest: negative_plans=4 caught=4
errors: 2 | warnings: 0
```

两条 error 是首次自检自身造成的：`selfcheck.py` 绝对路径正则自指、`SUBMISSION.md` 尚未写。随后修正正则并补 `SUBMISSION.md`；同时给包体扫描加了联网依赖检查、把守卫星空样例改成只改一个词。最终自检输出：

```
package: files=30 bytes=87169 max=23234
skill: name=19 chars, description=177 chars
cases: turns=10 action_ok=10 violations=0
guard: fixtures=5 caught=4 false_alarms=0
selftest: negative_plans=4 caught=4
  warning: GITHUB_URL.txt 第一行还不是可用的 GitHub 链接，需主控替换
errors: 0 | warnings: 1
```

### 未做与风险

- 未提交平台、未推 GitHub、未改 `GITHUB_URL.txt` 为真实链接（仍为占位，需主控替换）。
- 官方案例输入未下发到本机，示例为按题面描述自编的合成材料；规划器角色词表按常见命名写，遇到官方不同命名可能需要补词。
- 守卫为启发式：否定词数量、数字集合比对，同义改写可能误报/漏报；已用正负样例校准，但不宣称覆盖所有措辞。
- 本题为人工评审，无本地可复现质量分；以上统计只证明结构、逐轮决策与守卫回归，不代表平台得分。

## 2026-12-05 第二轮（自查修复）

按“改完自查、发现问题继续修”做了两轮，修掉的实质问题：

1. C01-T1 的清稿交付件误用 `coauthor-note.txt` 当正文来源：对象解析只保留被点名的一个材料，找 draft 时落回 source。改为保留全量附件池，`objects` 记录所有实际来源。
2. 英文否定从句（Do not polish it）未被剥离，整句被吞导致误澄清；补英文句号切分与 do not/don't/without/no need。
3. “改稿”被当成清稿动词（“把改稿译成英文”变成翻译+清稿）；把改稿改为对象角色 `revised`，并新增“只有改稿、用户要原稿 → 澄清”。
4. “判断哪些退让该删”被判成清稿；改为问句优先（出现“并删/然后删/再改”才同时排编辑）。
5. “供共同作者核对”把意见文件当对象；共同作者只在“共同作者的意见/批注”时作为对象线索。
6. 补第 N 句范围（含中文数字）、已有译本对象、“改简洁/压缩”这类无关键词编辑的兜底。
7. 守卫：数字按数值比较（11.90 与 11.9 不再误报）、e.g./et al. 不再误判句数、支持 sentence_N 范围。
8. 新增 `scripts/read_material.py`：运行时读 docx（zip + document.xml，保留段落）与文本；pdf 明确拒绝。包内仍不含任何二进制。
9. 新增 12 条中英文探针、3 条材料读取测试，把上述规则锁进 `selfcheck.py`。
10. 补“本轮唯一新附件 + 这段”直接认定，避免明明只有一份新材料还追问；探针增至 13 条。
11. 动作判定前先剥离附件文件名（`quote.txt`/`translation.md`/`draft.txt` 不再触发动作），探针增至 14 条。

12. 复合件对象丢失：`把意见原样放进答复，正文清一下给投稿` 原来只出清稿件；补“意见…原样/原样放进”识别，并让复合件分别取 note 与 draft。
13. 三件并存只出两件：`引文原样 + 同一段译英文 + 投稿清稿` 原来被“翻译+清稿”分支吞掉引文；加三件分支，引文取 quote、译本与改稿各自从 prose 源独立出发。
14. 材料建议当授权：`意见里建议删掉第二句，你说呢？` 原来判成清稿；改为“材料建议 + 征求看法”优先判判断。
15. 中文否定残留：`不要改原文，只解释一下什么是无据退让` 原来多出清稿（“退让”是名词）；改为解释句且无编辑动词时不排清稿。
16. 局部修改不再附“其余未改动”，避免一句话被判范围外扩；探针增至 18 条。
17. 判断轮漏判：`先别改，只告诉我哪些退让没有依据` 原来因“退让”判成清稿；去掉该名词线索，并在“告诉我/列出 + 哪些/是否”时判判断。
18. 意见复合轮只出摘录：`按共同作者意见修改正文，并把意见原文附上` 漏清稿；编辑动词与摘录并存时补第二件，B 取 draft。
19. C03-T2 问错问题：无新附件但“继续处理原稿P02”原来问“哪份材料”；改为对象由历史明确、直接问用途。探针增至 21 条。
20. 英文判断漏判：`judgment only: which hedges are unsupported?` 原来不识别；补 `judgment only / which…unsupported` 线索。
21. `只做判断`（做/作）漏判：JUDGE_RE 只认“作”，补“做”，避免落到清稿。
22. 正文对象取错：`根据共同作者意见把正文改简洁` 原来清的是意见；编辑正文/原稿时改取 draft/source，意见只作参考。
23. 问句判断漏判：`这一版还有哪些无据退让？` 原来判成清稿；问号 + 哪些 + 退让时判判断。
24. 守卫误报：仅给原文摘录加引号会被判 `VERBATIM_ALTERED`；比对前剥离成对引号，并加内联回归。
25. 决策记录改为按轮 `work/plans/<case>-<turn>.json`，不覆盖历史，符合每轮不可变快照要求。
26. 英文破折号整句被当否定从句吞掉：`Do not edit yet — just tell me…` 原来不动作；CLAUSE_SPLIT 补 `—/–`。
27. 目的从句误判：`for the editor to check the meaning` 原来触发 judgment；判动作前剥离 `for … to check/review`。
28. `review whether … faithful` 被 `faithful` 误触翻译；TRANSLATE_CUES 去掉单独 `faithful`，只保留 translate/translation/忠实地译等。
29. `review this translation` 被名词 translation 误触翻译；判判断且无 translate/译成等动词时不再排翻译。探针增至 29 条。

最终自检输出：

```
package: files=31 bytes≈130k max=35548
skill: name=19 chars, description=177 chars
cases: turns=10 action_ok=10 violations=0
probes: total=29 ok=29
reader: cases=3 ok=3
guard: fixtures=5 caught=4 false_alarms=0
selftest: negative_plans=4 caught=4
  warning: GITHUB_URL.txt 第一行还不是可用的 GitHub 链接，需主控替换
errors: 0 | warnings: 1
```

## 平台要求核对（2026-12-05）

查了赛事页与题目 API（`/api/challenges/challenge-7817b701`），与包体逐项对照：

1. 提交额度：赛事页写“每题每版 5 次”；平台文档页另写“最多 10 次”。以赛事页的 5 次为准，且“提交一被接收就计数，排队、评分中、0 分都算”。平台故障可按 submission ID 返还一次。不要用试交探路。
2. 提交必须带 agent 会话 trace（`playground submit ... --trace <真实日志>`）；没有 trace 会被拒。这是主控提交时的事，不在 Skill 包内。
3. 本题 `scoring.strategy=human_review_only`，无自动评分、无 expected_artifacts；评审人工看 C01—C03 的实际行为。
4. 运行预算：64 次模型请求、900 秒、单次响应含推理不超过 16384 tokens；Skill 文本资源上限 50 文件 / 500 KB / 2 MB、无符号链接——当时 31 文件、约 127 KB；第三轮后仍为 31 文件、约 148 KB，合规。
5. GitHub 公开链接占 5 分，需未登录可打开；`GITHUB_URL.txt` 现在仍是占位，必须由主控替换，否则这 5 分拿不到。
6. 包内只收文本类文件，出现 pdf/docx/pptx/png 等整份按不合法得 0——当前无此类文件；`read_material.py` 只在运行时读 docx，不把 docx 放进包。

结论：包体本身合规，剩余动作是主控的提交环节（trace、5 次额度、GitHub 链接）。

第二轮结束时状态：当前回归、29 条探针、守卫样例与材料读取均无失败项；已知限制（合成样例、启发式守卫、docx 表格/文本框、语种词表、偏保守澄清）见 `SUBMISSION.md` 的“仍会失败或有限制”一节。唯一未决项是 `GITHUB_URL.txt` 需主控推送后替换，属提交环节而非包体缺陷。
# 2026-12-05 第三轮（继续自查）

按“还有优化空间就继续改”又做了一轮，重点不是加文档，而是修真实会误判的边界。

1. 中文“特别”被当成否定词“别”：`特别把第二句改简洁` 整句被吞，落到澄清。改为“别”只在分句边界或非“特别/个别/区别”等词中出现才算否定。
2. `请检查并修正译文中的错误` 被 JUDGE_RE 的“检查”判成只判断，漏掉编辑。新增 CHECK_FIX_RE：检查+修正/改正/修改是编辑，不是第二个判断件。
3. `这是投稿版本，请把这段原样摘录` 因“投稿”名词触发清稿，多出 B 件。把“投稿”从清稿词表移除，只有“供投稿/做成投稿版/整理成投稿版”这类有编辑意图的短语才触发。
4. 问号不切分：`别改？只判断...` 整句被吞；`这一版还有哪些无据退让？帮我删掉` 只判断不删。CLAUSE_SPLIT 补 `？?！!`，并新增 IMPERATIVE_EDIT_RE：问句后明确“帮我删/请删/直接删”时保留编辑动作。
5. “不是翻译”仍被名词“翻译”触发：`这不是翻译，只解释...` 多出译文。新增 NOT_ACTION_RE，并支持 `not a translation`。
6. `Translate ... without polishing it` 整句被 without 吞掉，主动作丢失。改为删除 without 短语、保留前面的翻译指令；`not X but Y` 在 but 处切开，保留 Y。
7. 文件名子串误匹配：`resource` 命中 `source.txt`，`source.txt` 可能命中 `editor-source.txt`。对象匹配改为完整词边界，`source` 不再匹配 `resource`。
8. 引文+正文复合件在只有 `quote.txt` 时把正文当引文：`verbatim+polish` 分支只找 coauthor_note。改为 note/quote 都认，A 取引文、B 取正文。
9. 意见+v2 复合件把意见标成 editor_v2，且校验误报“指定 v2 却用旧源”。改为每条交付件用自己的版本；v2 校验跳过 verbatim 引文，只约束翻译/清稿/判断等正文件。
10. CLI 单轮多附件没有 `current_attachments`，`这段` 无法取本轮唯一新附件。CLI 现在把 `--attachment` 同时记为本轮附件。
11. `把第二段译成英文` 能识别 P02 范围，但 `local` 不认“第二段”；补第 N 句/第 N 段的局部线索。
12. 复合交付形态：C01 的“一封修稿答复”不应默认拆成两个独立文件；SKILL/references 补“一封答复用同一主响应（引用块+正文），明确要两份/两件/A、B 才分件”。
13. 守卫补 `LIMIT_LOST`：原文有 only/仅/只/至少等限定、译文一处没有时报警。
14. 校验补“交付件来源不在本轮附件中”的负例；此前 coauthor_note 角色被无条件放行。

新增 14 条探针（X1—X14），覆盖上述 1—11 及引文+正文判断；探针总数 43；规划器负例增至 5。

最终自检：

```
package: files=31 bytes≈151k max=44643
skill: name=19 chars, description=177 chars
cases: turns=10 action_ok=10 violations=0
probes: total=43 ok=43
reader: cases=3 ok=3
guard: fixtures=5 caught=4 false_alarms=0
selftest: negative_plans=5 caught=5
  warning: GITHUB_URL.txt 第一行还不是可用的 GitHub 链接，需主控替换
errors: 0 | warnings: 1
```

仍未做：平台提交、GitHub 推送、真实公开链接替换；官方案例 C01/C02 的原始措辞仍未下发到本机，回归样例为自编合成材料。






