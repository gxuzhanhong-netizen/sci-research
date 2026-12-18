#!/usr/bin/env python3
"""Standard scholarly export formats for sci-research.

Exports a result set to BibTeX, RIS and CSL-JSON (used by Zotero, Mendeley,
EndNote, Pandoc and most reference managers), plus a reproducibility manifest.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path


def _ascii_slug(text: str, max_len: int = 24) -> str:
    s = re.sub(r'[^A-Za-z0-9]+', '', text or '')
    return s[:max_len]


def _bib_escape(text: str) -> str:
    t = str(text or '')
    t = t.replace('\\', '\\textbackslash{}')
    for a, b in (('&', '\\&'), ('%', '\\%'), ('$', '\\$'), ('#', '\\#'), ('_', '\\_'),
                 ('{', '\\{'), ('}', '\\}'), ('~', '\\textasciitilde{}'), ('^', '\\textasciicircum{}')):
        t = t.replace(a, b)
    return re.sub(r'\s+', ' ', t).strip()


def _is_initials(token: str) -> bool:
    t = (token or '').strip().rstrip('.')
    if not t:
        return False
    return len(t) <= 3 and t.isupper() and t.isalpha() or (len(t) <= 3 and '.' in token)


def _author_family(name: str) -> str:
    parts = [p for p in re.split(r'\s+', (name or '').strip()) if p]
    if not parts:
        return 'Anonymous'
    alpha = [p for p in parts if re.search(r'[A-Za-z]', p)]
    if not alpha:
        return parts[-1]
    # PubMed style "Dou Y" / "Zhang X" -> family is the first token
    if len(alpha) == 2 and _is_initials(alpha[1]) and not _is_initials(alpha[0]):
        return alpha[0]
    return alpha[-1]


def _split_author(name: str) -> dict:
    parts = [p for p in re.split(r'\s+', (name or '').strip()) if p]
    if len(parts) >= 2 and all(re.search(r'[A-Za-z]', p) for p in parts):
        # PubMed/Vancouver "Dou Y" or "Zhang XQ": family first, initials second
        if len(parts) == 2 and _is_initials(parts[1]) and not _is_initials(parts[0]):
            return {'family': parts[0], 'given': parts[1], 'station': 'pubmed'}
        # "Alice Zhang" / "Z. Y. Zhang": family last
        if not _is_initials(parts[-1]):
            return {'family': parts[-1], 'given': ' '.join(parts[:-1])}
    return {'literal': (name or 'Anonymous').strip()}


def make_bibtex(entries: list) -> str:
    used = set()
    out = []
    for p in entries:
        authors = p.get('authors') or []
        first = _author_family(authors[0]) if authors else 'anon'
        year = str(p.get('year') or '')[:4]
        title = p.get('title') or 'Untitled'
        word = next((w for w in re.findall(r'[A-Za-z0-9]+', title)
                     if len(w) > 3 and w.lower() not in {'the', 'and', 'with', 'from', 'using', 'study'}),
                    'paper')
        base = f"{_ascii_slug(first, 12)}{year}{_ascii_slug(word, 14)}" or 'ref'
        key = base
        n = 1
        while key in used:
            n += 1
            key = f"{base}{chr(96 + n)}"
        used.add(key)
        fields = [
            ('title', title),
            ('author', ' and '.join(authors) if authors else ''),
            ('journal', p.get('journal') or ('arXiv' if p.get('arxiv_id') else '')),
            ('year', year),
            ('doi', p.get('doi') or ''),
            ('url', p.get('url') or (f"https://doi.org/{p['doi']}" if p.get('doi') else '')),
            ('abstract', p.get('abstract') or ''),
            ('keywords', ', '.join(p.get('keywords') or [])),
            ('annote', p.get('annote') or ''),
            ('note', ', '.join(p.get('sources') or [])),
        ]
        lines = [f"@article{{{key},"]
        for name, val in fields:
            if val:
                lines.append(f"  {name} = {{{_bib_escape(val)}}},")
        lines.append("}")
        out.append('\n'.join(lines))
    return '\n\n'.join(out) + ('\n' if out else '')


def make_ris(entries: list) -> str:
    blocks = []
    for p in entries:
        lines = ['TY  - JOUR']
        for a in p.get('authors') or []:
            lines.append(f'AU  - {a}')
        lines.append(f"TI  - {p.get('title', '')}")
        if p.get('journal'):
            lines.append(f"JO  - {p['journal']}")
        if p.get('year'):
            lines.append(f"PY  - {str(p['year'])[:4]}")
        if p.get('doi'):
            lines.append(f"DO  - {p['doi']}")
        if p.get('url'):
            lines.append(f"UR  - {p['url']}")
        if p.get('abstract'):
            lines.append(f"AB  - {p['abstract']}")
        for kw in p.get('keywords') or []:
            lines.append(f"KW  - {kw}")
        for s in p.get('sources') or []:
            lines.append(f"DB  - {s}")
        lines.append(f"ID  - {p.get('rank', '')}")
        lines.append('ER  - ')
        blocks.append('\n'.join(lines))
    return '\n\n'.join(blocks) + ('\n' if blocks else '')


def make_csl_json(entries: list) -> list:
    items = []
    for p in entries:
        item = {
            'id': ('doi:' + p['doi']) if p.get('doi') else f"rank:{p.get('rank', '')}:{(p.get('title') or '')[:30]}",
            'type': 'paper-conference' if 'proceedings' in str(p.get('publication_type', '')).lower()
                    else ('article' if p.get('journal') == 'arXiv' else 'article-journal'),
            'title': p.get('title', ''),
            'author': [_split_author(a) for a in (p.get('authors') or [])],
            'container-title': p.get('journal') or '',
            'issued': {'date-parts': [[int(str(p['year'])[:4])]]} if str(p.get('year', ''))[:4].isdigit() else {},
            'abstract': p.get('abstract') or '',
            'keyword': ', '.join(p.get('keywords') or []),
            'URL': p.get('url') or '',
            'note': 'Sources: ' + ', '.join(p.get('sources') or []),
        }
        if p.get('doi'):
            item['DOI'] = p['doi']
        for src_field, csl_field in (('pmid', 'PMID'), ('pmcid', 'PMCID')):
            if p.get(src_field):
                item[csl_field] = p[src_field]
        if p.get('open_access'):
            item['is-open-access'] = True
        items.append({k: v for k, v in item.items() if v not in ('', None)})
    return items


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def write_all_exports(entries: list, out_dir: Path) -> dict:
    """Write results.bib, results.ris and results.csl.json; return file metadata."""
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    bib_path = out_dir / 'results.bib'
    bib_path.write_text(make_bibtex(entries), encoding='utf-8')
    ris_path = out_dir / 'results.ris'
    ris_path.write_text(make_ris(entries), encoding='utf-8')
    csl_path = out_dir / 'results.csl.json'
    csl_path.write_text(json.dumps(make_csl_json(entries), ensure_ascii=False, indent=1),
                        encoding='utf-8')
    for name, path in (('results.bib', bib_path), ('results.ris', ris_path),
                       ('results.csl.json', csl_path)):
        files[name] = {'bytes': path.stat().st_size, 'sha256': sha256_file(path)}
    return files


def write_manifest(out_dir: Path, meta: dict, file_names: list[str]) -> Path:
    """Write manifest.json with checksums for every produced artifact."""
    files = {}
    for name in file_names:
        p = out_dir / name
        if p.exists():
            files[name] = {'bytes': p.stat().st_size, 'sha256': sha256_file(p)}
    doc = dict(meta)
    doc['generated_at_utc'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    doc['files'] = files
    path = out_dir / 'manifest.json'
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding='utf-8')
    return path
