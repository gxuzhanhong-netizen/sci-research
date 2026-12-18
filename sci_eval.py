#!/usr/bin/env python3
"""sci_eval.py - Benchmark / regression harness for sci-research.

Runs one or more benchmark cases (natural-language queries with independent rubric
regexes), evaluates retrieval size & relevance, and writes eval_report.json / .md.

Usage:
  python3 sci_eval.py --case benchmarks/cases.json --all --target 1000 --out-dir ./eval_out
  python3 sci_eval.py --case benchmarks/cases.json --all --eval-only-dir ./eval_out
  python3 sci_eval.py --case benchmarks/cases.json --case-id perovskite_stability --target 1000
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import sci_research as sci_search  # noqa: E402


def _prep(text: str) -> str:
    t = (text or '').lower()
    t = t.replace('−', '-').replace('–', '-').replace('—', '-')
    t = re.sub(r'<[^>]+>', ' ', t)
    return re.sub(r'\s+', ' ', t)


def evaluate_entries(entries: list, rubric: dict, k_list=(100, 500, 1000)) -> dict:
    """Evaluate ranked entries [{'title','abstract',...}] against rubric."""
    required = [(r['name'], re.compile(r['regex'], re.I)) for r in rubric.get('required', [])]
    facets = [(f['name'], re.compile(f['regex'], re.I)) for f in rubric.get('facets', [])]
    high_any = rubric.get('high_relevance_requires_any_facet') or [n for n, _ in facets]

    per_entry = []
    for e in entries:
        title = _prep(e.get('title', ''))
        abstract = _prep(e.get('abstract', ''))
        has_abstract = len(abstract) >= 40
        text = title + ' ' + (abstract if has_abstract else '')
        core_hits = [name for name, rx in required if rx.search(text)]
        facet_hits = [name for name, rx in facets if rx.search(text)]
        core_rel = len(core_hits) == len(required)
        high_rel = core_rel and any(h in facet_hits for h in high_any)
        per_entry.append({
            'core_rel': core_rel,
            'high_rel': high_rel,
            'facet_hits': facet_hits,
            'has_abstract': has_abstract,
        })

    n = len(per_entry)
    core_total = sum(1 for x in per_entry if x['core_rel'])
    high_total = sum(1 for x in per_entry if x['high_rel'])

    precision_at = {}
    for k in k_list:
        if n >= 1 and k <= max(n, k):
            kk = min(k, n)
            top = per_entry[:kk]
            precision_at[f'P@{k}'] = round(sum(1 for x in top if x['core_rel']) / kk, 4) if top else 0.0
            precision_at[f'HighRel@{k}'] = round(sum(1 for x in top if x['high_rel']) / kk, 4) if top else 0.0

    facet_cov = {name: sum(1 for x in per_entry if name in x['facet_hits']) for name, _ in facets}
    return {
        'total': n,
        'core_relevant': core_total,
        'core_rate': round(core_total / n, 4) if n else 0.0,
        'high_relevant': high_total,
        'high_rate': round(high_total / n, 4) if n else 0.0,
        'facet_coverage': facet_cov,
        'precision': precision_at,
    }


def parse_v1_markdown(path: Path) -> list:
    """Parse the v1 markdown output format into entries."""
    txt = path.read_text(encoding='utf-8')
    blocks = re.split(r'\n-{20,}\n', txt)
    entries = []
    for b in blocks:
        m = re.search(r'### \d+\. (.*)', b)
        if not m:
            continue
        title = m.group(1)
        am = re.search(r'\*\*Abstract:\*\* (.*)', b)
        abstract = am.group(1) if am else ''
        entries.append({'title': title, 'abstract': abstract})
    return entries


def run_case(case: dict, args, out_dir: Path, eval_only_entries=None) -> dict:
    rubric = case['rubric']
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        'case_id': case['id'],
        'query': case['query'],
        'target': args.target,
        'evaluated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'rubric': {
            'required': [r['name'] for r in rubric['required']],
            'facets': [f['name'] for f in rubric['facets']],
            'high_relevance_requires_any_facet': rubric.get('high_relevance_requires_any_facet', []),
        },
    }

    entries = eval_only_entries
    if entries is None and args.eval_only_dir:
        cand = Path(args.eval_only_dir) / case['id'] / 'search_output' / 'results.json'
        if cand.exists():
            entries = json.loads(cand.read_text(encoding='utf-8')).get('results', [])
    if entries is None and args.eval_only and len(args.case_ids or []) <= 1:
        entries = json.loads(Path(args.eval_only).read_text(encoding='utf-8')).get('results', [])

    if entries is not None:
        report['mode'] = 'eval-only'
        report['metrics'] = evaluate_entries(entries, rubric)
        report['metrics']['target_met'] = len(entries) >= args.target
        report['runtime_s'] = None
    else:
        t0 = time.time()
        res = sci_search.run_search(case['query'], target=args.target, source=args.source,
                                    out_dir=str(out_dir / 'search_output'), timeout=args.timeout,
                                    verbose=not args.quiet)
        elapsed = time.time() - t0
        report['mode'] = 'full-run'
        report['runtime_s'] = round(elapsed, 1)
        report['search_stats'] = res['stats']
        report['plan'] = sci_search.plan_to_dict(res['plan'])
        report['metrics'] = evaluate_entries(res['results'], rubric)
        report['metrics']['target_met'] = len(res['results']) >= args.target

    baseline = None
    if args.baseline_md:
        entries_b = parse_v1_markdown(Path(args.baseline_md))
        baseline = {'source': args.baseline_md, 'metrics': evaluate_entries(entries_b, rubric)}
    elif args.baseline_json:
        baseline = json.loads(Path(args.baseline_json).read_text(encoding='utf-8'))
    if baseline:
        report['baseline'] = baseline

    md = render_markdown(report, case, baseline)
    (out_dir / 'eval_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'eval_report.md').write_text('\n'.join(md), encoding='utf-8')
    print('\n'.join(md))
    print(f"\nSaved: {out_dir / 'eval_report.json'}")
    return report


def render_markdown(report: dict, case: dict, baseline=None) -> list:
    md = []
    md.append(f"# sci-research Evaluation Report — {case['id']}")
    md.append('')
    md.append(f"- Query: `{case['query']}` ({case.get('english_query', '')})")
    md.append(f"- Target: {report['target']} | Mode: {report['mode']} | Runtime: {report.get('runtime_s')} s")
    md.append('')
    m = report['metrics']
    md.append('## Overall metrics')
    md.append('')
    md.append('| Metric | Value |')
    md.append('|---|---|')
    md.append(f"| Total retrieved (unique, core-filtered) | {m['total']} |")
    md.append(f"| Target met | {'YES' if m.get('target_met') else 'NO'} |")
    md.append(f"| Core-relevant (independent rubric) | {m['core_relevant']} ({m['core_rate']*100:.1f}%) |")
    md.append(f"| High-relevant (core + any facet) | {m['high_relevant']} ({m['high_rate']*100:.1f}%) |")
    for k, v in m['precision'].items():
        md.append(f"| {k} | {v:.3f} |")
    md.append('')
    if report.get('plan'):
        p = report['plan']
        md.append(f"- Translated query: `{p.get('translated_query', '')}`")
        md.append(f"- Core concepts: " + (' AND '.join(g['name'] for g in p.get('core_groups', [])) or '-'))
        fg = [f['name'] if isinstance(f, dict) else str(f) for f in p.get('facet_groups', [])]
        md.append(f"- Ranking facets: {', '.join(fg) or '-'}")
        md.append('')
    if m.get('facet_coverage'):
        md.append('Facet coverage: ' + ', '.join(f"{k}={v}" for k, v in m['facet_coverage'].items()))
        md.append('')
    if baseline:
        bm = baseline['metrics']
        md.append('## Baseline comparison')
        md.append('')
        md.append('| Metric | Baseline (v1) | Optimized (v2) |')
        md.append('|---|---:|---:|')
        md.append(f"| Total | {bm['total']} | {m['total']} |")
        md.append(f"| Core-relevant | {bm['core_relevant']} ({bm['core_rate']*100:.1f}%) | {m['core_relevant']} ({m['core_rate']*100:.1f}%) |")
        md.append(f"| High-relevant | {bm['high_relevant']} ({bm['high_rate']*100:.1f}%) | {m['high_relevant']} ({m['high_rate']*100:.1f}%) |")
        md.append('')
    if report.get('search_stats'):
        st = report['search_stats']
        md.append('## Source contribution')
        md.append('')
        md.append('| Source | Status | Hits | Fetched | Kept | Time (s) |')
        md.append('|---|---|---:|---:|---:|---:|')
        for name, s in st['sources'].items():
            md.append(f"| {name} | {s['status']} | {s['hit_count'] if s['hit_count'] is not None else '-'} | {s['fetched']} | {s['kept']} | {s['elapsed_s']} |")
        md.append('')
        md.append(f"Tiers: {st['tiers']} | Stage2 expansion used: {st.get('stage2_expansion_used')}")
        md.append('')
    return md


def render_summary(reports: list) -> list:
    md = ["# sci-research Multi-domain Benchmark Summary", "",
          "| Case | Query | Kept | Target | Core-rel | High-rel | P@100 | P@1000 | Runtime (s) |",
          "|---|---|---:|---|---:|---:|---:|---:|---:|"]
    for r in reports:
        m = r['metrics']
        p = m['precision']
        md.append(f"| {r['case_id']} | {r['query']} | {m['total']} | {'YES' if m.get('target_met') else 'NO'} | "
                  f"{m['core_relevant']} ({m['core_rate']*100:.1f}%) | {m['high_relevant']} ({m['high_rate']*100:.1f}%) | "
                  f"{p.get('P@100', 0):.3f} | {p.get('P@1000', 0):.3f} | {r.get('runtime_s')} |")
    md.append('')
    md.append('## Per-case plans')
    for r in reports:
        pl = r.get('plan') or {}
        md.append(f"- **{r['case_id']}**: `{pl.get('translated_query', '')}` → core = "
                  + (' AND '.join(g['name'] for g in pl.get('core_groups', [])) or '-')
                  + '; facets = ' + (', '.join(f['name'] if isinstance(f, dict) else str(f) for f in pl.get('facet_groups', [])) or '-'))
    return md


def main():
    parser = argparse.ArgumentParser(description='sci-research benchmark evaluator')
    parser.add_argument('--case', default=str(HERE / 'benchmarks' / 'cases.json'))
    parser.add_argument('--target', type=int, default=1000)
    parser.add_argument('--source', default='all')
    parser.add_argument('--out-dir', default=None)
    parser.add_argument('--timeout', type=float, default=420)
    parser.add_argument('--all', action='store_true', help='Run every case in the benchmark file')
    parser.add_argument('--case-id', action='append', default=None, help='Only run these case ids')
    parser.add_argument('--eval-only', default=None,
                        help='Evaluate an existing results.json instead of running a search')
    parser.add_argument('--eval-only-dir', default=None,
                        help='With --all: evaluate <dir>/<case_id>/search_output/results.json')
    parser.add_argument('--baseline-md', default=None,
                        help='Evaluate a v1 markdown output as baseline')
    parser.add_argument('--baseline-json', default=None,
                        help='Precomputed baseline metrics JSON to compare against')
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args()

    case_doc = json.loads(Path(args.case).read_text(encoding='utf-8'))
    cases = case_doc['cases']
    # filter
    selected = cases
    if args.case_id:
        selected = [c for c in selected if c['id'] in args.case_id]
    elif not args.all:
        selected = cases[:1]
    args.case_ids = [c['id'] for c in selected]

    out_dir = Path(args.out_dir) if args.out_dir else (Path.cwd() / 'sci_eval_out')
    out_dir.mkdir(parents=True, exist_ok=True)

    if len(selected) == 1 and not args.all:
        run_case(selected[0], args, out_dir)
        return

    reports = []
    for case in selected:
        print(f"\n{'#'*80}\n# CASE: {case['id']}  |  query: {case['query']}\n{'#'*80}")
        rep = run_case(case, args, out_dir / case['id'])
        reports.append(rep)

    (out_dir / 'eval_summary.json').write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding='utf-8')
    summary_md = render_summary(reports)
    (out_dir / 'eval_summary.md').write_text('\n'.join(summary_md), encoding='utf-8')
    print('\n' + '\n'.join(summary_md))
    print(f"\nSaved: {out_dir / 'eval_summary.json'}")


if __name__ == '__main__':
    main()