# Changelog

## 4.0.0 — 2026-12-18

**合并：原 `sci-report` v1.1.0 整体并入本技能，`sci-research` 成为“检索—文献库—成稿”单一技能。**

新增
- `bootstrap.py`：分 core / report / optional 三级做依赖自检，`--install` 自动 pip 安装，`--system` 输出 apt/brew 命令，`--models` 下载多语 ONNX 模型与 tokenizer，`--build-embeddings` 重建词向量；`--json` 输出机器可读报告。
- `report_plan.py`：把“报告引用 N 篇”换算成检索目标、候选池、精读队列、字数区间、章节/图数、核验批次与预计耗时，并在引用数不合理时告警。
- `library.py`：SQLite 文献库（跨检索累积、按 DOI/PMID/arXiv/标题去重）、分诊（keep/maybe/exclude、星标、标签、笔记）、导出（BibTeX/RIS/CSL-JSON/CSV/Markdown/JSON）、统计，以及**单文件离线 HTML 浏览页**（搜索、年份/状态/星标过滤、展开摘要、复制单条 BibTeX、下载筛选结果 .bib）。
- `SKILL.md` 新增 §0 调用协议：**先做依赖自检，再问“是否写报告 / 引用多少篇（70/100/200/300/1000 或自填）”**，然后才检索；两问答案分别落到 `report_plan.json` 与后续写作规模。
- `references/01–07`、`assets/tikz-template.tex`、`scripts/manuscript_audit.py`、`scripts/ref_verify.py`、`scripts/tikz/`（含 checkers）从 `sci-report` 迁入。
- 测试从 17 项扩到 32 项：新增 `tests/test_library_and_plan.py`（库去重/分诊/导出/HTML 离线性、预算换算、bootstrap 报告）与 `tests/test_report_scripts.py`（引用核验、稿件审计、TikZ lint）。

变更
- `research_exports.make_bibtex` 支持 `annote` 字段，用户笔记随 BibTeX 一起导出（Zotero 可读）。
- `_meta.json` 升级为 v4 结构：`requires` 分 core/report/optional，`scripts` 增加 bootstrap/plan/library/audit/verify/tikz。
- SKILL.md 重写为统一工作流：检索 → 建库 → 人工核对 → 按预算写作 → 审计 → 导出；保留 v3.1 的领域词包、curator 预检与数据源修复。

## 1.1.0 — 2026-12-18（原 sci-report）

- 合并 TikZ 相关技能（`tikz`、`tikz-figure-code`、`thesis-figure-skill`）的方法论：图契约、按构造布局、硬约束、编译—检查—看图闭环、学术配图审查。
- 新增 `references/07-tikz-visualization.md`，其中 §7 定义专著/长报告的“可视化解读”章节协议。
- 内置 `scripts/tikz/`：`render_tikz.py`、`lint_tikz.py`、`check_env.py` 及几何/静态检查器。
- 新增 `assets/tikz-template.tex` 起步模板。
- 质量闸门增至 14 项，测试增至 5 项。

## 1.0.0 — 2026-12-18（原 sci-report）

- 首次部署：Nature 风格写作、证据与引用核验、审稿模拟、回复信、导出与 QA。