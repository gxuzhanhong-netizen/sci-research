#!/usr/bin/env python3
"""Supplementary curated academic seed lookup by Chinese label.

Many common scientific method words (detection, stability, profile, topsoil, ...)
are not MeSH/CAS concepts, so they are absent from the bulk pulls.  This script
looks up Wikidata items for a curated list of Chinese academic terms and stores
their labels in all target languages (raw/wd/extra_terms.jsonl).
"""
import json
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parents[2] / "multilingual"
WD = HERE / "raw" / "wd"
UA = "Mozilla/5.0 (compatible; sci-search-terminology-research/1.0)"
PREFIXES = ("PREFIX wdt: <http://www.wikidata.org/prop/direct/>\n"
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
            "PREFIX wd: <http://www.wikidata.org/entity/>\n")
LANGS = ["en", "zh", "ru", "de", "fr", "es", "pt", "it", "ja", "ko", "ar",
         "pl", "tr", "id", "nl", "uk"]

EXTRA_ZH = [
    "检测", "测定", "测量", "稳定性", "剖面", "表层", "表层土壤", "土壤剖面", "深度剖面",
    "太阳能电池", "钙钛矿", "钙钛矿太阳能电池", "稳定性", "降解", "富集", "迁移", "吸附",
    "沉积", "沉积物", "浓度", "活度", "采样", "样品", "粒径", "粒径分布", "孔隙度",
    "含水率", "有机质", "氧化还原", "浸出", "提取", "消解", "放射化学", "质谱",
    "电感耦合等离子体质谱", "γ射线", "辐射", "线性回归", "相关系数", "灵敏度",
    "检出限", "回收率", "标准物质", "不确定度", "质量控制", "扫描电子显微镜",
    "透射电子显微镜", "X射线衍射", "红外光谱", "拉曼光谱", "核磁共振", "色谱",
    "液相色谱", "气相色谱", "电化学", "催化剂", "半导体", "纳米材料", "薄膜",
    "涂层", "界面", "表面", "相变", "热力学", "动力学", "量子点", "石墨烯",
    "碳纳米管", "二维材料", "合金", "腐蚀", "钝化", "退火", "掺杂", "晶格",
    "缺陷", "载流子", "光电", "光伏", "效率", "稳定性", "环境", "污染", "迁移率",
]


def sparql(query, endpoints=None, timeout=90, retries=2):
    endpoints = endpoints or ["https://qlever.dev/api/wikidata",
                              "https://wikidata.demo.openlinksw.com/sparql"]
    last = None
    for attempt in range(retries):
        for ep in endpoints:
            try:
                r = requests.post(ep, data={"query": PREFIXES + query},
                                  headers={"Accept": "application/sparql-results+json", "User-Agent": UA},
                                  timeout=timeout)
                if r.status_code == 200:
                    return r.json()["results"]["bindings"]
                last = f"{ep} HTTP {r.status_code} {r.text[:100]}"
            except Exception as e:
                last = f"{ep} ERR {type(e).__name__}"
        time.sleep(2)
    raise RuntimeError(last)


def main():
    terms = sorted(set(EXTRA_ZH))
    qids = {}
    # match Chinese labels (simplified is zh-hans or zh); one query for short list
    # NOTE: the OpenLink mirror accepts only the plain "zh" tag in VALUES queries
    # (zh-hans literals trigger a Virtuoso type error); generic method words are
    # written identically in simplified and traditional Chinese anyway.
    for i in range(0, len(terms), 40):
        chunk = terms[i:i + 40]
        vals = " ".join(json.dumps(t, ensure_ascii=False) + "@zh" for t in chunk)
        q = f"SELECT ?item ?lab WHERE {{ VALUES ?lab {{ {vals} }} ?item rdfs:label ?lab . }}"
        try:
            r = requests.get("https://wikidata.demo.openlinksw.com/sparql",
                             params={"query": PREFIXES + q, "format": "json"},
                             headers={"User-Agent": UA}, timeout=120)
            if r.status_code != 200:
                print("zh chunk status", r.status_code, r.text[:120], flush=True)
                continue
            rows = r.json()["results"]["bindings"]
            for b in rows:
                qid = b["item"]["value"].rsplit("/", 1)[-1]
                qids[qid] = b["lab"]["value"]
        except Exception as e:
            print("zh label chunk failed:", type(e).__name__, flush=True)
        time.sleep(0.3)
    print("zh label-matched items:", len(qids), flush=True)

    items = {}
    ids = sorted(qids)
    for i in range(0, len(ids), 60):
        chunk = ids[i:i + 60]
        vals = " ".join(f"wd:{q}" for q in chunk)
        q = (f'SELECT ?item ?label WHERE {{ VALUES ?item {{ {vals} }} '
             f'?item rdfs:label ?label . FILTER(lang(?label) IN ("en","zh","zh-hans","ru","de","fr","es","pt","it","ja","ko","ar","pl","tr","id","nl","uk")) }}')
        try:
            rows = sparql(q, endpoints=["https://wikidata.demo.openlinksw.com/sparql"])
        except Exception as e:
            print("label chunk failed:", e, flush=True)
            continue
        for b in rows:
            qid = b["item"]["value"].rsplit("/", 1)[-1]
            lab = b["label"]["value"]
            lg = b["label"].get("xml:lang", "")
            if lg == "zh-hans":
                lg = "zh"
            r = items.setdefault(qid, {"en": "", "labels": {}})
            r["labels"].setdefault(lg, [])
            if lab not in r["labels"][lg]:
                r["labels"][lg].append(lab)
            if lg == "en":
                r["en"] = lab
        time.sleep(0.2)

    out = WD / "extra_terms.jsonl"
    n = 0
    with out.open("w", encoding="utf-8") as f:
        for qid, r in sorted(items.items()):
            if not r["en"]:
                continue
            f.write(json.dumps({"item": qid, "en": r["en"], "labels": r["labels"],
                                "src": ["wikidata_extra"]}, ensure_ascii=False) + "\n")
            n += 1
    print("DONE extra terms:", n, "->", out, flush=True)


if __name__ == "__main__":
    main()