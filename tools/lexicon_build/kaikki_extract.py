#!/usr/bin/env python3
"""Extract multilingual translations of academic terms from the English Wiktionary
(kaikki.org Wiktextract JSONL, 534 MB gz) — streamed, memory-light.

Keeps entries where:
  * the English headword is in the academic vocabulary (seed terms + Wikidata term labels), OR
  * the entry carries a science-topic category (physics, chemistry, biology, medicine, ...)

Output: raw/kaikki_translations.jsonl.gz
"""
import gzip
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "multilingual"
RAW = HERE / "raw"

TARGET_LANGS = {"zh", "ru", "de", "fr", "es", "pt", "it", "ja", "ko", "ar",
                "pl", "tr", "id", "nl", "uk"}

SCIENCE_TOPIC_WORDS = [
    "physics", "chemistry", "biology", "medicine", "mathematics", "math", "statistics",
    "computer science", "computing", "engineering", "geology", "astronomy", "ecology",
    "genetic", "genomics", "neuroscience", "biochemistry", "molecular biology", "cell biology",
    "microbiology", "immunology", "pharmacology", "anatomy", "physiology", "pathology",
    "botany", "zoology", "virology", "oncology", "surgery", "cardiology", "psychiatry",
    "epidemiology", "public health", "dentistry", "veterinary", "climate", "environmental",
    "metallurgy", "mineralogy", "petrology", "paleontology", "seismology", "volcanology",
    "oceanography", "meteorology", "hydrology", "soil science", "agronomy", "agriculture",
    "optics", "thermodynamics", "electromagnetism", "relativity", "quantum", "particle",
    "nuclear", "astrophysics", "cosmology", "planetary", "geophysics", "fluid dynamics",
    "acoustics", "electronics", "telecommunication", "artificial intelligence", "machine learning",
    "cryptography", "programming", "algorithm", "data structure", "software", "computer",
    "number theory", "algebra", "geometry", "calculus", "topology", "probability", "logic",
    "organic chemistry", "inorganic chemistry", "analytical chemistry", "chemical element",
    "chemical reaction", "materials science", "nanotechnology", "semiconductor", "photonics",
    "aerospace", "robotics", "bioinformatics", "biotechnology", "genetics", "evolution",
    "anthropology", "archaeology", "linguistics", "economics", "finance", "sociology",
    "psychology", "geography", "crystallography", "spectroscopy", "chromatography",
]
SCIENCE_SET = set(w.lower() for w in SCIENCE_TOPIC_WORDS)


def main():
    vocab_path = Path(sys.argv[1]) if len(sys.argv) > 1 else RAW / "academic_en_vocab.json"
    out_path = RAW / "kaikki_translations.jsonl.gz"
    vocab = set(x.lower() for x in json.loads(vocab_path.read_text(encoding="utf-8")))
    print(f"vocab size: {len(vocab)}", flush=True)

    try:
        import orjson
        loads = orjson.loads
    except Exception:
        loads = json.loads

    t0 = time.time()
    n_lines = 0
    n_kept = 0
    n_tr = 0
    seen = set()
    # purge previous output
    if out_path.exists():
        out_path.unlink()
    with gzip.open(RAW / "kaikki_en.jsonl.gz", "rt", encoding="utf-8") as fin, \
            gzip.open(out_path, "wt", encoding="utf-8", compresslevel=4) as fout:
        for line in fin:
            n_lines += 1
            if '"translations"' not in line:
                continue
            try:
                d = loads(line)
            except Exception:
                continue
            trs = d.get("translations")
            if not trs:
                continue
            word = (d.get("word") or "").strip()
            if not word:
                continue
            wl = word.lower()
            in_vocab = wl in vocab
            if not in_vocab:
                # category-based science inclusion
                cats = d.get("categories") or []
                is_sci = False
                for c in cats:
                    nm = (c.get("name") or "").lower()
                    if any(k in nm for k in SCIENCE_SET):
                        is_sci = True
                        break
                if not is_sci:
                    continue
            rec_out = {"word": word, "pos": d.get("pos", ""),
                       "in_vocab": in_vocab, "src": "wiktionary"}
            for t in trs:
                lc = t.get("code") or t.get("lang_code") or ""
                tw = (t.get("word") or "").strip()
                if lc not in TARGET_LANGS or not tw:
                    continue
                # skip entries that are only a taxonomic/transliteration marker
                if len(tw) > 80:
                    continue
                key = (word, lc, tw.lower())
                if key in seen:
                    continue
                seen.add(key)
                fout.write(json.dumps({**rec_out, "lang": lc, "translation": tw,
                                       "roman": t.get("roman", ""),
                                       "tags": t.get("tags", [])[:4]},
                                      ensure_ascii=False) + "\n")
                n_tr += 1
            n_kept += 1
            if n_lines % 500000 == 0:
                print(f"  lines={n_lines} kept_entries={n_kept} translations={n_tr} "
                      f"{time.time()-t0:.0f}s", flush=True)
    print(f"DONE: lines={n_lines} kept_entries={n_kept} translations={n_tr} "
          f"elapsed={time.time()-t0:.0f}s -> {out_path}", flush=True)


if __name__ == "__main__":
    main()