#!/usr/bin/env python3
"""Build the unified multilingual academic lexicon for sci-search.

Inputs (raw/):
  * seed_en_terms.json          curated sci-search English vocabulary (~865 terms)
  * wikidata_terms.jsonl        Wikidata labels (MeSH / CAS / seed items) in 16 languages
  * kaikki_translations.jsonl.gz English Wiktionary translations (filtered to academic terms)
  * muse_academic.json          MUSE bilingual dictionaries filtered to academic English words

Outputs (multilingual/):
  * lexicon.json / lexicon.json.gz   unified lexicon: {meta, terms:[{en, tr, src, c}]}
  * lexicon_stats.json                counts, language coverage, samples
"""
import gzip
import json
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "multilingual"
RAW = HERE / "raw"

LANGS = ["zh", "ru", "de", "fr", "es", "pt", "it", "ja", "ko", "ar",
         "pl", "tr", "id", "nl", "uk"]
LANG_SCRIPT_LATIN = {"de", "fr", "es", "pt", "it", "pl", "tr", "id", "nl"}

SRC_WEIGHT = {
    "wikidata_seed": 0.96,
    "wikidata_mesh": 0.90,
    "wikidata_cas": 0.86,
    "wiktionary_vocab": 0.84,
    "wiktionary_topic": 0.74,
    "muse": 0.58,
}
BAD_TAGS = {"obsolete", "archaic", "slang", "vulgar", "rare", "nonstandard", "misspelling",
            "dated", "informal", "colloquial", "dialectal", "nonstandard", "poetic"}


def norm_en(s: str) -> str:
    s = (s or "").strip().lower()
    s = s.replace("’", "'")
    s = " ".join(s.split())
    return s


def clean_label(s: str, lang: str, canonical_en: str):
    if not isinstance(s, str):
        return None
    t = s.strip()
    if not t or len(t) > 70 or "\n" in t or "\t" in t:
        return None
    if len(t) < 2 and lang not in ("zh", "ja", "ko"):
        return None
    # drop labels that are just lists or contain markup
    if any(x in t for x in [";", "、", "<", ">", "{", "}"]):
        return None
    if t.count(" ") > 5:
        return None
    return t


def main():
    t0 = time.time()
    # canonical_en -> {"tr": {lang: {variant: weight}}, "src": set(), "c": float}
    terms = defaultdict(lambda: {"tr": defaultdict(dict), "src": set(), "c": 0.0})

    def add(canonical: str, lang: str, label: str, source: str):
        w = SRC_WEIGHT[source]
        rec = terms[canonical]
        rec["src"].add(source)
        rec["c"] = max(rec["c"], w)
        if lang not in LANGS:
            return
        lab = clean_label(label, lang, canonical)
        if not lab:
            return
        cur = rec["tr"][lang].get(lab)
        if cur is None or w > cur:
            rec["tr"][lang][lab] = w

    seeds = set(x.lower() for x in json.loads((RAW / "seed_en_terms.json").read_text(encoding="utf-8")))

    # 1) Wikidata terms
    n_wd = 0
    wd_en_labels = set()
    with (RAW / "wikidata_terms.jsonl").open(encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            en = norm_en(d.get("en", ""))
            if not en or len(en) > 70 or not any(c.isalpha() for c in en):
                continue
            if en.isdigit():
                continue
            wd_en_labels.add(en)
            srcs = d.get("src") or []
            for s in srcs:
                source = {"wikidata_mesh": "wikidata_mesh", "wikidata_cas": "wikidata_cas",
                          "wikidata_seed": "wikidata_seed"}.get(s)
                if not source:
                    continue
                for lang, labels in (d.get("labels") or {}).items():
                    if lang not in LANGS:
                        continue
                    for lab in labels or []:
                        add(en, lang, lab, source)
                n_wd += 1

    # 2) Wiktionary translations
    n_wk = 0
    wk_path = RAW / "kaikki_translations.jsonl.gz"
    if wk_path.exists():
        with gzip.open(wk_path, "rt", encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                word = norm_en(d.get("word", ""))
                if not word or len(word) > 60:
                    continue
                tags = set(t.lower() for t in (d.get("tags") or []))
                if tags & BAD_TAGS:
                    continue
                lang = d.get("lang", "")
                tr = d.get("translation", "")
                if not tr or "\n" in tr:
                    continue
                source = "wiktionary_vocab" if d.get("in_vocab") else "wiktionary_topic"
                add(word, lang, tr, source)
                n_wk += 1

    # 3) MUSE (only for canonical terms already present from higher-quality sources)
    n_muse = 0
    muse_path = RAW / "muse_academic.json"
    if muse_path.exists():
        muse = json.loads(muse_path.read_text(encoding="utf-8"))
        for lang, pairs in muse.items():
            if lang not in LANGS:
                continue
            for foreign, en in pairs.items():
                en_n = norm_en(en)
                if not en_n or len(en_n) > 70:
                    continue
                add(en_n, lang, foreign, "muse")
                n_muse += 1

    # Finalize: order variants by weight desc, keep max 3 per language
    out_terms = []
    lang_counts = {l: 0 for l in LANGS}
    total_tr = 0
    for en, rec in terms.items():
        tr_out = {}
        for lang, variants in rec["tr"].items():
            ordered = sorted(variants.items(), key=lambda kv: (-kv[1], len(kv[0]), kv[0]))
            vals = []
            for v, _w in ordered:
                vl = v.lower()
                if vl not in [x.lower() for x in vals]:
                    vals.append(v)
                if len(vals) >= 3:
                    break
            if vals:
                tr_out[lang] = vals
                lang_counts[lang] += len(vals)
                total_tr += len(vals)
        if not tr_out and en not in seeds:
            # no translation at all and not a curated seed term -> skip
            continue
        conf = min(0.99, rec["c"] + 0.02 * max(0, len(rec["src"]) - 1))
        out_terms.append({
            "en": en,
            "tr": tr_out,
            "src": sorted(rec["src"]),
            "c": round(conf, 2),
        })
    out_terms.sort(key=lambda x: (-x["c"], x["en"]))

    built = time.strftime("%Y-%m-%d %H:%M:%S")
    meta = {
        "name": "sci-search multilingual academic terminology lexicon",
        "version": "1.0",
        "built": built,
        "languages": ["en"] + LANGS,
        "n_terms": len(out_terms),
        "n_translations": total_tr,
        "language_coverage": lang_counts,
        "sources": {
            "wikidata_seed": {"desc": "Wikidata labels for sci-search curated seed terms (matched by English label)",
                              "license": "CC0 1.0 (Wikidata)"},
            "wikidata_mesh": {"desc": "Wikidata labels of MeSH-coded items (wdt:P486), geographic/person/org classes excluded",
                              "license": "CC0 1.0 (Wikidata); MeSH descriptors public domain (NLM)"},
            "wikidata_cas": {"desc": "Wikidata labels of CAS-coded chemical items (wdt:P231) that have a Chinese label",
                             "license": "CC0 1.0 (Wikidata)"},
            "wiktionary_vocab": {"desc": "English Wiktionary translations (via kaikki.org Wiktextract), headword in academic vocabulary",
                                 "license": "CC BY-SA 3.0 / GFDL (Wiktionary)"},
            "wiktionary_topic": {"desc": "English Wiktionary translations for entries in science-topic categories",
                                 "license": "CC BY-SA 3.0 / GFDL (Wiktionary)"},
            "muse": {"desc": "MUSE bilingual dictionaries (top-10k word pairs), filtered to academic English headwords",
                     "license": "CC BY-SA 3.0 (MUSE, Facebook AI Research)"},
        },
        "confidence_rule": "max(source weight)+0.02*(distinct sources-1), capped 0.99; "
                           "weights: seed .96, MeSH .90, CAS .86, wiktionary(vocab) .84, wiktionary(topic) .74, MUSE .58",
        "selection_rules": "professional academic terms only; geographic/person/organization items excluded; "
                           "single canonical lowercase English term per concept; per-language variants ordered "
                           "by source confidence (first = preferred), max 3 variants per language; "
                           "labels with listing punctuation or >70 chars dropped",
    }
    doc = {"meta": meta, "terms": out_terms}
    out_json = HERE / "lexicon.json"
    out_gz = HERE / "lexicon.json.gz"
    out_json.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    with gzip.open(out_gz, "wt", encoding="utf-8", compresslevel=6) as f:
        json.dump(doc, f, ensure_ascii=False)

    stats = {
        "meta": meta,
        "n_wikidata_rows": n_wd,
        "n_wiktionary_rows": n_wk,
        "n_muse_rows": n_muse,
        "lexicon_json_mb": round(out_json.stat().st_size / 1e6, 2),
        "lexicon_gz_mb": round(out_gz.stat().st_size / 1e6, 2),
        "sample_terms": [
            next((t for t in out_terms if t["en"] == k), None)
            for k in ["plutonium", "soil", "perovskite solar cell", "crispr", "ocean acidification",
                      "microplastics", "solid state electrolyte", "transformer"]
        ],
        "elapsed_s": round(time.time() - t0, 1),
    }
    (HERE / "lexicon_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DONE: terms={len(out_terms)} translations={total_tr} langs={lang_counts}")
    print(f"json={stats['lexicon_json_mb']}MB gz={stats['lexicon_gz_mb']}MB elapsed={stats['elapsed_s']}s")


if __name__ == "__main__":
    main()