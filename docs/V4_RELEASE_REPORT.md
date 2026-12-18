# v4.0.0 Release Report — 检索、文献库与成稿合一

日期：2026-12-18 · 作者：gxuzhanhong-netizen · 许可：MIT

## 1. 目标

v3.1 解决了"一条问题 → 1000 篇可核验文献"的召回与导出；写作能力此前在独立技能 `sci-report` 中，两者需要手工串联，且存在三个实际痛点：

1. 用户拿到一堆 JSON / BibTeX，**无法逐条判断哪些该读、哪些该引**；
2. "写一份引用 200 篇的报告"没有可执行的换算，**检索目标、篇幅、章节全靠临场估计**；
3. 换机器或换 Agent 环境时，**依赖缺失要反复试错**（LaTeX、字体、PyMuPDF、模型）。

v4 把这三件事做成技能的一部分：调用即自检依赖、调用即询问报告需求与引用篇数、每次检索都沉淀成可人工查看的文献库；同时把 `sci-report` 的写作规范、TikZ 与审计工具整体并入。

## 2. 交付内容

| 模块 | 文件 | 作用 |
|---|---|---|
| 依赖自检 | `bootstrap.py` | core/report/optional 三级检查；`--install` pip 安装；`--system` 系统包命令；`--models` 可选 ONNX；`--json` 报告 |
| 引用预算 | `report_plan.py` | 引用篇数 → 检索目标 / 候选池 / 精读队列 / 字数 / 章节 / 图数 / 核验批次 |
| 文献库 | `library.py` | SQLite 累积、去重、分诊（keep/maybe/exclude、星标、标签、笔记）、六种导出、离线 HTML 浏览页 |
| 写作规范 | `references/01–07` | 证据与引用、故事结构、语言、图表、审稿回复、导出验收、TikZ 与可视化解读 |
| 质检工具 | `scripts/manuscript_audit.py`、`scripts/ref_verify.py`、`scripts/tikz/*` | 引用审计、DOI 核验、TikZ 编译/缺字/几何检查 |

## 3. 调用协议（写入 SKILL.md §0）

1. 运行 `bootstrap.py`；core 缺失先修，report 缺失则声明"可检索、暂不能出 PDF"。
2. 用 `interaction_ask` 问两件事：是否写报告；引用多少篇（70/100/200/300/1000 或自填）。
   - 用户已说明 → 跳过；拒答 → 默认"标准综述 + 100 篇"并声明假设。
3. `report_plan.py` 落盘 `report_plan.json`，后续检索目标与写作规模以此为准。

## 4. 验证

### 4.1 单元测试（32 项，全部通过）

```
python3 -m unittest discover -s tests -v
Ran 32 tests — OK
```

覆盖：查询规划（10 项）、词表（1 项）、导出与 manifest（3 项）、引用核验（2 项）、稿件审计（1 项）、TikZ lint（2 项）、文献库（5 项：去重/标题去重/检索过滤分诊导出/HTML 离线性/CSV BOM）、引用预算（4 项）、bootstrap 报告（1 项）。

### 4.2 端到端（真实网络 + 真实数据）

- 检索：`microplastics drinking water --target 60 --source pubmed,openalex` → 144 条唯一、139 条核心相关、TARGET MET（OpenAlex 429 被隔离并如实报告）。
- 建库：把两轮 Pu/soil 历史检索（844 条 + 698 条）入库 → 去重后 **851 条**，跨 run 合并来源；`stats` 输出年份分布（1957–2027）与 Top 期刊（J. Environ. Radioactivity 156 条）。
- 浏览页：`library.py html` 生成 2.7 MB 单文件页面，Chromium 实测搜索 "Maralinga" 命中 9 条、状态徽标（keep ★）正确、无外部请求。
- 分诊与导出：`mark --status keep --star --note` → `export --format bib` 输出含 `annote` 字段的 BibTeX；RIS/CSL/CSV 同步验证。

### 4.3 部署验证

从 GitHub 全新 `git clone`（6.0 MB）后：`bootstrap.py` 返回"环境齐全"、32 项测试通过、`report_plan.py --cites 300 --genre monograph` 正常输出（1800 检索目标 / 6.6 万字 / 25 节 / 20 幅图）。

## 5. 已知限制

- 大模型文件不入库：`multilingual/models/*.onnx`（113 MB）与 `embeddings/term_embeddings.npz`（23 MB）被 `.gitignore` 排除，需 `bootstrap.py --models` 下载或按 `multilingual/INSTALL.md` 重建；缺失时仅多语 OOV 回退降级，检索不受影响。
- 共享 IP 下 OpenAlex / Semantic Scholar / Crossref 常返回 429；技能会标记 `rate_limited` 并继续，必要时配置 `.env` 的 API key。
- `library.html` 是只读快照：分诊需 `library.py mark` 写回后重新生成。
- 引用预算的耗时是线性外推（1000 篇约 150 s ×1.3 余量），实际受网络与源限流影响。

## 6. 升级指引（v3.1 → v4.0）

- 旧命令全部兼容：`sci_research.py` 参数未变，输出文件未变（新增 `annote` 字段仅影响 BibTeX 导出内容）。
- 原 `sci-report` 用户：改用 `sci-research/references/` 与 `scripts/`，路径一一对应；`sci-report` 目录已变为转发存根。
- 新增建议流程：检索后先 `library.py ingest` + `html`，人工核对后再 `export --status keep`，写作阶段只用 keep 池。