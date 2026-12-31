#!/usr/bin/env python3
"""bootstrap.py — 调用前的环境自检与依赖安装（sci-research-beta v4.1）。

用法
----
    python3 bootstrap.py                 # 只检查，打印表格与修复命令
    python3 bootstrap.py --install       # 检查 + 自动 pip 安装缺失的 Python 包
    python3 bootstrap.py --system        # 额外打印/执行系统包安装命令（Linux/macOS）
    python3 bootstrap.py --models        # 下载可选的多语 ONNX 模型与 tokenizer
    python3 bootstrap.py --build-embeddings   # 用已下载模型重建 term_embeddings.npz
    python3 bootstrap.py --json out.json # 机器可读报告

分级
----
core     : Python>=3.10、requests —— 缺了无法检索
report   : XeLaTeX + ctex、poppler(pdftoppm)、PyMuPDF、TikZ 宏包、中文字体 —— 缺了无法出 PDF/图
pdf      : Java 11+、内置 integrations/odl-pdf/ —— 缺了 PDF 识别不可用
local    : 内置 integrations/sag2/ —— 缺了本地多跳检索不可用
optional : numpy / onnxruntime / tokenizers / pdfplumber / opencc —— 缺了只降级

退出码：0 = core 齐全（默认）；1 = core 缺失；加 --strict 时 report 缺失也返回 1。
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable or "python3"

LATEX_PACKAGES = [
    ("ctex.sty", "texlive-lang-chinese / mactex"),
    ("tikz.sty", "texlive-pictures"),
    ("pgfplots.sty", "texlive-pictures"),
    ("booktabs.sty", "texlive-latex-extra"),
    ("longtable.sty", "texlive-latex-recommended"),
    ("tcolorbox.sty", "texlive-latex-extra"),
    ("caption.sty", "texlive-latex-recommended"),
    ("enumitem.sty", "texlive-latex-extra"),
    ("fancyhdr.sty", "texlive-latex-recommended"),
    ("fontspec.sty", "texlive-xetex"),
    ("geometry.sty", "texlive-latex-base"),
    ("xcolor.sty", "texlive-latex-recommended"),
    ("hyperref.sty", "texlive-latex-base"),
]

PY_PACKAGES = [
    # (import name, pip name, tier, purpose)
    ("requests", "requests", "core", "多源检索（PubMed/OpenAlex/Crossref…）"),
    ("fitz", "pymupdf", "report", "TikZ 几何检查、PDF 页面渲染"),
    ("pdfplumber", "pdfplumber", "optional", "PDF 表格抽取（证据录入）"),
    ("numpy", "numpy", "optional", "多语词向量、统计与绘图"),
    ("onnxruntime", "onnxruntime", "optional", "多语 OOV 语义回退"),
    ("tokenizers", "tokenizers", "optional", "ONNX 分词"),
    ("opencc", "opencc", "optional", "简繁转换"),
]

MODEL_REPO = "Xenova/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_DIR = HERE / "multilingual" / "models" / "paraphrase-multilingual-MiniLM-L12-v2"
MODEL_FILES = [
    ("tokenizer.json", f"https://huggingface.co/{MODEL_REPO}/resolve/main/tokenizer.json"),
    ("onnx/model_quantized.onnx",
     f"https://huggingface.co/{MODEL_REPO}/resolve/main/onnx/model_quantized.onnx"),
]

OK, MISS, WARN = "OK", "MISSING", "WARN"


def run(cmd: list[str], timeout: int = 20) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
        return p.returncode, p.stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)


def check_python() -> list[dict]:
    out = []
    major, minor = sys.version_info[:2]
    ok = (major, minor) >= (3, 10)
    out.append({"tier": "core", "name": "Python >= 3.10", "status": OK if ok else MISS,
                "detail": f"{major}.{minor}.{sys.version_info[2]}", "fix": "安装 Python 3.10+"})
    return out


def check_py_packages() -> tuple[list[dict], list[str]]:
    import importlib.util
    rows, missing = [], []
    for mod, pip_name, tier, purpose in PY_PACKAGES:
        found = importlib.util.find_spec(mod) is not None
        if found:
            status, detail = OK, "已安装"
            if mod == "fitz":  # PyMuPDF 新旧导入名
                detail = "已安装（PyMuPDF）"
        else:
            status, detail = (MISS if tier != "optional" else WARN), "未安装"
            missing.append(pip_name)
        rows.append({"tier": tier, "name": f"python:{pip_name}", "status": status,
                     "detail": f"{detail}（{purpose}）", "fix": f"{PY} -m pip install --user {pip_name}"})
    return rows, missing


def check_binaries() -> list[dict]:
    rows = []
    for name, tier, purpose in [
        ("xelatex", "report", "LaTeX → PDF（中文用 ctex）"),
        ("pdftoppm", "report", "PDF 逐页渲染，目检图与版面"),
        ("fc-list", "optional", "检查中文字体"),
        ("tlmgr", "optional", "安装缺失的 LaTeX 宏包"),
    ]:
        path = shutil.which(name)
        rows.append({"tier": tier, "name": f"bin:{name}", "status": OK if path else (MISS if tier == "report" else WARN),
                     "detail": path or "未找到", "fix": {
                         "xelatex": "apt install texlive-xetex texlive-lang-chinese  # 或安装 MacTeX/TeX Live",
                         "pdftoppm": "apt install poppler-utils  # macOS: brew install poppler",
                         "fc-list": "apt install fontconfig",
                         "tlmgr": "随 TeX Live 安装",
                     }[name]})
    return rows


def check_integrations() -> list[dict]:
    """v4.1-beta 内置扩展：PDF 结构化提取（odl-pdf）与本地多跳检索（SAG2）。

    缺失只降级相应扩展能力，不影响 v4 的检索/文献库/成稿主流程；
    修复脚本随技能打包，不在自检阶段自动改环境。
    """
    rows = []
    java = shutil.which("java")
    if java:
        rc, out = run(["java", "-version"], timeout=10)
        first = (out or "").splitlines()[0] if out else "java 可用"
        rows.append({"tier": "pdf", "name": "bin:java", "status": OK if rc == 0 else WARN,
                     "detail": first, "fix": "安装 Java 11+ 并加入 PATH"})
    else:
        rows.append({"tier": "pdf", "name": "bin:java", "status": MISS, "detail": "未找到 java",
                     "fix": "安装 Java 11+（OpenDataLoader PDF 运行时依赖）"})

    odl = HERE / "integrations" / "odl-pdf" / "scripts" / "odl"
    if odl.exists():
        rc, out = run([str(odl), "--help"], timeout=20)
        ok = rc == 0
        detail = "内置 odl-pdf 可用" if ok else (out or "调用失败").splitlines()[-1][:120]
    else:
        ok, detail = False, "缺少 integrations/odl-pdf/scripts/odl"
    rows.append({"tier": "pdf", "name": "ext:odl-pdf", "status": OK if ok else MISS,
                 "detail": detail,
                 "fix": f"bash {HERE / 'integrations/odl-pdf/scripts/ensure_cli.sh'}"})

    sag2 = HERE / "integrations" / "sag2" / "scripts" / "sag2"
    if sag2.exists():
        rc, out = run([str(sag2), "--help"], timeout=20)
        ok = rc == 0
        detail = "内置 sag2-cli 可用" if ok else (out or "调用失败").splitlines()[-1][:120]
    else:
        ok, detail = False, "缺少 integrations/sag2/scripts/sag2"
    rows.append({"tier": "local", "name": "ext:sag2", "status": OK if ok else MISS,
                 "detail": detail,
                 "fix": f"bash {HERE / 'integrations/sag2/scripts/ensure_cli.sh'}"})
    return rows


def check_latex_packages() -> list[dict]:
    rows = []
    if not shutil.which("xelatex"):
        return rows
    for pkg, hint in LATEX_PACKAGES:
        rc, out = run(["kpsewhich", pkg]) if shutil.which("kpsewhich") else (127, "")
        found = rc == 0 and bool(out)
        rows.append({"tier": "report", "name": f"tex:{pkg}", "status": OK if found else MISS,
                     "detail": out if found else "kpsewhich 未找到",
                     "fix": f"tlmgr install 对应宏包，或 apt install {hint}"})
    return rows


def check_fonts() -> list[dict]:
    if not shutil.which("fc-list"):
        return [{"tier": "report", "name": "fonts:CJK", "status": WARN, "detail": "无 fc-list，跳过",
                 "fix": "安装 fontconfig 后重试"}]
    rc, out = run(["fc-list", ":lang=zh", "family"])
    families = {line.split(",")[0].strip() for line in out.splitlines() if line.strip()}
    need = {"Noto Serif CJK SC": "Noto Serif CJK SC", "Noto Sans CJK SC": "Noto Sans CJK SC"}
    rows = []
    for label, fam in need.items():
        hit = any(fam.lower() in f.lower() for f in families)
        rows.append({"tier": "report", "name": f"font:{label}", "status": OK if hit else WARN,
                     "detail": "已安装" if hit else f"未找到（已发现 {len(families)} 个中文字体族）",
                     "fix": "apt install fonts-noto-cjk  # macOS: brew install --cask font-noto-serif-cjk-sc"})
    return rows


def install_pip(packages: list[str]) -> int:
    if not packages:
        print("没有缺失的 Python 包。")
        return 0
    print(f"安装 Python 包：{', '.join(packages)}")
    rc, out = run([PY, "-m", "pip", "install", "--user", "--upgrade", *packages], timeout=600)
    print(out[-2000:])
    return rc


def system_commands() -> list[str]:
    sysname = platform.system()
    if sysname == "Linux":
        return [
            "sudo apt-get update",
            "sudo apt-get install -y texlive-xetex texlive-lang-chinese texlive-latex-extra texlive-pictures poppler-utils fonts-noto-cjk",
        ]
    if sysname == "Darwin":
        return ["brew install --cask mactex-no-gui", "brew install poppler",
                "brew install --cask font-noto-serif-cjk-sc font-noto-sans-cjk-sc"]
    return ["Windows：安装 TeX Live（含 ctex）、MiKTeX 或 TinyTeX；安装 Poppler 并加入 PATH；安装 Noto CJK 字体"]


def download_models(force: bool = False) -> int:
    import urllib.request
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    rc_all = 0
    for rel, url in MODEL_FILES:
        dest = MODEL_DIR / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and not force and dest.stat().st_size > 0:
            print(f"已存在，跳过：{dest}（{dest.stat().st_size/1e6:.1f} MB）")
            continue
        print(f"下载 {rel} …")
        try:
            with urllib.request.urlopen(url, timeout=120) as r, open(dest, "wb") as f:
                shutil.copyfileobj(r, f)
            print(f"  完成：{dest}（{dest.stat().st_size/1e6:.1f} MB）")
        except Exception as e:  # 网络失败不致命
            print(f"  失败：{e}\n  可手动下载：{url}")
            rc_all = 1
    return rc_all


def build_embeddings() -> int:
    script = HERE / "tools" / "lexicon_build" / "build_embeddings.py"
    if not script.exists():
        print(f"缺少脚本：{script}")
        return 1
    rc, out = run([PY, str(script)], timeout=3600)
    print(out[-2000:])
    return rc


def render(rows: list[dict]) -> None:
    width = max(len(r["name"]) for r in rows) + 2
    print(f"{'组件'.ljust(width)} {'级别':10s} {'状态':8s} 说明")
    print("-" * (width + 60))
    for r in rows:
        print(f"{r['name'].ljust(width)} {r['tier']:10s} {r['status']:8s} {r['detail'][:80]}")
    bad = [r for r in rows if r["status"] == MISS]
    if bad:
        print("\n修复建议：")
        for r in bad:
            print(f"  - {r['name']}: {r['fix']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="sci-research 环境自检与依赖安装")
    ap.add_argument("--install", action="store_true", help="自动 pip 安装缺失的 Python 包")
    ap.add_argument("--system", action="store_true", help="打印（root 下执行）系统包安装命令")
    ap.add_argument("--models", action="store_true", help="下载可选多语 ONNX 模型与 tokenizer")
    ap.add_argument("--build-embeddings", action="store_true", help="重建 term_embeddings.npz")
    ap.add_argument("--json", default=None, help="把报告写入 JSON")
    ap.add_argument("--strict", action="store_true", help="report 级依赖缺失也返回 1")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    rows = check_python()
    py_rows, missing = check_py_packages()
    rows += py_rows
    rows += check_binaries()
    rows += check_integrations()
    rows += check_latex_packages()
    rows += check_fonts()

    if args.install and missing:
        install_pip(missing)
        # 重新检测
        rows = check_python()
        rows += check_py_packages()[0]
        rows += check_binaries() + check_integrations() + check_latex_packages() + check_fonts()

    if not args.quiet:
        print(f"sci-research 环境自检 — {platform.system()} / Python {platform.python_version()}\n")
        render(rows)

    core_bad = [r for r in rows if r["tier"] == "core" and r["status"] == MISS]
    report_bad = [r for r in rows if r["tier"] == "report" and r["status"] == MISS]
    pdf_bad = [r for r in rows if r["tier"] == "pdf" and r["status"] == MISS]
    local_bad = [r for r in rows if r["tier"] == "local" and r["status"] == MISS]

    if args.system:
        print("\n系统依赖安装命令：")
        for cmd in system_commands():
            print("  " + cmd)
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            for cmd in system_commands():
                if cmd.startswith("sudo "):
                    print(f"（root 环境，执行）{cmd}")
                    run(cmd.split(), timeout=1800)

    rc = 0
    if args.models:
        rc |= download_models()
    if args.build_embeddings:
        rc |= build_embeddings()

    if args.json:
        Path(args.json).write_text(json.dumps(
            {"platform": platform.platform(), "python": platform.python_version(),
             "checks": rows, "core_missing": [r["name"] for r in core_bad],
             "report_missing": [r["name"] for r in report_bad],
             "pdf_missing": [r["name"] for r in pdf_bad],
             "local_search_missing": [r["name"] for r in local_bad]},
            ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n报告已写入 {args.json}")

    print("\n结论：", end="")
    if core_bad:
        print(f"核心依赖缺失（{', '.join(r['name'] for r in core_bad)}）→ 检索不可用。")
        return 1
    if report_bad:
        print(f"检索可用；成稿/出图缺 {len(report_bad)} 项（见上），可先只做检索与文献库。")
        return 1 if (args.strict or rc) else 0
    ext_bad = pdf_bad + local_bad
    if ext_bad:
        print(f"检索与成稿可用；PDF 解析/多跳检索扩展缺 {len(ext_bad)} 项"
              f"（{', '.join(r['name'] for r in ext_bad)}），按上方 fix 补齐即可。")
        return rc
    print("检索、成稿、PDF 解析与多跳检索环境齐全。")
    return rc


if __name__ == "__main__":
    sys.exit(main())