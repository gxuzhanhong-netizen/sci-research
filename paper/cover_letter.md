**Cover letter**

[Date]

The Editors
*Research Synthesis Methods*

**Re: Submission of “SCI Research Beta: an open, citation-budgeted, audit-first workflow for AI-assisted evidence synthesis and scientific writing”**

Dear Editors,

We are pleased to submit our manuscript, **“SCI Research Beta: an open, citation-budgeted, audit-first workflow for AI-assisted evidence synthesis and scientific writing,”** for consideration as a **Research Article (Methods/Perspective)** in *Research Synthesis Methods*. If the editors consider the software implementation the more appropriate emphasis, we would also welcome evaluation under the journal's **Software Focus** article type.

The manuscript addresses a practical and methodological gap in AI-assisted evidence synthesis. Existing tools have advanced individual steps—search, screening, data extraction, scientific question answering, and drafting—but rarely make the full chain from a search question to a cited sentence inspectable, reproducible, and governable. The failure modes that matter most in evidence synthesis are therefore not only model errors: they include unverifiable references, unreported search decisions, hidden retrieval drift, citation padding, and claims that cannot be traced back to primary evidence. The article argues that citations and evidence should be treated as scarce, auditable resources with explicit budgets and provenance, and describes **SCI Research Beta**, an open-source workflow that implements that stance.

The manuscript's contributions are:

1. A four-layer workflow (**PLAN → ACQUIRE → READ → SYNTHESISE**) whose artifacts link query planning, multi-source searching, deduplication, page-level PDF extraction, local multi-hop retrieval, drafting, claim–evidence mapping, and manuscript audit.
2. **Citation-budget planning** as a planning primitive: genre-, language-, and section-aware citation allocation before retrieval and writing, with programmatic consistency checks.
3. A **keep-only citation pool**, a **claim–evidence matrix**, and machine-checkable manuscript/reference audits that operationalize reporting and research-integrity norms in software.
4. **Local, logged multi-hop retrieval** over the acquired and parsed corpus, with corpus-binding and retrieval logs that make the reading path an inspectable artifact.
5. An **agent protocol** with mandatory pre-questions, explicit budgets, and honest failure reporting, keeping the human author accountable.
6. An **open, reproducible engineering benchmark** and implementation, explicitly separated from the effectiveness evidence that remains to be collected.

We are explicit about the evidence boundary. The manuscript reports preliminary **engineering benchmarks**—including 54/54 SHA-256 manifest matches, 36/36 passing tests, 10/10 query-planning scenarios, 20/20 genre-by-citation-budget checks, deterministic PDF smoke tests, and local index retrieval at approximately 0.10 s median latency over 2,773 documents—but it does **not** claim improvements in review quality, writing quality, citation accuracy, or researcher productivity. Section 7 sets out a falsifiable evaluation agenda covering utility, citation validity, reproducibility, human factors, and cost. We believe this honesty strengthens the methodological contribution and fits the journal's role in shaping rigorous synthesis methods.

*Research Synthesis Methods* is our first-choice venue because its scope explicitly includes literature retrieval and information science, data extraction, software, graphics, and reporting of synthesis results, and because its readership is precisely the community that will scrutinize the workflow's evidentiary claims. The manuscript cites 300 references across evidence-synthesis methodology, AI screening and extraction, retrieval-augmented scientific question answering, autonomous research agents, document parsing, citation integrity, reproducibility, and scholarly search infrastructure. All 300 references were held in the workflow's local library, checked for bibliographic consistency, and cited from the keep-only pool; the bibliography and a paragraph-level citation map are provided as supplementary material.

The code, documentation, and benchmark scripts are available in the project repository at https://github.com/gxuzhanhong-netizen/sci-research (branch `beta/v4.1.0`, commit `9f7da3b`). The manuscript is original, has not been published previously, and is not under consideration elsewhere. All authors have read and approved the submitted version and declare no competing financial interests. The authors used SCI Research Beta during manuscript preparation and take full responsibility for the final content. Author names, affiliations, funding information, and the date are to be completed in the submission system and title page before submission.

We hope the manuscript will be of interest to your readers and look forward to the reviewers' comments.

Sincerely,

[Corresponding author name]
[Affiliation]
[Email]
