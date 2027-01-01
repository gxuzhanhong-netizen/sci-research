---
name: sci-research-beta
display_name: "SCI Research Beta"
description: "SCI Research Beta（sci-research-beta）：从文献检索到成稿的一体化科研 Beta 技能（v4.1-beta），在 sci-research v4 基础上内置 OpenDataLoader PDF 结构化提取（odl-pdf）与 SAG2 本地全文/多跳检索。一条研究问题 → 多源检索（PubMed/Europe PMC/OpenAlex/Semantic Scholar/Crossref/OpenAIRE/arXiv，可选 WoS/Scopus/Springer）→ 本地文献库（SQLite + BibTeX/RIS/CSL-JSON/CSV + 离线 HTML 人工分诊）→ 按用户指定引用篇数写论文/综述/专著/技术报告（Nature 风格结构、TikZ 图与可视化解读、引用核验、模拟审稿、LaTeX/PDF 导出）。遇到 PDF 文本/表格/版面/扫描件识别时走内置 odl-pdf 流程；遇到多级检索、多跳检索、本地全文检索、相关文档探索或多轮追问证据时走内置 SAG2 流程。调用时先自检依赖并询问是否写报告、报告引用多少篇文献。支持中英俄德法西日韩阿等 15+ 语言。"
---

# SCI Research Beta

> **统一名称：SCI Research Beta**（slug：`sci-research-beta`）。所有 Agent 在文档、对话、报告与交付物中统一使用此名称，不使用旧中文名。

**一条研究问题 → 可人工核对的文献库 → 按指定引用篇数写成的报告；PDF 识别与多跳检索也已内置。**

v4.1-beta 在 v4 基础上内置两个子技能：`integrations/odl-pdf/`（OpenDataLoader PDF 结构化提取）与 `integrations/sag2/`（SAG2 本地全文/多跳检索）。写作规范、TikZ 绘图、引用审计、模拟审稿继续保留在 `references/` 与 `scripts/` 里。

---

## 0. 调用协议（每次调用先做这三步）

### Step A — 依赖自检（必做，先于一切检索）

```bash
python3 bootstrap.py            # 只检查：core / report / pdf / local / optional 清单
python3 bootstrap.py --install  # 自动 pip 安装缺失的 Python 包
python3 bootstrap.py --system   # 打印（root 下执行）apt/brew 安装命令
python3 bootstrap.py --models   # 可选：下载多语 ONNX 模型与 tokenizer
```

- **core**（`Python>=3.10`、`requests`）缺失 → 检索无法运行，先修再继续，并把修复命令告诉用户。
- **report**（`xelatex`+`ctex`、`pdftoppm`、`PyMuPDF`、TikZ 宏包、Noto CJK 字体）缺失 → 检索与文献库仍可用；若用户要成稿，先 `--install`，系统包按 `--system` 输出的命令请用户执行。
- **optional**（`numpy`/`onnxruntime`/`tokenizers`/`pdfplumber`/`opencc`）缺失只降级：多语 OOV 语义回退、PDF 表格抽取不可用，其余照常。
- **pdf**（Java 11+、内置 `integrations/odl-pdf/`）缺失 → PDF 识别不可用；按 `bootstrap.py` 输出的 fix 运行 `integrations/odl-pdf/scripts/ensure_cli.sh`。
- **local**（内置 `integrations/sag2/`）缺失 → 本地多跳检索不可用；运行 `integrations/sag2/scripts/ensure_cli.sh`（Rust >= 1.88，仅源码重建时需要）。
- 自检结果写进交付说明（"环境：Python 3.12 / XeLaTeX OK / odl-pdf OK / sag2 OK / 模型未装，多语回退降级"），不要假装齐全。

### Step B — 两问前置（必问，除非用户已明确）

**在开始检索之前**，用 `interaction_ask` 一次性问清（无此工具时在正文里直接问，并给出默认值）：

| 问题 | 选项 |
|---|---|
| ① 要不要在检索后写报告？ | 只检索 + 建文献库（不写正文）／速览简报／标准综述／深度综述或专著 |
| ② 报告计划引用多少篇文献？ | 70 ／ 100 ／ 200 ／ 300 ／ 1000（也允许用户自填任意篇数） |

规则：
- 用户已经说了（"写篇 200 篇引用的综述""只要文献，不要写"）→ **不要再问**，直接执行并复述你的理解。
- 用户只说了"查文献"→ 仍要问①；②只在①不是"只检索"时才需要。
- 用户拒答或要求直接开始 → 用默认值：**写标准综述、引用 100 篇**，并在开头一行声明该假设。
- 把答案落盘，后续所有环节以它为准：`report_plan.py --cites N --genre G --json report_plan.json`。

### Step C — 换算预算（回答"能不能写完"）

```bash
python3 report_plan.py --cites 200 --genre review --json report_plan.json
```

输出检索目标、候选池、精读队列、字数区间、章节/图数、核验批次与预计耗时；`warnings` 会在引用数不合理（<10、>600、目标 >6000、专著却只给 80 篇）时提示调整。**引用篇数不是文末数字，而是检索目标与写作规模的约束**：200 篇引用意味着约 1600 篇核心相关候选、约 2.6 万字、8 节、6 幅图。

> **扩展路由（v4.1-beta）**：遇到 PDF 附件、下载的 PDF、需要表格/版面/页码识别 → 先读 `references/08-pdf-and-multihop.md` §1，并加载 `integrations/odl-pdf/SKILL.md` 按需使用；遇到多级/多跳检索、本地全文检索、相关文档探索 → 读 `references/08-pdf-and-multihop.md` §2，并加载 `integrations/sag2/SKILL.md`。两条链路的输出都要接回文献库 `keep` 池与 claim–evidence matrix。

---

## 1. 检索（证据入口）

```bash
python3 sci_research.py "<检索式>" --target 1000 --out-dir results/<slug>
python3 sci_research.py "固态电解质的锂离子电池研究进展" --target 1000 --out-dir results/ssb
python3 sci_research.py "Alzheimer's disease biomarker" --year-from 2020 --open-access --target 500
python3 sci_research.py "MXene supercapacitor electrodes" --limit 20 --source pubmed   # 快速探路
```

- 查询规划由开放词表驱动（`lexicons/concepts.json`、`lexicons/zh_en.json`、`multilingual/lexicon.json.gz`），任意学科、任意语言；领域词包（`lexicons/domains/*.json`）只在 `activation_terms` 命中时合并，`--auto-lexicon` 会做 curator 预检并把激活词包写进 manifest。
- 产出：`results.json` / `results.csv` / `results.md` / **`results.bib` / `results.ris` / `results.csl.json`** / `stats.json` / `manifest.json`（含每个文件的 SHA-256）。
- 目标未达成时如实报告 `target_met: false` 与各源命中数，**不拿不相关记录凑数**。
- 关键参数：`--target/--limit`、`--source`、`--source-limit`、`--out-dir`、`--top`、`--full-md`、`--strict`、`--timeout`（默认 420 s）、`--no-expand`、`--year-from/--year-to`、`--open-access`、`--no-cache`、`--auto-lexicon`。

## 2. 文献库（每次都建，供人工核对）

检索只是"捞回来"，**文献库才是可交付、可复核的资产**。任何 ≥20 条命中的检索都要建库：

```bash
python3 library.py ingest results/<slug>/results.json --run-id <slug>   # 按 DOI/PMID/arXiv/标题去重，跨检索累积
python3 library.py list --query "plutonium" --year-from 2015 --limit 30  # 命令行速览
python3 library.py show <ID>                                            # 摘要 + BibTeX + 元数据
python3 library.py html --out library/library.html                      # 单文件离线浏览页（推荐交付）
python3 library.py export --out library/all.bib   --format bib           # 全库 BibTeX
python3 library.py export --out library/refs.bib  --format bib --status keep   # 只导出确定要引用的
python3 library.py export --out library/refs.ris  --format ris
python3 library.py export --out library/refs.csl.json --format csl
python3 library.py export --out library/table.csv --format csv
python3 library.py stats                                                # 年份/期刊/状态分布
```

**人工查看是流程的一部分，不是可选装饰**：

1. 生成 `library.html` 后**把文件交给用户打开**（离线单文件，不发任何网络请求），页面支持按标题/摘要/作者/期刊/DOI 搜索、按年份/状态/星标过滤、展开摘要、复制单条 BibTeX、下载当前筛选结果的 `.bib`。
2. 用户逐条核对后，用命令写回分诊结果：
   ```bash
   python3 library.py mark <ID> --status keep --star --note "有 0–15 cm 分层数据"
   python3 library.py mark <ID> --status exclude --note "只有总活度，无剖面"
   python3 library.py tag  <ID> --add 近源场
   ```
3. **报告只能引用 `keep` 的记录**：`export --status keep` 生成 `refs.bib`，写作阶段以它为唯一引用池；`inbox`/`maybe` 不得进正文。
4. 每次重新入库或改分诊后重跑 `html`，让浏览页与库同步。

## 2.5 PDF 解析与多跳检索（v4.1-beta 内置扩展）

两条扩展都随技能打包，不需要再单独加载兄弟技能；详细规程见 `references/08-pdf-and-multihop.md`。

### 2.5A PDF 识别（内置 odl-pdf）

触发：任何 PDF 输入、PDF 表格/公式/版面抽取、扫描件判断、需要把 PDF 变成可检索证据。

```bash
python3 scripts/pdf_extract.py paper.pdf --out-dir extracted/paper
python3 scripts/pdf_extract.py pdfs/ --out-dir extracted/ --workers 2
# 复杂选项先读已安装版本 help：
integrations/odl-pdf/scripts/odl --help
```

- 产出 `extracted/.../json/<slug>.json`（含页码/坐标/元素类型）、`markdown/<slug>.md`、`manifest.json`（`ok/text_elements/tables/pages`）。
- **退出码 0 不等于成功**：以 `manifest.json` 的 `ok` 与元素统计为准；无文本的扫描件按 `integrations/odl-pdf/SKILL.md` 走 OCR/Hybrid（本部署的 `[hybrid]` 为可选未预装，缺失时如实说明，不要伪造 OCR 结果）。
- 复杂任务先读 `integrations/odl-pdf/scripts/odl --help`，再按 `integrations/odl-pdf/SKILL.md` 的静默失败清单校验；需要核对单个 JSON 时用 `integrations/odl-pdf/scripts/verify-json.py`。
- 引用 PDF 证据时保留文件路径 + 页码（JSON `page number`）或原句；PDF 文本不能代替书目元数据。

### 2.5B 多级检索与多跳检索（内置 SAG2）

触发：需要在文献库或 PDF 全文中多轮追问、从命中 A 跳到 B、找相关文档、grep 数字/术语，或本地语料足够支撑问题时。

```bash
# 1) 文献库 + PDF Markdown → 本地语料
python3 scripts/library_corpus.py export --library library/library.sqlite3 \
  --pdf-dir extracted/markdown --out-dir local_corpus
# 2) 建 contentless incremental 索引（可 update；read/grep/explore 要带 --source-dir）
python3 scripts/library_corpus.py build --corpus local_corpus \
  --index local_corpus.sag2.sqlite --index-workers 2
# 3) 检索 → 读回正文 → 抽新术语/矛盾 → 下一跳
SAG2=integrations/sag2/scripts/sag2
"$SAG2" search  --index local_corpus.sag2.sqlite --source-dir local_corpus --query "..." --limit 10 --json
"$SAG2" read    --index local_corpus.sag2.sqlite --source-dir local_corpus --path <path> --offset 0 --length 2000 --json
"$SAG2" explore --index local_corpus.sag2.sqlite --source-dir local_corpus --document <doc_id> --limit 5
"$SAG2" update  --index local_corpus.sag2.sqlite --input local_corpus --index-workers 2
```

- 多跳循环 2–4 跳：每跳一个完整 query → `search` → `read` 核读 → 抽取新术语/方法/反例 → 生成下一跳 query 或 `explore`；把 `hop,query,path,document_id,excerpt,stance,next_terms` 写入 `multihop_log.csv`，停跳条件与完整模板见 `references/08-pdf-and-multihop.md` §2.4。
- 只引用本次真实返回的 `doc=`/`path` 与标题；本地检索不冒充公网穷尽，发现的新术语要回接 `sci_research.py` 外部检索并 `library.py ingest` 到同一文献库。
- 详细参数以 `integrations/sag2/scripts/sag2 <command> --help` 为准；完整约束读 `integrations/sag2/SKILL.md` 与 `references/parameters.md`。

## 3. 成稿流水线（用户要报告时）

任务路由（只读当前需要的 1–2 个模块，不要通读）：

| 任务 | 先读 | 再读 |
|---|---|---|
| 从零写论文/综述/书 | `references/02-story-and-structure.md` | `03`、`04`、`06` |
| 证据综合/引用管理 | `references/01-evidence-and-citation.md` | `02`、`05` |
| 润色、改写、中译英 | `references/03-language-and-revision.md` | `02` |
| 画图/做表/图注 | `references/04-figures-and-tables.md` | `06` |
| 机制图/TikZ/pgfplots | `references/07-tikz-visualization.md` | `04`、`assets/tikz-template.tex`、`scripts/tikz/` |
| 专著可视化解读章 | `references/07-tikz-visualization.md` §7 | `02`、`04` |
| PDF 解析/表格/OCR 判断 | `references/08-pdf-and-multihop.md` §1 + `integrations/odl-pdf/SKILL.md` | `integrations/odl-pdf/references/` |
| 多级/多跳本地检索 | `references/08-pdf-and-multihop.md` §2 + `integrations/sag2/SKILL.md` | `integrations/sag2/references/parameters.md`、`scripts/library_corpus.py` |
| 查引用/核对参考文献 | `references/01-evidence-and-citation.md` | `scripts/ref_verify.py` |
| 自审稿/审稿回复 | `references/05-review-and-response.md` | `scripts/manuscript_audit.py`、`03`、`06` |

### 八步

1. **Intake**：确认文体、读者、语言、篇幅、目标格式；篇幅以 `report_plan.json` 的字数区间为准。
2. **Evidence**：以 `refs.bib`（keep 池）为引用池，建 claim–evidence matrix（每条主张：支持/反驳/中性证据、强度、可引原句或页码）。缺证据的主张降级为假设或删除。 PDF 证据走 §2.5A 抽取并保留页码/坐标；多跳证据走 §2.5B 并写 `multihop_log.csv`。
3. **Story**：一句话 thesis（对象+矛盾+回答）→ 故事骨架（Discovery / Mechanism / Problem-solver / Contradiction / Field-map / Systematic review / Book synthesis）→ 章节表（读者问题、本章 claim、证据、图表、衔接）。**章节数、字数、图数对齐 `report_plan.json`**。
4. **Draft**：每段五拍——claim → evidence（cite）→ interpretation → boundary/alternative → bridge。先写证据章，再写引言/讨论，最后摘要与标题。
5. **Figures**：一图一结论，正文先提问再引图，caption 自包含（对象、方法、n、误差、来源）。机制图/框架图/路线图走 TikZ 子流程：图契约 → 按构造布局 → `python3 scripts/tikz/lint_tikz.py fig.tex`（静态+编译+缺字必须 0+几何重叠）→ `render_tikz.py` → **用 Read 打开 PNG 亲眼看** → 改到干净再交付。
6. **Citation audit**：`python3 scripts/manuscript_audit.py draft.tex`（未定义引用、未引用条目、重复 key、缺 DOI、过度断言、章节字数）；`python3 scripts/ref_verify.py refs.bib --out ref_report.json` 逐条核 DOI/题名/年份。引用数偏离目标 ±10% 要说明原因。
7. **Red team**：按 `05` 用三种视角审（证据/统计、领域专家、跨领域读者），冻结 Blocking/Major/Minor 后统一修改。
8. **Export**：中文长文默认 LaTeX(ctex)+XeLaTeX 两遍编译；查 0 undefined citation、0 missing figure、目录页码、表格不溢出、`Missing character` 为 0、TikZ 图已目检。

### 写作质量闸门（提交前 17 问）

1. 标题是否说出问题/发现/对象？ 2. 摘要是否含背景张力→缺口→本文→关键数字→边界？ 3. 引言第 3–5 段是否给出具体 gap（不是"研究较少"）？ 4. 每个证据小节首句是否是可检验 claim？ 5. 图表是否都在正文被引用且图注自包含？ 6. 强结论是否标注证据等级与边界？ 7. 是否区分"无发现"与"没测"？ 8. 是否报告矛盾证据与失败案例？ 9. 机制是否标为 hypothesis？ 10. 引用是否一手、可核验、与 claim 对齐（有无引文漂移）？ 11. 是否删掉 AI 腔与空泛结语？ 12. 是否说明方法局限与外推边界？ 13. 结构图是否走完"图契约—构造布局—编译—看图"且缺字为 0？ 14. 可视化解读章是否一图一问、配足解读、可回溯到正文？
15. 若用了 PDF 抽取：`manifest.json` 中目标文档 `ok=true`，PDF 证据能定位到页码/原句，未把无文本的扫描件当识别成功？
16. 若用了 SAG2 多跳：保留 `multihop_log.csv`，每条引用来自实际 `search` 命中并用 `read` 核读，未只看标题下结论？
17. 引用池是否仍只来自文献库 `keep` 记录，PDF 文本与本地语料没有被当成未核验的公共文献？

## 4. 交付契约

- **只要检索**：`results.json/.bib/.ris/.csl.json/.csv/.md` + `library/library.html` + `library/all.bib`（或按分诊导出的 `refs.bib`）+ 一句话说明检索式、日期、源状态、`target_met`。
- **要报告**：`main.tex` + `main.pdf`（或 DOCX）+ `refs.bib` + `evidence_matrix.csv` + `review_report.md`（+ `response_letter.md`）；专著另附分章源文件与 TikZ `.tex`。
- 任何交付都附"证据与限制摘要"：用了哪些源、纳排标准、哪些结论是推断、哪些仍空白。
- **若用了 PDF/SAG2**：附 `extracted/manifest.json`、`local_corpus.manifest.json`、`multihop_log.csv`（以及抽取的 Markdown/JSON）；索引可用 `python3 scripts/library_corpus.py build ... --rebuild` 复现。
- 交付前确认：库内记录与正文引用一致；`library.html` 是重新生成的；没有把 `inbox` 记录写进正文。

## 5. CLI 速查

| 命令 | 用途 |
|---|---|
| `bootstrap.py [--install/--system/--models/--json]` | 依赖自检与安装 |
| `report_plan.py --cites N --genre brief\|report\|review\|monograph` | 引用篇数 → 检索/写作预算 |
| `sci_research.py "<query>" --target N --out-dir DIR` | 多源检索与导出 |
| `library.py ingest/list/show/mark/tag/export/html/stats/runs` | 文献库全流程 |
| `scripts/ref_verify.py refs.bib [--offline]` | DOI/题名/年份核验 |
| `scripts/manuscript_audit.py draft.tex` | 引用与断言审计 |
| `scripts/tikz/lint_tikz.py fig.tex` / `render_tikz.py` | TikZ 检查与渲染 |
| `scripts/pdf_extract.py INPUT --out-dir DIR` | 内置 odl-pdf 批量 PDF → JSON/Markdown + manifest |
| `scripts/library_corpus.py export/build` | 文献库 + PDF 文本 → SAG2 语料目录与增量索引 |
| `integrations/odl-pdf/scripts/odl` / `verify-json.py` | ODL 原生命令入口与 JSON 结构校验 |
| `integrations/sag2/scripts/sag2` | SAG2 建索引/search/read/explore/grep/update |
| `python3 -m unittest discover -s tests -v` | 全部离线测试 |
| `sci_eval.py --case benchmarks/cases.json --all` | 检索基准评测 |

## 6. 目录结构

```
sci-research-beta/
├── SKILL.md                     # 本文件：调用协议 + 全部工作流
├── README.md                    # 面向使用者的说明与安装
├── bootstrap.py                 # 依赖自检/安装/模型下载
├── report_plan.py               # 引用篇数 → 预算
├── sci_research.py              # 检索主程序（多源、排序、导出）
├── research_planner.py          # 数据驱动查询规划
├── research_exports.py          # BibTeX/RIS/CSL-JSON/manifest
├── sci_multilingual.py          # 多语词表 + ONNX 回退
├── library.py                   # 文献库：入库/分诊/导出/HTML
├── sci_eval.py                  # 独立基准评测
├── lexicon_curator.py           # 领域词包 gaps/validate/install
├── lexicons/                    # concepts.json、zh_en.json、domains/*.json、schema
├── multilingual/                # lexicon.json.gz、INSTALL.md（大模型不入库）
├── tools/lexicon_build/         # 多语词表/向量离线构建脚本（非运行时依赖）
├── references/01..08            # 写作/引用/图表/TikZ/审稿/导出 + PDF/多跳规范
├── assets/tikz-template.tex     # TikZ 起步模板
├── scripts/manuscript_audit.py  # 引用/断言/字数审计
├── scripts/ref_verify.py        # Crossref 核验
├── scripts/tikz/                # lint / render / check_env + checkers
├── scripts/pdf_extract.py       # 内置 odl-pdf：PDF 批量结构化提取 + manifest
├── scripts/library_corpus.py    # 文献库/PDF 文本 → SAG2 语料与增量索引
├── integrations/odl-pdf/        # 内置 OpenDataLoader PDF 技能（完整 references/scripts/assets）
├── integrations/sag2/           # 内置 SAG2 本地检索技能（含 bin/sag2-cli、references/scripts）
├── references/08-pdf-and-multihop.md  # PDF 解析与多跳检索规程
├── tests/                       # 离线测试（含 beta 集成测试）
├── benchmarks/cases.json        # 10 个跨学科/跨语言评测用例
└── docs/                        # 学术规范与版本报告
```

## 7. 配置、数据源与限制

**可选配置** `~/.aut_sci_write/.env` 或技能内 `.env`（不入库）：`NCBI_API_KEY/EMAIL/TOOL`、`OPENALEX_API_KEY/EMAIL`、`SEMANTIC_SCHOLAR_API_KEY`、`CROSSREF_MAILTO`、`WOS_API_KEY`、`SCOPUS_API_KEY`(+`ELSEVIER_INSTTOKEN`)、`SPRINGER_API_KEY`、`SPRINGER_OA_API_KEY`。无 key 也能跑，限流源会标 `rate_limited` 并隔离。

**数据源行为**：OpenAlex 无 key 时用 `page=` 分页；Semantic Scholar 先试 `/paper/search/bulk` 再回退分页；OpenAIRE 用 10 条小页；Europe PMC 503 隔离；默认发礼貌 `mailto`（`CROSSREF_MAILTO` 等可覆盖）。所有元数据只来自公开学术 API，**不抓取付费全文、不编造记录**。

**限制**：召回受源可用性与查询宽度约束，窄主题可能真的不足 1000 篇（如实报 `target_met:false`）；共享 IP 易遇 429；词表对罕见词形退化为精确 token 或向量检索；`library.html` 是只读快照，分诊需用 `mark` 命令写回后重新生成。

## 8. 与其他技能协作

- `sheet/xlsx`：证据矩阵、文献计量表；`word/ppt/html`：其他交付格式。
- `doubao-visualization`：回答内嵌图表；`TikZ` 系列技能的方法已并入 `references/07` + `scripts/tikz/`，不必再单独加载。
- `odl-pdf` 与 `sag2` 已完整内置在 `integrations/`，优先用内置路径；需要单独调用时也保留独立技能入口。
- 来源与许可：见 `NOTICE.md`（TikZ 方法吸收自 `tikz`、`tikz-figure-code`、`thesis-figure-skill`；v4.1-beta 内置 OpenDataLoader PDF（Apache-2.0）与 SAG2（MIT），许可证在 `integrations/*/assets/`；Nature 风格结构参考公开写作规范）。
- 不编造文献/DOI/数据/审稿意见；引用标准法规必须给版本年份；用户材料与检索冲突时如实并列。