# SCI Research Beta (v4.1.0-beta.1)

> **统一名称：SCI Research Beta**（slug `sci-research-beta`）。所有 Agent 与文档统一使用此名称，不使用旧中文名。

> **检索 → 文献库 → 成稿：一个技能完成。** 任意学科、任意语言的一条研究问题，变成可人工核对的文献库，再变成按指定引用篇数写成的论文、综述或专著。

开源上游：[gxuzhanhong-netizen/sci-research](https://github.com/gxuzhanhong-netizen/sci-research)（`sci-search` v2.2 的后继；v4 并入原 `sci-report`）。本目录是独立的 **v4.1-beta 技能 SCI Research Beta**（slug `sci-research-beta`），在 v4.0.0 基础上完整内置 `odl-pdf` 与 `sag2` 两个子技能。

v3 的检索内核保持不变：领域无关的数据驱动查询规划、15+ 语言词表、多源检索、去重与透明排序、BibTeX/RIS/CSL-JSON 导出、可复现 manifest。v4 在其上补了三件事——**调用即自检依赖**、**调用即询问是否写报告与引用多少篇**、**每次检索都沉淀成可人工查看的文献库**。

---

## 它解决什么问题

| 常见做法 | 后果 | 本技能的做法 |
|---|---|---|
| 让模型"凭记忆"列参考文献 | 编造 DOI、张冠李戴 | 只用公开学术 API 检索到的元数据，逐条可核验 |
| 检索完给一堆 JSON | 用户无法逐条判断相关性 | 入库 + 生成离线 HTML 浏览页，可搜索/过滤/看摘要/复制 BibTeX |
| 直接写"综述" | 引用数、篇幅、章节全靠感觉 | `report_plan.py` 把"引用 200 篇"换算成检索目标、字数、章节、图数与核验批次 |
| 引用与正文脱节 | 引文漂移、凑引用 | claim–evidence matrix + `manuscript_audit.py` + `ref_verify.py` |
| 结构图靠生成式图片 | 文字乱码、箭头错位 | TikZ 按构造布局 + `lint_tikz.py`（编译/缺字/几何重叠）+ 人工看图 |

## v4.1-beta 新增（融合 odl-pdf 与 sag2）

- **内置 PDF 结构化提取（`integrations/odl-pdf/`）**：OpenDataLoader PDF（ODL）2.7.0；`scripts/pdf_extract.py` 批量把 PDF 转成 JSON（含页码/坐标/元素类型）+ Markdown + `manifest.json`；遇到 PDF 附件、表格、版面、扫描件判断时自动走该流程。ODL 原生命令、静默失败排查、Hybrid/OCR 指南完整保留在 `integrations/odl-pdf/SKILL.md` 与 references/scripts 中。
- **内置 SAG2 本地多跳检索（`integrations/sag2/`）**：自带 `bin/sag2-cli`；`scripts/library_corpus.py` 把文献库与 PDF Markdown 导出为语料目录，并构建可增量更新、可 `read`/`grep` 的 contentless 索引；支持 `search → read → explore/新 query` 的 2–4 跳循环，引用可回溯到 `path`/`doc=`。
- **依赖自检扩展**：`bootstrap.py` 新增 `pdf`（Java + ODL）与 `local`（SAG2）两级检查，缺失只降级对应扩展，不影响 v4 主流程。
- **法规/流程整合**：`references/08-pdf-and-multihop.md` 给出两条链路的触发条件、命令、验证、证据回写与失败处理；写作质量闸门扩到 17 问，交付契约新增 PDF/SAG2 产物与 `multihop_log.csv`。
- **集成测试**：新增 `tests/test_beta_integrations.py`，覆盖 PDF 批量抽取、文献库/PDF→语料导出、SAG2 增量建索引与 `search`/`read` 端到端。

## v4 新增

- **调用即自检**：`bootstrap.py` 分 core / report / optional 三级检查依赖；`--install` 自动补 Python 包，`--system` 给出系统包命令，`--models` 拉取可选多语模型。
- **调用即询问**：先问两件事——*要不要写报告*、*报告引用多少篇（70/100/200/300/1000 或自填）*；用户已说明则跳过，拒答则默认"标准综述 + 100 篇"并声明。
- **引用预算**：`report_plan.py --cites 200 --genre review` → 1600 篇检索目标、约 2.6 万字、8 节、6 幅图、8 批核验、约 312 秒检索。
- **文献库**：`library.py`（SQLite）跨检索累积、按 DOI/PMID/arXiv/标题去重；支持 `keep/maybe/exclude` 分诊、星标、标签、笔记；导出 BibTeX / RIS / CSL-JSON / CSV / Markdown。
- **人工浏览页**：`library.py html` 生成单文件离线 HTML，带搜索、年份/状态/星标过滤、摘要展开、单条 BibTeX 复制、筛选结果 `.bib` 下载。
- **成稿能力整体并入**：`references/01–07`、`assets/tikz-template.tex`、`scripts/manuscript_audit.py`、`scripts/ref_verify.py`、`scripts/tikz/`（含 checkers）。
- **32 项离线测试**：查询规划、评分、导出、清单、引用核验、稿件审计、文献库、预算、TikZ 编译。

## 快速开始

```bash
# 0. 环境自检（core / report / pdf / local / optional）
python3 bootstrap.py
```

```bash
# 1. 环境自检（缺什么直接告诉你，并给修复命令）
python3 bootstrap.py
python3 bootstrap.py --install        # 自动装缺失的 Python 包
python3 bootstrap.py --system         # 系统包（LaTeX/poppler/字体）命令

# 2. 检索（默认目标 1000 篇核心相关）
python3 sci_research.py "plutonium soil depth profile" --target 1000 --out-dir results/pu

# 3. 入库 + 生成可人工核对的浏览页
python3 library.py ingest results/pu/results.json --run-id pu
python3 library.py html --out library/library.html

# 4. 分诊后只导出要引用的文献
python3 library.py mark 3f2a91c8 --status keep --star --note "有 0–15 cm 分层数据"
python3 library.py export --out library/refs.bib --format bib --status keep

# 5. 规划并写作（示例：200 篇引用的综述）
python3 report_plan.py --cites 200 --genre review --json report_plan.json

# 6. 可选：PDF → 结构化提取（触发 odl-pdf）
python3 scripts/pdf_extract.py paper.pdf --out-dir extracted/paper

# 7. 可选：文献库 + PDF → SAG2 本地多跳检索
python3 scripts/library_corpus.py export --library library/library.sqlite3 \
  --pdf-dir extracted/markdown --out-dir local_corpus
python3 scripts/library_corpus.py build --corpus local_corpus \
  --index local_corpus.sag2.sqlite --index-workers 2
integrations/sag2/scripts/sag2 search --index local_corpus.sag2.sqlite \
  --source-dir local_corpus --query "你的问题" --limit 10 --json
```

## 三层能力

### 1) 检索层 `sci_research.py`

```bash
python3 sci_research.py "<query>" --target 1000 --out-dir results/run1
python3 sci_research.py "固态电解质的锂离子电池研究进展" --target 1000
python3 sci_research.py "обучение с подкреплением" --target 1000
python3 sci_research.py "Alzheimer's disease biomarker" --year-from 2020 --open-access --target 500
python3 sci_research.py "MXene supercapacitor electrodes" --limit 20 --source pubmed
```

- 多源：PubMed、Europe PMC、OpenAlex、Semantic Scholar、Crossref、OpenAIRE、arXiv；可选 WoS / Scopus / Springer（有 key 才启用，无 key 干净跳过）。
- 查询规划由开放词表驱动（`lexicons/concepts.json` 168 个通用概念、`lexicons/zh_en.json` 534 条中英术语、`multilingual/lexicon.json.gz` 33,195 词条 / 245,065 译名），15+ 语言；领域词包按 `activation_terms` 激活，`--auto-lexicon` 做 curator 预检并写入 manifest。
- 输出：`results.json`、`results.csv`、`results.md`、`results.bib`、`results.ris`、`results.csl.json`、`stats.json`、`manifest.json`（含每个文件的 SHA-256）。
- 目标未达成时如实报告 `target_met: false` 与各源状态，不用不相关记录凑数。

### 2) 文献库层 `library.py`

```bash
python3 library.py ingest results/run1/results.json --run-id run1
python3 library.py list --query plutonium --year-from 2015 --status inbox --limit 30
python3 library.py show 3f2a91c8
python3 library.py mark 3f2a91c8 --status keep --star --note "有剖面数据"
python3 library.py tag  3f2a91c8 --add 近源场
python3 library.py export --out library/refs.bib --format bib --status keep
python3 library.py export --out library/refs.ris --format ris --status keep
python3 library.py export --out library/table.csv --format csv
python3 library.py html --out library/library.html
python3 library.py stats
python3 library.py runs
```

- 库文件默认 `./library/library.sqlite3`，可用 `--db` 或环境变量 `SCI_LIBRARY_DB` 指定。
- 去重优先级：DOI → PMID → arXiv ID → 规范化标题；同一文献多次命中时合并来源、取最高相关度，保留已有分诊与笔记。
- 状态流：`inbox`（待读）→ `keep` / `maybe` / `exclude`；**报告只引用 `keep`**。
- HTML 浏览页为离线单文件（无 CDN、无网络请求），可直接发给合作者核对。

### 3) 成稿层（规范在 `references/`，工具在 `scripts/`）

| 环节 | 文件 | 用途 |
|---|---|---|
| 证据与引用 | `references/01-evidence-and-citation.md` | 证据分级、claim–evidence matrix、引文核验 |
| 故事与结构 | `references/02-story-and-structure.md` | thesis、故事骨架、章节表、专著/综述结构 |
| 语言与润色 | `references/03-language-and-revision.md` | 五拍段落、动词强度、去 AI 腔、中译英 |
| 图表 | `references/04-figures-and-tables.md` | 图型选择、caption 规范、表格设计 |
| 审稿与回复 | `references/05-review-and-response.md` | 三视角审稿、Blocking/Major/Minor、逐点回复 |
| 导出与验收 | `references/06-export-and-qa.md` | LaTeX/PDF/Word/PPT 与编译检查清单 |
| TikZ 与可视化解读 | `references/07-tikz-visualization.md` | 图契约、按构造布局、硬约束、专著可视化解读章 |
| 引用核验 | `scripts/ref_verify.py` | Crossref 逐条比对 DOI/题名/作者/年份 |
| 稿件审计 | `scripts/manuscript_audit.py` | 未定义引用、未引用条目、重复 key、缺 DOI、过度断言、字数 |
| TikZ 检查 | `scripts/tikz/lint_tikz.py`、`render_tikz.py`、`check_env.py` | 编译、缺字、几何重叠、PNG 渲染 |

## 调用协议（给 Agent 的约定）

1. **先自检**：`python3 bootstrap.py`；core 缺失先修，report 缺失则说明"可检索但暂时不能出 PDF"。
2. **再问两件事**：是否写报告？引用多少篇？（70 / 100 / 200 / 300 / 1000，可自填）
   - 用户已明确 → 不重复问；
   - 用户拒答 → 默认"标准综述 + 100 篇"，并在开头声明假设。
3. **然后按预算执行**：`report_plan.py` 给出检索目标与写作规模；检索 → 入库 → HTML 核对 → 分诊 → 写作 → 审计 → 导出。
4. **路由扩展**：遇到 PDF 走 `scripts/pdf_extract.py` / `integrations/odl-pdf/`；遇到多级/多跳/本地全文检索走 `scripts/library_corpus.py` + `integrations/sag2/`，两者产物都回写文献库并纳入引用证据链。

## 环境要求

| 级别 | 组件 | 缺失后果 |
|---|---|---|
| core | Python ≥ 3.10、`requests` | 无法检索 |
| report | XeLaTeX + `ctex`、`pdftoppm`、`PyMuPDF`、TikZ/pgfplots、Noto CJK 字体 | 可检索建库，不能出 PDF/图 |
| optional | `numpy`、`onnxruntime`、`tokenizers`、`pdfplumber`、`opencc` | 多语 OOV 回退、PDF 表格抽取、简繁转换降级 |
| pdf | Java 11+、`opendataloader-pdf` 2.7.0（内置 `integrations/odl-pdf/` 包装器；Hybrid/OCR 为可选 extra） | 不能从 PDF 提取结构化文本 |
| local | 内置 `integrations/sag2/bin/sag2-cli`（Rust >= 1.88 仅在重编译时需要） | 本地多跳检索不可用 |

```bash
python3 bootstrap.py --install          # Python 包
python3 bootstrap.py --system           # 打印 apt/brew 命令（root 下会执行）
python3 bootstrap.py --models           # 可选多语模型（ONNX + tokenizer）
python3 bootstrap.py --build-embeddings # 重建 term_embeddings.npz
bash integrations/odl-pdf/scripts/ensure_cli.sh   # 检查/补齐 Java+ODL（当前环境已装）
bash integrations/sag2/scripts/ensure_cli.sh      # 检查内置 SAG2 二进制（缺失时才需 Rust 重建）
```

## 目录结构

```
sci-research/
├── SKILL.md                     # Agent 入口：调用协议 + 工作流 + 质量闸门
├── README.md
├── bootstrap.py                 # 依赖自检 / 安装 / 模型下载
├── report_plan.py               # 引用篇数 → 检索与写作预算
├── sci_research.py              # 多源检索、排序、导出
├── research_planner.py          # 数据驱动查询规划
├── research_exports.py          # BibTeX / RIS / CSL-JSON / manifest
├── sci_multilingual.py          # 多语词表 + ONNX 回退
├── library.py                   # 文献库：入库/分诊/导出/HTML
├── sci_eval.py                  # 独立基准评测
├── lexicon_curator.py           # 领域词包 gaps/validate/install
├── journal_db.json
├── lexicons/                    # concepts、zh_en、domains/*、schema
├── multilingual/                # lexicon.json.gz、INSTALL.md、构建脚本
├── references/01..07            # 写作规范
├── assets/tikz-template.tex
├── scripts/                     # manuscript_audit、ref_verify、tikz/*、pdf_extract.py、library_corpus.py
├── integrations/odl-pdf/        # 内置 PDF 结构化提取子技能（Apache-2.0）
├── integrations/sag2/           # 内置 SAG2 多跳检索子技能 + bin/sag2-cli（MIT）
├── references/08-pdf-and-multihop.md  # PDF 与多跳检索规程
├── tests/                       # 32 项原有测试 + beta 集成测试
├── benchmarks/cases.json
└── docs/                        # 学术规范与版本报告
```

## 数据源与学术礼仪

- 只用公开学术 API 的元数据；遵守各平台条款与速率限制；默认携带礼貌 `mailto`（`CROSSREF_MAILTO` / `OPENALEX_EMAIL` / `NCBI_EMAIL` 可覆盖）。
- 不抓取付费全文，不编造记录；引用前请以 DOI/出版社页面复核书目信息。
- 可选 API key 写入 `~/.aut_sci_write/.env` 或技能内 `.env`（`.gitignore` 已排除）：
  `NCBI_API_KEY`、`OPENALEX_API_KEY`、`SEMANTIC_SCHOLAR_API_KEY`、`CROSSREF_MAILTO`、`WOS_API_KEY`、`SCOPUS_API_KEY`(+`ELSEVIER_INSTTOKEN`)、`SPRINGER_API_KEY`、`SPRINGER_OA_API_KEY`。

## 测试与评测

```bash
python3 -m unittest discover -s tests -v          # 36 项离线测试（32 项原有 + 4 项 beta 集成）
python3 sci_eval.py --case benchmarks/cases.json --all --target 1000 --out-dir eval_all

# Beta 基线与集成基准：核心一致性 + 查询规划/预算/文献库导出 + PDF + SAG2
python3 benchmarks/beta_benchmark.py --baseline ../sci-research \
  --library library/library.sqlite3 --work-dir /tmp/beta-bench
```

最近一次基准结果见 `docs/V4_1_BETA_BENCHMARK.md`：核心文件 54/54 SHA-256 一致、查询规划 10/10 一致、文献库导出格式一致、基线 32 项与 beta 36 项测试全部通过；PDF 文本/表格/无文本拦截通过；SAG2 在 2,773 条真实文献库上建索引约 1.6 s、索引 8.95 MB、检索中位约 0.10 s，增量更新通过。

## 许可与致谢

MIT（`integrations/odl-pdf/` 为 Apache-2.0，`integrations/sag2/` 为 MIT；详见 [NOTICE.md](NOTICE.md)）。方法论来源与数据许可见 NOTICE；版本变更见 [CHANGELOG.md](CHANGELOG.md)。