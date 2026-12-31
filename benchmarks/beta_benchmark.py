#!/usr/bin/env python3
"""beta_benchmark.py — sci-research-beta vs v4 baseline and integration benchmarks.

用法（示例）：
    python3 benchmarks/beta_benchmark.py \
        --baseline /path/to/sci-research \
        --library /path/to/library.sqlite3 \
        --sample-pdf /path/to/sample.pdf \
        --work-dir /tmp/beta-bench \
        --report-json bench.json --report-md BENCHMARK.md

检查内容：
1. v4 核心文件 SHA-256 一致性（排除有意修改/新增的 beta 文件）
2. 10 个基准查询的查询规划/布尔式输出逐字节一致
3. report_plan 预算输出一致
4. 文献库导出（BibTeX/RIS/CSL-JSON）一致
5. 两个版本的离线测试通过数与耗时
6. 新增 PDF 提取（文本/表格/无文本扫描件校验）
7. 新增 SAG2 导出/建索引/检索/读取/探索/增量更新 + 多跳 fixture
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable or "python3"
CHANGED_INTENTIONALLY = {
    "SKILL.md", "README.md", "CHANGELOG.md", "_meta.json", "NOTICE.md",
    "bootstrap.py", "docs/V4_1_BETA_BENCHMARK.md", "benchmarks/beta_benchmark.py",
    ".gitignore", "tests/test_beta_integrations.py",
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd, cwd=None, timeout=600, env_extra=None):
    env = os.environ.copy()
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    if env_extra:
        env.update(env_extra)
    t0 = time.perf_counter()
    try:
        p = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           timeout=timeout, env=env)
        return {"rc": p.returncode, "output": p.stdout, "seconds": round(time.perf_counter() - t0, 3)}
    except subprocess.TimeoutExpired as e:
        return {"rc": 124, "output": f"TIMEOUT after {timeout}s: {e}", "seconds": round(time.perf_counter() - t0, 3)}


def file_parity(baseline: Path, candidate: Path) -> dict:
    legacy, missing, mismatched = [], [], []
    for p in sorted(baseline.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(baseline).as_posix()
        if rel in CHANGED_INTENTIONALLY:
            continue
        legacy.append(rel)
        q = candidate / rel
        if not q.exists():
            missing.append(rel)
        elif sha(p) != sha(q):
            mismatched.append(rel)
    return {"legacy_files_checked": len(legacy), "missing": missing,
            "mismatched": mismatched, "identical": len(legacy) - len(missing) - len(mismatched),
            "pass": not missing and not mismatched}


def query_plan_parity(baseline: Path, candidate: Path, cases_path: Path) -> dict:
    code = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
import research_planner as rp
cases = json.load(open(sys.argv[2], encoding="utf-8"))["cases"]
out = []
for c in cases:
    plan = rp.build_query_plan(c["query"])
    out.append({"id": c["id"], "query": c["query"], "plan": rp.plan_to_dict(plan),
                "boolean": rp.boolean_query(plan)})
print(json.dumps(out, ensure_ascii=False, sort_keys=True))
'''
    results = {}
    for name, root in [("baseline", baseline), ("candidate", candidate)]:
        r = run([PY, "-c", code, str(root), str(cases_path)], timeout=180)
        results[name] = r
    if results["baseline"]["rc"] != 0 or results["candidate"]["rc"] != 0:
        return {"pass": False, "error": results}
    a = json.loads(results["baseline"]["output"])
    b = json.loads(results["candidate"]["output"])
    same = a == b
    return {"cases": len(a), "identical_cases": sum(1 for x, y in zip(a, b) if x == y),
            "pass": same, "baseline_seconds": results["baseline"]["seconds"],
            "candidate_seconds": results["candidate"]["seconds"]}


def report_plan_parity(baseline: Path, candidate: Path) -> dict:
    code = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
import report_plan as rp
out = {}
for cites in (70, 100, 200, 300, 1000):
    for genre in ("brief", "report", "review", "monograph"):
        out[f"{genre}:{cites}"] = rp.plan(cites, genre)
print(json.dumps(out, ensure_ascii=False, sort_keys=True))
'''
    ra = run([PY, "-c", code, str(baseline)], timeout=60)
    rb = run([PY, "-c", code, str(candidate)], timeout=60)
    if ra["rc"] or rb["rc"]:
        return {"pass": False, "error": {"baseline": ra["output"][-500:], "candidate": rb["output"][-500:]}}
    a, b = json.loads(ra["output"]), json.loads(rb["output"])
    return {"combinations": len(a), "identical": a == b, "pass": a == b}


def library_parity(baseline: Path, candidate: Path, work: Path) -> dict:
    wd = work / "lib_parity"
    wd.mkdir(parents=True, exist_ok=True)
    results = wd / "results.json"
    recs = []
    for i in range(8):
        recs.append({"title": f"Plutonium soil migration benchmark {i}",
                     "authors": ["Zhang, Wei", "Li, Ming"], "year": 2010 + i,
                     "journal": "Journal of Environmental Radioactivity",
                     "doi": f"10.1000/bench.{i}", "pmid": str(2000 + i),
                     "abstract": f"Pu depth profile in soil core {i}; 0-15 cm migration.",
                     "url": f"https://doi.org/10.1000/bench.{i}", "score": 12 - i,
                     "sources": ["pubmed", "openalex"], "open_access": bool(i % 2)})
    results.write_text(json.dumps({"query": "plutonium soil", "results": recs}), encoding="utf-8")
    digests = {}
    for name, root in [("baseline", baseline), ("candidate", candidate)]:
        db = wd / f"{name}.sqlite3"
        outd = wd / name
        outd.mkdir(exist_ok=True)
        r = run([PY, root / "library.py", "--db", db, "ingest", results, "--run-id", "b1"], timeout=60)
        if r["rc"] != 0:
            return {"pass": False, "error": f"{name} ingest failed: {r['output'][-500:]}"}
        run([PY, root / "library.py", "--db", db, "mark", "0", "--status", "keep"], timeout=30)
        for fmt, ext in [("bib", "bib"), ("ris", "ris"), ("csl", "csl.json")]:
            out = outd / f"refs.{ext}"
            x = run([PY, root / "library.py", "--db", db, "export", "--out", out, "--format", fmt], timeout=60)
            if x["rc"] != 0:
                return {"pass": False, "error": f"{name} export {fmt} failed: {x['output'][-500:]}"}
            digests[f"{name}:{fmt}"] = sha(out)
    same = all(digests[f"baseline:{fmt}"] == digests[f"candidate:{fmt}"] for fmt in ("bib", "ris", "csl"))
    return {"formats": ["bib", "ris", "csl"], "pass": same, "digests_equal": same}


def tests_bench(root: Path) -> dict:
    r = run([PY, "-m", "unittest", "discover", "-s", "tests"], cwd=root, timeout=300)
    ran = None
    for line in r["output"].splitlines():
        if line.startswith("Ran ") and " test" in line:
            try:
                ran = int(line.split()[1])
            except (ValueError, IndexError):
                pass
    return {"ok": r["rc"] == 0 and "OK" in r["output"].splitlines()[-1], "tests": ran,
            "seconds": r["seconds"], "rc": r["rc"], "tail": "\n".join(r["output"].splitlines()[-4:])}


def make_pdf_fixtures(d: Path) -> dict:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.pdfgen import canvas

    d.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    text_pdf = d / "text_pdf.pdf"
    doc = SimpleDocTemplate(str(text_pdf), pagesize=A4)
    doc.build([
        Paragraph("Benchmark PDF text extraction with a heading and paragraph.", styles["Title"]),
        Spacer(1, 12),
        Paragraph("OpenDataLoader should recover this English sentence and its paragraph structure.", styles["BodyText"]),
    ])
    table_pdf = d / "table_pdf.pdf"
    data = [["Event", "Total mass (Msun)", "Effective spin", "Redshift"],
            ["GW150914", "65", "0.06", "0.09"],
            ["GW190412", "37", "0.25", "0.14"],
            ["GW190521", "150", "0.08", "0.82"]]
    t = Table(data, colWidths=[100, 120, 100, 80])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.8, colors.black),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]))
    doc2 = SimpleDocTemplate(str(table_pdf), pagesize=A4)
    doc2.build([Paragraph("Compact binary coalescence table benchmark", styles["Title"]),
                Spacer(1, 12), t, Spacer(1, 12),
                Paragraph("Table detection should recover one table with headers and numeric cells.", styles["BodyText"])])
    blank_pdf = d / "blank_pdf.pdf"
    c = canvas.Canvas(str(blank_pdf))
    c.rect(50, 500, 300, 200)
    c.showPage()
    c.save()
    return {"text": text_pdf, "table": table_pdf, "blank": blank_pdf}


def pdf_bench(candidate: Path, work: Path, sample_pdf: Path | None) -> dict:
    fdir = work / "pdf_fixtures"
    fixtures = make_pdf_fixtures(fdir)
    out = {}
    for key, pdf in fixtures.items():
        od = work / f"pdf_out_{key}"
        r = run([PY, candidate / "scripts/pdf_extract.py", pdf, "--out-dir", od], timeout=180)
        mf = od / "manifest.json"
        item = None
        if mf.exists():
            item = json.loads(mf.read_text(encoding="utf-8"))["results"][0]
        out[key] = {
            "rc": r["rc"], "seconds": r["seconds"],
            "ok": bool(item and item.get("ok")),
            "text_elements": item.get("text_elements") if item else None,
            "tables": item.get("tables") if item else None,
            "markdown_chars": item.get("markdown_chars") if item else None,
            "error": (item.get("error") if item else None),
            "output": r["output"][-400:],
        }
    if sample_pdf and sample_pdf.exists():
        od = work / "pdf_out_sample"
        r = run([PY, candidate / "scripts/pdf_extract.py", sample_pdf, "--out-dir", od], timeout=180)
        mf = od / "manifest.json"
        if mf.exists():
            it = json.loads(mf.read_text(encoding="utf-8"))["results"][0]
            out["sample_pdf"] = {"rc": r["rc"], "seconds": r["seconds"], "ok": it.get("ok"),
                                  "pages": it.get("pages"), "text_elements": it.get("text_elements"),
                                  "tables": it.get("tables"), "markdown_chars": it.get("markdown_chars"),
                                  "input": str(sample_pdf)}
        else:
            out["sample_pdf"] = {"rc": r["rc"], "seconds": r["seconds"], "ok": False,
                                 "error": r["output"][-400:]}
    passed = (out["text"]["rc"] == 0 and out["text"]["ok"]
              and out["table"]["rc"] == 0 and out["table"]["ok"]
              and (out["table"]["tables"] or 0) >= 1
              and out["blank"]["rc"] == 1 and not out["blank"]["ok"])
    return {"fixtures": out, "pass": bool(passed)}


def parse_sag2_build(output: str) -> dict:
    info = {}
    for line in output.splitlines():
        for key in ("documents", "chunks", "fingerprint", "profile", "action"):
            if line.startswith(key + ":"):
                info[key] = line.split(":", 1)[1].strip()
    return info


def sag2_bench(candidate: Path, work: Path, library: Path | None) -> dict:
    sag2 = candidate / "integrations/sag2/scripts/sag2"
    result = {"pass": False}
    # --- deterministic 3-doc multi-hop fixture ---
    mh = work / "multihop"
    corpus = mh / "corpus"
    corpus.mkdir(parents=True, exist_ok=True)
    (corpus / "doc-a.md").write_text(
        "# MXene electrode degradation\n\nTi3C2 MXene electrodes undergo hydrolysis in aqueous electrolyte, "
        "forming TiO2 surface oxides and releasing transition metal ions.\n", encoding="utf-8")
    (corpus / "doc-b.md").write_text(
        "# Transition metal dissolution in acidic electrolyte\n\nDissolved transition metal ions migrate "
        "to the counter electrode and catalyze electrolyte decomposition in acidic cells.\n", encoding="utf-8")
    (corpus / "doc-c.md").write_text(
        "# Perovskite solar cell stability\n\nMoisture ingress and thermal stress degrade perovskite absorbers.\n",
        encoding="utf-8")
    idx = mh / "index.sqlite"
    b = run([sag2, "build", "--incremental", "--input", corpus, "--output", idx, "--index-workers", "1"], timeout=120)
    if b["rc"] != 0:
        return {"pass": False, "error": f"multihop build failed: {b['output'][-500:]}"}
    s1 = run([sag2, "search", "--index", idx, "--source-dir", corpus, "--query",
              "MXene electrode degradation hydrolysis", "--limit", "3", "--json"], timeout=60)
    h1 = json.loads(s1["output"])["hits"] if s1["rc"] == 0 else []
    hop1_ok = bool(h1) and h1[0]["path"] == "doc-a.md"
    s2 = run([sag2, "search", "--index", idx, "--source-dir", corpus, "--query",
              "transition metal dissolution acidic electrolyte", "--limit", "3", "--json"], timeout=60)
    h2 = json.loads(s2["output"])["hits"] if s2["rc"] == 0 else []
    hop2_ok = bool(h2) and h2[0]["path"] == "doc-b.md"
    ex = run([sag2, "explore", "--index", idx, "--source-dir", corpus, "--document", "1", "--limit", "5"], timeout=60)
    explore_ok = ex["rc"] == 0 and "doc-b" in ex["output"]
    rd = run([sag2, "read", "--index", idx, "--source-dir", corpus, "--path", "doc-a.md",
              "--offset", "0", "--length", "200", "--json"], timeout=60)
    read_ok = rd["rc"] == 0 and "transition metal" in rd["output"]
    result["multihop_fixture"] = {
        "hop1_top1": h1[0]["path"] if h1 else None, "hop1_ok": hop1_ok,
        "hop2_top1": h2[0]["path"] if h2 else None, "hop2_ok": hop2_ok,
        "explore_ok": explore_ok, "read_ok": read_ok,
        "pass": bool(hop1_ok and hop2_ok and explore_ok and read_ok),
        "build_seconds": b["seconds"],
    }
    # --- optional real library scale benchmark ---
    if library and library.exists():
        scale = {}
        corpus2 = work / "library_corpus"
        manifest = work / "library_corpus.manifest.json"
        ex = run([PY, candidate / "scripts/library_corpus.py", "export",
                  "--library", library, "--out-dir", corpus2, "--manifest", manifest], timeout=180)
        scale["export_rc"] = ex["rc"]
        scale["export_seconds"] = ex["seconds"]
        if ex["rc"] == 0:
            mf = json.loads(manifest.read_text(encoding="utf-8"))
            scale["documents"] = mf["documents"]
            scale["library_docs"] = mf["library_docs"]
        idx2 = work / "library_corpus.sag2.sqlite"
        bd = run([PY, candidate / "scripts/library_corpus.py", "build",
                  "--corpus", corpus2, "--index", idx2, "--index-workers", "2"], timeout=300)
        scale["build_rc"] = bd["rc"]
        scale["build_seconds"] = bd["seconds"]
        scale["index_bytes"] = idx2.stat().st_size if idx2.exists() else 0
        scale["build_info"] = parse_sag2_build(bd["output"])
        queries = [
            "proton exchange membrane fuel cell degradation durability",
            "oxygen reduction reaction platinum catalyst",
            "water management high temperature PEMFC",
        ]
        latencies, hit_counts = [], []
        for q in queries:
            ts = []
            hits = []
            for _ in range(3):
                x = run([sag2, "search", "--index", idx2, "--source-dir", corpus2,
                         "--query", q, "--limit", "10", "--json"], timeout=60)
                ts.append(x["seconds"])
                if x["rc"] == 0:
                    try:
                        hits = json.loads(x["output"])["hits"]
                    except json.JSONDecodeError:
                        hits = []
            latencies.append(round(sorted(ts)[len(ts) // 2], 3))
            hit_counts.append(len(hits))
        scale["search_latency_s_median"] = latencies
        scale["search_hit_counts"] = hit_counts
        # read first hit and add/update a probe document
        top_path = None
        x = run([sag2, "search", "--index", idx2, "--source-dir", corpus2, "--query", queries[0],
                 "--limit", "3", "--json"], timeout=60)
        if x["rc"] == 0:
            hs = json.loads(x["output"])["hits"]
            top_path = hs[0].get("path") if hs else None
        scale["top_path"] = top_path
        if top_path:
            r = run([sag2, "read", "--index", idx2, "--source-dir", corpus2, "--path", top_path,
                     "--offset", "0", "--length", "300", "--json"], timeout=60)
            scale["read_ok"] = r["rc"] == 0 and bool(r["output"].strip())
        probe = corpus2 / "beta-probe-new.md"
        probe.write_text("# Beta probe\n\nZetaBetaProbeToken unique calibration phrase.\n", encoding="utf-8")
        up = run([sag2, "update", "--index", idx2, "--input", corpus2, "--index-workers", "2"], timeout=180)
        scale["update_rc"] = up["rc"]
        scale["update_seconds"] = up["seconds"]
        if up["rc"] == 0:
            ps = run([sag2, "search", "--index", idx2, "--source-dir", corpus2,
                      "--query", "ZetaBetaProbeToken", "--limit", "3", "--json"], timeout=60)
            hits = json.loads(ps["output"])["hits"] if ps["rc"] == 0 else []
            scale["update_probe_found"] = any((h.get("path") or "") == "beta-probe-new.md" for h in hits)
        scale["pass"] = bool(
            scale.get("export_rc") == 0 and scale.get("build_rc") == 0
            and scale.get("index_bytes", 0) > 0 and hit_counts and all(n > 0 for n in hit_counts)
            and scale.get("read_ok") and scale.get("update_rc") == 0 and scale.get("update_probe_found")
        )
        result["real_library"] = scale
        result["pass"] = bool(result["multihop_fixture"]["pass"] and scale["pass"])
    else:
        result["real_library"] = {"skipped": True}
        result["pass"] = bool(result["multihop_fixture"]["pass"])
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default=str(ROOT.parent / "sci-research"))
    ap.add_argument("--candidate", default=str(ROOT))
    ap.add_argument("--library", default=None)
    ap.add_argument("--sample-pdf", default=None)
    ap.add_argument("--work-dir", default=None)
    ap.add_argument("--report-json", default=None)
    ap.add_argument("--report-md", default=None)
    args = ap.parse_args(argv)
    baseline = Path(args.baseline).resolve()
    candidate = Path(args.candidate).resolve()
    library = Path(args.library).expanduser().resolve() if args.library else None
    sample_pdf = Path(args.sample_pdf).expanduser().resolve() if args.sample_pdf else None
    work = Path(args.work_dir).expanduser().resolve() if args.work_dir else Path(tempfile.mkdtemp(prefix="beta-bench-"))
    work.mkdir(parents=True, exist_ok=True)

    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "baseline": str(baseline), "candidate": str(candidate),
        "environment": {"python": sys.version.split()[0], "work_dir": str(work)},
    }
    report["file_parity"] = file_parity(baseline, candidate)
    report["query_plan_parity"] = query_plan_parity(baseline, candidate, candidate / "benchmarks/cases.json")
    report["report_plan_parity"] = report_plan_parity(baseline, candidate)
    report["library_parity"] = library_parity(baseline, candidate, work)
    report["tests"] = {"baseline": tests_bench(baseline), "candidate": tests_bench(candidate)}
    report["pdf"] = pdf_bench(candidate, work, sample_pdf)
    report["sag2"] = sag2_bench(candidate, work, library)

    checks = {
        "file_parity": report["file_parity"]["pass"],
        "query_plan_parity": report["query_plan_parity"]["pass"],
        "report_plan_parity": report["report_plan_parity"]["pass"],
        "library_parity": report["library_parity"]["pass"],
        "baseline_tests": report["tests"]["baseline"]["ok"],
        "candidate_tests": report["tests"]["candidate"]["ok"]
                            and report["tests"]["candidate"]["tests"] >= report["tests"]["baseline"]["tests"],
        "pdf_integration": report["pdf"]["pass"],
        "sag2_integration": report["sag2"]["pass"],
    }
    report["checks"] = checks
    report["overall_pass"] = all(checks.values())

    md = ["# SCI Research Beta 基准测试报告", "",
          f"- 生成时间（UTC）：{report['generated_at']}",
          f"- 基线：`sci-research` v4.0.0（`{baseline}`）",
          f"- 候选：`sci-research-beta` v4.1.0-beta.1（`{candidate}`）",
          f"- 总体结论：**{'通过' if report['overall_pass'] else '未通过'}**", "",
          "## 结果总览", "",
          "| 检查项 | 结果 | 关键指标 |", "|---|---|---|"]
    fp = report["file_parity"]
    md.append(f"| v4 核心文件一致性 | {'PASS' if fp['pass'] else 'FAIL'} | {fp['identical']}/{fp['legacy_files_checked']} 个文件 SHA-256 完全一致 |")
    qp = report["query_plan_parity"]
    md.append(f"| 查询规划一致性（10 个基准用例） | {'PASS' if qp['pass'] else 'FAIL'} | {qp.get('identical_cases', 0)}/{qp.get('cases', 0)} 输出完全一致；beta {qp.get('candidate_seconds', '-')}s |")
    rp_ = report["report_plan_parity"]
    md.append(f"| 引用预算规划一致性 | {'PASS' if rp_['pass'] else 'FAIL'} | {rp_.get('combinations', 0)} 组 genre×cites 输出完全一致 |")
    lp = report["library_parity"]
    md.append(f"| 文献库导出（BibTeX/RIS/CSL） | {'PASS' if lp['pass'] else 'FAIL'} | 3 种格式摘要一致={lp.get('digests_equal')} |")
    tb, tc = report["tests"]["baseline"], report["tests"]["candidate"]
    md.append(f"| 离线测试套件 | {'PASS' if checks['baseline_tests'] and checks['candidate_tests'] else 'FAIL'} | 基线 {tb['tests']} 项 / {tb['seconds']}s（{'OK' if tb['ok'] else 'FAIL'}）；beta {tc['tests']} 项 / {tc['seconds']}s（{'OK' if tc['ok'] else 'FAIL'}） |")
    pdf = report["pdf"]["fixtures"]
    md.append(f"| PDF 提取（文本/表格/无文本拦截） | {'PASS' if report['pdf']['pass'] else 'FAIL'} | 文本元素 {pdf['text']['text_elements']}，表格 {pdf['table']['tables']} 个，空白扫描件被拦截={not pdf['blank']['ok']} |")
    mh = report["sag2"]["multihop_fixture"]
    md.append(f"| SAG2 多跳 fixture | {'PASS' if mh['pass'] else 'FAIL'} | hop1={mh['hop1_ok']} hop2={mh['hop2_ok']} explore={mh['explore_ok']} read={mh['read_ok']} |")
    rl = report["sag2"].get("real_library", {})
    if rl and not rl.get("skipped"):
        md.append(f"| SAG2 真实文献库规模测试 | {'PASS' if rl.get('pass') else 'FAIL'} | {rl.get('documents')} 条记录，建索引 {rl.get('build_seconds')}s，索引 {rl.get('index_bytes', 0)/1024/1024:.2f} MB，中位检索 {rl.get('search_latency_s_median')} s，update={'OK' if rl.get('update_probe_found') else 'FAIL'} |")
    else:
        md.append("| SAG2 真实文献库规模测试 | SKIP | 未提供 --library |")
    md += ["", "## 详细数据", "", "### PDF 提取", ""]
    for k, v in pdf.items():
        md.append(f"- `{k}`: rc={v['rc']}, ok={v['ok']}, text_elements={v.get('text_elements')}, tables={v.get('tables')}, "
                  f"md_chars={v.get('markdown_chars')}, time={v['seconds']}s"
                  + (f", pages={v.get('pages')}" if v.get("pages") is not None else ""))
    md += ["", "### SAG2 真实文献库（fuelcell/demo 语料）", ""]
    if rl and not rl.get("skipped"):
        md.append(f"- 导出：{rl.get('documents')} 篇，{rl.get('export_seconds')}s（rc={rl.get('export_rc')}）")
        md.append(f"- 建索引：{rl.get('build_seconds')}s，索引 {rl.get('index_bytes', 0)/1024/1024:.2f} MB，"
                  f"documents={rl.get('build_info', {}).get('documents')}, chunks={rl.get('build_info', {}).get('chunks')}")
        md.append(f"- 检索延迟中位数（3 次）：{rl.get('search_latency_s_median')} s；命中数：{rl.get('search_hit_counts')}")
        md.append(f"- 读取首条命中：ok={rl.get('read_ok')}；增量 update：rc={rl.get('update_rc')}，"
                  f"新文档可检索={rl.get('update_probe_found')}，耗时 {rl.get('update_seconds')}s")
    else:
        md.append("- 未提供 `--library`，跳过。")
    md += ["", "### 测试套件", "", f"- 基线：{tb['tail']}", f"- 候选：{tc['tail']}", ""]
    md_text = "\n".join(md)
    if args.report_json:
        Path(args.report_json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.report_md:
        Path(args.report_md).write_text(md_text, encoding="utf-8")
    print(md_text)
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
