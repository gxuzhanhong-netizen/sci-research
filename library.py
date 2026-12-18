#!/usr/bin/env python3
"""library.py — 把检索命中沉淀为可人工查看、可分诊、可导出的本地文献库。

设计目标
--------
1. 每次检索（sci_research.py 的 results.json）都能一键入库，跨多次检索累积、按 DOI 去重。
2. 库本身是 SQLite（`library/library.sqlite3`），不依赖任何第三方包，可备份、可迁移。
3. 导出对齐参考文献管理器：BibTeX / RIS / CSL-JSON / CSV / Markdown。
4. 生成**单文件离线 HTML 浏览页**：搜索、按年份/状态/星标/标签过滤、看摘要、复制 BibTeX、
   下载当前筛选结果为 .bib —— 用户不必读 JSON 就能逐条核对命中内容。
5. 人工分诊写回库：`mark`（keep/maybe/exclude/星标/笔记）、`tag`；报告只引用 keep 的记录。

典型用法
--------
    python3 library.py ingest results/pu_soil/results.json --run-id pu2026
    python3 library.py list --query plutonium --year-from 2015 --limit 30
    python3 library.py mark 3f2a91c8 --status keep --star --note "有 0-15cm 剖面数据"
    python3 library.py export --out refs.bib --format bib --status keep
    python3 library.py html --out library.html
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import research_exports as rx  # noqa: E402

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id TEXT PRIMARY KEY,
    doi TEXT, pmid TEXT, pmcid TEXT, arxiv_id TEXT,
    title TEXT, authors TEXT, year INTEGER, journal TEXT,
    abstract TEXT, url TEXT, oa_url TEXT,
    open_access INTEGER DEFAULT 0,
    publication_type TEXT, times_cited INTEGER,
    score REAL, tier INTEGER, sources TEXT,
    status TEXT DEFAULT 'inbox',
    star INTEGER DEFAULT 0,
    tags TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    added_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    query TEXT, out_dir TEXT, created_at TEXT,
    n_records INTEGER, params TEXT
);
CREATE TABLE IF NOT EXISTS run_records (
    run_id TEXT, record_id TEXT, rank INTEGER, score REAL,
    PRIMARY KEY (run_id, record_id)
);
CREATE INDEX IF NOT EXISTS idx_records_year ON records(year);
CREATE INDEX IF NOT EXISTS idx_records_status ON records(status);
CREATE INDEX IF NOT EXISTS idx_records_doi ON records(doi);
CREATE INDEX IF NOT EXISTS idx_run_records ON run_records(run_id);
"""

STATUSES = ("inbox", "keep", "maybe", "exclude")


# ---------------------------------------------------------------- helpers
def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def default_db() -> Path:
    env = os.environ.get("SCI_LIBRARY_DB")
    return Path(env) if env else Path.cwd() / "library" / "library.sqlite3"


def connect(db: Path) -> sqlite3.Connection:
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def norm_doi(doi: str | None) -> str:
    d = (doi or "").strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    return d


def norm_title(title: str | None) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", (title or "").lower()).strip()


def dedupe_key(rec: dict) -> str:
    doi = norm_doi(rec.get("doi"))
    if doi:
        return "doi:" + doi
    if rec.get("pmid"):
        return "pmid:" + str(rec["pmid"]).strip()
    if rec.get("arxiv_id"):
        return "arxiv:" + str(rec["arxiv_id"]).strip().lower()
    return "title:" + hashlib.sha1(norm_title(rec.get("title")).encode()).hexdigest()[:20]


def record_id(rec: dict) -> str:
    return hashlib.sha1(dedupe_key(rec).encode()).hexdigest()[:12]


def as_int(v, default=None):
    try:
        return int(str(v)[:4])
    except (TypeError, ValueError):
        return default


def json_list(v) -> str:
    if isinstance(v, (list, tuple)):
        return json.dumps(list(v), ensure_ascii=False)
    if isinstance(v, str) and v.strip():
        return json.dumps([v.strip()], ensure_ascii=False)
    return "[]"


def load_json_list(s: str | None) -> list:
    try:
        v = json.loads(s or "[]")
        return v if isinstance(v, list) else [str(v)]
    except json.JSONDecodeError:
        return []


def load_entries(path: Path) -> tuple[list[dict], dict]:
    """接受 results.json（{stats, results:[...]}）或裸列表；返回 (entries, meta)。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        entries = data.get("results") or data.get("entries") or []
        meta = {k: v for k, v in data.items() if k != "results"}
    elif isinstance(data, list):
        entries, meta = data, {}
    else:
        raise SystemExit(f"无法识别 {path} 的结构：需要 results.json 或记录列表")
    return [e for e in entries if isinstance(e, dict)], meta


def guess_query(results_path: Path, meta: dict) -> str | None:
    for key in ("query", "search_query"):
        if isinstance(meta.get(key), str):
            return meta[key]
    plan = meta.get("plan")
    if isinstance(plan, dict) and plan.get("query"):
        return plan["query"]
    manifest = results_path.parent / "manifest.json"
    if manifest.exists():
        try:
            return json.loads(manifest.read_text(encoding="utf-8")).get("query")
        except json.JSONDecodeError:
            return None
    return None


# ---------------------------------------------------------------- ingest
def cmd_ingest(args) -> int:
    conn = connect(Path(args.db))
    path = Path(args.results)
    entries, meta = load_entries(path)
    if not entries:
        print("没有可入库的记录。")
        return 1
    run_id = args.run_id or path.parent.name or "run"
    query = args.query or guess_query(path, meta) or ""
    ts = now_utc()
    new = upd = 0
    for rank, rec in enumerate(entries, start=1):
        rid = record_id(rec)
        row = conn.execute("SELECT * FROM records WHERE id=?", (rid,)).fetchone()
        payload = dict(
            doi=norm_doi(rec.get("doi")) or None,
            pmid=str(rec["pmid"]) if rec.get("pmid") else None,
            pmcid=str(rec["pmcid"]) if rec.get("pmcid") else None,
            arxiv_id=str(rec["arxiv_id"]) if rec.get("arxiv_id") else None,
            title=(rec.get("title") or "").strip(),
            authors=json_list(rec.get("authors")),
            year=as_int(rec.get("year")),
            journal=(rec.get("journal") or "").strip(),
            abstract=(rec.get("abstract") or "").strip(),
            url=rec.get("url") or "",
            oa_url=rec.get("oa_url") or "",
            open_access=1 if rec.get("open_access") else 0,
            publication_type=str(rec.get("publication_type") or ""),
            times_cited=as_int(rec.get("times_cited")),
            score=float(rec.get("score") or 0.0),
            tier=as_int(rec.get("tier")),
            sources=json_list(rec.get("sources") or rec.get("source")),
        )
        if row is None:
            conn.execute(
                """INSERT INTO records (id, doi, pmid, pmcid, arxiv_id, title, authors, year, journal,
                       abstract, url, oa_url, open_access, publication_type, times_cited, score, tier,
                       sources, status, star, tags, notes, added_at, updated_at)
                   VALUES (:id,:doi,:pmid,:pmcid,:arxiv_id,:title,:authors,:year,:journal,:abstract,
                       :url,:oa_url,:open_access,:publication_type,:times_cited,:score,:tier,:sources,
                       'inbox',0,'','',:ts,:ts)""",
                dict(id=rid, ts=ts, **payload),
            )
            new += 1
        else:
            merged = {}
            for k, v in payload.items():
                old = row[k]
                if k == "score":
                    merged[k] = max(float(v or 0), float(old or 0))
                elif k == "sources":
                    s = sorted(set(load_json_list(old)) | set(load_json_list(v)))
                    merged[k] = json.dumps(s, ensure_ascii=False)
                elif k in ("abstract", "oa_url", "url", "journal", "publication_type", "pmcid",
                           "arxiv_id", "pmid"):
                    merged[k] = v or old
                elif k == "times_cited":
                    merged[k] = max(int(v or 0), int(old or 0))
                elif v not in (None, "", 0):
                    merged[k] = v
            sets = ", ".join(f"{k}=:{k}" for k in merged)
            conn.execute(f"UPDATE records SET {sets}, updated_at=:ts WHERE id=:id",
                         dict(merged, ts=ts, id=rid))
            upd += 1
        conn.execute("INSERT OR REPLACE INTO run_records (run_id, record_id, rank, score) VALUES (?,?,?,?)",
                     (run_id, rid, rank, float(rec.get("score") or 0.0)))
    conn.execute(
        "INSERT OR REPLACE INTO runs (run_id, query, out_dir, created_at, n_records, params) VALUES (?,?,?,?,?,?)",
        (run_id, query, str(path.parent.resolve()), ts, len(entries),
         json.dumps(meta.get("filters") or meta.get("parameters") or {}, ensure_ascii=False)),
    )
    conn.commit()
    total = conn.execute("SELECT COUNT(*) c FROM records").fetchone()["c"]
    print(f"入库完成：新增 {new} 条，更新 {upd} 条；库内共 {total} 条。")
    print(f"run_id={run_id}  query={query or '(未知)'}")
    print(f"浏览：python3 library.py html --out library.html")
    return 0


# ---------------------------------------------------------------- select
def build_filters(args) -> tuple[str, list]:
    where, params = [], []
    status = getattr(args, "status", None)
    if status and status != "all":
        if status == "active":  # 未排除
            where.append("status != 'exclude'")
        else:
            where.append("status = ?")
            params.append(status)
    if getattr(args, "starred", False):
        where.append("star = 1")
    if getattr(args, "query", None):
        q = f"%{args.query.lower()}%"
        where.append("(lower(title) LIKE ? OR lower(abstract) LIKE ? OR lower(authors) LIKE ? OR lower(journal) LIKE ? OR lower(doi) LIKE ?)")
        params += [q, q, q, q, q]
    if getattr(args, "tag", None):
        where.append("lower(tags) LIKE ?")
        params.append(f"%{args.tag.lower()}%")
    if getattr(args, "year_from", None):
        where.append("year >= ?")
        params.append(args.year_from)
    if getattr(args, "year_to", None):
        where.append("year <= ?")
        params.append(args.year_to)
    if getattr(args, "min_score", None) is not None:
        where.append("score >= ?")
        params.append(args.min_score)
    return (" WHERE " + " AND ".join(where)) if where else "", params


ORDER = {
    "score": "score DESC, year DESC",
    "year": "year DESC, score DESC",
    "cited": "times_cited DESC, score DESC",
    "added": "added_at DESC, score DESC",
    "title": "title COLLATE NOCASE ASC",
}


def select_records(conn, args) -> list[dict]:
    where, params = build_filters(args)
    order = ORDER.get(getattr(args, "sort", "score") or "score", ORDER["score"])
    limit = getattr(args, "limit", None)
    sql = f"SELECT * FROM records{where} ORDER BY {order}" + (f" LIMIT {int(limit)}" if limit else "")
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def row_to_entry(row: dict) -> dict:
    return {
        "title": row["title"],
        "authors": load_json_list(row["authors"]),
        "year": row["year"],
        "journal": row["journal"],
        "doi": row["doi"],
        "url": row["url"] or (f"https://doi.org/{row['doi']}" if row["doi"] else ""),
        "abstract": row["abstract"],
        "keywords": [t for t in (row["tags"] or "").split(",") if t],
        "annote": row["notes"] or "",
        "sources": load_json_list(row["sources"]),
        "rank": row["id"],
        "publication_type": row["publication_type"],
        "pmid": row["pmid"],
        "pmcid": row["pmcid"],
        "open_access": bool(row["open_access"]),
    }


# ---------------------------------------------------------------- commands
def cmd_list(args) -> int:
    conn = connect(Path(args.db))
    rows = select_records(conn, args)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    total = conn.execute("SELECT COUNT(*) c FROM records").fetchone()["c"]
    print(f"共 {len(rows)} 条（库内 {total} 条）  排序：{args.sort}")
    print(f"{'ID':13s} {'年':5s} {'状态':8s} {'分':5s} {'作者':14s} {'期刊':22s} 标题")
    for r in rows:
        authors = load_json_list(r["authors"])
        first = authors[0].split(",")[0] if authors else "-"
        flag = ("★" if r["star"] else " ") + r["status"][:6]
        title = (r["title"] or "")[:64]
        print(f"{r['id']:13s} {str(r['year'] or '-'):5s} {flag:8s} {r['score'] or 0:5.1f} "
              f"{first[:14]:14s} {(r['journal'] or '-')[:22]:22s} {title}")
    return 0


def resolve_ids(conn, tokens: list[str]) -> list[str]:
    out = []
    for tok in tokens:
        rows = conn.execute("SELECT id FROM records WHERE id LIKE ?", (tok + "%",)).fetchall()
        if not rows:
            print(f"警告：找不到 {tok}")
        elif len(rows) > 1:
            print(f"警告：{tok} 命中 {len(rows)} 条，已跳过（请给更长的 ID）")
        else:
            out.append(rows[0]["id"])
    return out


def cmd_show(args) -> int:
    conn = connect(Path(args.db))
    ids = resolve_ids(conn, [args.id])
    if not ids:
        return 1
    r = dict(conn.execute("SELECT * FROM records WHERE id=?", (ids[0],)).fetchone())
    authors = load_json_list(r["authors"])
    print(f"ID      : {r['id']}")
    print(f"标题    : {r['title']}")
    print(f"作者    : {', '.join(authors) or '-'}")
    print(f"年份    : {r['year']}    期刊: {r['journal'] or '-'}")
    print(f"DOI     : {r['doi'] or '-'}    PMID: {r['pmid'] or '-'}    arXiv: {r['arxiv_id'] or '-'}")
    print(f"来源    : {', '.join(load_json_list(r['sources'])) or '-'}   开放获取: {'是' if r['open_access'] else '否'}")
    print(f"评分    : {r['score']}  tier={r['tier']}  被引: {r['times_cited']}")
    print(f"状态    : {r['status']}  {'★' if r['star'] else ''}  标签: {r['tags'] or '-'}")
    print(f"笔记    : {r['notes'] or '-'}")
    print(f"链接    : {r['url'] or r['oa_url'] or '-'}")
    print("\n摘要：\n" + (r["abstract"] or "(无摘要)"))
    print("\nBibTeX：\n" + rx.make_bibtex([row_to_entry(r)]))
    return 0


def cmd_mark(args) -> int:
    conn = connect(Path(args.db))
    ids = resolve_ids(conn, args.ids)
    if not ids:
        return 1
    for rid in ids:
        sets, params = ["updated_at=?"], [now_utc()]
        if args.status:
            sets.append("status=?")
            params.append(args.status)
        if args.star:
            sets.append("star=1")
        if args.unstar:
            sets.append("star=0")
        if args.note is not None:
            sets.append("notes=?")
            params.append(args.note)
        params.append(rid)
        conn.execute(f"UPDATE records SET {', '.join(sets)} WHERE id=?", params)
    conn.commit()
    print(f"已更新 {len(ids)} 条：{', '.join(ids)}")
    return 0


def cmd_tag(args) -> int:
    conn = connect(Path(args.db))
    ids = resolve_ids(conn, args.ids)
    for rid in ids:
        row = conn.execute("SELECT tags FROM records WHERE id=?", (rid,)).fetchone()
        tags = {t.strip() for t in (row["tags"] or "").split(",") if t.strip()}
        if args.add:
            tags.add(args.add.strip())
        if args.remove:
            tags.discard(args.remove.strip())
        conn.execute("UPDATE records SET tags=?, updated_at=? WHERE id=?",
                     (",".join(sorted(tags)), now_utc(), rid))
    conn.commit()
    print(f"已更新标签：{len(ids)} 条")
    return 0


def cmd_export(args) -> int:
    conn = connect(Path(args.db))
    rows = select_records(conn, args)
    entries = [row_to_entry(r) for r in rows]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fmt = args.format
    if fmt == "bib":
        out.write_text(rx.make_bibtex(entries), encoding="utf-8")
    elif fmt == "ris":
        out.write_text(rx.make_ris(entries), encoding="utf-8")
    elif fmt == "csl":
        out.write_text(json.dumps(rx.make_csl_json(entries), ensure_ascii=False, indent=1), encoding="utf-8")
    elif fmt == "json":
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    elif fmt == "csv":
        import csv
        cols = ["id", "doi", "pmid", "title", "authors", "year", "journal", "score", "status",
                "star", "tags", "notes", "abstract", "sources", "url"]
        with open(out, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for r in rows:
                w.writerow([
                    r["id"], r["doi"], r["pmid"], r["title"],
                    "; ".join(load_json_list(r["authors"])), r["year"], r["journal"],
                    r["score"], r["status"], r["star"], r["tags"], r["notes"],
                    r["abstract"], ", ".join(load_json_list(r["sources"])), r["url"],
                ])
    elif fmt == "md":
        lines = [f"# 文献库导出（{len(rows)} 条）", "",
                 "| # | 年份 | 作者 | 标题 | 期刊 | DOI | 状态 |", "|---|---|---|---|---|---|---|"]
        for i, r in enumerate(rows, 1):
            authors = load_json_list(r["authors"])
            first = authors[0].split(",")[0] if authors else "-"
            lines.append(f"| {i} | {r['year'] or '-'} | {first} | {r['title'] or '-'} | "
                         f"{(r['journal'] or '-')} | {r['doi'] or '-'} | {r['status']}{'★' if r['star'] else ''} |")
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        raise SystemExit(f"未知格式：{fmt}")
    print(f"已导出 {len(entries)} 条 → {out}（{out.stat().st_size} 字节）")
    return 0


def cmd_stats(args) -> int:
    conn = connect(Path(args.db))
    total = conn.execute("SELECT COUNT(*) c FROM records").fetchone()["c"]
    print(f"库内记录：{total} 条")
    for r in conn.execute("SELECT status, COUNT(*) c FROM records GROUP BY status ORDER BY c DESC"):
        print(f"  {r['status']:9s} {r['c']}")
    yrs = conn.execute("SELECT MIN(year) a, MAX(year) b FROM records WHERE year IS NOT NULL").fetchone()
    if yrs["a"]:
        print(f"年份跨度：{yrs['a']}–{yrs['b']}")
    print("按十年：")
    for r in conn.execute("SELECT (year/10)*10 d, COUNT(*) c FROM records WHERE year IS NOT NULL GROUP BY d ORDER BY d"):
        print(f"  {int(r['d'])}s  {'█' * min(60, r['c'])} {r['c']}")
    print("Top 期刊：")
    for r in conn.execute("SELECT journal, COUNT(*) c FROM records WHERE journal != '' GROUP BY journal ORDER BY c DESC LIMIT 10"):
        print(f"  {r['c']:4d}  {r['journal']}")
    runs = conn.execute("SELECT * FROM runs ORDER BY created_at DESC LIMIT 10").fetchall()
    if runs:
        print("最近入库的检索：")
        for r in runs:
            print(f"  {r['created_at']}  {r['run_id']:16s} {r['n_records']:5d} 条  {r['query'][:60]}")
    return 0


def cmd_runs(args) -> int:
    conn = connect(Path(args.db))
    rows = conn.execute("SELECT * FROM runs ORDER BY created_at DESC").fetchall()
    for r in rows:
        print(f"{r['created_at']}  {r['run_id']:16s} {r['n_records']:5d} 条  {r['query'][:70]}")
    return 0


# ---------------------------------------------------------------- html
def cmd_html(args) -> int:
    conn = connect(Path(args.db))
    rows = select_records(conn, args)
    records = []
    for r in rows:
        authors = load_json_list(r["authors"])
        records.append({
            "id": r["id"],
            "title": r["title"] or "",
            "authors": authors,
            "first": authors[0].split(",")[0] if authors else "",
            "year": r["year"],
            "journal": r["journal"] or "",
            "doi": r["doi"] or "",
            "pmid": r["pmid"] or "",
            "abstract": r["abstract"] or "",
            "url": r["url"] or (f"https://doi.org/{r['doi']}" if r["doi"] else ""),
            "oa": bool(r["open_access"]),
            "score": r["score"] or 0,
            "cited": r["times_cited"] or 0,
            "sources": load_json_list(r["sources"]),
            "status": r["status"],
            "star": bool(r["star"]),
            "tags": r["tags"] or "",
            "notes": r["notes"] or "",
            "bib": rx.make_bibtex([row_to_entry(r)]).strip(),
        })
    payload = json.dumps(records, ensure_ascii=False).replace("<", "\\u003c")
    html = HTML_TEMPLATE.replace("__TITLE__", args.title).replace("__DATA__", payload)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"已生成浏览页：{out}（{len(records)} 条，{out.stat().st_size // 1024} KB）")
    print("直接用浏览器打开即可；页面为离线单文件，不会上传任何数据。")
    return 0


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--ink:#1c2430;--muted:#6b7785;--line:#e3e8ef;--bg:#f7f9fc;--accent:#1f4e79;--keep:#1f7a4d;--ex:#b23b3b}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 -apple-system,"Segoe UI","Noto Sans CJK SC","PingFang SC",sans-serif}
header{position:sticky;top:0;z-index:9;background:#fff;border-bottom:1px solid var(--line);padding:14px 22px}
h1{margin:0 0 8px;font-size:17px;font-weight:700;color:var(--accent)}
.sub{color:var(--muted);font-size:12px;margin-bottom:10px}
.controls{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
input[type=search],select{padding:6px 9px;border:1px solid var(--line);border-radius:6px;font-size:13px;background:#fff}
input[type=search]{min-width:280px;flex:1}
button{padding:6px 11px;border:1px solid var(--line);background:#fff;border-radius:6px;cursor:pointer;font-size:13px}
button:hover{border-color:var(--accent);color:var(--accent)}
.count{color:var(--muted);font-size:12px;margin-left:auto}
.starwrap{display:inline-flex;align-items:center;gap:5px;font-size:13px;color:var(--muted);cursor:pointer;white-space:nowrap}
main{padding:16px 22px 60px;max-width:1180px;margin:0 auto}
.row{background:#fff;border:1px solid var(--line);border-radius:8px;padding:11px 14px;margin-bottom:8px}
.row:hover{border-color:#b9c6d6}
.hd{display:flex;gap:10px;align-items:baseline;cursor:pointer}
.y{font-variant-numeric:tabular-nums;color:var(--muted);font-size:12px;min-width:42px}
.t{font-weight:600;flex:1}
.badge{font-size:11px;padding:1px 6px;border-radius:999px;border:1px solid var(--line);color:var(--muted);white-space:nowrap}
.badge.keep{color:var(--keep);border-color:#bfe0cd}
.badge.exclude{color:var(--ex);border-color:#e8c4c4}
.meta{color:var(--muted);font-size:12px;margin:4px 0 0 52px}
.ab{margin:10px 0 0 52px;white-space:pre-wrap;font-size:13px;color:#2c3745;display:none}
.ab.open{display:block}
.acts{margin:8px 0 0 52px;display:none;gap:8px;flex-wrap:wrap}
.acts.open{display:flex}
.acts a{font-size:12px;color:var(--accent);text-decoration:none;border-bottom:1px dotted var(--accent)}
.tag{background:#eef3f9;color:#34506e;border-radius:4px;padding:0 5px;font-size:11px;margin-left:4px}
footer{color:var(--muted);font-size:12px;padding:0 22px 30px;max-width:1180px;margin:0 auto}
kbd{background:#eef1f5;border-radius:3px;padding:0 4px;font-size:11px}
</style></head>
<body>
<header>
  <h1>__TITLE__</h1>
  <div class="sub">离线浏览页 · 数据来自本地文献库（SQLite） · 不含任何网络请求</div>
  <div class="controls">
    <input id="q" type="search" placeholder="搜索标题 / 摘要 / 作者 / 期刊 / DOI（按 / 聚焦）">
    <select id="status"><option value="all">全部状态</option><option value="inbox">待读（inbox）</option><option value="keep">保留（keep）</option><option value="maybe">待定（maybe）</option><option value="exclude">排除（exclude）</option></select>
    <select id="yfrom"></select><select id="yto"></select>
    <label class="starwrap"><input type="checkbox" id="star"> 只看星标</label>
    <select id="sort"><option value="score">按相关度</option><option value="year">按年份</option><option value="cited">按被引</option></select>
    <button id="dl">下载筛选结果 .bib</button>
    <span class="count" id="count"></span>
  </div>
</header>
<main id="list"></main>
<footer>
  单击条目展开摘要与操作；<kbd>/</kbd> 聚焦搜索框。分诊写回用命令行：
  <code>python3 library.py mark &lt;ID&gt; --status keep --star --note "..."</code>。
  本页为只读快照，重新生成即可看到最新状态。
</footer>
<script>
const DATA = __DATA__;
const $ = id => document.getElementById(id);
const esc = s => (s||"").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const years = DATA.map(d=>d.year).filter(y=>y);
const ymin = years.length?Math.min(...years):0, ymax = years.length?Math.max(...years):0;
function fillYear(sel, val){ for(let y=ymax;y>=ymin;y--){const o=document.createElement("option");o.value=y;o.textContent=y;sel.appendChild(o);} sel.value=val; }
fillYear($("yfrom"),""); fillYear($("yto"),"");
$("yfrom").insertAdjacentHTML("afterbegin",'<option value="">起始年</option>');
$("yto").insertAdjacentHTML("afterbegin",'<option value="">截止年</option>');
$("yfrom").value=""; $("yto").value="";
let current = [];
function match(d){
  const q = $("q").value.trim().toLowerCase();
  if(q && !(d.title+" "+d.abstract+" "+d.authors.join(" ")+" "+d.journal+" "+d.doi+" "+d.tags).toLowerCase().includes(q)) return false;
  const st = $("status").value; if(st!=="all" && d.status!==st) return false;
  if($("star").checked && !d.star) return false;
  if($("yfrom").value && (!d.year || d.year < +$("yfrom").value)) return false;
  if($("yto").value && (!d.year || d.year > +$("yto").value)) return false;
  return true;
}
function render(){
  const sort = $("sort").value;
  current = DATA.filter(match).sort((a,b)=> sort==="year" ? (b.year||0)-(a.year||0) : sort==="cited" ? b.cited-a.cited : b.score-a.score);
  $("count").textContent = current.length + " / " + DATA.length + " 条";
  $("list").innerHTML = current.map((d,i)=>`
    <div class="row" data-i="${i}">
      <div class="hd" onclick="toggle(${i})">
        <span class="y">${d.year||"—"}</span>
        <span class="t">${esc(d.title)||"(无标题)"}</span>
        ${d.oa?'<span class="badge">OA</span>':''}
        <span class="badge ${d.status}">${d.status}${d.star?" ★":""}</span>
      </div>
      <div class="meta">${esc(d.first||"—")} · ${esc(d.journal||"—")} · 相关度 ${(d.score||0).toFixed(1)} · 被引 ${d.cited||0}${d.tags?` <span class="tag">${esc(d.tags)}</span>`:""}</div>
      <div class="ab" id="ab${i}">${esc(d.abstract)||"(无摘要)"}${d.notes?`\n\n【笔记】${esc(d.notes)}`:""}</div>
      <div class="acts" id="ac${i}">
        ${d.url?`<a href="${esc(d.url)}" target="_blank" rel="noopener">打开原文</a>`:""}
        ${d.doi?`<a href="https://doi.org/${esc(d.doi)}" target="_blank" rel="noopener">DOI</a>`:""}
        <a href="#" onclick="copyBib(${i});return false;">复制 BibTeX</a>
        <a href="#" onclick="copyId(${i});return false;">复制 ID（${d.id}）</a>
        <span class="badge">来源：${esc((d.sources||[]).join(", ")||"—")}</span>
      </div>
    </div>`).join("");
}
function toggle(i){ $("ab"+i).classList.toggle("open"); $("ac"+i).classList.toggle("open"); }
function copyBib(i){ navigator.clipboard.writeText(current[i].bib).then(()=>toast("BibTeX 已复制")); }
function copyId(i){ navigator.clipboard.writeText(current[i].id).then(()=>toast("ID 已复制")); }
let t;
function toast(msg){ let el=document.getElementById("toast"); if(!el){el=document.createElement("div");el.id="toast";
  el.style.cssText="position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:#1c2430;color:#fff;padding:8px 14px;border-radius:6px;font-size:13px;z-index:99";
  document.body.appendChild(el);} el.textContent=msg; clearTimeout(t); t=setTimeout(()=>el.remove(),1600); }
$("dl").onclick = () => {
  const bib = current.map(d=>d.bib).join("\n\n");
  const blob = new Blob([bib], {type:"application/x-bibtex;charset=utf-8"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = "library_selection.bib"; a.click();
  URL.revokeObjectURL(a.href);
};
["q","status","yfrom","yto","sort"].forEach(id=>$(id).addEventListener("input",render));
$("star").addEventListener("change",render);
document.addEventListener("keydown",e=>{ if(e.key==="/" && document.activeElement.tagName!=="INPUT"){e.preventDefault();$("q").focus();} });
render();
</script></body></html>
"""


# ---------------------------------------------------------------- cli
def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="sci-research 文献库：入库、检索、分诊、导出、HTML 浏览")
    p.add_argument("--db", default=str(default_db()), help="SQLite 路径（默认 ./library/library.sqlite3）")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("ingest", help="把 results.json 入库（按 DOI/PMID/标题去重）")
    s.add_argument("results")
    s.add_argument("--run-id", default=None)
    s.add_argument("--query", default=None)
    s.set_defaults(func=cmd_ingest)

    for name, fn, helptext in (("list", cmd_list, "列出/搜索库内记录"), ("search", cmd_list, "同 list")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--query", default=None)
        s.add_argument("--status", default="all", choices=list(STATUSES) + ["all", "active"])
        s.add_argument("--starred", action="store_true")
        s.add_argument("--tag", default=None)
        s.add_argument("--year-from", type=int, default=None)
        s.add_argument("--year-to", type=int, default=None)
        s.add_argument("--min-score", type=float, default=None)
        s.add_argument("--limit", type=int, default=40)
        s.add_argument("--sort", default="score", choices=list(ORDER))
        s.add_argument("--json", action="store_true")
        s.set_defaults(func=fn)

    s = sub.add_parser("show", help="查看单条记录（含摘要与 BibTeX）")
    s.add_argument("id")
    s.set_defaults(func=cmd_show)

    s = sub.add_parser("mark", help="人工分诊：状态/星标/笔记")
    s.add_argument("ids", nargs="+")
    s.add_argument("--status", choices=STATUSES, default=None)
    s.add_argument("--star", action="store_true")
    s.add_argument("--unstar", action="store_true")
    s.add_argument("--note", default=None)
    s.set_defaults(func=cmd_mark)

    s = sub.add_parser("tag", help="增删标签")
    s.add_argument("ids", nargs="+")
    s.add_argument("--add", default=None)
    s.add_argument("--remove", default=None)
    s.set_defaults(func=cmd_tag)

    s = sub.add_parser("export", help="导出 BibTeX/RIS/CSL-JSON/CSV/Markdown")
    s.add_argument("--out", required=True)
    s.add_argument("--format", default="bib", choices=["bib", "ris", "csl", "csv", "md", "json"])
    s.add_argument("--query", default=None)
    s.add_argument("--status", default="all", choices=list(STATUSES) + ["all", "active"])
    s.add_argument("--starred", action="store_true")
    s.add_argument("--tag", default=None)
    s.add_argument("--year-from", type=int, default=None)
    s.add_argument("--year-to", type=int, default=None)
    s.add_argument("--min-score", type=float, default=None)
    s.add_argument("--sort", default="year", choices=list(ORDER))
    s.set_defaults(func=cmd_export)

    s = sub.add_parser("html", help="生成单文件离线浏览页")
    s.add_argument("--out", required=True)
    s.add_argument("--title", default="文献库 · 检索命中浏览")
    s.add_argument("--query", default=None)
    s.add_argument("--status", default="all", choices=list(STATUSES) + ["all", "active"])
    s.add_argument("--starred", action="store_true")
    s.add_argument("--tag", default=None)
    s.add_argument("--year-from", type=int, default=None)
    s.add_argument("--year-to", type=int, default=None)
    s.add_argument("--min-score", type=float, default=None)
    s.add_argument("--limit", type=int, default=None)
    s.add_argument("--sort", default="score", choices=list(ORDER))
    s.set_defaults(func=cmd_html)

    s = sub.add_parser("stats", help="库统计")
    s.set_defaults(func=cmd_stats)
    s = sub.add_parser("runs", help="列出已入库的检索")
    s.set_defaults(func=cmd_runs)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())