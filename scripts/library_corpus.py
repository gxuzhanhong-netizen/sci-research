#!/usr/bin/env python3
"""library_corpus.py — 把文献库与抽取出的 PDF 文本变成 SAG2 可检索的本地语料。

两个子命令：
    export  文献库（SQLite）+ PDF Markdown → 语料目录（每篇一个 .md）+ 清单
    build   用内置 SAG2 把语料目录建成可增量更新、可 read/grep 的本地索引

典型用法：
    python3 scripts/library_corpus.py export --library library/library.sqlite3 \
        --pdf-dir extracted/markdown --out-dir local_corpus
    python3 scripts/library_corpus.py build --corpus local_corpus \
        --index local_corpus.sag2.sqlite --index-workers 2
    integrations/sag2/scripts/sag2 search --index local_corpus.sag2.sqlite \
        --source-dir local_corpus --query "..." --limit 10

设计要点：
- 语料目录只放生成的 .md 文档；清单写在目录外（<out-dir>.manifest.json），不污染索引。
- 文件名携带稳定的记录/来源标识，search 结果里的 path 可直接回溯到文献库或 PDF。
- build 默认建 --incremental contentless 索引（支持 update，read/grep 需传 --source-dir）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAG2 = ROOT / "integrations" / "sag2" / "scripts" / "sag2"
sys.path.insert(0, str(ROOT))
import library as lib  # noqa: E402


def slugify(text: str, max_len: int = 48) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff.\-]+", "-", (text or "").strip(), flags=re.UNICODE)
    s = re.sub(r"-+", "-", s).strip("-._")
    return (s[:max_len].rstrip("-._") or "untitled")


def manifest_path_for(out_dir: Path) -> Path:
    return out_dir.parent / (out_dir.name + ".manifest.json")


def clean_previous(out_dir: Path, manifest_path: Path) -> None:
    """只删除上一次 export 清单列出的文件，不碰用户自己的文件。"""
    if not out_dir.exists():
        return
    if not manifest_path.exists():
        if any(out_dir.iterdir()):
            raise SystemExit(
                f"输出目录非空且没有上一份清单：{out_dir}\n"
                "为避免误删，请换一个空目录，或手动确认后清空该目录再运行。")
        return
    try:
        old = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise SystemExit(f"无法读取旧清单：{manifest_path}；请换一个空目录。")
    for rel in old.get("files", []):
        p = (out_dir / rel).resolve()
        try:
            p.relative_to(out_dir.resolve())
        except ValueError:
            continue
        if p.is_file():
            p.unlink()


def render_library_doc(row: dict) -> tuple[str, str]:
    title = (row.get("title") or "Untitled").strip()
    authors = "; ".join(lib.load_json_list(row.get("authors")))
    rec_id = row.get("id") or ""
    fname = f"library-{rec_id}-{slugify(title, 40)}.md"
    lines = [f"# {title}", "", f"- Record ID: {rec_id}"]
    if authors:
        lines.append(f"- Authors: {authors}")
    for label, key in [("Year", "year"), ("Journal", "journal"), ("DOI", "doi"),
                       ("PMID", "pmid"), ("arXiv ID", "arxiv_id")]:
        val = row.get(key)
        if val:
            lines.append(f"- {label}: {val}")
    if row.get("url"):
        lines.append(f"- URL: {row['url']}")
    lines.append(f"- Status: {row.get('status') or 'inbox'}"
                 + (" | Starred" if row.get("star") else ""))
    if row.get("tags"):
        lines.append(f"- Tags: {row['tags']}")
    if row.get("notes"):
        lines.append(f"- Notes: {str(row['notes']).strip()}")
    abstract = (row.get("abstract") or "").strip()
    lines.append("")
    lines.append("## Abstract")
    lines.append("")
    lines.append(abstract if abstract else "(no abstract in library record)")
    return fname, "\n".join(lines).rstrip() + "\n"


def render_pdf_doc(path: Path, rel: str) -> tuple[str, str]:
    slug = slugify(str(Path(rel).with_suffix("")), 60)
    fname = f"pdf-{slug}.md"
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        text = "(empty extracted text)"
    if not text.lstrip().startswith("#"):
        title = path.stem
        text = f"# PDF: {title}\n\n{text}"
    return fname, text.rstrip() + "\n"


def cmd_export(args) -> int:
    out_dir = Path(args.out_dir).expanduser().resolve()
    manifest_path = Path(args.manifest).expanduser().resolve() if args.manifest else manifest_path_for(out_dir)
    if out_dir.exists():
        clean_previous(out_dir, manifest_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    written: list[dict] = []
    seen_names: set[str] = set()

    def unique_name(name: str) -> str:
        base, ext = os.path.splitext(name)
        n, cand = 2, name
        while cand in seen_names:
            cand = f"{base}-{n}{ext}"
            n += 1
        seen_names.add(cand)
        return cand

    lib_count = 0
    lib_path = None
    if args.library:
        candidate = Path(args.library).expanduser()
        if candidate.exists():
            lib_path = candidate
        elif str(args.library) == "library/library.sqlite3":
            print(f"提示：未找到默认文献库 {candidate}，本次只导出 PDF 文本。", file=sys.stderr)
        else:
            raise SystemExit(f"找不到文献库：{candidate}")
    if lib_path is not None:
        statuses = [s.strip() for s in (args.status or "").split(",") if s.strip()]
        conn = sqlite3.connect(str(lib_path))
        conn.row_factory = sqlite3.Row
        try:
            sql = "SELECT * FROM records"
            params = []
            if statuses:
                sql += " WHERE status IN (" + ",".join("?" for _ in statuses) + ")"
                params = statuses
            sql += " ORDER BY COALESCE(score, 0) DESC, year DESC, id ASC"
            for row in conn.execute(sql, params):
                rec = dict(row)
                fname, text = render_library_doc(rec)
                fname = unique_name(fname)
                (out_dir / fname).write_text(text, encoding="utf-8")
                written.append({"file": fname, "source": "library", "record_id": rec.get("id"),
                                "status": rec.get("status"), "title": rec.get("title"),
                                "doi": rec.get("doi")})
                lib_count += 1
        finally:
            conn.close()

    pdf_count = 0
    if args.pdf_dir:
        pdf_dir = Path(args.pdf_dir).expanduser()
        if not pdf_dir.exists():
            raise SystemExit(f"找不到 PDF 文本目录：{pdf_dir}")
        for p in sorted(x for x in pdf_dir.rglob("*")
                        if x.is_file() and x.suffix.lower() in (".md", ".txt")
                        and not any(part.startswith(".") for part in x.relative_to(pdf_dir).parts)):
            rel = p.relative_to(pdf_dir).as_posix()
            fname, text = render_pdf_doc(p, rel)
            fname = unique_name(fname)
            (out_dir / fname).write_text(text, encoding="utf-8")
            written.append({"file": fname, "source": "pdf", "pdf_text_path": str(p),
                            "relative_path": rel, "chars": len(text)})
            pdf_count += 1

    if not written:
        print("警告：没有生成任何语料文档（文献库为空且没有 PDF 文本）。", file=sys.stderr)
    manifest = {
        "tool": "sci-research-beta/library_corpus export",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "library": str(lib_path) if lib_path is not None else None,
        "pdf_dir": str(Path(args.pdf_dir).expanduser()) if args.pdf_dir else None,
        "status_filter": args.status,
        "out_dir": str(out_dir),
        "library_docs": lib_count,
        "pdf_docs": pdf_count,
        "documents": len(written),
        "files": [w["file"] for w in written],
        "items": written,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"导出完成：{lib_count} 条文献库记录 + {pdf_count} 篇 PDF 文本 → {out_dir}")
    print(f"语料清单：{manifest_path}")
    print(f"下一步建索引：python3 {Path(__file__).resolve()} build --corpus {out_dir} "
          f"--index {out_dir}.sag2.sqlite --index-workers 2")
    return 0


def cmd_build(args) -> int:
    corpus = Path(args.corpus).expanduser().resolve()
    index = Path(args.index).expanduser().resolve()
    if not corpus.is_dir():
        raise SystemExit(f"找不到语料目录：{corpus}")
    if not any(corpus.glob("*.md")):
        raise SystemExit(f"语料目录没有 .md 文档：{corpus}")
    if not SAG2.exists():
        raise SystemExit(f"找不到内置 SAG2 包装器：{SAG2}")
    if index.exists() and not args.rebuild:
        raise SystemExit(
            f"索引已存在：{index}\n需要重建时加 --rebuild（使用 SAG2 --swap 原子替换），"
            "或换一个新索引路径。")
    cmd = [str(SAG2), "build", "--incremental", "--input", str(corpus),
           "--output", str(index)]
    if args.index_workers:
        cmd += ["--index-workers", str(args.index_workers)]
    if args.chunk_chars:
        cmd += ["--chunk-chars", str(args.chunk_chars)]
    if args.profile:
        cmd += ["--profile", args.profile]
    if args.rebuild and index.exists():
        cmd += ["--swap"]
    proc = subprocess.run(cmd, text=True)
    if proc.returncode != 0:
        return proc.returncode
    print("\n索引已就绪（SAG2 contentless incremental）。检索/读取/探索时请带 --source-dir：")
    print(f"  {SAG2} search --index {index} --source-dir {corpus} --query \"...\" --limit 10")
    print(f"  {SAG2} read   --index {index} --source-dir {corpus} --path <文件名> --offset 0 --length 2000 --json")
    print(f"  {SAG2} grep   --index {index} --source-dir {corpus} --query \"<词>\" --json")
    print(f"  {SAG2} explore --index {index} --source-dir {corpus} --document <doc_id> --limit 5")
    print(f"语料更新后：{SAG2} update --index {index} --input {corpus} --index-workers 2")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="文献库/PDF 文本 → SAG2 本地语料与索引")
    sub = ap.add_subparsers(dest="command", required=True)

    e = sub.add_parser("export", help="把文献库 + PDF Markdown 导出为语料目录")
    e.add_argument("--library", default="library/library.sqlite3",
                   help="文献库 SQLite 路径（默认 library/library.sqlite3；传空字符串可跳过）")
    e.add_argument("--pdf-dir", default=None, help="PDF 抽取出的 Markdown 目录（scripts/pdf_extract.py 的 markdown/）")
    e.add_argument("--status", default=None, help="只导出指定状态，逗号分隔（如 keep,maybe；默认全部）")
    e.add_argument("--out-dir", required=True, help="语料目录（只放生成的 .md）")
    e.add_argument("--manifest", default=None, help="语料清单路径（默认 <out-dir>.manifest.json，写在目录外）")
    e.set_defaults(func=cmd_export)

    b = sub.add_parser("build", help="用内置 SAG2 构建可增量更新、可 read/grep 的索引")
    b.add_argument("--corpus", required=True, help="export 生成的语料目录")
    b.add_argument("--index", required=True, help="输出的 .sqlite 索引路径")
    b.add_argument("--index-workers", type=int, default=2, help="SAG2 构建线程数（默认 2，内存受限用 1）")
    b.add_argument("--chunk-chars", type=int, default=None, help="SAG2 分块字符数（默认沿用 SAG2 默认值）")
    b.add_argument("--profile", default=None, help="SAG2 分词 profile（默认 sag2-zh-v1）")
    b.add_argument("--rebuild", action="store_true", help="允许覆盖已有索引（SAG2 --swap 原子替换）")
    b.set_defaults(func=cmd_build)

    args = ap.parse_args(argv)
    if args.command == "export" and args.library == "":
        args.library = None
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
