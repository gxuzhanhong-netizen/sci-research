# SCI Research Beta — Manuscript v0.2 (review package)

This directory contains the v0.2 review package for the manuscript:

> **SCI Research Beta: an open, citation-budgeted, audit-first workflow for AI-assisted evidence synthesis and scientific writing**

The implementation described in the manuscript is on branch `beta/v4.1.0` (commit `9f7da3b`) of this repository.

## Contents

- `manuscript.pdf` / `manuscript.tex` — English manuscript (submission version).
- `manuscript_zh.pdf` / `manuscript_zh.tex` — Chinese translation for review (审校版).
- `cover_letter.md` — cover letter prepared for *Research Synthesis Methods*.
- `journal_screening.md` — journal screening notes (first-choice venue and alternatives).
- `refs.bib` — 300-reference bibliography exported from the workflow library.
- `citation_map.csv`, `citation_groups_expanded*.json` — paragraph-to-reference citation map.
- `claim_evidence_map.csv` — claim–evidence matrix.
- `audit_report.json`, `manuscript_zh_audit.json` — manuscript and reference audit reports.
- `figures/` — Figure 1 architecture diagram (PDF/PNG/SVG/TikZ source).
- `search_logs/`, `search_queries.tsv`, `selected_300*.json`, `candidate_selection.json` — search and screening provenance.
- `build_*.py`, `make_refs.py`, `select_candidates.py`, `final_selection.py` — reproducible build and selection scripts.

The large `results/` search outputs and `library/library.sqlite3` database are not stored in this branch; the curated selection and all manuscript-level artifacts needed to inspect and rebuild the document are included.

## Rebuild

```bash
cd paper
python3 build_manuscript.py
xelatex manuscript.tex && bibtex manuscript && xelatex manuscript.tex && xelatex manuscript.tex

python3 build_manuscript_zh.py
xelatex manuscript_zh.tex && bibtex manuscript_zh && xelatex manuscript_zh.tex && xelatex manuscript_zh.tex
```

Requires XeLaTeX with `ctex`, `natbib`, `booktabs`, and `Noto Serif/Sans CJK SC` for the Chinese version.
