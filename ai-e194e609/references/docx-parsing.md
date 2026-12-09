# DOCX 编号与高亮解析说明

## 1. 包内不携带 Word

作品包不允许放 `.docx`、`.pdf`、`.zip`。运行时输入是平台挂载的 Word；本目录的 `examples/` 只保存 JSON 合成夹具，不保存 Word 二进制。`extract_docx.py --selftest` 和 `make_fixture_docx.py` 在临时目录现场构造小型 DOCX，因此包内仍然没有 `.docx`。

### 2.1 输入入口与查找顺序

`find_docx` 先读 `input.json`/`case.json` 的 `docx`、`docx_path`、`file`、`manuscript`、`input_docx`；`docx` 值可以是相对路径、绝对路径、base64 或 data URI（也接受 `docx_base64`、`docx_b64`、`word_base64`、`document_base64`）。base64 以 `UEsDB` 开头时解码到临时 `.docx`，不写回输入目录；base64 且未给 `source` 时来源标记固定为 `decoded.docx`，避免临时文件名进入结果。找不到显式字段时再递归查找输入目录下的第一个 `.docx`。`case.json` 与 `input.json` 同时存在时按字段合并，`case.json` 优先；`input.json` 的案例字段可放顶层或 `case` 对象里。

## 2. 实际读取的 XML

| 目标 | OOXML 位置 | 处理 |
|---|---|---|
| 正文段落 | `word/document.xml` → `w:body` → `w:p` | 包括表格单元格内的段落；每段生成 `P0001` 递增 ID |
| 段落文本 | `w:t` | 拼接同一段所有 run；`xml:space="preserve"` 的空格保留 |
| 黄色高亮 | `w:rPr/w:highlight` 或 `w:rPr/w:shd` | `w:highlight` 只接受 `yellow`/`darkYellow`；`w:shd` 只接受 `FFFF00`、`FFF200`、`FFCC00`、`YELLOW` |
| 编号 | 段落段首的 `E01`—`E09`（可配置） | 默认正则要求编号在段首；正文中的“见 E01”不会误判为编辑目标；由 `config.json` 的 `target_pattern` 控制 |
| 锁定段 | 所有非目标正文段 | 只读；只记录 ID 和原文，不进入改写 |

页眉、页脚、脚注、批注、目录和文本框不读取（文本框整段跳过）；`w:ins` 内的文本会作为正文读取；`w:del` 的删除文本（`w:delText`）不读取。编号在表格单元格里时可以正常提取。

## 3. 编号匹配

默认正则等价于：

```text
(?m)^\s*([Ee]\d{1,2})(?=\s|[:：、.．,，;；]|$)
```

`^` 限定在段首，`\s*` 允许段首空格/制表符；编号后必须是空白、冒号、顿号、句号、逗号、分号或段尾。这样“见 E01”“E01 的补充说明”不会把非目标段误当目标。大小写不敏感。一个段落只取第一个编号作为目标 ID；同一段出现两个及以上编号时记 `multi_target`（blocking），不自动拆分。为发现 `E05 E06 ...`，解析器还会扫描段内所有编号样 token，但会排除 `E01—E08` 这类范围写法；多编号段整段进入 `locked`，目标数随之少一段，再由 `target_count_short` 暴露缺口。目标数少于该案的 `expected_targets` 记 `target_count_short`，多于 `expected_targets` 或超过 `config.json` 的 `max_targets` 记 `target_count_long`（均为 blocking；`config.json` 默认 8，P01 用 `case.json` 覆盖为 9）；装配阶段再记 `target_count_over`。

## 4. 高亮缺失与范围不一致

- 有编号、无黄色高亮：按编号处理，写 `highlight_missing`（blocking），整体降为 `partial`；这是“编号优先、高亮辅助”，避免漏段，但不假装通过。
- 有黄色高亮、无编号：只记录 `highlighted_without_id`（info），不改写；防止把强调句误当目标。
- 高亮只覆盖编号 run、正文 run 未覆盖：仍按整段处理，`highlighted_text` 记录高亮片段，人工复核；不单独造状态。

## 5. 可复现命令

```bash
python3 scripts/extract_docx.py --input "$INPUT_DIR" --work "$WORK_DIR"
python3 scripts/extract_docx.py --selftest
python3 scripts/make_fixture_docx.py --selftest
```

Windows 本地调试时用 PowerShell 的 `$env:TEMP` 等环境变量传目录；作品内不写作者机器的绝对路径。

## 6. 为什么用标准库

`zipfile` + `xml.etree.ElementTree` 足以读取固定案例的段落、文本和高亮，避免引入 `python-docx` 依赖，符合离线、轻量、可复现要求。若真实 DOCX 使用其他底纹颜色或结构（内容控件、文本框、跨单元格合并），当前版本不保证识别；应在 `uncertainties` 说明并请求人工确认，而不是静默漏改。

