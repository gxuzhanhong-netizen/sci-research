import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import library as lib  # noqa: E402
import report_plan as rp  # noqa: E402


def sample_results(n=5):
    recs = []
    for i in range(n):
        recs.append({
            "title": f"Plutonium depth profile study {i}",
            "authors": ["Zhang, Wei", "Li, Ming"],
            "year": 2000 + i,
            "journal": "Journal of Environmental Radioactivity",
            "doi": f"10.1000/test.{i}",
            "pmid": str(1000 + i),
            "abstract": "Pu inventory in 0-15 cm soil.",
            "url": f"https://doi.org/10.1000/test.{i}",
            "sources": ["pubmed", "openalex"] if i % 2 else ["pubmed"],
            "score": 10 - i * 0.5,
            "tier": 2,
            "open_access": i % 2 == 1,
        })
    return {"stats": {"query": "plutonium soil"}, "results": recs}


class ReportPlanTests(unittest.TestCase):
    def test_review_200_maps_to_1600(self):
        p = rp.plan(200, "review")
        self.assertEqual(p["retrieval_target"], 1600)
        self.assertEqual(p["reading_queue"], 320)
        self.assertGreater(p["words"]["max"], p["words"]["min"])

    def test_small_brief_keeps_minimum_target(self):
        p = rp.plan(70, "brief")
        self.assertEqual(p["retrieval_target"], 1000)

    def test_monograph_warns_on_low_cites(self):
        p = rp.plan(80, "monograph")
        self.assertTrue(any("专著" in w for w in p["warnings"]))

    def test_cli_writes_json(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "plan.json"
            r = subprocess.run([sys.executable, str(ROOT / "report_plan.py"),
                                "--cites", "300", "--genre", "report", "--json", str(out)],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["cites"], 300)
            self.assertIn("next_commands", data)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = Path(self.td.name)
        self.db = self.dir / "lib.sqlite3"
        self.results = self.dir / "results.json"
        self.results.write_text(json.dumps(sample_results(5), ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.td.cleanup()

    def cli(self, *args):
        r = subprocess.run([sys.executable, str(ROOT / "library.py"), "--db", str(self.db), *args],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        return r.stdout

    def test_ingest_and_dedupe(self):
        out = self.cli("ingest", str(self.results), "--run-id", "r1")
        self.assertIn("新增 5 条", out)
        out = self.cli("ingest", str(self.results), "--run-id", "r2")
        self.assertIn("新增 0 条", out)
        self.assertIn("更新 5 条", out)
        with sqlite3.connect(self.db) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM records").fetchone()[0], 5)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM runs").fetchone()[0], 2)

    def test_dedupe_by_title_when_no_doi(self):
        recs = sample_results(2)["results"]
        for r in recs:
            r.pop("doi")
            r.pop("pmid")
        path = self.dir / "nodoi.json"
        path.write_text(json.dumps({"results": recs}), encoding="utf-8")
        self.cli("ingest", str(path), "--run-id", "x")
        path2 = self.dir / "nodoi2.json"
        path2.write_text(json.dumps({"results": recs}), encoding="utf-8")
        out = self.cli("ingest", str(path2), "--run-id", "y")
        self.assertIn("新增 0 条", out)

    def test_search_filter_mark_export(self):
        self.cli("ingest", str(self.results), "--run-id", "r1")
        out = self.cli("list", "--query", "plutonium", "--year-from", "2002", "--json")
        rows = json.loads(out)
        self.assertEqual(len(rows), 3)
        rid = rows[0]["id"]
        self.cli("mark", rid, "--status", "keep", "--star", "--note", "有剖面数据")
        bib = self.dir / "keep.bib"
        self.cli("export", "--out", str(bib), "--format", "bib", "--status", "keep")
        text = bib.read_text(encoding="utf-8")
        self.assertIn("@article", text)
        self.assertIn("剖面数据", text)
        ris = self.dir / "keep.ris"
        self.cli("export", "--out", str(ris), "--format", "ris", "--status", "keep")
        self.assertIn("TY  - JOUR", ris.read_text(encoding="utf-8"))

    def test_html_is_offline_and_contains_records(self):
        self.cli("ingest", str(self.results), "--run-id", "r1")
        page = self.dir / "library.html"
        self.cli("html", "--out", str(page), "--title", "测试库")
        html = page.read_text(encoding="utf-8")
        self.assertIn("测试库", html)
        self.assertIn("Plutonium depth profile study 0", html)
        self.assertNotIn("https://cdn", html)
        self.assertNotIn("<script src=", html)

    def test_export_csv_has_bom_and_rows(self):
        self.cli("ingest", str(self.results), "--run-id", "r1")
        out = self.dir / "lib.csv"
        self.cli("export", "--out", str(out), "--format", "csv")
        raw = out.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(len(raw.decode("utf-8-sig").strip().splitlines()), 6)


class BootstrapTests(unittest.TestCase):
    def test_json_report_shape(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "env.json"
            r = subprocess.run([sys.executable, str(ROOT / "bootstrap.py"), "--quiet", "--json", str(out)],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.assertIn(r.returncode, (0, 1), r.stdout)
            data = json.loads(out.read_text(encoding="utf-8"))
            for key in ("checks", "core_missing", "report_missing", "python"):
                self.assertIn(key, data)
            self.assertTrue(data["checks"])
            names = {c["name"] for c in data["checks"]}
            self.assertIn("python:requests", names)


if __name__ == "__main__":
    unittest.main(verbosity=2)