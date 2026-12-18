# Sci Research v3.0 — Release & Validation Report

日期：2026-12-18（UTC+8）  
目录：`/home/user/.doubao/agent_mode/workspace/.user_skills/sci-research/`  
前身：`sci-search` v2.2（私有仓库 `gxuzhanhong-netizen/sci-search`，commit `14626ef`）  
目标：新建通用学术检索技能 `sci-research`，弱化特定关键词与领域硬编码，提升跨学科/跨语言兼容性，达到学术平台检索与引用标准，并推送至 GitHub 私有仓库。

## 1. 核心改动

### 1.1 领域中立、数据驱动的查询规划
- 新文件 `research_planner.py`（v3.0）：
  - 彻底移除旧脚本中的元素/同位素符号特权分支、核素语境正则、固定意图 facet 触发词与特定主题词典。
  - 所有词表来自可替换 JSON：`lexicons/concepts.json`（168 个通用学术概念，11 个大类：AI/CS、生物医学、材料化学、能源、环境地球、物理数学、工程、经济社科等，含严格等价同义词与 stage-2 broad 词）、`lexicons/zh_en.json`（534 条中英学术术语）。
  - 带引号短语优先；多词概念最长匹配；核心概念最多 3 个；无概念命中时按具体性选未知技术 token 作核心（保证任意新术语可检索）；单概念时补一个高具体性未知 token 作第二核心；剩余 token 成为加权排序 facet（具体修饰 1.0×、意图词 0.7×、通用学术词 0.3×）。
  - 支持布尔/引号检索语法解析，且生成各源兼容的核心布尔查询；支持中文简体/繁体、俄语、德语、法语等自然语言查询。
- 已验证规划样例：

| 查询 | 核心概念（必须匹配） | facets |
|---|---|---|
| 钙钛矿太阳能电池的稳定性研究 | perovskite solar cell AND stability | — |
| CRISPR gene editing off-target effects | crispr AND gene editing AND off target | — |
| transformer attention mechanism | transformer AND attention mechanism | — |
| microplastics detection in drinking water | microplastics AND drinking water | detection |
| 固态电解质的锂离子电池研究进展 | solid state electrolyte AND lithium ion battery | progress |
| ocean acidification effects on coral reefs | ocean acidification AND coral reef | effect |
| Alzheimer's disease biomarker | alzheimer disease AND biomarker | — |
| MXene supercapacitor electrodes | mxene AND supercapacitor AND electrode | — |
| large language model reasoning | large language model AND reasoning | — |
| quantum entanglement decoherence | quantum entanglement AND decoherence | — |
| обучение с подкреплением | reinforcement learning | — |
| 基因组编辑脱靶效应 | gene editing AND off target | — |
| graph neural network drug discovery | graph neural network AND drug discovery | — |

领域中立性由 `tests/test_planner.py::test_domain_neutral_lexicon` 离线断言（`concepts.json` 与规划器/检索主代码不含特定主题特权词）。

### 1.2 检索、排序与稳健性（`sci_research.py` v3.0）
- 默认目标 `--target 1000`，按核心概念命中计“相关且唯一”论文；facet 只影响排序、不影响核心相关性资格；评分公开 `score_components {core, facet, citation_bonus}`。
- 多源并发：PubMed、Europe PMC、OpenAlex、Semantic Scholar、Crossref、OpenAIRE、arXiv；配置 key 后启用 WoS / Scopus / Springer Metadata / Springer OA（无 key 自动 `skipped`）。
- 网络礼仪与稳健性：统一礼貌 `User-Agent` 携带联系邮箱；Crossref/OpenAlex/NCBI `mailto`；尊重 `Retry-After`；指数退避；线程本地 + 全局墙钟 deadline 双重截止；分块响应也受总截止时间约束；单源失败隔离并输出状态 `ok / rate_limited / error / skipped`。
- 源上限随 target 缩放（target=1000 时 PubMed 2400、Europe PMC 1100、OpenAIRE 1400、S2 1000、其余 1500）；小 target 快速返回。
- 细化抓取超时：Europe PMC 单页 35s、OpenAIRE 单页 20s、PubMed 重试 2 次，避免单个慢源拖垮总预算。
- 元数据规范化：DOI 归一化、PMID、PMCID、arXiv ID、OpenAlex ID、Semantic Scholar ID、来源 URL；跨源 DOI + 标题并查集去重合并；保留来源列表、检索时间戳、OA 标记/链接、pub type、citation count。
- 新增过滤：`--year-from`、`--year-to`、`--open-access`；`--strict` 要求摘要。
- 多语言翻译层（`sci_multilingual.py`）：33,195 canonical terms / 245,065 translations（15 种语言），优先保护中英词典最长匹配，再调用统一多语言词典，拉丁英文默认不被误转；词典未命中时用 ONNX 句向量（paraphrase-multilingual-MiniLM-L12-v2）做术语候选回退；模型/索引缺失时自动降级为纯词典。

### 1.3 学术平台导出与可复现性（`research_exports.py`）
每次运行输出：
- `results.json`：完整记录 + 可解释评分组件 + 来源/检索时间
- `results.csv`：规范书目字段
- `results.md`：查询计划、源状态表、Top 结果
- `results.bib`：BibTeX
- `results.ris`：RIS（Zotero / Mendeley / EndNote）
- `results.csl.json`：CSL-JSON（Pandoc / 引文管理器）
- `stats.json`：各源命中/抓取/贡献、分层、facet、年份分布、plan、filters
- `manifest.json`：工具版本、原始查询与翻译后查询、plan、参数、filters、摘要、UTC 时间戳、所有输出文件 SHA-256

## 2. 测试与实测结果

### 2.1 离线单测
`python3 -m unittest discover -s tests -v` → **12 tests, OK**（2.9s）  
覆盖：基准规划非空/核心 ≤3、9+ 领域规划、多语言翻译、领域中立性、未知术语、带引号短语、布尔查询、评分、过滤、BibTeX/RIS/CSL 转换、manifest 校验、评测指标。

### 2.2 端到端全源实测（默认 target=1000）

**中文：`钙钛矿太阳能电池的稳定性研究`**（`--timeout 100 --no-cache`）
- plan: `perovskite solar cell AND stability`
- 用时 **58.2s**；unique **2757**；core-relevant **2618**；**TARGET MET**
- 各源：PubMed ok 2400（hit 8029, 56.1s）、OpenAlex ok 200（hit 98752, 10.6s）、Semantic Scholar ok 100（hit 71617, 20.3s）、arXiv ok 160、Europe PMC 503、Crossref 429、OpenAIRE 超时、WoS/Scopus/Springer skipped
- 输出目录：`/home/user/Doubao/chats/38461014804864514/sci-research-v3/live/perovskite_zh/`（7 个结果文件 + stats + manifest，SHA-256 清单完整）

**英文：`microplastics detection in drinking water`**（`--timeout 110 --no-cache`）
- plan: `microplastics AND drinking water` | facet: detection
- 用时 **112.7s**；unique **2034**；core-relevant **927**；**TARGET SHORT（未达 1000，如实报告）**
- 各源：PubMed ok 838（PubMed 该主题总命中仅 838）、OpenAlex ok 200（总命中 30529，但后续页被上游限流）、Europe PMC 503、S2 429、Crossref 429、OpenAIRE 超时、arXiv 0
- 说明：本轮共享 IP 下部分公共源限流导致跨源补充不足；此前 v2.2 全源同名查询曾达 1476 篇（当时 Europe PMC/Crossref 可用）。属上游可用性与源覆盖限制，非相关度过滤造成；工具没有用低相关记录凑数，`target_met=false` 并输出源命中数。

### 2.3 独立量表基准（`sci_eval.py` + `benchmarks/cases.json`，单源 PubMed `--target 1000`）

| case | 语言 | kept | 目标达成 | core 相关率 | 高相关率 | P@100 | P@1000 | 用时 |
|---|---|---|---|---|---|---|---|---|
| perovskite_stability | zh | 2291 | YES | 92.8% | 92.8% | 0.960 | 0.960 | 58.4s |
| alzheimers_biomarker | en | 2311 | YES | 99.1% | 96.7% | 1.000 | 0.999 | 66.6s |
| reinforcement_learning_ru | ru | 2396 | YES | 97.7% | 93.0% | 1.000 | 1.000 | 54.2s |
| transformer_attention | en | 2387 | YES | 99.8% | 95.4% | 1.000 | 1.000 | 53.0s |
| microplastics_drinking_water | en | 803 | NO（PubMed 总量 838） | 96.1% | 94.5% | 0.990 | 0.961 | 72.9s |

注：以上为 `--source pubmed` 单源测试，用于独立可重复验证规划与排序；全源能力见 2.2。评测完整 JSON 位于项目目录 `sci-research-v3/eval/`（每个 case 独立 `eval_report.json/.md`，汇总见 `eval_summary_all.json`）。其余 5 个基准用例（crispr_off_target、solid_state_electrolyte、ocean_acidification_coral、mxene_supercapacitor、llm_reasoning）已完成离线规划断言，真实评测可按 README 命令运行。

### 2.4 过滤与导出
- `--year-from 2022 --open-access --source pubmed --target 30 --limit 30` 测试：返回 9 条，年份 2022–2024，全部 `open_access=true` 且含 PMC 链接；manifest 记录 filters。
- BibTeX/RIS/CSL-JSON 已校验：作者解析兼容 PubMed “Family Initials” 与 “Given Family”；manifest 中全部 SHA-256 校验通过。

## 3. 已知限制
1. 共享 IP 下公共 API 限流/不稳定：OpenAlex、Semantic Scholar、Crossref 可能 429；Europe PMC 可能 503；OpenAIRE 可能慢或超时。建议在 `.env` 配置 `NCBI_API_KEY`、`OPENALEX_EMAIL`、`SEMANTIC_SCHOLAR_API_KEY`、`CROSSREF_MAILTO` 等以提升配额。
2. 极窄主题真实文献量可能 <1000；工具如实输出 `target_met=false` 与源命中数，不伪造/填充。
3. 多语言词典覆盖以规范学术名词为主，稀有屈折形式/新造词走 token 回退或向量 OOV 回退；德语复合词偶尔只译出核心部分（如 Perowskit-Solarzellen → perovskite solar），不影响核心召回。
4. 代码仍保留通用中英翻译词表中的常规词条（例如某些环境/地学术语），它们仅用于任意中文查询翻译，不构成检索加权或领域特权；`concepts.json` 与规划/检索代码已由单测保证不含特定主题特权。
5. 多语言 ONNX 模型（113 MB）与术语向量矩阵（24 MB）、原始词典 JSONL（约 560 MB）不入 Git，仅保留构建脚本与 2.3 MB 压缩术语表；见 `multilingual/INSTALL.md`。未安装向量模型的纯净克隆仍可完成词典翻译与检索；德语 `Boden` 等多义词的上下文消歧依赖可选向量模型（有模型时 `Plutonium im Boden → plutonium soil`，无模型时词表按最高置信度回退为 `bed`，单测验证不崩溃并保留 `plutonium`）。

## v3.0.1 数据源修复（2026-12-18）

问题：v3.0 在 2026-12-18 的钚-土壤检索中出现 OpenAlex/Crossref 429、Semantic Scholar 429、OpenAIRE 超时、Europe PMC 503，唯一文献降至 823、核心相关 698。

修复内容：
- Semantic Scholar 优先调用 `/graph/v1/paper/search/bulk`（单次最多 1000 条、低限流），失败时回退分页接口；实测单次返回 1000 条、2.2 秒。
- OpenAlex 新政策要求 cursor 翻页必须有 API key；无 key 时自动改用 `page=` 分页（实测可抓取 1600 条），并降低请求失败时的分页噪音。
- Crossref 默认携带礼貌 `mailto`，实测抓取 1598 条。
- OpenAIRE 使用 10 条小分页、6 路并发并受总 deadline 限制，实测抓取 270 条。
- 默认 `mailto`/联系邮箱改为项目公开 noreply 地址，仍可由环境变量覆盖；PubMed `tool` 默认改为 `sci-research`。
- Europe PMC 仍为上游 503（服务端暂时不可用），客户端保留重试并隔离错误，不阻塞其他源。

复测（`plutonium soil depth profile`，target=1000，timeout=145）：唯一的 **3940**，核心相关 **1434**，**TARGET MET**，耗时 147.9 秒；各源 PubMed 617、OpenAlex 1600、Semantic Scholar 1000、Crossref 1598、OpenAIRE 270、arXiv 1。核心相关量从 698 恢复到 1434（v2.1 为 1672），且未重新引入任何特定主题关键词特权。

开源同义词/词向量模型调研见 `docs/SYNONYM_MODELS.md`。

## 4. 交付与版本
- 新技能：`sci-research` v3.0.1，`SKILL.md` / `README.md` / `_meta.json` / `docs/` 完整。
- GitHub 仓库：`https://github.com/gxuzhanhong-netizen/sci-research`（默认分支 `main`；2026-12-18 起已开源，公开可见，MIT License）。首次发布 commit `1aecc89`；本地发布目录 `/home/user/Doubao/chats/38461014804864514/sci-research-github/`。不含大模型/向量/原始下载/缓存，仅代码、词表、基准、测试、文档（26 个文件，约 2.7 MB）。
- 旧 `sci-search` 仓库与技能目录保持原状，不做破坏性改动。
