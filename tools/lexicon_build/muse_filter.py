#!/usr/bin/env python3
"""Filter MUSE bilingual dictionaries (top-10k word pairs per language) down to academic terms:
keep only pairs whose English side is in the academic English vocabulary.

Output: raw/muse_academic.json  {lang: {foreign_word: english_word}}
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "multilingual"
RAW = HERE / "raw"
TARGET_LANGS = ["zh", "ru", "de", "fr", "es", "pt", "it", "ja", "ko", "ar",
                "pl", "tr", "id", "nl", "uk"]
STOP = set("""a an the of in on at to for with from by as is are was were be been being and or not no
this that these those it its their our we i you he she they them his her my your me us do does did
have has had will would can could should may might must shall about into over under between through
during per via than then also very more most less least many much some any all each every other
such only just here there when where why how what which who whom whose out up down off again
further once because while both few own same so too s t don now new one two three first second
time year years day days way ways thing things people man men woman women child children world life
good bad big small long little old great different important next early young large high low
number part place case group problem fact hand right left eye eyes head face home house room
work works working use used using make made making take taken taking get got getting go going went
come came coming see saw seen look looked looking give gave given find found think thought know knew
want wanted say said tell told ask asked need needed try tried call called keep kept let put
""".split())
WORD_RE = re.compile(r"^[^\s]+(?:\s[^\s]+)?$")


def main():
    vocab_path = Path(sys.argv[1]) if len(sys.argv) > 1 else RAW / "academic_en_vocab.json"
    vocab = set(x.lower() for x in json.loads(vocab_path.read_text(encoding="utf-8")))
    print(f"vocab size: {len(vocab)}", flush=True)
    out = {}
    for lang in TARGET_LANGS:
        p = RAW / "muse" / f"{lang}-en.txt"
        if not p.exists():
            continue
        pairs = {}
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.strip().split("\t") if "\t" in line else line.strip().split(" ")
            if len(parts) < 2:
                continue
            fw, en = parts[0].strip(), parts[1].strip().lower()
            if not fw or not en or en in STOP or len(en) < 3 and not en.isupper():
                continue
            if en in vocab and (en.isalpha() or " " in en or "-" in en):
                pairs.setdefault(fw, en)
        out[lang] = pairs
        print(f"  {lang}: {len(pairs)} pairs kept", flush=True)
    dest = RAW / "muse_academic.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    print("DONE ->", dest, flush=True)


if __name__ == "__main__":
    main()