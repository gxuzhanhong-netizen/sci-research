#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_env.py — 检查 TikZ 渲染环境（LaTeX 引擎 / pdf 转图工具）。"""
import shutil
import sys
from pathlib import Path

TOOLS = {
    "xelatex": "TeX 引擎（推荐，中文友好）",
    "lualatex": "TeX 引擎（备选）",
    "pdflatex": "TeX 引擎（备选，中文需 xelatex）",
    "pdftoppm": "PDF → PNG（poppler）",
    "pdftocairo": "PDF → SVG（poppler）",
    "dvisvgm": "PDF → SVG（备选）",
    "magick": "ImageMagick（备选转换）",
}


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print("Python:", sys.executable, sys.version.split()[0])
    print("技能目录:", Path(__file__).resolve().parent.parent)
    missing = []
    for name, desc in TOOLS.items():
        p = shutil.which(name)
        print(f"{'OK ' if p else '-- '} {name:11s} {desc} {('→ ' + p) if p else ''}")
        if not p and name in ("xelatex", "pdftoppm"):
            missing.append(name)
    if not shutil.which("xelatex") and not shutil.which("lualatex") and not shutil.which("pdflatex"):
        print("\n[!] 没有任何 LaTeX 引擎：请安装 TeX 发行版（Windows: MiKTeX / TeX Live；Linux: texlive-xetex）。")
        return 1
    if missing:
        print("\n[!] 缺少关键工具：", ", ".join(missing))
        return 1
    print("\n环境就绪，可以渲染。")
    return 0


if __name__ == "__main__":
    sys.exit(main())