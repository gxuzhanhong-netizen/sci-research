# 06 导出格式与交付验收

## 1. 格式选择

| 交付物 | 默认格式 | 说明 |
|---|---|---|
| 中文论文/综述/专著 | LaTeX（ctex）+ XeLaTeX → PDF | 结构稳定、公式/引用/目录可靠；保留 `.tex` 源文件 |
| 英文论文 | LaTeX（article）→ PDF | 按目标期刊模板；或 DOCX 若期刊要求 |
| 可编辑报告 | DOCX（按 word 技能） | 生成后回读检查样式/域/引用 |
| 汇报 | PPTX（按 ppt 技能） | 一页一结论；图注来源齐全 |
| 网页/交互 | HTML（按 html 技能） | 适合长报告与图表联动 |

## 2. LaTeX 长文档检查表

- `\documentclass`、字体（ctex 用 Fandol/Noto CJK）、`geometry` 页边距、行距；
- 目录、图表编号、交叉引用（`\label`/`\ref`/`\cite`）两遍以上编译；
- 无 `undefined references/citations`、无 overfull hbox 超 5pt、无缺图；
- 表格用 `booktabs`，长表用 `longtable`/`tabularx`，列宽用 `p{}` 防止溢出；
- 参考文献 DOI 用 `\doi{}` 或纯文本；中文标点下引用前后空格统一；
- 中文字体嵌入：`pdffonts book.pdf` 检查；页数/封面日期与交付一致；
- 渲染抽查封面、目录、含图页、表页、参考文献页。

## 3. 引用与数字一致性

- 摘要、正文、表格、结论中的同一数值一致（含有效数字/单位）；
- 每个 `\cite{}` key 在 bibliography 有定义；每个条目至少被引用一次（除非标注为推荐阅读）；
- 图表在正文首次引用后才出现；编号连续；
- 缩写首次定义且全文统一；术语中英对照一致。

## 4. 交付前总验收（脚本 + 人工）

1. `python3 scripts/ref_verify.py refs.bib --out ref_report.json`：无未解释的 `mismatch/unresolved`。
2. `python3 scripts/manuscript_audit.py main.tex --out audit.json`：undefined=0，duplicate=0；overclaim 词逐条确认。
3. 人工抽检 5–10 条关键引用回原文；检查摘要/结论未超证据。
4. 编译并渲染抽查；文件大小/页数正常。
5. 交付包：成稿 + 源文件 + 证据矩阵/检索说明（必要时）+ 审计报告（内部或附录）。

## 5. 交付回复写法

- 开头直接说交付了什么（书名/报告名、页数/章节范围、核心更新）。
- 用 3–5 条说清：证据基础、结构/内容亮点、真实性与局限、复现方式。
- 不粘贴大段正文；不重复已由交付卡片给出的链接/路径。
- 明确标出哪些是推断、哪些尚待实验验证。
