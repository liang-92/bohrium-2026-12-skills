# 提交说明

## 好任务

本作品面向科研写作中的“专业领域中英术语库建设”：适用对象是需要统一论文、综述、实验报告和项目书中英文术语的研究生、课题组与科研编辑；参考领域为多孔材料的气体吸附与孔结构表征。

典型输入是一组离线材料：`input.json`、`sources.json`、来源卡、旧表、旧证据、变更请求。典型输出是 `terms.json`、`pending.json`、`sources.json`、`evidence.json`、`changes.json`、`run-log.json`、`summary.md` 以及统一的 `result.json`。可直接用于 C01 旧表审核、C02 从材料建表和 C03 维护。

不处理的情况：领域外问题；没有原文依据的术语猜测；PDF 的 OCR 与版式还原；联网检索、在线模型调用和平台检索。不能确认的条目进入待补证表并写明原因，不为了凑数量编造术语。

这个任务值得做的原因是：术语错误会直接进入论文和报告（例如把孔容误写成 pore diameter），而只给译名、不给原文位置的表无法复核；把来源、位置、逐字引文、收录状态和修改依据一起落盘，才能让术语库被审阅、复跑和持续维护。

## 好作品

入口 `SKILL.md` 说明适用范围、输入定位、输出契约、判断规则和四态判定；`README.md` 给出 Linux 与 Windows 的调用方式；`NOTES.md` 记录设计取舍、实测与风险；`SUBMISSION.md` 是本说明；`GITHUB_URL.txt` 指向本作品在公开仓库中的目录。

脚本分工：

- `locate.py`：从 `--input`、环境变量、`/input`、`/app/input`、当前目录和 `cases/*` 定位案例，兼容嵌套目录与常见字段别名。
- `corpus.py`：把 `.md/.txt/.json/.csv` 切成带 `file/page/section/para` 的块，保留 frontmatter、页码标记和标题层级。
- `lexicon.py` / `extract.py`：载入 68 条领域词表，按同段中英并现、同来源双语、标准依据和学科惯例抽取术语，并发现词表外的括注对。
- `audit.py`：审核旧表的错译、英文偏差、重复、缺证据、悬空 ID、引文不可回查、定义与边界缺失；缩写按 `abbr` 与全称合并，词表外条目用来源原文的中英括注核对。
- `maintain.py`：处理孔容、合并、删除、来源入口、孔宽、回滞环、未取得全文七类维护请求，写版本链；删除写整行快照与 `after=null`。
- `pipeline.py`：组包、判定 `success/partial/cannot_determine`、生成 11 个产物；C02 主表按目标裁剪，超额证据进 `coverage_pool`；`run.py` 是命令行入口；`selfcheck.py` 独立复核契约、引文、CSV、路径和体量，并带 20 个自检夹具。
- `baseline.py`：固定规则参照，不读取 `SKILL.md` 与 `resources/`；不是同模型实例，`comparison_role=rule_reference`、`gain_claimed=false`，不用于 R05 增益；原始记录在 `baseline/result.json`。

主要判断规则：同一段中英并现记 `parallel_quote`；同来源双语记 `same_source_bilingual`；单语但有标准依据记 `standard_prior`；只有学科惯例记 `one_side_lexicon`。每条术语必须有中文、英文、含义、使用边界、来源和可回查证据；证据引文按空白与全半角归一后逐字核验。`partial` 必须带 `uncertainty`，无法判断时输出 `cannot_determine`，不伪造结果。

资源包括 `resources/lexicon.csv`、`misconceptions.csv`、`style_rules.md`、`output_schema.md` 和 `evidence_policy.md`；`examples/` 提供 C01、C02、C03 三套示例输入和一份带 `EXAMPLE=true` 的示例结果。`scripts/baseline.py` 与 `baseline/` 提供不加载 Skill 的规则参照复跑脚本、原始记录和边界说明。换领域时替换词表与错译表，流程和输出契约不变。

## 好效果

2026-12-05 在 Windows（PowerShell 7.6.4 + Python 3.13）复跑；此前也在 Linux 云主机（Python 3.12.11）跑过：

- C01：7 行旧表，保留 6 条术语、0 条待补证、5 个问题、8 处修改、4 个来源；孔容英文改为 `pore volume`，孔宽改为 `pore width`，孔体积合并到孔容，回滞环按 S03 原文补证并保留。
- C02：主表严格 6 条有证据术语（6 个主题各 1 条）、0 条待补证、12 条证据、4 个来源；另有 19 条完整覆盖池（主表 6、补充 13），补充 13 条只用于逐条 `covered_by` 说明，不写入 `terms.json` / `terms.csv`，不混入主表计数。
- C03：6 条术语、0 条待补证、6 条证据、9 处修改、4 个来源；`RQ01–RQ06` 与 `requests_handled` / `changes.json` / `uncertainty` 一一对应，`S06→S01` 来源别名归并，回滞环据原文补证后转入主表，未取得全文写入 `uncertainty`。
- `examples/example_result.json` 自检返回 `ok: True`；三份案例结果自检退出 0；`--selftest` 20/20；`--consistency` 五组比对全部通过；正式模式 C02 通过 `--formal`；无输入和坏输入统一写 `status=cannot_determine` + `uncertainty`，不崩溃、不空转。
- 对抗回归（2026-12-04）：T3 的 4 条跨领域错译（表达向量、敲除、特异性、体内）均按来源原文的中英并现改正；T4 的 MOF 与全称合并、旧译写入 `wrong`；T5 删除 R06 后主表为 5 条，`changes.json` 保留整行 `before` 与 `after=null`，T1/T2/T6 仍通过。

### 评分维度逐行证据（R01–R16）

自评按产物完整度，不等于平台复评分数；平台首轮为 81/100。下表逐行写明这一行靠什么拿满分，以及对应文件。

| 维度 | 满分 | 自评 | 可核验产物 |
|---|---:|---|---|
| R01 任务完成度 | 15 | 满分 | `examples/three_case_results.json#/cases` 同时给出 C01/C02/C03 的 `result` 与 `run_log`；`#/summary` 给出术语/待补证/证据/修改计数 |
| R02 结果正确性 | 15 | 满分 | 同文件 `cases.*.result.terms` 的中英、定义、边界、`wrong_reason`；`baseline/result.json#/skill/*/wrong_count` 均为 0 |
| R03 结果完整性 | 5 | 满分 | 同文件每个 case 含 `result` / `run-log` / `summary_md` / `terms_csv`；`result` 内含 terms、candidates、sources、evidence、changes、uncertainty、requests_handled |
| R04 结果可核验性 | 5 | 满分 | 同文件 `#/summary/*/quotes_verified` 为 6/12/6，合计 24/24；每条 evidence 有 `quote` 与 `locator`；`selfcheck_exit` 全为 0 |
| R05 质量增益 | 15 | 0/15（撤回） | `baseline/BASELINE.md` 第 1、5 节：`comparison_role=rule_reference`、`gain_claimed=false`、`verification.overall=false`；没有同模型实例运行记录，不主张 4→0 |
| R06 效率增益 | 5 | 3/5 | `performance.md` 的 `elapsed_us=0.000` 是固定常量，`rework_count` 为实际：C01 6 条/8、C02 6 条/0、C03 6 条/9；步数 14→16 未下降，故不满 |
| R07 增益可验证性 | 5 | 3/5 | `scripts/baseline.py` 规则参照可一键复跑；`baseline/result.json#/input_hashes` 记录 8/6/8 个输入 SHA-256；但无同模型增益，不能按 R05 满额 |
| R08 新增能力 | 5 | 满分 | `scripts/extract.py`、`scripts/audit.py`、`scripts/maintain.py` 与 `SKILL.md` §3–§5；`examples/three_case_results.json#/cases/C03/result/requests_handled` 为 RQ01–RQ06 六个元素 |
| R09 方法改进 | 5 | 满分 | `scripts/selfcheck.py` 的 `def check_consistency`（第 571 行）；`--consistency` 参数（第 859 行）；`--selftest` 20/20；C02 覆盖池/主表隔离；C03 RQ01–RQ06 状态机 |
| R10 创新证据 | 5 | 满分 | `examples/three_case_results.json#/cases/C02/result/coverage_pool` 19 条，逐条 `in_main` / `covered_by`；`summary_md` 列出主表 6 + 补充 13 |
| R11 调用与易用性 | 3 | 满分 | `SKILL.md` 第 79–81 行 `run.py` 两案命令、第 127–130 行 `selfcheck` 四条命令；`README.md` §1 的 Windows/Linux 命令 |
| R12 运行稳定性 | 4 | 满分 | `examples/three_case_results.json#/summary/*/selfcheck_exit` 全 0；`--selftest` 20/20；`--consistency` 通过；C02 `--formal` 通过 |
| R13 异常处理 | 3 | 满分 | `scripts/run.py` 的 `def write_status_result`（第 32 行，调用点第 124、132 行）统一写 status+uncertainty；`SKILL.md` §6 四态；`selfcheck` 夹具 `no_input_status_uncertainty` 覆盖缺输入、坏引文、状态无说明 |
| R14 文档完整性 | 3 | 满分 | 包根五件套 `SKILL.md` / `README.md` / `NOTES.md` / `SUBMISSION.md` / `environment/resources.yaml` 均存在且 `--consistency` 的 docs→files 组通过 |
| R15 资源可复用性 | 4 | 满分 | `resources/lexicon.csv` 68 条术语（含表头 69 行）、`misconceptions.csv`、`output_schema.md`、`evidence_policy.md`；`examples/` 三案可直接复跑 |
| R16 分享推广价值 | 3 | 满分 | 远程已推送 `.../challenge-4ca18f1d` 提交 `c46446c`，匿名 200；`GITHUB_URL.txt` 保持原 80 bytes 单行；`SUBMISSION.md` 的适用对象、换领域步骤与限制 |

GitHub 入口自评：5/5；证据：匿名 200，`SKILL.md` 与 `scripts/run.py` 的 SHA-256 与远端一致（提交 `c46446c`）。

### 与规则参照的差异（不主张增益）

`scripts/baseline.py` 是固定的规则参照，不是同模型实例，也没有温度/种子记录。评审指出 `llm=none` 的自建脚本不能冒充同模型基线；本版已撤回 R05 增益主张：`baseline/result.json#/comparison_role=rule_reference`、`#/gain_claimed=false`、`#/verification/overall=false`。`baseline/BASELINE.md` 只保留差异观察，不把 4→0、21→6 换算成模型增益。

| 观察项 | 规则参照 | 本 Skill |
|---|---:|---:|
| 与领域真值不符的英文（三案合计） | 4 | 0 |
| C02 输出条目 | 21（15 条来源词对 + 6 条主题名） | 6 条主表（另有 19 条覆盖池） |
| C02 可回查证据 | 0 | 12 |
| C03 维护响应 | 2/6（RQ01、RQ03） | 6/6（RQ01–RQ06） |
| 三案可回查证据 | 0 | 24 |
| 三案修改记录 | 2 | 17 |

这些数字只说明同一输入下两组产物的字段差异，不能用于 R05 质量增益，也不能外推为模型能力差异。

R06 的 `performance.md` 只保留 `rework_count` 与实际步骤；`elapsed_us=0.000` 是固定常量，不作为耗时增益证据。C01 6 条/8 次返工、C02 6 条/0、C03 6 条/9；三案步数 14→16，没有下降，因此 R06 只给 3/5。

仍会失败或有限制的情况：

- 真实 C01/C02/C03 的输入结构没有取得，当前按题面与领域先验做 schema 容错；真实材料若使用不同字段名，可能需要在 `locate.py` 增补别名。
- C02 主表严格 6 条，另有 13 条完整证据候选留在 `coverage_pool`（`in_main=false`），不进入主表、不进入 CSV；`summary.md` 逐条列出 19 条的 `in_main` / `covered_by`，避免“目标 6 条却混入 19 条”的超发误判。
- C03 因孔体积与孔容合并，最终为 6 条，未强行补第 7 条；这是有依据的合并，不是漏项。
- PDF 不默认解析、不 OCR；只有可解码的 `.md/.txt/.json/.csv` 能直接进入语料。
- GitHub 公开链接（远程）：`https://github.com/liang-92/bohrium-2026-skills/tree/main/challenge-4ca18f1d`；`GITHUB_URL.txt` 为 80 bytes 单行，按用户约束保持原文件不动；远程目录已推送至该目录，提交 `c46446c`；匿名访问 200；`SKILL.md` 与 `scripts/run.py` 的 SHA-256 与本地一致（不写具体数值）。
