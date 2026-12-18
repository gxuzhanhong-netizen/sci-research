# sci-research v3.1.0 Release Report

Date: 2026-12-18

## What changed

- `research_planner.py` (planner version 3.1): loads `lexicons/domains/*.json`; a domain pack is merged only if one of its `activation_terms` matches the translated query. `plan_to_dict` reports `active_domain_packs`.
- `lexicon_curator.py` (new): CLI `gaps`, `validate`, `install` implementing the curator-agent preflight → deterministic validation → install workflow. The module contains no domain keywords.
- `lexicons/lexicon.schema.json` (new): schema for domain packs.
- `lexicons/domains/nuclear_environment.json` (new example pack): activation terms include plutonium/soil/radioactivity/fallout/nuclear/isotope/contamination; concepts `plutonium` (20 isotope-aware terms, abbreviation `pu` requires context) and `soil` (14 terms), with broad terms, sources and confidence.
- `sci_research.py` (v3.1.0): `--auto-lexicon` runs preflight and writes `lexicon.active_domain_packs` / `lexicon.auto_preflight` into `manifest.json`.
- `tests/test_lexicon.py` (new): 5 tests covering activation/isolation, gaps, shipped-pack validation, abbreviation guard, duplicate-synonym conflict.

## Validation

Offline: `python3 -m unittest discover -s tests -v` → **17 tests OK**.

Live run: `plutonium soil depth profile --target 1000 --timeout 145 --auto-lexicon --no-cache`

| Metric | v3.0.1 | v3.1.0 |
|---|---|---|
| Unique records | 3940 | **5599** |
| Core-relevant | 1434 | **1709** |
| Target met (1000) | yes | yes |
| Elapsed | 147.9 s | 149.6 s |

Plan: `plutonium (20 terms) AND soil (14 terms)` with facets depth/profile. Active pack: `nuclear_environment`.

Source status in the v3.1.0 run: PubMed ok (2323 hits), OpenAlex ok (1600 fetched), Semantic Scholar ok (1000), Crossref ok (1596), OpenAIRE ok (80), arXiv ok (1), Europe PMC HTTP 503.

## Known limitations

- Public-source quotas and latency dominate the wall-clock time; Europe PMC availability is external.
- Domain-pack quality depends on curator review; the validator enforces structural and conflict rules, not scientific truth.
- A conservative title/abstract screen of the v3.1 results identified ~129 Pu+soil+profile candidates (vs ~72 in v3.0.1); the book's 53 counted soil/peat profiles (22 near-field, 31 far-field) are a lower bound.
