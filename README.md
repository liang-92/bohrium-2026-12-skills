# bohrium-2026-12-skills

玻尔 2026 年 12 月赛 **新题** Agent Skill 提交集合。

仓库为公开仓库，供评审匿名访问。每个顶层目录对应一个 challenge id，目录内的 `SKILL.md` 是该 Skill 的入口文件，其余为 `references/`、`examples/`、`scripts/` 等支撑材料。

## 目录与 challenge id

| 目录 | challenge id | 主题 |
|---|---|---|
| [`ai-53cb5f80/`](ai-53cb5f80/) | `ai-53cb5f80` | 语境判别 |
| [`ai-e194e609/`](ai-e194e609/) | `ai-e194e609` | 保真改写 |
| [`challenge-b54a152b/`](challenge-b54a152b/) | `challenge-b54a152b` | 讨论起草 |
| [`challenge-7817b701/`](challenge-7817b701/) | `challenge-7817b701` | 边界识别 |
| [`challenge-2dd1f64c/`](challenge-2dd1f64c/) | `challenge-2dd1f64c` | 讨论起草（备用实现） |
| [`challenge-4ca18f1d/`](challenge-4ca18f1d/) | `challenge-4ca18f1d` | 术语库 |

`challenge-4ca18f1d` 是在 81 分冻结快照基础上上传的版本：除 `GITHUB_URL.txt` 改为本仓库单行链接、`NOTES.md` 末尾追加一段恢复记录（+1,472 字节）外，其余 43 个文件与冻结快照逐字节相同。冻结快照另存于上一仓库同一题目的固定路径，供比对：

<https://github.com/liang-92/bohrium-2026-12-academic-skills/tree/main/skills/12-bilingual-termbase>

## 约定

- 入口：每个目录下的 `SKILL.md`（含 frontmatter 与执行流程说明）。
- 脚本全部为 Python，示例输入/输出放在各自目录的 `examples/` 下，可直接复现。
- 每个目录下的 `GITHUB_URL.txt` 第一行为该目录的公开链接，供平台 GitHub 分项读取。
- 仓库不包含密钥、访问令牌、`.env`、个人信息或平台私有数据；不包含 `.docx` / `.pdf` / `.zip` 等二进制资源，也不包含本地测试产物。

## 许可

仅用于本次赛事提交与评审阅读。
