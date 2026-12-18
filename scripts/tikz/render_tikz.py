#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_tikz.py — 把 TikZ .tex 文件编译为 PDF / PNG / SVG（跨平台，豆包适配版）。

支持：
  * 完整 LaTeX 文档（含 \\documentclass）——原样编译；
  * 只写 \\begin{tikzpicture}...\\end{tikzpicture}（及 \\usetikzlibrary 等）片段——自动包进 standalone 文档，中文自动加 ctex。

用法：
  python render_tikz.py figure.tex                     # 默认输出 figure.pdf / figure.png(300dpi) / figure.svg
  python render_tikz.py figure.tex --dpi 600           # 更高分辨率 PNG
  python render_tikz.py figure.tex --outdir out        # 输出到指定目录
  python render_tikz.py figure.tex --engine pdflatex   # 指定引擎（auto/xelatex/pdflatex/lualatex）
  python render_tikz.py figure.tex --no-svg            # 只要 PDF+PNG
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]")


def run(cmd, cwd=None):
    p = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def read_text(p: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return p.read_text(encoding=enc)
        except Exception:
            continue
    return p.read_text(encoding="utf-8", errors="replace")


def wrap_partial(src: str, engine: str) -> str:
    """把不含 \\documentclass 的片段包成 standalone 文档。"""
    pre, body = [], []
    for line in src.splitlines():
        s = line.strip()
        if s.startswith(("\\usetikzlibrary", "\\usepackage", "\\usepgfplotslibrary",
                         "\\pgfplotsset", "\\usepgfplotslibrary", "\\definecolor")):
            pre.append(line)
        else:
            body.append(line)
    head = ["\\documentclass[tikz,border=6pt]{standalone}",
            "\\usepackage{amsmath,amssymb}"]
    if CJK_RE.search(src):
        if engine == "xelatex":
            head.append("\\usepackage{ctex}")
        else:
            print("[警告] 检测到中文但引擎是 %s，中文可能无法渲染；建议用 xelatex。" % engine,
                  file=sys.stderr)
    doc = "\n".join(head + pre) + "\n\\begin{document}\n" + "\n".join(body) + "\n\\end{document}\n"
    return doc


def pick_engine(user: str) -> str:
    if user != "auto":
        return user
    for e in ("xelatex", "lualatex", "pdflatex"):
        if shutil.which(e):
            return e
    return "xelatex"


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="Compile TikZ .tex to PDF/PNG/SVG")
    ap.add_argument("tex")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--engine", default="auto", choices=["auto", "xelatex", "pdflatex", "lualatex"])
    ap.add_argument("--outdir", default="")
    ap.add_argument("--no-pdf", action="store_true")
    ap.add_argument("--no-png", action="store_true")
    ap.add_argument("--no-svg", action="store_true")
    args = ap.parse_args()

    tex = Path(args.tex).resolve()
    if not tex.exists():
        print("找不到 tex 文件: %s" % tex)
        return 2

    engine = pick_engine(args.engine)
    if not shutil.which(engine):
        print("找不到 LaTeX 引擎 %s。请安装 TeX 发行版（Windows: MiKTeX/TeX Live，Linux: texlive-xetex）。" % engine)
        return 2

    outdir = Path(args.outdir).resolve() if args.outdir else tex.parent
    outdir.mkdir(parents=True, exist_ok=True)
    stem = tex.stem

    raw = read_text(tex)
    full = "\\documentclass" in raw
    wrapped = False
    work_tex = tex
    tmpdir = None
    if not full:
        wrapped_src = wrap_partial(raw, engine)
        tmpdir = Path(tempfile.mkdtemp(prefix="tikz_render_"))
        work_tex = tmpdir / (stem + ".tex")
        work_tex.write_text(wrapped_src, encoding="utf-8")
        wrapped = True
        compile_cwd = tmpdir
    else:
        compile_cwd = tex.parent

    # 编译
    rc, out = run([engine, "-interaction=nonstopmode", "-halt-on-error",
                   "-file-line-error", work_tex.name], cwd=compile_cwd)
    pdf_path = work_tex.with_suffix(".pdf")
    log_path = work_tex.with_suffix(".log")
    if rc != 0 or not pdf_path.exists():
        print("编译失败（%s）。日志摘录：" % engine)
        errlines = [l for l in out.splitlines() if l.startswith(("!", "./", "! "))][:8]
        print("\n".join(errlines) if errlines else out[-1500:])
        if log_path.exists():
            try:
                lt = log_path.read_text(encoding="utf-8", errors="replace")
                i = lt.find("\n!")
                if i >= 0:
                    print("--- log ---\n" + lt[i:i + 800])
            except Exception:
                pass
        if tmpdir:
            print("临时目录保留在:", tmpdir)
        return 1

    # 检查字体缺字
    if log_path.exists():
        lt = log_path.read_text(encoding="utf-8", errors="replace")
        mc = lt.count("Missing character")
        if mc:
            print("[警告] 日志中有 %d 条 Missing character（字体缺字，常见于中文）——请检查日志。" % mc,
                  file=sys.stderr)

    # 复制 PDF
    final_pdf = outdir / (stem + ".pdf")
    if final_pdf.resolve() != pdf_path.resolve():
        shutil.copyfile(pdf_path, final_pdf)

    # PNG
    final_png = outdir / (stem + ".png")
    if not args.no_png:
        pdftoppm = shutil.which("pdftoppm")
        if pdftoppm:
            rc2, out2 = run([pdftoppm, "-png", "-r", str(args.dpi), "-singlefile",
                             str(final_pdf), str(final_png.with_suffix(""))])
            if rc2 != 0 or not final_png.exists():
                print("[警告] pdftoppm 失败: " + out2[-300:], file=sys.stderr)
        elif shutil.which("magick"):
            run(["magick", "-density", str(args.dpi), str(final_pdf), str(final_png)])
        else:
            print("[警告] 未找到 pdftoppm / magick，无法导出 PNG。", file=sys.stderr)

    # SVG
    final_svg = outdir / (stem + ".svg")
    if not args.no_svg:
        ok = False
        if shutil.which("pdftocairo"):
            rc3, _ = run(["pdftocairo", "-svg", str(final_pdf), str(final_svg)])
            ok = rc3 == 0 and final_svg.exists()
        if not ok and shutil.which("dvisvgm"):
            rc3, _ = run(["dvisvgm", "--pdf", "--no-fonts", str(final_pdf), "-o", str(final_svg)])
            ok = rc3 == 0 and final_svg.exists()
        if not ok and shutil.which("magick"):
            rc3, _ = run(["magick", str(final_pdf), str(final_svg)])
            ok = rc3 == 0 and final_svg.exists()
        if not ok:
            print("[警告] 未能导出 SVG（缺 pdftocairo / dvisvgm）。", file=sys.stderr)

    print("OK")
    print("tex:", tex)
    print("pdf:", final_pdf if final_pdf.exists() else "(未生成)")
    print("png:", final_png if final_png.exists() else "(未生成)")
    print("svg:", final_svg if final_svg.exists() else "(未生成)")
    if wrapped and tmpdir:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())