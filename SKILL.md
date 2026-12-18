---
name: sci-research
description: General academic literature research and evidence retrieval. Use for any research question in any scholarly field, in Chinese/English/Russian/German/French/Spanish/Japanese/Korean/Arabic/etc. Performs domain-agnostic query planning, multi-source retrieval (PubMed, Europe PMC, OpenAlex, Semantic Scholar, Crossref, OpenAIRE, arXiv, optional Web of Science/Scopus/Springer), dedupe/merge, transparent relevance ranking, default target 1000 core-relevant unique papers in one call, and exports BibTeX/RIS/CSL-JSON/JSON/CSV/Markdown with a reproducibility manifest. Triggers on literature search, systematic search, finding papers, citation export or research evidence lookup.
author: gxuzhanhong-netizen
license: MIT
triggers:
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
  - 影响因子
  - 期刊分区
  - Web of Science
  - WoS
  - SCI检索
  - arXiv
  - PubMed
  - Springer
  - Springer Nature
  - Scopus
  - Elsevier
  - Semantic Scholar
  - OpenAlex
  - Crossref
  - find papers
  - search papers
  - literature search
  - systematic review
  - research papers
  - citation export
  - impact factor
---

# Sci Research (sci-research) — v3.1.0

**One general research question in any discipline and any supported language → ≥1000 core-relevant unique papers per call (default `--target 1000`), with reference-manager-ready exports and a reproducible manifest.**

v3.1.0 introduces a curator-agent lexicon workflow: domain packs under `lexicons/domains/` are activated only when their `activation_terms` match the query, and `lexicon_curator.py` provides `gaps` / `validate` / `install` commands with a JSON schema, ambiguous-abbreviation guard and conflict checks. The shipped `nuclear_environment` pack is an example, not code-level privilege. `--auto-lexicon` runs the preflight and records active packs in the manifest. All v3.0.1 data-source fixes remain: Semantic Scholar bulk endpoint + paged fallback, OpenAlex page-based paging without an API key, default polite `mailto` for OpenAlex/Crossref/NCBI, and tuned OpenAIRE paging.

## What's new in v3.1

1. **Domain packs as data, not code**: `lexicons/domains/*.json` define concepts plus `activation_terms`; the planner merges a pack only when an activation term (e.g. `plutonium`, `soil`, `radioactive`, `fallout`) appears, so `Pu` is not confused with polyurethane and unrelated domains stay clean.
2. **Curator preflight (`lexicon_curator.py`)**: `gaps "<query>"` lists unmatched technical terms and available packs; a curator agent writes a JSON patch per `lexicons/lexicon.schema.json`; `validate patch.json` runs deterministic checks (domain/version, non-empty synonyms, duplicate/conflict detection, `abbreviations[].requires_context` non-empty, sources, confidence); `install patch.json [--force]` promotes a valid pack.
3. **Search integration**: `python3 sci_research.py "<query>" --auto-lexicon` records `lexicon.active_domain_packs` and `lexicon.auto_preflight` in `manifest.json`.
4. **Validation**: 17 offline unit tests; live Pu/soil test (`--target 1000 --timeout 145 --auto-lexicon --no-cache`) returned **5599 unique / 1709 core-relevant, TARGET MET** in 149.6 s (vs 3940 / 1434 for v3.0.1), with the `plutonium` concept expanded to 20 isotope-aware terms and `soil` to 14 terms.

This skill is the general-purpose successor of `sci-search` v2.2. It keeps the reliable multi-source scholarly retrieval core but removes domain-specific keyword privileges: query planning is driven by open, replaceable lexicon data (`lexicons/concepts.json`, `lexicons/zh_en.json`) and a general multilingual terminology layer (`multilingual/lexicon.json.gz` + optional ONNX sentence-embedding fallback).

## When to use

Use for any literature/research discovery request, for example:
- `钙钛矿太阳能电池的稳定性研究` → core `perovskite solar cell AND stability`
- `CRISPR gene editing off-target effects` → core `crispr AND gene editing AND off target`
- `microplastics detection in drinking water` → core `microplastics AND drinking water`
- `固态电解质的锂离子电池研究进展` → core `solid state electrolyte AND lithium ion battery`
- `обучение с подкреплением` → core `reinforcement learning`
- `Alzheimer's disease biomarker` / `MXene supercapacitor electrodes` / `quantum entanglement decoherence`

No topic pair is special-cased. Arbitrary out-of-lexicon terms still work: unknown technical tokens automatically become core concepts by specificity, and unlogged modifiers become weighted ranking facets.

## What's new in v3.0

1. **Domain-agnostic, data-driven query planner** (`research_planner.py`, `lexicons/`):
   - `lexicons/concepts.json`: 168 general scientific concepts and strictly-equivalent synonyms across AI/CS, biomedicine, materials/chemistry, energy, environment/earth, physics/math, engineering, economics/social science.
   - `lexicons/zh_en.json`: 534 curated Chinese-English academic terms.
   - Multi-word phrases matched longest-first; quoted phrases preserved; Boolean operators/quoted scholarly syntax supported; no keyword-pair boosting; no element/isotope/nuclear-context special-case regex; no hardcoded intent facet triggers.
   - Core concepts capped at 3 and selected by phrase/curated-concept priority then specificity; every leftover content token becomes an independently weighted facet (generic academic words 0.3×, intent words 0.7×, specific modifiers 1.0×). Ranking is fully explained in `score_components`.
2. **Multilingual compatibility**: 15+ languages via unified academic terminology lexicon (33,195 canonical terms / 245,065 translations; zh, ru, de, fr, es, pt, it, ja, ko, ar, pl, tr, id, nl, uk), Simplified/Traditional Chinese, ambiguity resolution using multilingual embeddings when available, and OOV semantic fallback. Missing lexicon/model degrades gracefully.
3. **Academic-platform standards**:
   - Official public scholarly APIs only; polite User-Agent with configured contact email (`CROSSREF_MAILTO`/`OPENALEX_EMAIL`/`NCBI_EMAIL`), `mailto` polite-pool parameters, `Retry-After`-aware exponential backoff, hard wall-clock deadline enforcement so slow sources cannot block the run.
   - Standard identifiers preserved & merged: DOI, PMID, PMCID, arXiv ID, OpenAlex/Semantic Scholar IDs; source provenance and retrieval timestamp per record; open-access flag/URL.
   - Optional filters: `--year-from`, `--year-to`, `--open-access`.
   - Reproducible exports per run: `results.json`, `results.csv`, `results.md`, **`results.bib` (BibTeX), `results.ris` (RIS), `results.csl.json` (CSL-JSON)**, `stats.json`, **`manifest.json`** (parameters, plan, summary, SHA-256 checksums of every output).
4. **Robustness**: per-source failures are isolated and reported; transparent source status (`ok` / `rate_limited` / `error` / `skipped`); target-driven stage-2 recall expansion; small `--target` stays fast while default 1000 keeps generous recall caps.
5. **Independent evaluation**: `sci_eval.py` + `benchmarks/cases.json` with 10 cross-domain, cross-language cases and independent hand-written rubrics; `tests/test_planner.py` covers planner, scoring, filters, exports, manifest and eval.

## Usage

```bash
# Default: 1000 core-relevant unique papers, all public sources
python3 sci_research.py "perovskite solar cell stability" --target 1000 --out-dir results/perovskite

# Chinese / Russian / German / French natural-language queries
python3 sci_research.py "固态电解质的锂离子电池研究进展" --target 1000 --out-dir results/ssb
python3 sci_research.py "обучение с подкреплением" --target 1000 --out-dir results/rl
python3 sci_research.py "Stabilität von Perowskit-Solarzellen" --target 100 --out-dir results/de_example

# Filters and strict mode
python3 sci_research.py "Alzheimer's disease biomarker" --year-from 2020 --open-access --target 500
python3 sci_research.py "CRISPR off-target" --strict --source pubmed,europepmc --target 300

# Quick exploratory run (small target)
python3 sci_research.py "MXene supercapacitor electrodes" --limit 20 --source pubmed

# Debug query plan only (offline, no network)
python3 -c "import json, sci_research as s; print(json.dumps(s.plan_to_dict(s.build_query_plan('graph neural network drug discovery')), ensure_ascii=False, indent=2))"

# Run tests
python3 -m unittest discover -s tests -v

# Benchmark (all cases; add --case-id ID for one/more)
python3 sci_eval.py --case benchmarks/cases.json --case-id perovskite_stability --target 1000 --out-dir eval_out
python3 sci_eval.py --case benchmarks/cases.json --all --target 1000 --out-dir eval_all
```

### CLI options
- `--target N` (alias `--limit N`): target core-relevant unique papers (default 1000)
- `--source`: `all` (default) or comma list: `pubmed, europepmc, openalex, semantic_scholar, crossref, openaire, arxiv, wos, scopus, springer_meta, springer_oa`
- `--source-limit N`: override per-source fetch cap
- `--out-dir DIR`: output directory
- `--top N`: number of entries summarized in `results.md` (default 50)
- `--full-md`: include all entries in `results.md`
- `--strict`: require an abstract for every kept record
- `--timeout SEC`: overall wall-clock budget (default 420)
- `--no-expand`: disable stage-2 expanded recall
- `--year-from YYYY` / `--year-to YYYY`: publication year filter
- `--open-access`: keep only open-access records (PMC/OpenAlex/S2/Europe PMC OA flags)
- `--no-cache`: do not write the optional local library cache

### Output files
- `results.json`: `{stats, results:[{rank, score, tier, core_title, core_total, facet_hits, score_components, title, authors, year, journal, doi, pmid, pmcid, arxiv_id, url, sources, times_cited, publication_type, open_access, oa_url, abstract, retrieved_at, ...}]}`
- `results.csv`: standard bibliographic columns + identifiers + OA/provenance + abstracts
- `results.md`: human-readable summary (query plan, source contribution table, top papers)
- `results.bib`, `results.ris`, `results.csl.json`: BibTeX, RIS, CSL-JSON for Zotero/Mendeley/EndNote/Pandoc
- `stats.json`: source status/contribution, tiers, facet coverage, year distribution, plan, filters
- `manifest.json`: tool/version, query, plan, parameters, filters, summary, UTC timestamp, SHA-256 checksums

## Configuration (optional)

Create `~/.aut_sci_write/.env` or skill-local `.env` (never committed):
- `NCBI_API_KEY`, `NCBI_EMAIL`, `NCBI_TOOL` — PubMed E-utilities higher rate limit
- `OPENALEX_API_KEY`, `OPENALEX_EMAIL` — OpenAlex polite pool / key
- `SEMANTIC_SCHOLAR_API_KEY` — Semantic Scholar higher rate limit
- `CROSSREF_MAILTO` — Crossref polite pool & contact email in User-Agent
- `WOS_API_KEY`, `SCOPUS_API_KEY` (+ `ELSEVIER_INSTTOKEN`), `SPRINGER_API_KEY`, `SPRINGER_OA_API_KEY` — key-gated sources (skipped cleanly when absent)

Without any API key, the public sources still run; rate-limited/failed sources are reported as `rate_limited`/`error` and do not abort the search.

## Multilingual terminology pack

`multilingual/lexicon.json.gz` (2.3 MB, shipped) contains 33,195 canonical English academic terms / 245,065 translations built from Wikidata (CC0), English Wiktionary (CC BY-SA 3.0) and MUSE (CC BY-SA 3.0); each record carries source and confidence fields. The optional ONNX model and term embedding matrix are **not** shipped in git (see `multilingual/INSTALL.md` for download/rebuild); when absent, dictionary translation and English planning continue normally.

## Directory structure

```
sci-research/
├── SKILL.md
├── README.md
├── _meta.json
├── sci_research.py          # main CLI + multi-source retrieval/ranking/exports
├── research_planner.py      # domain-agnostic data-driven query planner
├── research_exports.py      # BibTeX / RIS / CSL-JSON / manifest writers
├── sci_multilingual.py      # multilingual lexicon + ONNX OOV fallback
├── sci_eval.py              # independent rubric benchmark harness
├── journal_db.json
├── lexicons/
│   ├── concepts.json        # 168 general concepts + synonyms (data-driven)
│   └── zh_en.json           # 534 Chinese-English academic terms
├── multilingual/
│   ├── lexicon.json.gz      # unified multilingual terminology table (shipped)
│   ├── lexicon_stats.json
│   ├── INSTALL.md
│   └── scripts/             # reproducible lexicon/embedding build pipeline
├── benchmarks/cases.json    # 10 cross-domain/cross-lingual rubric cases
├── tests/test_planner.py    # offline unit/regression tests
└── docs/
    ├── ACADEMIC_STANDARD.md # scholarly API/output standards checklist
    └── V3_RELEASE_REPORT.md # optimization & validation report
```

## Data sources & scholarly use

v3.0.1 source behavior: OpenAlex now requires a free API key for cursor paging beyond page 1, so the fetcher automatically uses classic `page=` pagination when no key is configured; Semantic Scholar tries the `/paper/search/bulk` endpoint first (1000 records per request) and falls back to paged search; OpenAIRE uses 10-record pages to avoid its slow large-page responses; Europe PMC 503 outages are isolated and reported. A polite contact is sent by default (`gxuzhanhong-netizen@users.noreply.github.com`, override with `CROSSREF_MAILTO`/`OPENALEX_EMAIL`/`NCBI_EMAIL`).

All metadata comes from public scholarly APIs (PubMed/NCBI, Europe PMC, OpenAlex, Semantic Scholar, Crossref, OpenAIRE, arXiv; optional WoS/Scopus/Springer). Respect each provider's terms and rate limits; configure contact/API keys via `.env`, do not scrape paywalled full text, and verify bibliographic details against the DOI/publisher page before citing. Exports are generated only from retrieved metadata; no records are fabricated.

## Limitations

- Recall depends on source availability and query breadth. Very narrow topics may legitimately have <1000 papers in existence; the tool reports `target_met: false` and source hit counts honestly rather than padding with irrelevant records.
- Public APIs may be rate-limited (HTTP 429) or temporarily unavailable (HTTP 503) from shared IPs; configure API keys/polite email or retry later.
- Lexicon coverage is strong for canonical scientific nouns/terms; rare inflected forms or newly coined terms fall back to exact tokens / embedding retrieval.
