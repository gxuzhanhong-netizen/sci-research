# Target Journal Screening for the SCI Research Beta Methods / Perspective Paper

**Prepared:** 2027-01-01  
**Manuscript concept:** A Methods / Perspective article presenting **SCI Research Beta** (v4.1.0-beta.1), an open, agent-operable workflow that couples multi-source scholarly retrieval, a persistent human-reviewable literature library, structured PDF extraction, local multi-hop retrieval, citation-budgeted planning and citation/manuscript auditing. Planned citation budget: 300 references. Language: English.

> Fees, article types and policies change frequently. Figures below were checked against official journal/publisher pages on 2027-01-01 and should be re-verified immediately before submission.

## 1. Screening criteria

1. **Scope fit:** accepts methodological, software, perspective or science-of-science work on literature retrieval, evidence synthesis, scholarly communication or research software.
2. **Article type:** has a realistic route for a Methods/Perspective or software/tool paper, not only original empirical articles.
3. **Audience and citations:** read by evidence-synthesis methodologists, information scientists, research software engineers or digital-science scholars who cite tooling work.
4. **Evaluation bar:** the journal can accept a design + open-source implementation + preliminary technical benchmark paper without requiring a large randomised user trial; where an empirical evaluation is mandatory, we flag that gap.
5. **Openness and cost:** open-access options, APCs, waiver policies and code/data-sharing requirements.
6. **Practical submission risk:** prestige/fit trade-off, likely review cycle and alternative positioning.

## 2. Shortlist comparison

| Journal (publisher) | Scope fit for SCI Research Beta | Suitable article route | Evaluation / artifact bar | Open access & APC | Assessment |
|---|---|---|---|---|---|
| **Research Synthesis Methods** (Cambridge University Press; formerly Wiley) | **Very high.** Explicitly covers literature retrieval and information science, data extraction, software, graphics and reporting of synthesis results; interdisciplinary synthesis methods. | Research Article; **Software Focus** (software tools and computational methods for evidence synthesis); Research in Brief (1,500 words). No formal page limit for Research Articles. | Methods must be of broad relevance; code and worked examples expected for Software Focus. Our design + benchmark fits, but must be framed around **evidence synthesis workflow**, not generic writing automation. | Gold open access since 2025; APC expected only where no transformative agreement/funding, with waivers available. | **Best primary target.** The journal's scope statement names nearly every component of the pipeline. |
| **Quantitative Science Studies** (MIT Press; ISSI) | **High.** Methodological/theoretical articles on scholarly communication, science indicators, scholarly search and the scientific workforce; open to studies proposing or testing novel methodological approaches. | Article (typically 5,000–8,000 words) or Review (5,000–10,000 words). | Requires open sharing of all data needed to reproduce findings; software sharing strongly recommended. A science-of-science framing and quantitative evaluation of retrieval/library behaviour are needed. | Gold open access; no submission fee; APC applies on acceptance (institutional agreements/waivers may apply). | **Best alternative if reframed as a science-of-science infrastructure paper** with bibliometric evaluation. |
| **Scientometrics** (Springer) | **High–medium.** Quantitative aspects of science communication and scholarly information; welcomes new methods and empirical studies. | Research Article / short communication; invited reviews only. | Needs a quantitative scientometric contribution (e.g., coverage, recall, library scaling, cross-source overlap). A pure tool description is weaker. | Hybrid: subscription route available; optional open-access APC. Median first decision ~26 days (journal-reported). | **Strong alternative** after adding an informetric evaluation section. |
| **PLOS ONE** | **Medium–high.** Explicitly accepts submissions describing methods, software, databases or tools. | Research Article (methods/software). | Requires **utility, validation and availability**: open source, archived, demonstrated intended purpose and improvement over existing options via proof-of-principle or preliminary analysis. | Gold open access; listed standard research article fee ~US$3,165 (other article types US$2,477); fee assistance/Research4Life available. | **Viable broad-audience route**, but reviewers will demand a clearer comparative validation than our internal engineering benchmark. |
| **F1000Research** (Taylor & Francis) | **High for speed.** Accepts Software Tool Articles and Methods across disciplines; post-publication open peer review. | **Software Tool Article**; Method Article; Opinion. | Sound-science check; software tool articles must describe code/method and reproducibility. Post-publication review continues until approved. | APC US$1,268 for Software Tool Articles; waivers for low-income economies; indexed after positive peer review. | **Lowest-friction fallback / rapid dissemination route.** Lower prestige and not Web of Science-indexed, but excellent fit for a software artefact. |
| **SoftwareX** (Elsevier) | **Medium–high.** Multidisciplinary peer-reviewed journal dedicated to research software and its impact. | Original Software Publication (software description, architecture, examples). | Software must be publicly available, citable and demonstrate application/impact. Short, structured software paper; 300 references would be far beyond the norm. | Gold open access; DOAJ lists APC up to US$1,560 with waiver policy; single-anonymous review; ~16 weeks submission-to-publication average. | **Good short tool-paper route**, not ideal for a 300-reference Methods/Perspective manuscript. |
| **Journal of Open Source Software (JOSS)** | **Medium–high for software credit.** Short paper describing open research software; review on GitHub. | Short paper (~1,000 words) + software repository. | Requires OSI license, obvious research application, feature-complete software, tests, at least six months of public development history and evidence of research impact. | Free; no submission fees. | **Not immediately eligible** because the public repo/branch history is new (<6 months) and independent adoption evidence is still thin. Revisit later. |
| **PeerJ Computer Science** | **Medium.** Broad computer science, AI/NLP/IR, software engineering, HCI; soundness-based review. | Research Article, Literature Review, AI Application Article. | Needs a computer-science framing and empirical evaluation; does not accept opinion/hypothesis papers. | APC US$2,370; 2025 IF 2.9; acceptance rate ~33%. | **Good CS venue** if we add comparative experiments against retrieval/RAG baselines. |
| **JASIST** (Wiley/ASIS&T) | **Medium–high.** Information retrieval, scholarly communication, human–information interaction and tools. | Research Article; conceptual/empirical work welcome. | Must engage information-science theory or human-information interaction, ideally with user study or retrieval evaluation. | Hybrid; optional OA APC. | **Strong information-science alternative** if we add user/task evaluation. |
| **Journal of Informetrics** (Elsevier) | **Medium.** Bibliometrics, scientometrics, webometrics, research evaluation; methods encouraged. | Research Article. | Case studies need innovative methodological elements; expects rigorous quantitative informetric contribution. | Hybrid; optional OA APC. | **Only if** the paper is rebuilt around a bibliometric method/evaluation. |

## 3. Recommendation

### Primary target: Research Synthesis Methods — Research Article or Software Focus

**Why it wins:** the journal's own scope explicitly lists *literature retrieval and information science, data extraction, software, graphics and reporting of synthesis results*, and it offers a Software Focus article type. SCI Research Beta's distinctive contribution is not “another PDF parser” or “another chatbot”; it is an **auditable evidence-synthesis workflow** that keeps retrieval, PDF evidence, local multi-hop reading, citation budgeting and manuscript audit in one traceable chain. That is directly legible to RSM's readership. Its open-access policy also removes the financial barrier for authors without funding.

**Manuscript positioning:** frame the paper as a methodological/perspective contribution on *auditable, human-in-the-loop AI workflows for evidence synthesis*, using SCI Research Beta as the reference implementation and open benchmark. Emphasize the workflow contract and failure modes, not only the tool.

### First alternative: Quantitative Science Studies (Article, 5,000–8,000 words)

**When to choose it:** if we add a quantitative science-of-science evaluation (cross-source coverage, deduplication accuracy, screening yield, library scaling, reproducibility of manifests) and shorten the manuscript to 5,000–8,000 words. QSS is gold open access and strongly aligned with scholarly communication infrastructure, but requires open data/code and a sharper science-of-science question than RSM does.

### Second alternative: Scientometrics

**When to choose it:** if the evaluation is built around informetric quantities (source overlap, recall/precision against a gold set, citation coverage, discipline/language bias). Scientometrics is hybrid and has a fast median first decision (~26 days), but a pure workflow description without quantitative scientometric analysis will be seen as out of scope.

### Rapid-dissemination fallback: F1000Research Software Tool Article

**When to choose it:** if speed and transparent post-publication review matter more than traditional prestige, or if the authors want reviewer feedback before a later extended journal version. The US$1,268 Software Tool Article APC is lower than PLOS ONE/PeerJ CS, and the article type matches the artefact.

### Other routes, in order of fit

- **PLOS ONE / PeerJ Computer Science:** choose only after adding comparative experiments against existing retrieval/RAG/screening tools and a clear utility/validation section.
- **SoftwareX:** choose if reducing the manuscript to a concise software paper (and moving the 300-reference landscape review elsewhere).
- **JOSS:** defer until six months of public development history and independent adoption evidence exist.
- **JASIST / Journal of Informetrics:** choose only with a dedicated information-science or informetrics evaluation.

## 4. What the manuscript must prove to survive review

1. **Novelty is architectural and procedural, not a single model:** end-to-end provenance chain from query → deduplicated library → human triage → PDF page/coordinate JSON → local multi-hop index → claim–evidence matrix → citation audit → LaTeX/PDF.
2. **Auditability by construction:** SHA-256 manifests, citation-key audits, page-level PDF evidence, contentless incremental index with `--source-dir` verification, `multihop_log.csv`, claim–evidence matrix and keep-only citation pool.
3. **Citation budgeting is a planning primitive:** target reference count translates into retrieval target, candidate pool, deep-reading queue, word/section/figure budget and verification batches; this directly addresses citation padding and citation drift.
4. **Honest evidence boundary:** current results are engineering/benchmark evidence (36 tests, 54/54 core parity, 10/10 query planning, 20 budget configurations, PDF text/table/blank guard, 2,773-record SAG2 index at 8.95 MB with 6,049 chunks and ~0.10 s median search). They do not establish scientific-writing quality or researcher productivity; a controlled user study and independent comparative benchmark are needed before claiming efficacy.
5. **Reproducibility:** open repository, versioned commit, dependency bootstrap, offline test suite, explicit benchmark scripts and artifact manifest.

## 5. Official sources checked (2027-01-01)

- Research Synthesis Methods — aims/scope, open access, article types: https://www.cambridge.org/core/journals/research-synthesis-methods/information/about-this-journal/why-choose-this-journal ; https://www.cambridge.org/core/journals/research-synthesis-methods/information/author-instructions/preparing-your-materials
- Quantitative Science Studies — article types, data sharing, review: https://direct.mit.edu/qss/pages/submission-guidelines ; journal home: https://direct.mit.edu/qss
- Scientometrics — aims/scope and metrics: https://www.springer.com/journal/11192/aims-and-scope ; https://www.springer.com/11192/
- PLOS ONE — criteria/what we publish/submission guidelines: https://journals.plos.org/plosone/s/criteria-for-publication ; https://journals.plos.org/plosone/s/submission-guidelines ; fees: https://plos.org/FEES/
- F1000Research — about/peer review and charges: https://f1000research.com/about ; https://f1000research.com/for-authors/article-processing-charges ; software tool articles: https://think.f1000research.com/publish-a-software-tool-article/
- SoftwareX — aims/scope: https://www.elsevier.com/journals/softwarex/2352-7110/guide-for-authors ; DOAJ record: https://doaj.org/toc/2352-7110
- JOSS — submission requirements and review criteria: https://joss.readthedocs.io/en/latest/review_criteria.html ; https://joss.theoj.org/about
- PeerJ Computer Science — aims/scope and fees: https://peerj.com/about/aims-and-scope/cs ; https://peerj.com/journals/computer-science/
- JASIST — aims/scope: https://asistdl.onlinelibrary.wiley.com/hub/journal/23301643/homepage/productinformation ; author guidelines: https://asistdl.onlinelibrary.wiley.com/hub/journal/23301643/homepage/forauthors
- Journal of Informetrics — aims/scope: https://www.elsevier.com/journals/journal-of-informetrics/1751-1577/guide-for-authors
