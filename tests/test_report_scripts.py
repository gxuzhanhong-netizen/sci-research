import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'scripts' / 'tikz'))
import ref_verify as rv
import manuscript_audit as ma
import lint_tikz as lt

class AuditTests(unittest.TestCase):
    def test_bib_parse_and_title_sim(self):
        bib = """@article{a1, title={Plutonium in soil profiles}, year={2020}, doi={10.1000/x}, author={Zhang, Wei and Li, Ming}}"""
        recs = rv.parse_bib(bib)
        self.assertEqual(recs[0]['key'], 'a1')
        self.assertEqual(recs[0]['first_author'], 'Zhang, Wei')
        self.assertGreater(rv.title_sim(recs[0]['title'], 'Plutonium in soil profile'), 0.9)

    def test_offline_verify(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'r.json'
            p.write_text(json.dumps([{'key': 'k1', 'title': 'T', 'year': 2020, 'doi': '10.1/x', 'authors': ['A B']}]))
            recs = rv.parse_input(p)
            class S: pass
            res = rv.check_one(recs[0], S(), 'x@example.com', offline=True)
            self.assertEqual(res['status'], 'offline_ok')

    def test_manuscript_audit(self):
        tex = r"""\chapter{One}\label{c1}
Text \cite{a,b} and see \ref{c1}. This is for the first time.
\begin{thebibliography}{9}
\bibitem{a} A. doi:10.1/a.
\bibitem{b} B. no id.
\end{thebibliography}"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 't.tex'; p.write_text(tex)
            rep = ma.audit(p)
            self.assertEqual(rep['undefined_citations'], [])
            self.assertEqual(rep['duplicate_bibitems'], [])
            self.assertEqual(rep['bibitems_missing_doi'], ['b'])
            self.assertGreaterEqual(rep['approx_words'], 10)
            self.assertIn('for the first time', [x['phrase'] for x in rep['overclaim_phrases']])


class TikzTests(unittest.TestCase):
    def test_wrap_partial_adds_cjk_support(self):
        src = r'\begin{tikzpicture}\node {土壤}; \end{tikzpicture}'
        wrapped = lt.wrap_partial(src)
        self.assertIn('ctex', wrapped)
        self.assertIn('standalone', wrapped)

    @unittest.skipUnless(shutil.which('xelatex'), 'xelatex not installed')
    def test_lint_template_clean(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'fig.tex'
            p.write_text(r'''\documentclass[tikz,border=4pt]{standalone}
\usepackage{ctex}
\usetikzlibrary{positioning}
\begin{document}
\begin{tikzpicture}\node[draw] (a) {土壤}; \node[draw,right=of a] (b) {钚};\end{tikzpicture}
\end{document}''', encoding='utf-8')
            r = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'tikz' / 'lint_tikz.py'), str(p)],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn('0 missing characters', r.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
