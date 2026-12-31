# Attribution and Distillation Note

`sci-research` v4 merges the former `sci-report` skill (v1.0–1.1) into the retrieval skill of the same project.
The writing, figure and review methodology is an original synthesis written for this workspace and distills
concepts (not verbatim text) from the following open resources, whose authors are credited here:

- **Yuan1z0825/nature-skills** (Apache-2.0): thin-router skill design, nature-style writing/polishing/reviewer/response/citation/figure workflow separation, evidence-grounded review stance.
- **SyntaxSmith/nature-writing-skill** (no license file in repository at time of consultation; concepts only): story-craft/taste distinction, thin index plus on-demand references, narrative hook and limitation/outcome framing.
- **mumdark/nature-writing-studio** (no license file at repository at time of consultation; concepts only): corpus-distilled writing patterns, verb evidence tiers, anti-AI-tell checklist, multi-section consistency audit concept.
- **Workspace TikZ skills** (`tikz`, `tikz-figure-code`, `thesis-figure-skill`): distilled into `references/07-tikz-visualization.md`; renderer and geometry checkers in `scripts/tikz/` are adapted from their workspace scripts; `assets/tikz-template.tex` was newly written for this skill.

Data and model sources used by the retrieval and multilingual layers:

| Source | Use | License |
|---|---|---|
| PubMed / Europe PMC / OpenAlex / Semantic Scholar / Crossref / OpenAIRE / arXiv public APIs | bibliographic metadata | respective provider terms |
| Wikidata | multilingual term labels | CC0 1.0 |
| English Wiktionary (kaikki.org) | term translations | CC BY-SA 3.0 |
| MUSE bilingual dictionaries | bilingual term pairs | CC BY-SA 3.0 |
| `Xenova/paraphrase-multilingual-MiniLM-L12-v2` | optional ONNX sentence embeddings | Apache-2.0 |

The library, bootstrap, planning, audit and figure-checking scripts were written or adapted for this workspace and are MIT-licensed together with the rest of the skill, **except** the bundled files under `integrations/` noted below.

## v4.1-beta bundled integrations

| Bundled path | Upstream source | Version / commit | License | Notes |
|---|---|---|---|---|
| `integrations/odl-pdf/` | `https://github.com/opendataloader-project/opendataloader-pdf` (`skills/odl-pdf/`) | commit `8c7310ba3260d3f0368dfb4f08d69777be89bebf`; runtime `opendataloader-pdf` 2.7.0 (official PyPI release, installed separately via `uv tool`) | Apache-2.0 | Upstream `SKILL.md`、6 份 `references/`、4 个 scripts、LICENSE、NOTICE 原样收录；本地增加 `scripts/odl`、`scripts/odl-hybrid`、`scripts/ensure_cli.sh` 包装器与部署说明。许可证见 `integrations/odl-pdf/assets/LICENSE-Apache-2.0.txt` 与 `NOTICE-opendataloader-pdf.txt`。 |
| `integrations/sag2/` | `https://github.com/brianmiller123/sag2-rs` | source commit `9f932623f735ab691f00cfef865c0aa75a9ddea7`; `bin/sag2-cli` built from that source | MIT | 上游技能 `SKILL.md`、`references/`、`scripts/` 与本机构建的 `bin/sag2-cli` 收录；许可证见 `integrations/sag2/assets/LICENSE-sag2-rs.txt`。 |

Scripts added by the beta integration (`scripts/pdf_extract.py`, `scripts/library_corpus.py`, `references/08-pdf-and-multihop.md`) are original to this workspace and MIT-licensed. The bundled `integrations/` files remain under their upstream licenses.