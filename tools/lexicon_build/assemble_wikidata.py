#!/usr/bin/env python3
"""Assemble per-language Wikidata checkpoints into raw/wikidata_terms.jsonl."""
import json
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parents[2] / "multilingual"
RAW = HERE / "raw"
WD = RAW / "wd"
UA = "Mozilla/5.0 (compatible; sci-search-terminology-research/1.0)"
EP = "https://wikidata.demo.openlinksw.com/sparql"
PREFIXES = ("PREFIX wd: <http://www.wikidata.org/entity/>\n"
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n")
LANGS = ["en", "zh", "ru", "de", "fr", "es", "pt", "it", "ja", "ko", "ar",
         "pl", "tr", "id", "nl", "uk"]
EXCL_KEYWORDS = ("settlement", "city", "town", "village", "country", "state", "province",
                 "region", "continent", "island", "river", "lake", "mountain", "human",
                 "person", "organization", "company", "university", "hospital", "school",
                 "ethnic group", "language", "geographic", "administrative", "district",
                 "municipality", "county", "capital", "ocean", "sea", "peninsula", "valley",
                 "genus", "taxon")


def get_class_labels(qids):
    cache = WD / "class_labels.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    out = {}
    for i in range(0, len(qids), 200):
        chunk = qids[i:i + 200]
        vals = " ".join(f"wd:{q}" for q in chunk)
        q = f"SELECT ?c ?label WHERE {{ VALUES ?c {{ {vals} }} ?c rdfs:label ?label . FILTER(lang(?label)=\"en\") }}"
        try:
            r = requests.post(EP, data={"query": PREFIXES + q},
                              headers={"Accept": "application/sparql-results+json", "User-Agent": UA},
                              timeout=120)
            for b in r.json()["results"]["bindings"]:
                out[b["c"]["value"].rsplit("/", 1)[-1]] = b["label"]["value"].lower()
        except Exception as e:
            print("class label chunk failed:", e)
        time.sleep(0.3)
    cache.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def main():
    items = {}

    def rec(qid):
        return items.setdefault(qid, {"en": "", "labels": {}, "src": set()})

    # exclusion set
    cls_file = WD / "mesh_classes.jsonl"
    excluded = set()
    if cls_file.exists():
        qid2cls = {}
        for line in cls_file.open(encoding="utf-8"):
            d = json.loads(line)
            qid2cls.setdefault(d["qid"], set()).add(d["class"])
        all_cls = sorted({c for cs in qid2cls.values() for c in cs})
        print("distinct classes:", len(all_cls), flush=True)
        labels = get_class_labels(all_cls)
        for qid, cs in qid2cls.items():
            if any(any(k in labels.get(c, "") for k in EXCL_KEYWORDS) for c in cs):
                excluded.add(qid)
    print("excluded items:", len(excluded), flush=True)

    def load_family(prefix, src):
        for lang in LANGS:
            files = [WD / f"{prefix}_zh-hans.jsonl"] if lang == "zh" else []
            files.append(WD / f"{prefix}_{lang}.jsonl")
            for p in files:
                if not p.exists():
                    continue
                for line in p.open(encoding="utf-8"):
                    d = json.loads(line)
                    r = rec(d["qid"])
                    r["labels"].setdefault(lang, [])
                    if d["label"] not in r["labels"][lang]:
                        r["labels"][lang].append(d["label"])
                    if lang == "en":
                        r["en"] = d["label"]
                    r["src"].add(src)
    load_family("mesh", "wikidata_mesh")
    load_family("cas", "wikidata_cas")
    seed_items = WD / "seed_items.jsonl"
    if seed_items.exists():
        for line in seed_items.open(encoding="utf-8"):
            d = json.loads(line)
            r = rec(d["qid"])
            r["en"] = d["en"]
            r["src"].add("wikidata_seed")
        for lang in LANGS:
            for p in ([WD / "seed_labels_zh-hans.jsonl"] if lang == "zh" else []) + [WD / f"seed_labels_{lang}.jsonl"]:
                if p.exists():
                    for line in p.open(encoding="utf-8"):
                        d = json.loads(line)
                        r = rec(d["qid"])
                        r["labels"].setdefault(lang, [])
                        if d["label"] not in r["labels"][lang]:
                            r["labels"][lang].append(d["label"])
                        if lang == "en" and not r["en"]:
                            r["en"] = d["label"]

    out = RAW / "wikidata_terms.jsonl"
    n = 0
    with out.open("w", encoding="utf-8") as f:
        for qid, r in items.items():
            if qid in excluded or not r["en"]:
                continue
            f.write(json.dumps({"item": qid, "en": r["en"], "labels": r["labels"],
                                "src": sorted(r["src"])}, ensure_ascii=False) + "\n")
            n += 1
    print(f"DONE: {n} items -> {out}", flush=True)


if __name__ == "__main__":
    main()