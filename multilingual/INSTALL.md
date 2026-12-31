# Multilingual terminology pack — installation & rebuild

The repository ships only the compact lexicon (`lexicon.json.gz`, ~2.3 MB), build
scripts and statistics. Raw downloads (~560 MB), the ONNX model (~130 MB) and
the embedding matrix (~23 MB) are excluded via `.gitignore`.

## Data sources and licenses

| Source | Used for | License |
|---|---|---|
| Wikidata (via public SPARQL mirrors) | MeSH-coded items (`wdt:P486`, 43k entities), CAS-coded chemicals (`wdt:P231`), curated seed items — labels in 16 languages | CC0 1.0 |
| MeSH descriptors (NLM) | concept selection for biomedical items | Public domain (US Government) |
| English Wiktionary (kaikki.org Wiktextract dump, 1.5M entries) | translations of academic headwords | CC BY-SA 3.0 / GFDL |
| MUSE bilingual dictionaries (Facebook AI Research) | top-10k word pairs for 14 languages, filtered to academic vocabulary | CC BY-SA 3.0 |
| `Xenova/paraphrase-multilingual-MiniLM-L12-v2` (sentence-transformers) | 384-d multilingual sentence embeddings (ONNX int8) | Apache-2.0 |

## Files expected at runtime

```
multilingual/
├── lexicon.json.gz                 # shipped (unified lexicon)
├── lexicon_stats.json              # shipped
├── models/paraphrase-multilingual-MiniLM-L12-v2/   # NOT shipped — rebuild below
│   ├── tokenizer.json
│   └── onnx/model_quantized.onnx
├── embeddings/term_embeddings.npz  # NOT shipped — rebuild below
└── ../tools/lexicon_build/        # shipped build pipeline
```

Missing files never break search: `sci_multilingual` degrades to a no-op and
`sci_research.py` keeps the v3.0 English/multilingual behaviour.

## Rebuild steps

```bash
cd multilingual   # build scripts live in ../tools/lexicon_build/
# 1) raw terminology pulls (resumable; writes raw/wd/*.jsonl)
python3 ../tools/lexicon_build/fetch_wikidata2.py mesh cas classes seeds
python3 ../tools/lexicon_build/assemble_wikidata.py
# 2) Wiktionary translations (download raw/kaikki_en.jsonl.gz from kaikki.org first)
python3 ../tools/lexicon_build/kaikki_extract.py
# 3) MUSE dictionaries (raw/muse/<lang>-en.txt from dl.fbaipublicfiles.com/arrival/dictionaries)
python3 ../tools/lexicon_build/muse_filter.py
# 4) unified lexicon
python3 ../tools/lexicon_build/build_lexicon.py
# 5) embedding model (Hugging Face mirror accepted) + term index
#    files: tokenizer.json + onnx/model_quantized.onnx from Xenova/paraphrase-multilingual-MiniLM-L12-v2
python3 ../tools/lexicon_build/build_embeddings.py
```

Python dependencies: `requests numpy onnxruntime tokenizers==0.20.3 opencc-python-reimplemented orjson`.