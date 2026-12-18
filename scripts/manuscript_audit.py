#!/usr/bin/env python3
r"""Static audit for a LaTeX manuscript: citations, bibliography, overclaims, structure.

Usage: python3 manuscript_audit.py main.tex [--out audit.json] [--strict]
Checks:
- undefined \cite keys and duplicate \bibitem keys
- uncited bibliography entries
- bibliography entries missing DOI
- high-risk overclaim phrases (reported for human review, not auto-corrected)
- chapter/section word counts (approximate CJK chars + Latin words)
- duplicate \label definitions and \ref targets missing
"""
from __future__ import annotations
import argparse, json, re, sys
from collections import Counter
from pathlib import Path

OVERCLAIM = [
    "for the first time", "unprecedented", "proves", "proven", "definitively", "completely solved",
    "首次", "填补空白", "彻底解决", "必然", "毫无疑问", "颠覆", "证明了", "完全证明", "世界领先",
]


def strip_comments(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*$", "", ln) for ln in text.splitlines())


def expand_inputs(text: str, base: Path, depth: int = 0) -> str:
    if depth > 4:
        return text
    def repl(m):
        name = m.group(1).strip()
        if not name.endswith('.tex'):
            name += '.tex'
        p = (base / name)
        if p.exists():
            return expand_inputs(strip_comments(p.read_text(encoding='utf-8', errors='replace')), base, depth + 1)
        return m.group(0)
    return re.sub(r'\\input\{([^}]+)\}', repl, text)


def audit(tex_path: Path) -> dict:
    raw = tex_path.read_text(encoding="utf-8", errors="replace")
    text = expand_inputs(strip_comments(raw), tex_path.parent)
    cites = []
    for m in re.finditer(r"\\cite[a-zA-Z*]*\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}", text):
        for k in m.group(1).split(","):
            k = k.strip()
            if k: cites.append(k)
    cite_counts = Counter(cites)
    bibitems = re.findall(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", text)
    bib_counts = Counter(bibitems)
    dup_bib = [k for k, v in bib_counts.items() if v > 1]
    undefined = sorted(set(cite_counts) - set(bib_counts))
    uncited = sorted(set(bib_counts) - set(cite_counts))
    # DOI presence per bibitem block
    blocks = re.split(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", text)
    no_doi = []
    for i in range(1, len(blocks), 2):
        key, body = blocks[i], blocks[i+1]
        if "doi" not in body.lower():
            no_doi.append(key)
    labels = re.findall(r"\\label\{([^}]+)\}", text)
    refs = re.findall(r"\\(?:ref|eqref|pageref|autoref)\{([^}]+)\}", text)
    dup_labels = [k for k, v in Counter(labels).items() if v > 1]
    missing_refs = sorted(set(refs) - set(labels))
    over = []
    for phrase in OVERCLAIM:
        n = len(re.findall(re.escape(phrase), text, flags=re.I))
        if n:
            over.append({"phrase": phrase, "count": n})
    # chapter-ish structure: split on \chapter or \section
    parts = re.split(r"(\\chapter\*?\{[^}]*\}|\\section\*?\{[^}]*\})", text)
    sections = []
    cur_name = "(front matter)"
    cur_body = parts[0]
    def wc(s: str) -> int:
        cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
        latin = len(re.findall(r"[A-Za-z]+", s))
        return cjk + latin
    for i in range(1, len(parts), 2):
        sections.append({"name": cur_name, "cjk_chars_plus_latin_words": wc(cur_body)})
        cur_name = re.sub(r"\\(chapter|section)\*?\{([^}]*)\}", r"\2", parts[i])
        cur_body = parts[i+1]
    sections.append({"name": cur_name, "cjk_chars_plus_latin_words": wc(cur_body)})
    # drop empty front matter
    sections = [s for s in sections if s["name"] != "(front matter)" or s["cjk_chars_plus_latin_words"] > 20]
    total_words = wc(text)
    figures = len(re.findall(r"\\begin\{figure", text))
    tables = len(re.findall(r"\\begin\{(?:table|longtable)", text))
    return {
        "file": str(tex_path), "n_citations": len(cites), "unique_cited_keys": len(cite_counts),
        "n_bibitems": len(bibitems), "undefined_citations": undefined, "uncited_bibitems": uncited,
        "duplicate_bibitems": dup_bib, "bibitems_missing_doi": no_doi,
        "duplicate_labels": dup_labels, "missing_refs": missing_refs,
        "overclaim_phrases": over, "figures": figures, "tables": tables,
        "approx_words": total_words, "sections": sections,
        "blocking_issues": len(undefined) + len(dup_bib) + len(missing_refs),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tex"); ap.add_argument("--out", default="audit.json")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    rep = audit(Path(a.tex))
    Path(a.out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("n_citations", "n_bibitems", "blocking_issues", "approx_words", "uncited_bibitems")}, ensure_ascii=False))
    if a.strict and rep["blocking_issues"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
