# Sci Research — Academic Platform Standards Checklist

This document records how `sci-research` v3.0 meets scholarly retrieval / research-platform expectations.

## 1. Data sources and API etiquette
- **Official/public scholarly APIs only**: PubMed E-utilities (NCBI), Europe PMC (EBI), OpenAlex, Semantic Scholar Graph API, Crossref REST API, OpenAIRE, arXiv API; optional Clarivate WoS Starter, Elsevier Scopus, Springer Nature APIs when user supplies keys.
- **No scraping of publisher pages or paywalled full text**; only metadata and abstracts returned by APIs are stored.
- **Polite identification**: `User-Agent: sci-research/3.0 (open scholarly metadata retrieval; mailto:<configured contact>)`; `mailto`/`email`/`tool` parameters where supported (OpenAlex, Crossref, NCBI).
- **Rate-limit compliance**: exponential backoff with jitter-free bounded waits; honors `Retry-After` (aborts a source quickly when it asks for a long wait instead of blocking the whole run); isolated per-source statuses (`ok`, `rate_limited`, `error`, `skipped`).
- **Hard wall-clock budget** (`--timeout`, default 420 s): every HTTP connect/read is bounded by the remaining overall deadline, including nested page pools; slow sources cannot hang the run.
- **Graceful degradation**: a failed/rate-limited source never aborts the search; results from healthy sources are returned and the manifest/stats record what happened.
- **Local caching is opt-in metadata only** (`--no-cache` to disable); no credentials are written to outputs.

## 2. Query planning (domain neutral)
- No hard-coded research domain, keyword pair, isotope, element-symbol or fixed intent trigger in the planner.
- Vocabulary lives in replaceable data files: `lexicons/concepts.json` (168 general concepts, 11 categories) and `lexicons/zh_en.json` (534 curated terms).
- Multi-word phrase longest-match, quoted phrase preservation, singular/plural normalization, unknown technical token fallback by specificity, weighted leftover facets.
- Core concepts capped at 3 → deterministic Boolean queries for PubMed/Europe PMC/arXiv and plain queries for OpenAlex/S2/Crossref/OpenAIRE; stage-2 recall expansion uses only `broad` terms defined per concept.
- Multilingual: 33,195 canonical English terms / 245,065 translations in 15 languages; Chinese Simplified/Traditional via OpenCC; ambiguity resolution with ONNX sentence embeddings; OOV embedding fallback; missing optional model degrades silently.

## 3. Bibliographic metadata quality
- Standard identifiers: DOI (normalized), PMID, PMCID, arXiv ID, OpenAlex ID, Semantic Scholar ID, source URL.
- Canonical bibliographic fields: title, authors (ordered), year, journal/venue, abstract, keywords, MeSH terms, citation count, publication type.
- Cross-source dedupe: DOI + normalized-title union-find; merges sources, longest abstract, IDs, vocabulary terms, max citation count, open-access status.
- Open-access detection from PMC presence (PubMed), Europe PMC `isOpenAccess`, OpenAlex `open_access.is_oa`, Semantic Scholar `openAccessPdf`.
- DOI links `https://doi.org/<doi>` and source landing pages preserved.

## 4. Transparency, reproducibility, integrity
- **Ranking transparency**: every record exposes `score`, `tier`, `core_title/core_total`, `facet_hits`, `score_components {core, facet, citation_bonus}`.
- **Provenance**: `sources` list, `retrieved_at` UTC timestamp, source IDs.
- **Reproducibility manifest**: `manifest.json` stores tool/version, raw/translated query, query plan, parameters, filters, counts, timestamp, and SHA-256 checksums of all output files.
- **Honest reporting**: never fabricates or pads records; `target_met` false when corpus/source coverage is below target; `stats.json` reports per-source hit counts, status and kept contributions.
- **Standard citation exports**: BibTeX (`@article`), RIS (`TY  - JOUR`), CSL-JSON for Zotero/Mendeley/EndNote/Pandoc; author parsing supports both Vancouver "Family Initials" and "Given Family" forms.

## 5. Testability
- 12 offline unit/regression tests (`tests/test_planner.py`) cover 11 planner cases across 7 languages/disciplines, domain-neutral lexicon/code assertions, unknown-token fallback, quoted phrase, Boolean query shape, scoring eligibility, filters, BibTeX/RIS/CSL conversions, manifest checksum and eval metrics.
- Independent rubric benchmark (`benchmarks/cases.json`, 10 cases across AI/CS, biomedicine, materials/chemistry, energy, environment, neuroscience, Russian) scored by `sci_eval.py` with regexes not derived from internal planner data.

## 6. Responsible use
- Respect each API's terms of service and citation guidelines.
- Configure your contact/API keys in `~/.aut_sci_write/.env` or skill-local `.env` (git-ignored).
- Verify bibliographic details (authors, volume, pages, DOI) against the publisher/DOI page before formal citation.
- Missing/inaccessible sources are reported; do not interpret `target_met` as proof of comprehensiveness for a narrow topic.
