#!/usr/bin/env python3
"""Verify bibliographic records against Crossref.

Inputs: .bib (BibTeX), .json (list of records or {"results":[...]}), or .ris (basic).
Outputs JSON report; flags: ok / mismatch / unresolved / no_doi / offline_ok.
This script never invents metadata: it reports differences for human review.
"""
from __future__ import annotations
import argparse, json, re, sys, time, difflib
from pathlib import Path
from urllib.parse import quote

import requests

MAILTO_DEFAULT = "gxuzhanhong-netizen@users.noreply.github.com"


def norm_title(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = re.sub(r"[^a-z0-9\s]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def title_sim(a: str, b: str) -> float:
    a, b = norm_title(a), norm_title(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def parse_bib(text: str) -> list[dict]:
    out = []
    for m in re.finditer(r"@\w+\s*\{\s*([^,]+),", text):
        start = m.end()
        # find matching close brace for this entry
        depth, i = 1, start
        while i < len(text) and depth:
            if text[i] == "{": depth += 1
            elif text[i] == "}": depth -= 1
            i += 1
        body = text[start:i-1]
        fields = {}
        for fm in re.finditer(r"(\w+)\s*=\s*", body):
            key = fm.group(1).lower()
            j = fm.end()
            if j < len(body) and body[j] == "{":
                d, k = 1, j + 1
                while k < len(body) and d:
                    if body[k] == "{": d += 1
                    elif body[k] == "}": d -= 1
                    k += 1
                val = body[j+1:k-1]
            elif j < len(body) and body[j] == '"':
                k = body.find('"', j + 1)
                val = body[j+1:k]
            else:
                mm = re.match(r"[^,\n]+", body[j:])
                val = mm.group(0).strip() if mm else ""
            fields[key] = re.sub(r"\s+", " ", val).strip()
        authors = fields.get("author", "")
        out.append({
            "key": m.group(1).strip(),
            "title": fields.get("title", ""),
            "year": fields.get("year", "") or fields.get("date", "")[:4],
            "doi": fields.get("doi", ""),
            "journal": fields.get("journal", "") or fields.get("booktitle", ""),
            "authors": authors,
            "first_author": authors.split(" and ")[0].strip() if authors else "",
        })
    return out


def parse_input(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".bib":
        return parse_bib(text)
    if path.suffix.lower() == ".json":
        doc = json.loads(text)
        recs = doc.get("results", doc) if isinstance(doc, dict) else doc
        out = []
        if isinstance(recs, dict):
            recs = list(recs.values())
        for i, r in enumerate(recs or []):
            authors = r.get("authors") or []
            first = authors[0] if authors else ""
            if isinstance(first, dict):
                first = first.get("family") or first.get("name") or ""
            out.append({
                "key": str(r.get("key") or r.get("id") or i),
                "title": r.get("title") or "",
                "year": str(r.get("year") or r.get("publication_year") or ""),
                "doi": r.get("doi") or r.get("DOI") or "",
                "journal": r.get("journal") or r.get("container-title") or "",
                "authors": "; ".join(str(a) for a in authors) if authors else str(r.get("authors") or ""),
                "first_author": str(first),
            })
        return out
    # minimal RIS-ish fallback: split records by ER  -
    out, cur = [], {}
    for line in text.splitlines():
        if line.startswith("ER  -"):
            if cur: out.append(cur); cur = {}
            continue
        m = re.match(r"^([A-Z0-9]{2})\s+-\s+(.*)$", line)
        if m:
            tag, val = m.group(1), m.group(2).strip()
            cur.setdefault(tag, []).append(val)
    if cur: out.append(cur)
    res = []
    for i, r in enumerate(out):
        au = r.get("AU", [])
        res.append({"key": str(i), "title": (r.get("TI") or r.get("T1") or [""])[0],
                    "year": (r.get("PY") or r.get("Y1") or [""])[0][:4],
                    "doi": (r.get("DO") or [""])[0] or "", "journal": (r.get("JO") or [""])[0],
                    "authors": "; ".join(au), "first_author": au[0] if au else ""})
    return res


def surname(s: str) -> str:
    s = (s or "").strip()
    if not s: return ""
    if "," in s: return s.split(",")[0].strip().lower()
    return s.split()[-1].strip().lower()


def check_one(rec: dict, session: requests.Session, mailto: str, offline: bool) -> dict:
    doi = (rec.get("doi") or "").strip()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi, flags=re.I).strip()
    base = {"key": rec.get("key"), "title": rec.get("title"), "year": rec.get("year"),
            "doi": doi, "first_author": rec.get("first_author")}
    if not doi:
        return {**base, "status": "no_doi", "issues": ["missing DOI"]}
    if offline:
        return {**base, "status": "offline_ok", "issues": []}
    url = "https://api.crossref.org/works/" + quote(doi, safe="/")
    try:
        r = session.get(url, params={"mailto": mailto}, timeout=20,
                        headers={"User-Agent": f"sci-research ref_verify (mailto:{mailto})"})
    except Exception as e:
        return {**base, "status": "unresolved", "issues": [f"network error: {e}"]}
    if r.status_code == 404:
        return {**base, "status": "unresolved", "issues": ["DOI not found at Crossref (404)"]}
    if r.status_code != 200:
        return {**base, "status": "unresolved", "issues": [f"Crossref HTTP {r.status_code}"]}
    try:
        msg = r.json()["message"]
    except Exception:
        return {**base, "status": "unresolved", "issues": ["invalid Crossref JSON"]}
    cr_title = (msg.get("title") or [""])[0]
    cr_year = None
    for k in ("issued", "published-print", "published-online", "created"):
        parts = ((msg.get(k) or {}).get("date-parts") or [[None]])[0]
        if parts and parts[0]:
            cr_year = str(parts[0]); break
    cr_authors = msg.get("author") or []
    cr_first = ""
    if cr_authors:
        a = cr_authors[0]
        cr_first = a.get("family") or a.get("name") or ""
    issues = []
    sim = title_sim(rec.get("title", ""), cr_title)
    if sim < 0.80:
        issues.append(f"title similarity {sim:.2f} (crossref: {cr_title[:100]!r})")
    ry = str(rec.get("year") or "")
    if ry and cr_year and ry[:4].isdigit() and abs(int(ry[:4]) - int(cr_year)) > 1:
        issues.append(f"year mismatch: record={ry}, crossref={cr_year}")
    if cr_first and rec.get("first_author"):
        if surname(rec["first_author"]) != surname(cr_first):
            issues.append(f"first author mismatch: record={rec['first_author']!r}, crossref={cr_first!r}")
    return {**base, "status": "mismatch" if issues else "ok", "issues": issues,
            "crossref": {"title": cr_title, "year": cr_year, "first_author": cr_first,
                         "journal": (msg.get("container-title") or [""])[0], "title_similarity": round(sim, 3)}}


def main():
    ap = argparse.ArgumentParser(description="Verify bibliographic records against Crossref")
    ap.add_argument("input"); ap.add_argument("--out", default="ref_report.json")
    ap.add_argument("--mailto", default=MAILTO_DEFAULT)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    recs = parse_input(Path(a.input))
    if a.limit: recs = recs[:a.limit]
    sess = requests.Session()
    results = []
    for i, rec in enumerate(recs):
        res = check_one(rec, sess, a.mailto, a.offline)
        results.append(res)
        if i and i % 10 == 0:
            time.sleep(0.5)
    summary = {}
    for r in results:
        summary[r["status"]] = summary.get(r["status"], 0) + 1
    report = {"input": str(a.input), "n": len(results), "summary": summary, "results": results}
    Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"n": len(results), "summary": summary, "out": a.out}, ensure_ascii=False))


if __name__ == "__main__":
    main()
