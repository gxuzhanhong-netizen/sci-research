# sci-research (v3.1.0)

> A general-purpose academic literature research skill: one question → ≥1000 core-relevant unique papers (default target), standards-oriented metadata, BibTeX/RIS/CSL-JSON exports and a reproducibility manifest.

Open-source repository: [gxuzhanhong-netizen/sci-research](https://github.com/gxuzhanhong-netizen/sci-research) (successor of `sci-search` v2.2, rebuilt as a domain-agnostic skill).

## Why this new skill

`sci-search` v2.x grew out of an environmental-nuclear retrieval problem. Although v2.1/v2.2 generalized the planner, the code still carried domain privileges (element/isotope expansion, nuclear-context symbol regex, intent facet triggers, lengthy keyword dictionaries). **sci-research v3.0 removes those privileges completely** and moves vocabulary into replaceable JSON resources:

- `research_planner.py`: domain-agnostic planner. No keyword pair is hard-coded; no nuclear/element special-case; no fixed facet triggers.
- `lexicons/concepts.json`: 168 general scientific concepts (AI/CS, biomedicine, materials/chemistry, energy, environment/earth, physics/math, engineering, social science) with strictly-equivalent synonyms and stage-2 broad terms.
- `lexicons/zh_en.json`: 534 curated Chinese-English academic terms.
- `multilingual/`: 33,195 canonical English terms / 245,065 translations in 15 languages, with optional ONNX sentence-embedding OOV fallback.

For arbitrary out-of-lexicon queries, the most specific content tokens automatically become core concepts and remaining modifiers become weighted ranking facets — so new fields work without editing code.

## Quick start

```bash
# Default 1000 core-relevant unique papers
python3 sci_research.py "perovskite solar cell stability" --target 1000 --out-dir results/perovskite

# Other disciplines / languages
python3 sci_research.py "CRISPR gene editing off-target effects"
python3 sci_research.py "microplastics detection in drinking water"
python3 sci_research.py "固态电解质的锂离子电池研究进展"
python3 sci_research.py "обучение с подкреплением"
python3 sci_research.py "Alzheimer's disease biomarker" --year-from 2020 --open-access

# Quick exploratory query
python3 sci_research.py "MXene supercapacitor electrodes" --limit 20 --source pubmed

# Offline plan introspection
python3 -c "import json, sci_research as s; print(json.dumps(s.plan_to_dict(s.build_query_plan('graph neural network drug discovery')), ensure_ascii=False, indent=2))"

# Unit tests and benchmark
python3 -m unittest discover -s tests -v
python3 sci_eval.py --case benchmarks/cases.json --all --target 1000 --out-dir eval_all
```

## Outputs (every run)

| File | Contents |
|---|---|
| `results.json` | full records: rank, score, tier, core/facet match details, `score_components`, DOI/PMID/PMCID/arXiv ID, provenance (`sources`, `retrieved_at`), OA status/URL, abstract |
| `results.csv` | flattened bibliographic + provenance table |
| `results.md` | query plan, source-status table, top journals, top results |
| `results.bib` | BibTeX |
| `results.ris` | RIS (Zotero/Mendeley/EndNote) |
| `results.csl.json` | CSL-JSON |
| `stats.json` | source contribution, tiers, facet coverage, year distribution, plan, filters |
| `manifest.json` | version, query/plan/parameters, UTC timestamp, SHA-256 of every artifact |

## Curator-agent lexicon workflow (v3.1.0)

1. `python3 lexicon_curator.py gaps "plutonium soil depth profile"` — preflight: shows active domain packs and unmatched technical terms.
2. A curator agent (or human) writes a small domain pack JSON following `lexicons/lexicon.schema.json` (concepts, strictly-equivalent synonyms, broad terms, sources, confidence; ambiguous abbreviations require `requires_context`).
3. `python3 lexicon_curator.py validate patch.json` — deterministic validation (schema fields, duplicate/conflicting synonyms, abbreviation context, confidence floor).
4. `python3 lexicon_curator.py install patch.json [--force]` — promotes a valid pack to `lexicons/domains/<domain>.json`.
5. `python3 sci_research.py "<query>" --auto-lexicon ...` — the planner activates only packs whose `activation_terms` match the query, and the manifest records `lexicon.active_domain_packs` and `lexicon.auto_preflight`.

The shipped `lexicons/domains/nuclear_environment.json` (plutonium, soil) is a worked example. No domain term is hard-coded in `research_planner.py` or `sci_research.py`; `lexicons/concepts.json` stays domain-neutral.

Validation (2026-12-18, query `plutonium soil depth profile`, target=1000, deadline=145 s, `--auto-lexicon`): unique **5599**, core-relevant **1709**, **TARGET MET** in 149.6 s. Sources: PubMed 2323 hits, OpenAlex 1600 fetched, Semantic Scholar 1000, Crossref 1596, OpenAIRE 80, arXiv 1; Europe PMC was upstream 503. Compared with v3.0.1 (3940 unique / 1434 core-relevant), the domain pack recovered isotope-expanded recall without reintroducing hard-coded privileges. See `docs/V3_1_RELEASE_REPORT.md`.

## Data-source reliability (v3.0.1)

- **Semantic Scholar**: prefers the `/graph/v1/paper/search/bulk` endpoint (up to 1000 records/request, much less 429-prone than paged search), with automatic fallback to `/paper/search`.
- **OpenAlex**: cursor paging beyond page 1 now requires a free API key; without `OPENALEX_API_KEY` the client automatically uses classic `page=` pagination (first 10k results) and sends a polite `mailto`.
- **Crossref**: always sends a polite `mailto` and works without registration; `CROSSREF_MAILTO` overrides the default contact.
- **OpenAIRE**: switched to 10-record pages (large 50–100 record pages can take 1–2 minutes each on the public endpoint), with bounded parallelism and overall deadline.
- **Europe PMC**: retries and reports upstream 503 cleanly without blocking other sources.
- **PubMed**: default `tool=sci-research`, polite contact email always sent.

Validation (2026-12-18, query `plutonium soil depth profile`, target=1000, deadline=145 s): unique **3940**, core-relevant **1434**, **TARGET MET** in 147.9 s. Sources: PubMed 617, OpenAlex 1600, Semantic Scholar 1000, Crossref 1598, OpenAIRE 270, arXiv 1; Europe PMC was upstream 503; WoS/Scopus/Springer skipped (no API key). This restored core-relevant recall from 698 to 1434 without adding domain-specific keyword privileges.

## Academic-platform standards

- Queries only official/public scholarly APIs (PubMed E-utilities, Europe PMC, OpenAlex, Semantic Scholar, Crossref, OpenAIRE, arXiv; WoS/Scopus/Springer only when keys are configured).
- Polite `User-Agent` with contact email, `mailto` parameter, `Retry-After`-aware exponential backoff, per-source failure isolation, hard wall-clock deadline so a slow API cannot hang the whole run.
- Transparent ranking (`score_components`) and provenance (`sources`, `retrieved_at`, source IDs); dedupe by DOI + normalized title union-find with metadata merge.
- Optional `--year-from`, `--year-to`, `--open-access`; `--strict` requires abstract.
- Honest target reporting: `target_met` is false and hit counts are shown when a topic/source genuinely has <1000 papers (never padded).
- No record fabrication; verify bibliographic details against DOI/publisher before citing.

See `docs/ACADEMIC_STANDARD.md` for the full checklist and `docs/V3_RELEASE_REPORT.md` for validation results.

## Planner behavior (examples)

| Query | Core concepts (must match) | Ranking facets |
|---|---|---|
| 钙钛矿太阳能电池的稳定性研究 | perovskite solar cell AND stability | — |
| CRISPR gene editing off-target effects | crispr AND gene editing AND off target | — |
| transformer attention mechanism | transformer AND attention mechanism | — |
| 固态电解质的锂离子电池研究进展 | solid state electrolyte AND lithium ion battery | progress |
| microplastics detection in drinking water | microplastics AND drinking water | detection |
| Alzheimer's disease biomarker | alzheimer disease AND biomarker | — |
| обучение с подкреплением | reinforcement learning | — |
| 基因组编辑脱靶效应 | gene editing AND off target | — |

## Directory

```
sci-research/
├── SKILL.md / README.md / _meta.json
├── sci_research.py          # retrieval engine + CLI
├── research_planner.py      # data-driven domain-agnostic planner
├── research_exports.py      # BibTeX / RIS / CSL-JSON / manifest
├── sci_multilingual.py      # multilingual lexicon + embedding OOV fallback
├── sci_eval.py              # independent rubric benchmark harness
├── journal_db.json
├── lexicons/{concepts.json, zh_en.json}
├── multilingual/{lexicon.json.gz, lexicon_stats.json, INSTALL.md, scripts/}
├── benchmarks/cases.json    # 10 cross-domain/cross-language cases
├── tests/test_planner.py    # 12 offline tests
└── docs/{ACADEMIC_STANDARD.md, V3_RELEASE_REPORT.md}
```

## Data & licenses

Multilingual lexicon built from Wikidata (CC0), English Wiktionary (CC BY-SA 3.0) and MUSE (CC BY-SA 3.0); see `multilingual/INSTALL.md`. Raw dumps (~560 MB), ONNX model (~113 MB) and embedding matrix (~24 MB) are excluded from git. Code released under the [MIT License](LICENSE); the bundled multilingual terminology table is derived from CC0/CC BY-SA sources — see attribution above.
