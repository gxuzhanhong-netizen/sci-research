# Changelog

## 名称统一 — 2027-01-01

- 本 Skill 统一名称为 **SCI Research Beta**（slug `sci-research-beta`）；SKILL.md、README、`_meta.json` 与 `agents/` 显示配置全部同步，不再使用旧中文名。

## 4.1.0-beta.1 — 2027-01-01（SCI Research Beta：内置 odl-pdf + SAG2）

新增
- 建立独立 beta 技能 `sci-research-beta`（统一名称「SCI Research Beta」），完整承继 `sci-research` v4.0.0 的检索、文献库、成稿、TikZ 与审计能力。
- 完整内置 `integrations/odl-pdf/`（上游 OpenDataLoader PDF 技能提交 `8c7310ba`，Apache-2.0；运行时 `opendataloader-pdf` 2.7.0），保留 SKILL.md、6 份 references、4 个上游脚本，并补充 `scripts/odl`、`scripts/odl-hybrid`、`scripts/ensure_cli.sh`。
- 完整内置 `integrations/sag2/`（SAG2 源码提交 `9f932623`，MIT；含本机构建的 `bin/sag2-cli`、references、包装脚本与许可证）。
- 新增 `scripts/pdf_extract.py`：批量调用内置 ODL 抽取 JSON/Markdown，写出 `manifest.json` 并做意图级校验（无文本扫描件标 `ok=false`，失败时去掉 `-q` 抓取诊断）。
- 新增 `scripts/library_corpus.py`：`export` 将文献库 SQLite 记录与 PDF Markdown 导出为语料目录（含清单，目录只放 `.md`）；`build` 用内置 SAG2 建 contentless incremental 索引，支持 rebuild/swap 并打印 search/read/grep/explore/update 命令。
- 新增 `references/08-pdf-and-multihop.md`：PDF 识别触发与校验、SAG2 多跳循环 2–4 跳模板、证据回写文献库与失败处理；SKILL.md 新增 §2.5A/2.5B 路由、扩展自检、交付物与写作闸门 15–17 问。
- `bootstrap.py` 增加 `pdf`（Java + ODL）与 `local`（SAG2）检查及 `pdf_missing`/`local_search_missing` JSON 字段；`_meta.json` 升到 4.1.0-beta.1。
- 新增 `tests/test_beta_integrations.py` 并保持原有 32 项测试通过。
- 新增 `benchmarks/beta_benchmark.py` 与 `docs/V4_1_BETA_BENCHMARK.md`：核心文件/查询规划/预算/文献库导出一致性检查，PDF 文本/表格/无文本校验，SAG2 多跳 fixture 与 2,773 条真实文献库规模基准全部通过。

变更
- 技能 frontmatter 收敛为 `name`/`display_name`/`description`（补齐豆包与 OpenAI 显示配置），版本文本移到 `_meta.json`/CHANGELOG。
- `NOTICE.md` 记录内置第三方技能的来源、提交、许可证与边界（`integrations/` 保留上游许可证）。


## Unreleased — 2027-01-01 安全清理

- `library.py`：内嵌 HTML 模板移至 `assets/library.html`（输出页面逐字节不变），`list/search/export/html` 共用筛选参数注册函数。
- `research_planner.py`：压缩通用词表定义，删除未使用的语言提示常量，修正重复赋值；查询规划结果不变。
- `sci_research.py`：抽取抓取器共用的错误状态、命中数与并行分页辅助函数；移除未使用导入；检索记录与状态输出不变。
- `sci_multilingual.py`：合并翻译状态更新的重复分支。
- 多语数据构建脚本从 `multilingual/scripts/` 移至 `tools/lexicon_build/`（非运行时依赖），并同步 `bootstrap.py --build-embeddings` 与安装说明路径。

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