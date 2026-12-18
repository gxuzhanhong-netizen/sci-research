#!/usr/bin/env python3
"""Offline tests for domain lexicon packs and the curator validator."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import research_planner as rp  # noqa: E402
import lexicon_curator as lc  # noqa: E402


class DomainPackTests(unittest.TestCase):
    def test_domain_pack_activation_and_isolation(self):
        d = rp.plan_to_dict(rp.build_query_plan('plutonium soil depth profile'))
        self.assertIn('nuclear_environment', d['active_domain_packs'])
        names = [g['name'] for g in d['core_groups']]
        self.assertIn('plutonium', names)
        self.assertIn('soil', names)
        # a query without any activation term must not inherit nuclear vocabulary
        d2 = rp.plan_to_dict(rp.build_query_plan('microplastics detection in drinking water'))
        self.assertNotIn('nuclear_environment', d2['active_domain_packs'])
        self.assertNotIn('plutonium', [g['name'] for g in d2['core_groups']])

    def test_gaps_reports_activation_and_missing_terms(self):
        g = lc.detect_gaps('plutonium soil depth profile')
        self.assertIn('nuclear_environment', g['active_domain_packs'])
        self.assertIn('nuclear_environment', g['available_domain_packs'])

    def test_validate_shipped_pack(self):
        patch = json.loads((ROOT / 'lexicons' / 'domains' / 'nuclear_environment.json').read_text(encoding='utf-8'))
        rep = lc.validate_patch(patch)
        self.assertTrue(rep['valid'], rep['errors'])

    def test_validate_rejects_bad_patch(self):
        base = {
            'domain': 'test_domain', 'version': '1.0', 'description': 'test',
            'activation_terms': ['widget'], 'concepts': {
                'widget': {'category': 'object', 'synonyms': ['widgets'], 'broad': [],
                           'sources': ['test'], 'confidence': 0.9,
                           'abbreviations': [{'term': 'wd', 'requires_context': []}]}}}
        rep = lc.validate_patch(base)
        self.assertFalse(rep['valid'])
        self.assertTrue(any('requires_context' in e for e in rep['errors']))
        good = copy.deepcopy(base)
        good['concepts']['widget']['abbreviations'][0]['requires_context'] = ['widget']
        rep2 = lc.validate_patch(good)
        self.assertTrue(rep2['valid'], rep2['errors'])

    def test_validate_rejects_duplicate_synonym(self):
        patch = {
            'domain': 'test_domain', 'version': '1.0', 'description': 'test',
            'activation_terms': ['foo'], 'concepts': {
                'foo': {'category': 'x', 'synonyms': ['foo', 'bar'], 'broad': [], 'sources': ['s'], 'confidence': 0.9},
                'baz': {'category': 'x', 'synonyms': ['baz', 'bar'], 'broad': [], 'sources': ['s'], 'confidence': 0.9}}}
        rep = lc.validate_patch(patch)
        self.assertFalse(rep['valid'])
        self.assertTrue(any('conflicts with concept' in e for e in rep['errors']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
