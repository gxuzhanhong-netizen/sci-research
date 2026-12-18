---
name: sci-research
description: 从文献检索到成稿的一体化科研技能（v4）。一条研究问题 → 多源检索（PubMed/Europe PMC/OpenAlex/Semantic Scholar/Crossref/OpenAIRE/arXiv，可选 WoS/Scopus/Springer）→ 沉淀为本地文献库（SQLite + BibTeX/RIS/CSL-JSON/CSV + 可离线浏览的单文件 HTML，支持人工分诊）→ 按用户指定的引用篇数撰写论文/综述/专著/技术报告（Nature 风格结构、TikZ 图与可视化解读、引用核验、模拟审稿、LaTeX/PDF 导出）。调用时会先自检依赖，并询问是否需要写报告、报告引用多少篇文献。支持中英俄德法西日韩阿等 15+ 语言。
author: gxuzhanhong-netizen
version: 4.0.0
license: MIT
triggers:
  # 检索
  - 搜索文献
  - 查文献
  - 找论文
  - 最新论文
  - 相关文献
  - 文献检索
  - 文献综述
  - 学术检索
  - 开题
  - 参考文献
  - 导出参考文献
  - 文献库
  - 影响因子
  - 期刊分区
  - Web of Science
  - WoS
  - SCI检索
  - arXiv
  - PubMed
  - Springer
  - Scopus
  - Elsevier
  - Semantic Scholar
  - OpenAlex
  - Crossref
  - find papers
  - search papers
  - literature search
  - systematic review
  - citation export
  # 写作
  - 科研写作
  - 写论文
  - 写综述
  - 写书
  - 学术专著
  - 写报告
  - Nature 风格
  - 论文润色
  - 学术翻译
  - 科研绘图
  - TikZ
  - pgfplots
  - 机制图
  - 示意图
  - 可视化解读
  - 引用核查
  - 模拟审稿
  - 审稿回复
  - response letter
  - scientific writing
  - manuscript
  - review paper
---

# sci-research v4 — 检索 · 文献库 · 成稿

**一条研究问题 → 可人工核对的文献库 → 按指定引用篇数写成的报告。**
v4 把原 `sci-report`（v1.1.0）整体并入本技能：写作规范、TikZ 绘图、引用审计、模拟审稿都在 `references/` 与 `scripts/` 里，不再需要第二个技能。

---

## 0. 调用协议（每次调用先做这三步）

### Step A — 依赖自检（必做，先于一切检索）

```bash
python3 bootstrap.py            # 只检查：core / report / optional 三级清单
python3 bootstrap.py --install  # 自动 pip 安装缺失的 Python 包
python3 bootstrap.py --system   # 打印（root 下执行）apt/brew 安装命令
python3 bootstrap.py --models   # 可选：下载多语 ONNX 模型与 tokenizer
```

- **core**（`Python>=3.10`、`requests`）缺失 → 检索无法运行，先修再继续，并把修复命令告诉用户。
- **report**（`xelatex`+`ctex`、`pdftoppm`、`PyMuPDF`、TikZ 宏包、Noto CJK 字体）缺失 → 检索与文献库仍可用；若用户要成稿，先 `--install`，系统包按 `--system` 输出的命令请用户执行。
- **optional**（`numpy`/`onnxruntime`/`tokenizers`/`pdfplumber`/`opencc`）缺失只降级：多语 OOV 语义回退、PDF 表格抽取不可用，其余照常。
- 自检结果写进交付说明（"环境：Python 3.12 / XeLaTeX OK / 模型未装，多语回退降级"），不要假装齐全。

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
| 查引用/核对参考文献 | `references/01-evidence-and-citation.md` | `scripts/ref_verify.py` |
| 自审稿/审稿回复 | `references/05-review-and-response.md` | `scripts/manuscript_audit.py`、`03`、`06` |

### 八步

1. **Intake**：确认文体、读者、语言、篇幅、目标格式；篇幅以 `report_plan.json` 的字数区间为准。
2. **Evidence**：以 `refs.bib`（keep 池）为引用池，建 claim–evidence matrix（每条主张：支持/反驳/中性证据、强度、可引原句或页码）。缺证据的主张降级为假设或删除。
3. **Story**：一句话 thesis（对象+矛盾+回答）→ 故事骨架（Discovery / Mechanism / Problem-solver / Contradiction / Field-map / Systematic review / Book synthesis）→ 章节表（读者问题、本章 claim、证据、图表、衔接）。**章节数、字数、图数对齐 `report_plan.json`**。
4. **Draft**：每段五拍——claim → evidence（cite）→ interpretation → boundary/alternative → bridge。先写证据章，再写引言/讨论，最后摘要与标题。
5. **Figures**：一图一结论，正文先提问再引图，caption 自包含（对象、方法、n、误差、来源）。机制图/框架图/路线图走 TikZ 子流程：图契约 → 按构造布局 → `python3 scripts/tikz/lint_tikz.py fig.tex`（静态+编译+缺字必须 0+几何重叠）→ `render_tikz.py` → **用 Read 打开 PNG 亲眼看** → 改到干净再交付。
6. **Citation audit**：`python3 scripts/manuscript_audit.py draft.tex`（未定义引用、未引用条目、重复 key、缺 DOI、过度断言、章节字数）；`python3 scripts/ref_verify.py refs.bib --out ref_report.json` 逐条核 DOI/题名/年份。引用数偏离目标 ±10% 要说明原因。
7. **Red team**：按 `05` 用三种视角审（证据/统计、领域专家、跨领域读者），冻结 Blocking/Major/Minor 后统一修改。
8. **Export**：中文长文默认 LaTeX(ctex)+XeLaTeX 两遍编译；查 0 undefined citation、0 missing figure、目录页码、表格不溢出、`Missing character` 为 0、TikZ 图已目检。

### 写作质量闸门（提交前 14 问）

1. 标题是否说出问题/发现/对象？ 2. 摘要是否含背景张力→缺口→本文→关键数字→边界？ 3. 引言第 3–5 段是否给出具体 gap（不是"研究较少"）？ 4. 每个证据小节首句是否是可检验 claim？ 5. 图表是否都在正文被引用且图注自包含？ 6. 强结论是否标注证据等级与边界？ 7. 是否区分"无发现"与"没测"？ 8. 是否报告矛盾证据与失败案例？ 9. 机制是否标为 hypothesis？ 10. 引用是否一手、可核验、与 claim 对齐（有无引文漂移）？ 11. 是否删掉 AI 腔与空泛结语？ 12. 是否说明方法局限与外推边界？ 13. 结构图是否走完"图契约—构造布局—编译—看图"且缺字为 0？ 14. 可视化解读章是否一图一问、配足解读、可回溯到正文？

## 4. 交付契约

- **只要检索**：`results.json/.bib/.ris/.csl.json/.csv/.md` + `library/library.html` + `library/all.bib`（或按分诊导出的 `refs.bib`）+ 一句话说明检索式、日期、源状态、`target_met`。
- **要报告**：`main.tex` + `main.pdf`（或 DOCX）+ `refs.bib` + `evidence_matrix.csv` + `review_report.md`（+ `response_letter.md`）；专著另附分章源文件与 TikZ `.tex`。
- 任何交付都附"证据与限制摘要"：用了哪些源、纳排标准、哪些结论是推断、哪些仍空白。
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
| `python3 -m unittest discover -s tests -v` | 全部离线测试 |
| `sci_eval.py --case benchmarks/cases.json --all` | 检索基准评测 |

## 6. 目录结构

```
sci-research/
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
├── multilingual/                # lexicon.json.gz、INSTALL.md、构建脚本（大模型不入库）
├── references/01..07            # 写作/引用/图表/TikZ/审稿/导出规范
├── assets/tikz-template.tex     # TikZ 起步模板
├── scripts/manuscript_audit.py  # 引用/断言/字数审计
├── scripts/ref_verify.py        # Crossref 核验
├── scripts/tikz/                # lint / render / check_env + checkers
├── tests/                       # 32 项离线测试（规划、导出、审计、库、TikZ）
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
- 来源与许可：见 `NOTICE.md`（TikZ 方法吸收自 `tikz`、`tikz-figure-code`、`thesis-figure-skill`；Nature 风格结构参考公开写作规范）。
- 不编造文献/DOI/数据/审稿意见；引用标准法规必须给版本年份；用户材料与检索冲突时如实并列。