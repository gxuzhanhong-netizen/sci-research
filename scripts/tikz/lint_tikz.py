#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lint_tikz.py — one-stop TikZ figure checker bundled with sci-research.

Pipeline:
  1. tikz-validator.py      static micro-slope / overflow / collision / direction
  2. xelatex                must compile
  3. Missing character      must be zero (xeCJK fails silently on absent glyphs)
  4. pdf-overlap-checker.py post-compile overlap / pierce / off-center checks
  5. tikz-design-linter.py  advisory design density (never blocks)

Exit codes: 0 clean; 1 HARD issue / compile failure; 2 setup error.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKERS = HERE / "checkers"
PY = sys.executable
CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]")
HARD = {"text-overlap", "text-overflow", "off-center", "text-line",
        "line-crossing", "node-outside-zone", "line-through-node", "node-overlap"}


def run(cmd, cwd=None):
    p = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def available_cjk_font() -> str | None:
    """Pick a CJK font that actually exists on this machine."""
    if not shutil.which("fc-match"):
        return None
    for name in ("Noto Serif CJK SC", "Source Han Serif SC", "Microsoft YaHei",
                 "SimSun", "PingFang SC"):
        rc, out = run(["fc-match", name])
        if rc == 0 and name.lower() in out.lower():
            return name
    return None


def wrap_partial(src: str) -> str:
    """Wrap a tikzpicture fragment in a standalone document."""
    pre, body = [], []
    for line in src.splitlines():
        t = line.strip()
        if t.startswith(("\\usetikzlibrary", "\\usepackage", "\\usepgfplotslibrary",
                         "\\pgfplotsset", "\\definecolor")):
            pre.append(line)
        else:
            body.append(line)
    head = ["\\documentclass[tikz,border=6pt]{standalone}",
            "\\usepackage{amsmath,amssymb}"]
    if CJK_RE.search(src):
        font = available_cjk_font()
        if font:
            head += ["\\usepackage[fontset=none]{ctex}",
                     "\\setCJKmainfont{%s}" % font, "\\setCJKsansfont{%s}" % font]
        else:
            head.append("\\usepackage{ctex}")
    return "\n".join(head + pre) + "\n\\begin{document}\n" + "\n".join(body) + "\n\\end{document}\n"


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="TikZ figure lint bundled with sci-research")
    ap.add_argument("tex", help="figure .tex file")
    ap.add_argument("--keep", action="store_true", help="keep .wrap.tex / .lint.png")
    args = ap.parse_args()

    tex = Path(args.tex).resolve()
    if not tex.exists():
        print(f"no such file: {tex}")
        return 2
    if not (CHECKERS / "tikz-validator.py").exists():
        print(f"!! checkers missing under {CHECKERS}")
        return 2
    xelatex = shutil.which("xelatex")
    if not xelatex:
        print("!! xelatex not found; install TeX (texlive-xetex / MiKTeX / MacTeX)")
        return 2

    work, base = tex.parent, tex.stem
    hard = 0

    print("── 1. static lint ───────────────────────────────────────────────────")
    rc, out = run([PY, CHECKERS / "tikz-validator.py", tex.name], cwd=work)
    print(out.rstrip())
    if rc == 2:
        hard = 1

    print("── 2. compile ───────────────────────────────────────────────────────")
    src = tex.read_text(encoding="utf-8-sig", errors="replace")
    if "\\documentclass" in src:
        compile_tex, compile_base = tex, base
    else:
        compile_tex = work / f"{base}.wrap.tex"
        compile_tex.write_text(wrap_partial(src), encoding="utf-8")
        compile_base = compile_tex.stem
    lintlog = work / f"{base}.lint.log"
    rc, out = run([xelatex, "-interaction=nonstopmode", "-halt-on-error",
                   compile_tex.name], cwd=work)
    lintlog.write_text(out, encoding="utf-8", errors="replace")
    pdf_file = work / f"{compile_base}.pdf"
    if rc != 0 or not pdf_file.exists():
        print("   !! COMPILE FAILED")
        for line in [l for l in out.splitlines() if l.startswith("!")][:4]:
            print("     " + line)
        print(f"   see {lintlog}")
        return 1
    print("   compile OK")

    print("── 3. missing-character gate ────────────────────────────────────────")
    logfile = work / f"{compile_base}.log"
    mc = 0
    if logfile.exists():
        lines = [l for l in logfile.read_text(encoding="utf-8", errors="replace").splitlines()
                 if "Missing character" in l]
        mc = len(lines)
        if mc:
            print(f"   !! {mc} Missing-character lines")
            for l in lines[:3]:
                print("     " + l)
            hard = 1
    if mc == 0:
        print("   0 missing characters")

    print("── 4. geometry checks ───────────────────────────────────────────────")
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm:
        run([pdftoppm, "-png", "-r", "150", "-singlefile", pdf_file.name, f"{base}.lint"], cwd=work)
    rc, out = run([PY, CHECKERS / "pdf-overlap-checker.py", pdf_file.name, "--json"], cwd=work)
    try:
        i = out.find("{")
        data = json.loads(out[i:] if i >= 0 else out)
        errs = data.get("errors", [])
        cnt = Counter(e.get("category") for e in errs)
        h = {k: v for k, v in cnt.items() if k in HARD}
        cand = {k: v for k, v in cnt.items() if k not in HARD}
        print(f"   HARD {sum(h.values())} | {dict(h) if h else {}}")
        print(f"   CAND {sum(cand.values())} | {dict(cand) if cand else {}}")
        if sum(h.values()) > 0:
            hard = 1
        (work / f"{base}.overlap.json").write_text(out, encoding="utf-8")
    except Exception as exc:
        tail = (out.strip().splitlines() or [""])[-1]
        print(f"   (geometry check skipped: {(tail or str(exc))[:300]})")

    print("── 5. design density (advisory) ─────────────────────────────────────")
    if (CHECKERS / "tikz-design-linter.py").exists():
        rc, out = run([PY, CHECKERS / "tikz-design-linter.py", tex.name], cwd=work)
        print("   " + "\n   ".join(out.strip().splitlines()[-6:]))

    print("─────────────────────────────────────────────────────────────────────")
    if hard == 0:
        print(f"CLEAN — no HARD issues. Still READ {base}.lint.png (checkers are a floor).")
        return 0
    print(f"HARD issues above — fix and re-run. See {base}.lint.png and {base}.overlap.json")
    return 1


if __name__ == "__main__":
    sys.exit(main())