import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def tool_ok(cmd):
    try:
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        return r.returncode == 0
    except Exception:
        return False


ODL_OK = (ROOT / "integrations/odl-pdf/scripts/odl").exists() and tool_ok(
    [str(ROOT / "integrations/odl-pdf/scripts/odl"), "--help"])
SAG2_OK = (ROOT / "integrations/sag2/scripts/sag2").exists() and tool_ok(
    [str(ROOT / "integrations/sag2/scripts/sag2"), "--help"])


class BundleTests(unittest.TestCase):
    def test_integrated_skills_and_licenses_present(self):
        for rel in [
            "integrations/odl-pdf/SKILL.md",
            "integrations/odl-pdf/scripts/odl",
            "integrations/odl-pdf/scripts/verify-json.py",
            "integrations/odl-pdf/assets/LICENSE-Apache-2.0.txt",
            "integrations/sag2/SKILL.md",
            "integrations/sag2/scripts/sag2",
            "integrations/sag2/bin/sag2-cli",
            "integrations/sag2/assets/LICENSE-sag2-rs.txt",
            "references/08-pdf-and-multihop.md",
            "scripts/pdf_extract.py",
            "scripts/library_corpus.py",
        ]:
            self.assertTrue((ROOT / rel).exists(), rel)
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("references/08-pdf-and-multihop.md", skill)
        self.assertIn("integrations/odl-pdf", skill)
        self.assertIn("integrations/sag2", skill)
        self.assertIn("## 2.5 PDF 解析与多跳检索", skill)

    def test_bootstrap_reports_pdf_and_local_checks(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "env.json"
            r = subprocess.run([sys.executable, str(ROOT / "bootstrap.py"), "--quiet", "--json", str(out)],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.assertIn(r.returncode, (0, 1), r.stdout)
            data = json.loads(out.read_text(encoding="utf-8"))
            names = {c["name"] for c in data["checks"]}
            self.assertIn("ext:odl-pdf", names)
            self.assertIn("ext:sag2", names)
            self.assertIn("pdf_missing", data)
            self.assertIn("local_search_missing", data)


@unittest.skipUnless(SAG2_OK, "bundled sag2-cli unavailable on this platform")
class CorpusIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = Path(self.td.name)
        self.lib_db = self.dir / "lib.sqlite3"
        results = {
            "query": "plutonium soil",
            "results": [
                {"title": f"Plutonium depth profile study {i}", "authors": ["Zhang, Wei"],
                 "year": 2020 + i, "journal": "J Environ Radioact",
                 "doi": f"10.1000/beta.{i}",
                 "abstract": f"Plutonium migration in soil core {i}; cesium binds to illite clay.",
                 "score": 9.0 - i, "sources": ["pubmed"]}
                for i in range(3)
            ],
        }
        self.results_path = self.dir / "results.json"
        self.results_path.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
        ingest = subprocess.run([sys.executable, str(ROOT / "library.py"), "--db", str(self.lib_db),
                                 "ingest", str(self.results_path), "--run-id", "t1"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(ingest.returncode, 0, ingest.stdout)

    def tearDown(self):
        self.td.cleanup()

    def test_export_build_search_read_and_update(self):
        pdf_dir = self.dir / "pdf_md"
        pdf_dir.mkdir()
        (pdf_dir / "paper.md").write_text(
            "# Black hole ringdown\n\nQuasinormal modes of merging black holes test general relativity.\n",
            encoding="utf-8")
        corpus = self.dir / "corpus"
        manifest_path = self.dir / "corpus.manifest.json"
        r = subprocess.run([sys.executable, str(ROOT / "scripts/library_corpus.py"), "export",
                            "--library", str(self.lib_db), "--pdf-dir", str(pdf_dir),
                            "--out-dir", str(corpus), "--manifest", str(manifest_path)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["library_docs"], 3)
        self.assertEqual(manifest["pdf_docs"], 1)
        self.assertEqual(manifest["documents"], 4)
        names = sorted(p.name for p in corpus.glob("*.md"))
        self.assertEqual(len(names), 4)
        lib_doc = next(p for p in corpus.glob("library-*.md") if "study 0" in p.read_text(encoding="utf-8"))
        text = lib_doc.read_text(encoding="utf-8")
        self.assertIn("Record ID:", text)
        self.assertIn("Plutonium migration", text)
        self.assertIn("DOI: 10.1000/beta.0", text)

        index = self.dir / "corpus.sag2.sqlite"
        b = subprocess.run([sys.executable, str(ROOT / "scripts/library_corpus.py"), "build",
                            "--corpus", str(corpus), "--index", str(index), "--index-workers", "1"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(b.returncode, 0, b.stdout)
        self.assertTrue(index.exists())

        sag2 = str(ROOT / "integrations/sag2/scripts/sag2")
        s = subprocess.run([sag2, "search", "--index", str(index), "--source-dir", str(corpus),
                            "--query", "plutonium migration soil", "--limit", "5", "--json"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(s.returncode, 0, s.stdout)
        hits = json.loads(s.stdout)["hits"]
        self.assertTrue(hits)
        lib_hit = next(h for h in hits if (h.get("path") or "").startswith("library-"))
        rd = subprocess.run([sag2, "read", "--index", str(index), "--source-dir", str(corpus),
                             "--path", lib_hit["path"], "--offset", "0", "--length", "500", "--json"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(rd.returncode, 0, rd.stdout)
        self.assertIn("Plutonium", json.loads(rd.stdout)["content"])

        # incremental update: add a new doc and re-search for its unique term
        (corpus / "new-note.md").write_text("# Neutrino detection\n\nIceCube Cherenkov photons.\n",
                                            encoding="utf-8")
        u = subprocess.run([sag2, "update", "--index", str(index), "--input", str(corpus),
                            "--index-workers", "1"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(u.returncode, 0, u.stdout)
        s2 = subprocess.run([sag2, "search", "--index", str(index), "--source-dir", str(corpus),
                             "--query", "IceCube Cherenkov", "--limit", "5", "--json"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(s2.returncode, 0, s2.stdout)
        self.assertTrue(json.loads(s2.stdout)["hits"])


@unittest.skipUnless(ODL_OK and shutil.which("java"), "opendataloader-pdf or Java unavailable")
class PDFExtractIntegrationTests(unittest.TestCase):
    def test_pdf_extract_writes_json_markdown_and_manifest(self):
        try:
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import Paragraph, SimpleDocTemplate
        except Exception:
            self.skipTest("reportlab not installed")
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            pdf = d / "mini.pdf"
            doc = SimpleDocTemplate(str(pdf))
            st = getSampleStyleSheet()
            doc.build([Paragraph("Beta integration PDF extraction test paragraph.", st["BodyText"])])
            out = d / "out"
            r = subprocess.run([sys.executable, str(ROOT / "scripts/pdf_extract.py"), str(pdf),
                                "--out-dir", str(out)],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stdout)
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["ok_count"], 1)
            self.assertEqual(manifest["failed_count"], 0)
            item = manifest["results"][0]
            self.assertTrue(item["ok"])
            self.assertGreater(item["text_elements"], 0)
            md = Path(item["outputs"]["markdown"]).read_text(encoding="utf-8")
            self.assertIn("Beta integration PDF extraction test paragraph", md)
            js = json.loads(Path(item["outputs"]["json"]).read_text(encoding="utf-8"))
            self.assertIn("kids", js)


if __name__ == "__main__":
    unittest.main(verbosity=2)
