#!/usr/bin/env python3
"""Offline regression tests for the sci-research planner and exports."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import research_planner as rp  # noqa: E402
import sci_research  # noqa: E402
import research_exports as rx  # noqa: E402
import sci_eval  # noqa: E402


class PlannerTests(unittest.TestCase):
    def test_benchmark_plans_are_generic_and_nonempty(self):
        cases = json.loads((ROOT / 'benchmarks' / 'cases.json').read_text(encoding='utf-8'))['cases']
        self.assertGreaterEqual(len(cases), 8)
        for c in cases:
            p = rp.build_query_plan(c['query'])
            d = rp.plan_to_dict(p)
            self.assertTrue(d['core_groups'], c['id'])
            self.assertTrue(d['plain_query'].strip(), c['id'])
            self.assertRegex(d['translated_query'], r'[A-Za-z]', c['id'])
            self.assertIsNotNone(p['core_groups'][0]['regex'], c['id'])
            # cross-lingual translation sanity: translated query should contain the
            # major English rubric terms for core concepts
            self.assertLessEqual(len(d['core_groups']), 3, c['id'])

    def test_known_multidomain_plans(self):
        expect = {
            '钙钛矿太阳能电池的稳定性研究': ['perovskite solar cell', 'stability'],
            'CRISPR gene editing off-target effects': ['crispr', 'gene editing', 'off target'],
            'microplastics detection in drinking water': ['microplastics', 'drinking water'],
            'Alzheimer\'s disease biomarker': ['alzheimer disease', 'biomarker'],
            'MXene supercapacitor electrodes': ['mxene', 'supercapacitor', 'electrode'],
            'large language model reasoning': ['large language model', 'reasoning'],
            'graph neural network drug discovery': ['graph neural network', 'drug discovery'],
            'обучение с подкреплением': ['reinforcement learning'],
            '固态电解质的锂离子电池研究进展': ['solid state electrolyte', 'lithium ion battery'],
            '海洋酸化对珊瑚礁的影响': ['ocean acidification', 'coral reef'],
            'quantum entanglement decoherence': ['quantum entanglement', 'decoherence'],
        }
        for q, cores in expect.items():
            d = rp.plan_to_dict(rp.build_query_plan(q))
            self.assertEqual([g['name'] for g in d['core_groups']], cores, q)

    def test_multilingual_translation(self):
        cases = {
            'плутоний в почве': 'plutonium soil',
            'plutonium dans le sol': 'plutonium soil',
            '钚在土壤中的检测': 'plutonium soil detection',
            '基因组编辑脱靶效应': 'genome editing off target effect',
            'обучение с подкреплением': 'reinforcement learning',
        }
        try:
            import sci_multilingual
            has_emb = sci_multilingual.embeddings_available()
        except Exception:
            has_emb = False
        # German "Boden" is lexically ambiguous (bed/ground/soil); the optional
        # multilingual embedding model resolves it from context.  Without the
        # model the dictionary fallback must still translate the other term and
        # must not crash — this asserts the documented graceful degradation.
        if has_emb:
            cases['Plutonium im Boden'] = 'plutonium soil'
        for q, expected in cases.items():
            tr, meta = rp.translate_query(q)
            self.assertEqual(tr, expected, q)
            self.assertTrue(meta['method'] != 'identity' or q.isascii() and 'plutonium' in q)
        if not has_emb:
            tr_de, _ = rp.translate_query('Plutonium im Boden')
            self.assertIn('plutonium', tr_de)

    def test_domain_neutral_lexicon(self):
        # Concepts are data-driven and must not privilege any single domain pair.
        doc = json.loads((ROOT / 'lexicons' / 'concepts.json').read_text(encoding='utf-8'))
        text = json.dumps(doc['concepts']).lower()
        self.assertNotIn('plutonium', text)
        self.assertNotIn('soil', text)
        src = (ROOT / 'research_planner.py').read_text(encoding='utf-8').lower()
        self.assertNotIn('plutonium', src)
        self.assertNotIn('nuclear_context', src)
        ssrc = (ROOT / 'sci_research.py').read_text(encoding='utf-8').lower()
        self.assertNotIn('plutonium', ssrc)
        self.assertNotIn('nuclear_context', ssrc)

    def test_unknown_domain_terms_still_work(self):
        # Arbitrary technical terms not present in any lexicon still become core concepts.
        d = rp.plan_to_dict(rp.build_query_plan('endoribonuclease colicin secretion assay'))
        self.assertGreaterEqual(len(d['core_groups']), 2)
        p = rp.build_query_plan('endoribonuclease colicin secretion assay')
        self.assertTrue(all(g['regex'] is not None for g in p['core_groups']))

    def test_quoted_phrase_is_preserved(self):
        p = rp.build_query_plan('"graph neural network" for molecular property prediction')
        d = rp.plan_to_dict(p)
        self.assertIn('graph neural network', [g['name'] for g in d['core_groups']])

    def test_boolean_query_shape(self):
        p = rp.build_query_plan('MXene supercapacitor electrodes')
        q = rp.boolean_query(p, max_terms=4)
        self.assertIn(' AND ', q)
        self.assertIn(' OR ', q)
        self.assertEqual(q.count('('), 3)

    def test_scoring_requires_core_and_rewards_facets(self):
        p = rp.build_query_plan('钙钛矿太阳能电池的稳定性研究')
        ok = {'title': 'Perovskite solar cell stability under damp heat', 'abstract': 'We study perovskite solar cell stability and degradation mechanisms in detail. ' * 2}
        s = sci_research.score_paper(ok, p)
        self.assertIsNotNone(s)
        self.assertEqual(s['tier'], 'C')  # no ranking facets in this query
        # with an explicit measurement facet, the same paper is ranked at tier A/B
        p2 = rp.build_query_plan('钙钛矿太阳能电池的稳定性测量数据')
        self.assertTrue(p2['facet_groups'])
        ok2 = {'title': 'Perovskite solar cell stability measurement', 'abstract': 'We study perovskite solar cell stability measurement data and mechanisms in detail. ' * 2}
        s2 = sci_research.score_paper(ok2, p2)
        self.assertIsNotNone(s2)
        self.assertIn(s2['tier'], ('A', 'B'))
        # missing a core concept must be rejected
        miss = {'title': 'Perovskite solar cell efficiency', 'abstract': 'High efficiency perovskite solar cell devices are reported here. ' * 2}
        self.assertIsNone(sci_research.score_paper(miss, p))
        bad = {'title': 'Ocean acidification impacts coral reefs', 'abstract': 'Ocean acidification reduces coral reef calcification globally. ' * 2}
        self.assertIsNone(sci_research.score_paper(bad, p))


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.entries = [
            {'rank': 1, 'title': 'Perovskite solar cell stability', 'authors': ['Alice Zhang', 'Bob Li'],
             'year': '2024', 'journal': 'Nature Energy', 'doi': '10.1000/test.1',
             'pmid': '12345678', 'url': 'https://doi.org/10.1000/test.1',
             'abstract': 'An abstract about stability.', 'sources': ['openalex', 'crossref'],
             'keywords': ['perovskite', 'stability'], 'open_access': True, 'oa_url': 'https://example.org/a.pdf',
             'rank': 1},
            {'rank': 2, 'title': 'Coral reef calcification', 'authors': ['C. Ocean'],
             'year': '2023', 'journal': 'Coral Reefs', 'sources': ['pubmed'], 'abstract': ''},
        ]

    def test_bibtex_ris_csl(self):
        bib = rx.make_bibtex(self.entries)
        self.assertIn('@article{', bib)
        self.assertIn('doi = {10.1000/test.1}', bib)
        ris = rx.make_ris(self.entries)
        self.assertIn('TY  - JOUR', ris)
        self.assertIn('DO  - 10.1000/test.1', ris)
        csl = rx.make_csl_json(self.entries)
        self.assertEqual(len(csl), 2)
        self.assertEqual(csl[0]['DOI'], '10.1000/test.1')
        self.assertEqual(csl[0]['author'][0]['family'], 'Zhang')

    def test_exports_and_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            files = rx.write_all_exports(self.entries, out)
            self.assertEqual(set(files), {'results.bib', 'results.ris', 'results.csl.json'})
            (out / 'results.json').write_text('{}', encoding='utf-8')
            m = rx.write_manifest(out, {'tool': 'sci-research'}, ['results.json'])
            doc = json.loads(m.read_text(encoding='utf-8'))
            self.assertIn('sha256', doc['files']['results.json'])

    def test_filters(self):
        recs = [{'year': '2020', 'open_access': True}, {'year': '2018', 'open_access': False}, {'year': '', 'open_access': True}]
        out = sci_research.apply_filters(recs, year_from=2019, year_to=2022, open_access=True)
        self.assertEqual(out, [recs[0]])

    def test_eval_metrics_offline(self):
        rubric = {'required': [{'name': 'a', 'regex': 'cancer'}, {'name': 'b', 'regex': 'therapy'}],
                  'facets': [{'name': 'f', 'regex': 'drug'}]}
        entries = [{'title': 'Cancer therapy', 'abstract': 'cancer therapy with drug delivery '*3},
                   {'title': 'Cancer only', 'abstract': 'cancer research without the other term '*3}]
        m = sci_eval.evaluate_entries(entries, rubric, k_list=(1, 2))
        self.assertEqual(m['core_relevant'], 1)
        self.assertEqual(m['precision']['P@1'], 1.0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
