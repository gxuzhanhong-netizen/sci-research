#!/usr/bin/env python3
"""report_plan.py — 把“报告要引用多少篇文献”换算成可执行的检索与写作预算。

为什么需要它
------------
用户说“写一份引用 200 篇的报告”时，真正要定的是三件事：
  1. 检索阶段要捞多少候选（核心相关目标 `--target`），否则写到一半会发现可用文献不够；
  2. 正文规模（字数、章节、图表数），否则 200 篇引用会写成 200 条流水账；
  3. 人工核验的工作量（分几批读、每批多少条），否则引用可靠性无法保证。

用法
----
    python3 report_plan.py --cites 200 --genre review
    python3 report_plan.py --cites 70  --genre brief --json plan.json
    python3 report_plan.py --cites 1000 --genre monograph

输出：检索目标、候选池、精读队列、字数区间、章节数、图数、核验批次、预计耗时，
以及可直接复制的下一步命令。
"""
from __future__ import annotations

import argparse
import json
import math
import sys

GENRES = {
    # 每篇引用对应字数 / 每篇引用需要多少候选 / 每个小节承载多少引用
    "brief":     {"label": "研究简报 / 快评", "words_per_cite": 70,  "candidates_per_cite": 10, "cites_per_section": 20},
    "report":    {"label": "技术报告",         "words_per_cite": 95,  "candidates_per_cite": 9,  "cites_per_section": 18},
    "review":    {"label": "综述",             "words_per_cite": 130, "candidates_per_cite": 8,  "cites_per_section": 25},
    "monograph": {"label": "专著 / 长报告",     "words_per_cite": 220, "candidates_per_cite": 6,  "cites_per_section": 12},
}


def plan(cites: int, genre: str, language: str = "zh") -> dict:
    g = GENRES[genre]
    pool = math.ceil(cites * g["candidates_per_cite"])
    target = max(1000, int(math.ceil(pool / 100.0)) * 100)
    words = cites * g["words_per_cite"]
    sections = max(3, round(cites / g["cites_per_section"]))
    reading = math.ceil(cites * 1.6)
    batches = math.ceil(reading / 40)
    figures = max(2, round(sections * 0.8))
    # 实测：1000 目标约 150 s（多源、无缓存）；线性外推并留 30% 余量
    seconds = int(target / 1000 * 150 * 1.3)
    warnings = []
    if cites < 10:
        warnings.append("引用少于 10 篇：通常不需要独立文献库与报告流水线，建议直接回答。")
    if cites > 600:
        warnings.append("引用超过 600 篇：建议拆成 2–3 次检索（不同子问题）分别入库，再统一导出，避免单次超时。")
    if target > 6000:
        warnings.append(f"检索目标 {target} 篇较大：把 --timeout 提到 600 s 以上，或按年份/子主题分段检索。")
    if genre == "monograph" and cites < 120:
        warnings.append("专著体裁但引用偏少：专著通常 150 篇以上，或改为 review。")
    return {
        "cites": cites,
        "genre": genre,
        "genre_label": g["label"],
        "language": language,
        "retrieval_target": target,
        "candidate_pool": pool,
        "reading_queue": reading,
        "verification_batches": batches,
        "words": {"min": int(words * 0.75), "target": words, "max": int(words * 1.3)},
        "sections": sections,
        "figures": figures,
        "est_retrieval_seconds": seconds,
        "warnings": warnings,
        "next_commands": [
            f'python3 bootstrap.py --install',
            f'python3 sci_research.py "<你的检索式>" --target {target} --out-dir results/run1',
            f'python3 library.py ingest results/run1/results.json --run-id run1',
            f'python3 library.py html --out library/library.html',
            f'python3 library.py export --out library/refs.bib --format bib --status keep',
        ],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="引用篇数 → 检索与写作预算")
    ap.add_argument("--cites", type=int, required=True, help="报告计划引用的文献篇数")
    ap.add_argument("--genre", default="review", choices=list(GENRES))
    ap.add_argument("--language", default="zh", choices=["zh", "en"])
    ap.add_argument("--json", default=None, help="写入 JSON 路径")
    args = ap.parse_args(argv)

    p = plan(args.cites, args.genre, args.language)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False, indent=1)

    print(f"体裁：{p['genre_label']}    计划引用：{p['cites']} 篇    语言：{p['language']}")
    print(f"检索目标（核心相关）：{p['retrieval_target']} 篇   （候选池约 {p['candidate_pool']} 篇）")
    print(f"精读队列：{p['reading_queue']} 篇，分 {p['verification_batches']} 批（每批 40 条）")
    print(f"正文规模：{p['words']['min']:,}–{p['words']['max']:,} 字（目标 {p['words']['target']:,}）")
    print(f"章节：约 {p['sections']} 节    图表：约 {p['figures']} 幅")
    print(f"预计检索耗时：约 {p['est_retrieval_seconds']} 秒")
    for w in p["warnings"]:
        print(f"⚠ {w}")
    print("\n下一步：")
    for c in p["next_commands"]:
        print("  " + c)
    return 0


if __name__ == "__main__":
    sys.exit(main())