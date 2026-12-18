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

No code or substantial verbatim text from third-party repositories is copied into this skill. The library,
bootstrap, planning, audit and figure-checking scripts were written or adapted for this workspace and are
MIT-licensed together with the rest of the skill.