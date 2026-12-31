#!/usr/bin/env python3
"""Precompute multilingual embeddings for canonical English terms of the lexicon.

Output: multilingual/embeddings/term_embeddings.npz  (terms: str array, vectors: float16 [N,384])
"""
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[2] / "multilingual"
SKILL = HERE.parent
sys.path.insert(0, str(SKILL))

import sci_multilingual as ml  # noqa: E402


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    p = HERE / "lexicon.json.gz"
    if not p.exists():
        p = HERE / "lexicon.json"
    opener = gzip.open if p.suffix == ".gz" else open
    with opener(p, "rt", encoding="utf-8") as f:
        doc = json.load(f)
    terms = doc["terms"]
    if limit:
        terms = terms[:limit]
    names = [t["en"] for t in terms]
    print(f"embedding {len(names)} canonical terms ...", flush=True)
    t0 = time.time()
    vecs = ml.embed_texts(names, batch_size=64)
    dt = time.time() - t0
    out = HERE / "embeddings"
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "term_embeddings.npz",
                        terms=np.array(names),
                        vectors=vecs.astype(np.float16))
    sz = (out / "term_embeddings.npz").stat().st_size / 1e6
    print(f"DONE: {len(names)} terms, {dt:.1f}s ({len(names)/max(dt,1e-6):.0f} terms/s), file {sz:.1f} MB", flush=True)


if __name__ == "__main__":
    main()