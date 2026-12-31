#!/usr/bin/env python3
"""Resumable, parallel Wikidata terminology fetcher (via public SPARQL mirrors).

Writes per-language checkpoint files under raw/wd/:
  wd/mesh_<lang>.jsonl     {"qid","label"}  -- MeSH-coded items (wdt:P486)
  wd/cas_<lang>.jsonl      {"qid","label"}  -- CAS-coded items with Chinese label (wdt:P231)
  wd/mesh_classes.jsonl    {"qid","class"}  -- P31 class of MeSH items (for geo/person filtering)
  wd/seed_items.jsonl      {"qid","en"}     -- seed vocabulary English-label matches
  wd/seed_labels_<lang>.jsonl {"qid","label"}
"""
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parents[2] / "multilingual"
WD = HERE / "raw" / "wd"
WD.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (compatible; sci-search-terminology-research/1.0)"
ENDPOINTS = ["https://wikidata.demo.openlinksw.com/sparql", "https://qlever.dev/api/wikidata"]
PREFIXES = ("PREFIX wdt: <http://www.wikidata.org/prop/direct/>\n"
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
            "PREFIX wd: <http://www.wikidata.org/entity/>\n")
LANGS = ["en", "zh", "ru", "de", "fr", "es", "pt", "it", "ja", "ko", "ar",
         "pl", "tr", "id", "nl", "uk"]


def sparql(query, timeout=240, retries=3):
    last = None
    for attempt in range(retries):
        for ep in ENDPOINTS:
            try:
                r = requests.post(ep, data={"query": PREFIXES + query},
                                  headers={"Accept": "application/sparql-results+json", "User-Agent": UA},
                                  timeout=timeout)
                if r.status_code == 200:
                    try:
                        return r.json()["results"]["bindings"]
                    except Exception:
                        last = f"{ep} bad json {r.text[:100]}"
                else:
                    last = f"{ep} HTTP {r.status_code} {r.text[:100]}"
            except Exception as e:
                last = f"{ep} ERR {type(e).__name__}"
            time.sleep(1 + attempt)
    raise RuntimeError(last)


def fetch_lang(prop: str, lang: str, restrict_zh=False, page=5000):
    out = []
    last_item = None
    while True:
        extra = ' ?item rdfs:label ?zh0 . FILTER(lang(?zh0)="zh") ' if restrict_zh else ''
        keyset = f'FILTER(?item > <{last_item}>)' if last_item else ''
        q = (f'SELECT ?item ?label WHERE {{ ?item wdt:{prop} ?x . {extra} '
             f'?item rdfs:label ?label . FILTER(lang(?label) = "{lang}") {keyset} }} '
             f'ORDER BY ?item LIMIT {page}')
        rows = sparql(q)
        if not rows:
            break
        for b in rows:
            out.append((b["item"]["value"].rsplit("/", 1)[-1], b["label"]["value"]))
        last_item = rows[-1]["item"]["value"]
        if len(rows) < page:
            break
    return out


def run_mesh():
    def task(lang):
        p = WD / f"mesh_{lang}.jsonl"
        if p.exists() and p.stat().st_size > 0:
            return lang, None
        rows = fetch_lang("P486", lang)
        return lang, rows

    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(task, l): l for l in LANGS}
        for fut in as_completed(futs):
            lang = futs[fut]
            try:
                l, rows = fut.result()
                if rows is None:
                    print(f"MeSH {l}: already done", flush=True)
                    continue
                with (WD / f"mesh_{l}.jsonl").open("w", encoding="utf-8") as f:
                    for qid, lab in rows:
                        f.write(json.dumps({"qid": qid, "label": lab}, ensure_ascii=False) + "\n")
                print(f"MeSH {l}: {len(rows)} labels", flush=True)
            except Exception as e:
                print(f"MeSH {lang} FAILED: {e}", flush=True)


def run_cas():
    def task(lang):
        p = WD / f"cas_{lang}.jsonl"
        if p.exists() and p.stat().st_size > 0:
            return lang, None
        rows = fetch_lang("P231", lang, restrict_zh=True, page=3000)
        return lang, rows

    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(task, l): l for l in LANGS}
        for fut in as_completed(futs):
            lang = futs[fut]
            try:
                l, rows = fut.result()
                if rows is None:
                    print(f"CAS {l}: already done", flush=True)
                    continue
                with (WD / f"cas_{l}.jsonl").open("w", encoding="utf-8") as f:
                    for qid, lab in rows:
                        f.write(json.dumps({"qid": qid, "label": lab}, ensure_ascii=False) + "\n")
                print(f"CAS {l}: {len(rows)} labels", flush=True)
            except Exception as e:
                print(f"CAS {lang} FAILED: {e}", flush=True)


def run_classes():
    p = WD / "mesh_classes.jsonl"
    state = WD / "mesh_classes_state.txt"
    last_item = state.read_text().strip() if state.exists() else None
    mode = "a" if p.exists() else "w"
    total = 0
    with p.open(mode, encoding="utf-8") as f:
        while True:
            keyset = f'FILTER(?item > <{last_item}>)' if last_item else ''
            q = f'SELECT ?item ?class WHERE {{ ?item wdt:P486 ?x . ?item wdt:P31 ?class . {keyset} }} ORDER BY ?item LIMIT 5000'
            rows = sparql(q, timeout=240)
            if not rows:
                break
            for b in rows:
                f.write(json.dumps({"qid": b["item"]["value"].rsplit("/", 1)[-1],
                                    "class": b["class"]["value"].rsplit("/", 1)[-1]}) + "\n")
            last_item = rows[-1]["item"]["value"]
            state.write_text(last_item)
            total += len(rows)
            print(f"classes page {len(rows)} total={total}", flush=True)
            if len(rows) < 5000:
                break


def run_seeds():
    seeds = json.loads((HERE / "raw" / "seed_en_terms.json").read_text(encoding="utf-8"))
    cand = set()
    for t in seeds:
        cand.add(t)
        cand.add(t[:1].upper() + t[1:])
        cand.add(t.upper())
    cand = sorted(cand)
    items = {}
    # try QLever first for label matching
    for i in range(0, len(cand), 30):
        chunk = cand[i:i + 30]
        vals = " ".join(json.dumps(c) + "@en" for c in chunk)
        q = f'SELECT ?item ?en WHERE {{ VALUES ?en {{ {vals} }} ?item rdfs:label ?en . }}'
        rows = None
        for ep in ["https://qlever.dev/api/wikidata", "https://wikidata.demo.openlinksw.com/sparql"]:
            try:
                r = requests.post(ep, data={"query": PREFIXES + q},
                                  headers={"Accept": "application/sparql-results+json", "User-Agent": UA},
                                  timeout=60)
                if r.status_code == 200:
                    rows = r.json()["results"]["bindings"]
                    break
            except Exception:
                pass
        if rows is None:
            print(f"  seed chunk {i//30} failed", flush=True)
            continue
        for b in rows:
            qid = b["item"]["value"].rsplit("/", 1)[-1]
            items[qid] = b["en"]["value"]
    with (WD / "seed_items.jsonl").open("w", encoding="utf-8") as f:
        for qid, en in sorted(items.items()):
            f.write(json.dumps({"qid": qid, "en": en}, ensure_ascii=False) + "\n")
    print(f"seed items: {len(items)}", flush=True)

    qids = sorted(items)
    lock = threading.Lock()

    def task(lang):
        p = WD / f"seed_labels_{lang}.jsonl"
        if p.exists() and p.stat().st_size > 0:
            return lang, None
        rows_out = []
        for j in range(0, len(qids), 80):
            chunk = qids[j:j + 80]
            vals = " ".join(f"wd:{q}" for q in chunk)
            q = f'SELECT ?item ?label WHERE {{ VALUES ?item {{ {vals} }} ?item rdfs:label ?label . FILTER(lang(?label)="{lang}") }}'
            for attempt in range(2):
                try:
                    rows = sparql(q, timeout=120)
                    break
                except Exception:
                    rows = []
            for b in rows:
                rows_out.append((b["item"]["value"].rsplit("/", 1)[-1], b["label"]["value"]))
        return lang, rows_out

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(task, l): l for l in LANGS}
        for fut in as_completed(futs):
            lang = futs[fut]
            try:
                l, rows = fut.result()
                if rows is None:
                    print(f"seed labels {l}: already done", flush=True)
                    continue
                with (WD / f"seed_labels_{l}.jsonl").open("w", encoding="utf-8") as f:
                    for qid, lab in rows:
                        f.write(json.dumps({"qid": qid, "label": lab}, ensure_ascii=False) + "\n")
                print(f"seed labels {l}: {len(rows)}", flush=True)
            except Exception as e:
                print(f"seed labels {lang} FAILED: {e}", flush=True)


if __name__ == "__main__":
    steps = sys.argv[1:] or ["mesh", "cas", "classes", "seeds"]
    for st in steps:
        print(f"=== {st} ===", flush=True)
        {"mesh": run_mesh, "cas": run_cas, "classes": run_classes, "seeds": run_seeds}[st]()
    print("ALL DONE", flush=True)