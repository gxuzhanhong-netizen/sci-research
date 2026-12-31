#!/usr/bin/env python3
"""pdf_extract.py — PDF 批量结构化提取（sci-research-beta 内置 odl-pdf 桥接）。

把用户提供或检索获取的 PDF 交给内置的 OpenDataLoader PDF（ODL）流程，产出：
  <out-dir>/json/<slug>.json
  <out-dir>/markdown/<slug>.md
  <out-dir>/manifest.json

脚本只使用 ODL 的稳定核心选项（格式/输出目录/静默），复杂能力（OCR、表格增强、
页码、Hybrid 后端）请按 integrations/odl-pdf/SKILL.md 读取已安装版本 --help 后操作。

用法：
    python3 scripts/pdf_extract.py paper.pdf --out-dir extracted/paper
    python3 scripts/pdf_extract.py pdfs/ --out-dir extracted/ --workers 2
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ODL = ROOT / "integrations" / "odl-pdf" / "scripts" / "odl"
TEXT_KEYS = ("content", "text")
IMAGE_TYPES = ("image", "picture", "figure")
TABLE_TYPES = ("table",)
FORMAT_SUFFIX = {"json": ".json", "markdown": ".md", "html": ".html", "text": ".txt", "pdf": ".pdf"}


def walk(node, types, stats):
    """按 ODL JSON 的通用结构统计元素（与 odl-pdf/scripts/verify-json.py 同口径）。"""
    if isinstance(node, dict):
        t = node.get("type")
        if isinstance(t, str):
            types[t] = types.get(t, 0) + 1
            tl = t.lower()
            if any(k in tl for k in IMAGE_TYPES):
                stats["images"] += 1
            if any(k == tl for k in TABLE_TYPES):
                stats["tables"] += 1
            for tk in TEXT_KEYS:
                v = node.get(tk)
                if isinstance(v, str) and v.strip():
                    stats["text_elements"] += 1
                    break
        for v in node.values():
            walk(v, types, stats)
    elif isinstance(node, list):
        for v in node:
            walk(v, types, stats)


def summarize_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    types = {}
    stats = {"images": 0, "tables": 0, "text_elements": 0}
    walk(data, types, stats)
    pages = "unknown"
    if isinstance(data, dict):
        for key in ("number of pages", "number_of_pages", "pages", "page count"):
            if isinstance(data.get(key), int):
                pages = data[key]
                break
    return {"pages": pages, "typed_elements": sum(types.values()), **stats,
            "element_types": dict(sorted(types.items(), key=lambda kv: (-kv[1], kv[0])))}


def slugify(stem: str) -> str:
    s = re.sub(r"[^\w.\-]+", "_", stem, flags=re.UNICODE).strip("._-")
    return s or "document"


def expand_inputs(items: list[str]) -> list[Path]:
    pdfs: list[Path] = []
    for raw in items:
        p = Path(raw).expanduser()
        if p.is_dir():
            found = sorted(x for x in p.rglob("*") if x.is_file() and x.suffix.lower() == ".pdf")
            if not found:
                raise SystemExit(f"目录中没有 PDF：{p}")
            pdfs.extend(found)
        elif p.is_file():
            if p.suffix.lower() != ".pdf":
                raise SystemExit(f"不是 PDF 文件：{p}")
            pdfs.append(p)
        else:
            raise SystemExit(f"找不到输入：{p}")
    # 去重（保留首次出现顺序），避免软链/重复参数导致同一文件被抽取两次
    seen, out = set(), []
    for p in pdfs:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            out.append(rp)
    return out


def unique_slugs(pdfs: list[Path]) -> list[str]:
    counts = {}
    for p in pdfs:
        counts[p.stem] = counts.get(p.stem, 0) + 1
    out = []
    for p in pdfs:
        s = slugify(p.stem)
        if counts[p.stem] > 1:
            s += "-" + hashlib.sha1(str(p).encode("utf-8")).hexdigest()[:6]
        out.append(s)
    # 不同 stem 规范化后仍可能冲突
    used, final = set(), []
    for s in out:
        base, n = s, 2
        while s in used:
            s = f"{base}-{n}"
            n += 1
        used.add(s)
        final.append(s)
    return final


def extract_one(pdf: Path, slug: str, out_dir: Path, formats: str, pages: str | None,
                timeout: int, allow_empty: bool) -> dict:
    raw_dir = out_dir / "_raw" / slug
    if raw_dir.exists():
        shutil.rmtree(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    cmd = [str(ODL), str(pdf), "-f", formats, "-o", str(raw_dir), "-q"]
    if pages:
        cmd += ["--pages", pages]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, timeout=timeout)
        rc, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        rc, stdout, stderr = 124, "", f"timeout after {timeout}s"
    except OSError as exc:
        rc, stdout, stderr = 127, "", str(exc)

    error = None
    if rc != 0:
        # SKILL.md 诊断规则：quiet 会隐藏原因，失败时去掉 -q 重跑一次抓取真实报错
        retry = [x for x in cmd if x != "-q"]
        try:
            again = subprocess.run(retry, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, timeout=timeout)
            detail = (again.stdout + "\n" + again.stderr).strip()
        except Exception as exc:  # noqa: BLE001 - 诊断信息，不掩盖原始退出码
            detail = f"{stderr.strip()}\n(retry failed: {exc})"
        error = detail[-1500:] or f"ODL exited with code {rc}"

    result = {
        "input": str(pdf),
        "slug": slug,
        "returncode": rc,
        "outputs": {},
        "pages": "unknown",
        "text_elements": 0,
        "tables": 0,
        "images": 0,
        "has_text": False,
        "ok": False,
    }
    if rc != 0:
        result["error"] = error
        shutil.rmtree(raw_dir, ignore_errors=True)
        return result

    format_list = [f.strip().lower() for f in formats.split(",") if f.strip()]
    produced = list(raw_dir.iterdir()) if raw_dir.exists() else []
    # ODL 的输出文件名以输入 stem 命名；按扩展名找到对应文件，避免硬编码命名细节
    for fmt in format_list:
        suffix = FORMAT_SUFFIX.get(fmt)
        if not suffix:
            continue
        candidates = [x for x in produced if x.is_file() and x.suffix.lower() == suffix]
        if not candidates:
            result.setdefault("warnings", []).append(f"missing output format: {fmt}")
            continue
        dest_dir = out_dir / fmt
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{slug}{suffix}"
        shutil.copy2(candidates[0], dest)
        result["outputs"][fmt] = str(dest)

    json_path = Path(result["outputs"]["json"]) if "json" in result["outputs"] else None
    if json_path and json_path.exists():
        try:
            summary = summarize_json(json_path)
            result.update(summary)
            result["has_text"] = summary["text_elements"] > 0
        except (OSError, json.JSONDecodeError) as exc:
            result["warnings"] = result.get("warnings", []) + [f"invalid json: {exc}"]

    md_path = Path(result["outputs"]["markdown"]) if "markdown" in result["outputs"] else None
    if md_path and md_path.exists():
        md_chars = len(md_path.read_text(encoding="utf-8", errors="replace").strip())
        result["markdown_chars"] = md_chars
        if json_path is None:
            result["has_text"] = md_chars > 0

    if result["has_text"]:
        result["ok"] = True
    elif allow_empty:
        result["ok"] = True
        result["warnings"] = result.get("warnings", []) + ["no text detected (allowed by --allow-empty-text)"]
    else:
        result["error"] = ("no text detected: PDF may be scanned/image-only; "
                           "consult integrations/odl-pdf/SKILL.md (OCR / hybrid backend)")
    shutil.rmtree(raw_dir, ignore_errors=True)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="用内置 OpenDataLoader PDF 批量提取 PDF → JSON/Markdown")
    ap.add_argument("inputs", nargs="+", help="PDF 文件或目录（目录递归查找 *.pdf）")
    ap.add_argument("--out-dir", required=True, help="输出目录（json/、markdown/、manifest.json）")
    ap.add_argument("--formats", default="json,markdown", help="逗号分隔：json,markdown,html,text,pdf")
    ap.add_argument("--pages", default=None, help="只提取指定页（传给 ODL --pages，例如 1-3）")
    ap.add_argument("--workers", type=int, default=1, help="并行处理的 PDF 数（默认 1，低内存用 1）")
    ap.add_argument("--timeout", type=int, default=300, help="单个 PDF 的超时秒数")
    ap.add_argument("--allow-empty-text", action="store_true", help="没有文本也视为成功（只导图片时使用）")
    args = ap.parse_args(argv)

    if not ODL.exists():
        print(f"找不到内置 ODL 包装器：{ODL}", file=sys.stderr)
        return 2
    probe = subprocess.run([str(ODL), "--help"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if probe.returncode != 0:
        print("内置 opendataloader-pdf 当前不可用。请运行 "
              f"{ODL.parent / 'ensure_cli.sh'} 或查看 integrations/odl-pdf/SKILL.md。\n"
              f"详情：{probe.stderr.strip()[-500:]}", file=sys.stderr)
        return 2

    pdfs = expand_inputs(args.inputs)
    slugs = unique_slugs(pdfs)
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    def job(pair):
        pdf, slug = pair
        return extract_one(pdf, slug, out_dir, args.formats, args.pages,
                           args.timeout, args.allow_empty_text)

    if args.workers and args.workers > 1:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            results = list(ex.map(job, zip(pdfs, slugs)))
    else:
        results = [job(pair) for pair in zip(pdfs, slugs)]

    manifest = {
        "tool": "sci-research-beta/pdf_extract + odl-pdf",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "out_dir": str(out_dir),
        "formats": args.formats,
        "pages": args.pages,
        "input_count": len(pdfs),
        "ok_count": sum(1 for r in results if r["ok"]),
        "failed_count": sum(1 for r in results if not r["ok"]),
        "results": results,
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    raw_root = out_dir / "_raw"
    if raw_root.exists() and not any(raw_root.iterdir()):
        raw_root.rmdir()

    for r in results:
        status = "OK" if r["ok"] else "FAIL"
        details = []
        if r.get("text_elements"):
            details.append(f"text_elements={r['text_elements']}")
        if r.get("markdown_chars"):
            details.append(f"md_chars={r['markdown_chars']}")
        if r.get("tables"):
            details.append(f"tables={r['tables']}")
        extra = (" (" + ", ".join(details) + ")") if details else ""
        print(f"[{status}] {r['input']} -> {r['slug']}{extra}")
        if not r["ok"] and r.get("error"):
            print(f"       {r['error'].splitlines()[-1]}", file=sys.stderr)
    print(f"manifest: {manifest_path}")
    return 0 if manifest["failed_count"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
