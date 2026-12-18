#!/usr/bin/env python3
"""Multilingual terminology layer for sci-research (v3.0; evolved from sci-search v2.2).

Two cooperating components:
  1. A multilingual academic terminology lexicon (multilingual/lexicon.json.gz) built from
     Wikidata (MeSH / CAS / curated seed items), English Wiktionary translations and
     filtered MUSE bilingual dictionaries.  Maps Chinese / Russian / German / French /
     Spanish / Portuguese / Italian / Japanese / Korean / Arabic / Polish / Turkish /
     Indonesian / Dutch / Ukrainian terms to a single canonical English term.
  2. An optional multilingual sentence-embedding fallback (ONNX MiniLM, 50 languages) used
     when the lexicon cannot translate a query: the query is embedded and matched against
     precomputed canonical-term embeddings.

If lexicon / model files are missing every function degrades gracefully to a no-op.
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

_DIR = Path(__file__).resolve().parent / "multilingual"
_LEXICON_GZ = _DIR / "lexicon.json.gz"
_LEXICON_JSON = _DIR / "lexicon.json"
_MODEL_DIR = _DIR / "models" / "paraphrase-multilingual-MiniLM-L12-v2"
_ONNX_PATH = _MODEL_DIR / "onnx" / "model_quantized.onnx"
_TOKENIZER_PATH = _MODEL_DIR / "tokenizer.json"
_EMB_PATH = _DIR / "embeddings" / "term_embeddings.npz"

# Languages supported by the lexicon (canonical English excluded: identity)
LANGS = ["zh", "ru", "de", "fr", "es", "pt", "it", "ja", "ko", "ar",
         "pl", "tr", "id", "nl", "uk"]

CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
KANA_RE = re.compile(r"[\u3040-\u30ff]")
HANGUL_RE = re.compile(r"[\uac00-\ud7af]")
LATIN_RE = re.compile(r"[A-Za-zÀ-ÿĀ-ž0-9]")

CJK_STOPCHARS = set("的了在和中与及对为以等是有将把被从或之其于用把被所向跟同给让这那哪些个种样方式时")

LATIN_STOPWORDS = {
    "de": set("der die das den dem des ein eine einen einem einer eines und oder von zu mit für auf "
              "im in am aus bei nach über unter zwischen durch gegen ohne um ist sind wird werden "
              "wurde wurden hat haben had kann können soll müssen nicht kein keine als auch nach".split()),
    "fr": set("le la les un une des du de d et ou pour avec dans sur par au aux en entre vers chez "
              "est sont était été etre être cette ces ce cet qui que quoi dont où ne pas non plus "
              "comme mais donc car son sa ses leur leurs".split()),
    "es": set("el la los las un una unos unas de del y o para con en por sobre entre al a que "
              "es son fue fueron esta este estos estas se su sus no como más pero".split()),
    "pt": set("o a os as um uma uns umas de do da dos das e ou para com em no na nos nas por entre "
              "que é são foi foram este esta estes estas se seu sua seus suas não como mais mas".split()),
    "it": set("il lo la i gli le un uno una di del della dei degli delle e o per con in su tra fra "
              "che è sono fu sono questo questa questi queste si suo sua non come più ma".split()),
    "nl": set("de het een en of van voor met in op aan bij tussen door naar uit over onder is zijn "
              "wordt werden werd dit deze dat die niet geen als ook".split()),
    "pl": set("i w na z do dla przez o od po pod nad przy za jest są był była było jako oraz ale "
              "lub że się nie ten ta to te tych tym".split()),
    "tr": set("ve veya için ile bir bu şu o da de den dan ne nasıl hangi olarak olan var yok "
              "ile ilgili üzerine arasında".split()),
    "id": set("dan atau untuk dengan di dari pada ke dalam yang ini itu adalah merupakan sebagai "
              "oleh pada terhadap antara tidak bukan serta".split()),
}

DIACRITIC_HINTS = [
    ("de", "äöüß"),
    ("fr", "éèêëàâçùûœ"),
    ("es", "ñ¿¡"),
    ("pt", "ãõçáâê"),
    ("it", "ìòù"),
    ("pl", "łżźćńęą"),
    ("tr", "ğış"),
    ("uk", "іїєґ"),
]

LANG_SUFFIXES = {
    "ru": ["ами", "ями", "ого", "его", "ому", "ему", "ыми", "ими", "ой", "ей", "ах", "ях",
           "ов", "ев", "ам", "ям", "ом", "ем", "ую", "юю", "ая", "яя", "ое", "ее", "ые", "ие",
           "ый", "ий", "а", "я", "у", "ю", "е", "и", "ы", "о", "ь"],
    "uk": ["ами", "ями", "ого", "ому", "ий", "ій", "их", "ах", "ях", "ам", "ям", "ом", "ем",
           "а", "я", "у", "ю", "е", "і", "и", "ї", "о", "ь"],
    "de": ["ern", "en", "er", "es", "em", "e", "s", "n"],
    "fr": ["es", "s", "x"],
    "es": ["es", "s"],
    "pt": ["es", "s"],
    "it": ["i", "e", "a", "o"],
    "pl": ["ami", "ach", "ów", "y", "i", "e", "a", "em"],
    "tr": ["ları", "leri", "lar", "ler", "ın", "in", "un", "ün", "ı", "i", "u", "ü"],
    "id": ["nya", "kan"],
    "nl": ["en", "s"],
}


def _norm(s: str) -> str:
    s = (s or "").lower().strip()
    s = s.replace("’", "'").replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", " ", s)
    return s


def _stem(word: str, lang: str) -> str:
    w = _norm(word)
    best = w
    for suf in LANG_SUFFIXES.get(lang, []):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            cand = w[: -len(suf)]
            if len(cand) > len(best) or best == w:
                best = cand
                break
    return best


class MultilingualLexicon:
    def __init__(self, path: Path | None = None):
        self.entries = {}
        self.index = {lang: {} for lang in LANGS}
        self.alt_index = {lang: {} for lang in LANGS}
        self.stem_index = {lang: {} for lang in LANGS}
        self.meta = {}
        p = path or (_LEXICON_GZ if _LEXICON_GZ.exists() else _LEXICON_JSON)
        if not p.exists():
            return
        opener = gzip.open if p.suffix == ".gz" else open
        with opener(p, "rt", encoding="utf-8") as f:
            data = json.load(f)
        self.meta = data.get("meta", {})
        entries = data.get("terms", [])
        try:
            import opencc
            self._t2s = opencc.OpenCC("t2s").convert
        except Exception:
            self._t2s = None
        for e in entries:
            en = _norm(e.get("en", ""))
            if not en:
                continue
            self.entries[en] = e
            conf = float(e.get("c", 0.5))
            tr = e.get("tr") or {}
            for lang, variants in tr.items():
                if lang not in self.index:
                    continue
                for v in variants or []:
                    k = _norm(v)
                    if not k or (len(k) < 2 and lang not in ("zh", "ja", "ko")):
                        continue
                    keys = [k]
                    if lang == "zh" and getattr(self, "_t2s", None):
                        ks = _norm(self._t2s(k))
                        if ks and ks != k:
                            keys.append(ks)
                    for kk in keys:
                        cur = self.index[lang].get(kk)
                        if cur is None or conf > cur[1]:
                            self.index[lang][kk] = (en, conf)
                        alts = self.alt_index[lang].setdefault(kk, {})
                        if conf >= alts.get(en, 0.0):
                            alts[en] = conf
        # stem fallback index (single words only)
        for lang in LANGS:
            for k, (en, conf) in self.index[lang].items():
                if " " in k or len(k) < 5:
                    continue
                st = _stem(k, lang)
                if len(st) >= 4:
                    cur = self.stem_index[lang].get(st)
                    if cur is None or conf > cur[1]:
                        self.stem_index[lang][st] = (en, conf)

    # ------------------------------------------------------------------
    def lookup(self, lang: str, word: str):
        k = _norm(word)
        hit = self.index.get(lang, {}).get(k)
        if hit:
            return hit
        if " " not in k and len(k) >= 5:
            st = _stem(k, lang)
            hit = self.stem_index.get(lang, {}).get(st)
            if hit:
                return hit
        return None

    def _detect_latin_lang(self, text: str):
        low = " " + _norm(text) + " "
        words = re.findall(r"[^\s]+", low)
        scores = {}
        for lang, sw in LATIN_STOPWORDS.items():
            s = sum(1 for w in words if w.strip(".,;:!?()[]{}\"'") in sw)
            if s:
                scores[lang] = s
        if scores:
            return max(scores, key=scores.get)
        for lang, chars in DIACRITIC_HINTS:
            if any(c in low for c in chars) and lang in self.index:
                return lang
        return None

    def _translate_cjk_greedy(self, text: str, lang: str):
        idx = self.index.get(lang) or {}
        if not idx:
            return text, []
        maxlen = min(12, max((len(k) for k in idx), default=0))
        out = []
        hits = []
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if not CJK_RE.match(ch) and not KANA_RE.match(ch) and ch not in "・ー":
                out.append(ch)
                i += 1
                continue
            matched = False
            for L in range(min(maxlen, n - i), 0, -1):
                seg = text[i:i + L]
                if L == 1 and ch in CJK_STOPCHARS:
                    continue
                hit = idx.get(seg)
                if L == 1 and hit and hit[1] < 0.85:
                    # single characters are ambiguous; only trust high-confidence (Wikidata) hits
                    hit = None
                if hit:
                    out.append(f" {hit[0]} ")
                    hits.append((seg, lang, hit[0]))
                    i += L
                    matched = True
                    break
            if not matched:
                out.append(ch)
                i += 1
        return "".join(out), hits

    def _translate_space_tokens(self, text: str, lang: str):
        idx = self.index.get(lang) or {}
        if not idx:
            return text, []
        toks = re.findall(r"[^\s]+", text)
        stop = LATIN_STOPWORDS.get(lang, set())
        out = []
        hits = []
        i = 0
        n = len(toks)
        while i < n:
            matched = False
            # try longest phrase first (up to 4 tokens)
            for L in range(min(4, n - i), 0, -1):
                seg = " ".join(toks[i:i + L])
                clean = seg.strip(".,;:!?()[]{}\"'")
                hit = idx.get(clean) if clean else None
                if hit is None and L == 1:
                    hit = self.lookup(lang, clean)
                if hit:
                    out.append(f" {hit[0]} ")
                    hits.append((clean, lang, hit[0]))
                    i += L
                    matched = True
                    break
            if matched:
                continue
            w = toks[i]
            clean = w.strip(".,;:!?()[]{}\"'").lower()
            if clean in stop:
                i += 1
                continue
            # hyphenated compounds (e.g. German "Perowskit-Solarzelle")
            if "-" in clean and len(clean) > 3:
                parts = [p for p in clean.split("-") if p]
                if len(parts) > 1:
                    p_out, p_hits = [], []
                    for part in parts:
                        h = idx.get(part) or (self.lookup(lang, part) if len(part) >= 4 else None)
                        if h:
                            p_out.append(h[0])
                            p_hits.append((part, lang, h[0]))
                        else:
                            p_out.append(part)
                    if p_hits:
                        out.append(" " + " ".join(p_out) + " ")
                        hits.extend(p_hits)
                        i += 1
                        continue
            out.append(w)
            i += 1
        return " ".join(out), hits

    def translate(self, text: str):
        """Translate non-English segments of *text* into canonical English terms."""
        if not text:
            return text, []
        out = text
        all_hits = []
        had_nonlatin = bool(CJK_RE.search(out) or KANA_RE.search(out) or
                            CYRILLIC_RE.search(out) or ARABIC_RE.search(out) or
                            HANGUL_RE.search(out))
        # script-based languages
        if CJK_RE.search(out) or KANA_RE.search(out):
            lang = "ja" if (KANA_RE.search(out) and "ja" in self.index and self.index["ja"]) else "zh"
            if KANA_RE.search(out) and CJK_RE.search(out):
                # mixed Japanese: try ja first, then zh for leftover kanji
                t, h = self._translate_cjk_greedy(out, "ja")
                out, all_hits = t, all_hits + h
                if CJK_RE.search(out):
                    t, h = self._translate_cjk_greedy(out, "zh")
                    out, all_hits = t, all_hits + h
            else:
                t, h = self._translate_cjk_greedy(out, lang)
                out, all_hits = t, all_hits + h
        if CYRILLIC_RE.search(out):
            lang = "uk" if any(c in out for c in "іїєґІЇЄҐ") else "ru"
            t, h = self._translate_space_tokens(out, lang)
            out, all_hits = t, all_hits + h
            if lang == "uk" and CYRILLIC_RE.search(out):
                t, h = self._translate_space_tokens(out, "ru")
                out, all_hits = t, all_hits + h
        if ARABIC_RE.search(out):
            t, h = self._translate_space_tokens(out, "ar")
            out, all_hits = t, all_hits + h
        if HANGUL_RE.search(out):
            t, h = self._translate_space_tokens(out, "ko")
            out, all_hits = t, all_hits + h
        # Latin-script languages (skip when the query already had a non-Latin script:
        # the remaining Latin tokens are canonical English terms produced above)
        if LATIN_RE.search(out) and not had_nonlatin:
            lang = self._detect_latin_lang(out)
            if lang and lang in self.index:
                t, h = self._translate_space_tokens(out, lang)
                out, all_hits = t, all_hits + h
            elif not lang:
                # no stopword/diacritic cue: pick the Latin language with most lexicon hits
                best = None
                for cand in ("de", "fr", "es", "pt", "it", "nl", "pl", "tr", "id"):
                    if cand not in self.index:
                        continue
                    t, h = self._translate_space_tokens(out, cand)
                    if h and (best is None or len(h) > len(best[2])):
                        best = (t, h, h)
                if best is not None:
                    out, all_hits = best[0], all_hits + best[1]
        out = re.sub(r"\s+", " ", out).strip()
        out = self._resolve_ambiguities(out, all_hits)
        return out, all_hits

    def _resolve_ambiguities(self, out, hits):
        """Disambiguate a foreign surface form with several canonical candidates
        using the embedding similarity between candidate and the other query terms."""
        if not hits or not embeddings_available():
            return out
        try:
            import numpy as np
            for idx_h, (surface, lang, en) in enumerate(hits):
                cands = self.alt_index.get(lang, {}).get(_norm(surface))
                if not cands or len(cands) < 2:
                    continue
                ctx = []
                for j, (_, _, other) in enumerate(hits):
                    if j != idx_h and other != en and other not in ctx:
                        ctx.append(other)
                if not ctx:
                    continue
                cand_list = [c for c in cands if c != en] + [en]
                if len(cand_list) < 2:
                    continue
                vecs = embed_texts([" ".join(ctx)] + cand_list)
                sims = vecs[1:] @ vecs[0]
                best = cand_list[int(np.argmax(sims))]
                if best != en:
                    token = f" {en} "
                    padded = f" {out} "
                    if token in padded:
                        out = padded.replace(token, f" {best} ", 1).strip()
        except Exception:
            return out
        return out


_LEXICON_SINGLETON = None


def get_lexicon() -> MultilingualLexicon:
    global _LEXICON_SINGLETON
    if _LEXICON_SINGLETON is None:
        _LEXICON_SINGLETON = MultilingualLexicon()
    return _LEXICON_SINGLETON


def translate_text(text: str) -> str:
    try:
        lex = get_lexicon()
        if not lex.entries:
            return text
        out, _ = lex.translate(text)
        return out
    except Exception:
        return text


# ---------------------------------------------------------------------------
# Multilingual embedding fallback (ONNX MiniLM, 384-d, 50 languages)
# ---------------------------------------------------------------------------
_EMB_CACHE = {"session": None, "tokenizer": None, "matrix": None, "terms": None}
_EMB_IMPORT_RE = re.compile(r"[A-Za-z0-9]")


def embeddings_available() -> bool:
    return _ONNX_PATH.exists() and _TOKENIZER_PATH.exists() and _EMB_PATH.exists()


def _load_model():
    if _EMB_CACHE["session"] is not None:
        return _EMB_CACHE
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(_TOKENIZER_PATH))
    tok.enable_truncation(max_length=128)
    sess = ort.InferenceSession(str(_ONNX_PATH), providers=["CPUExecutionProvider"])
    _EMB_CACHE.update({"session": sess, "tokenizer": tok})
    return _EMB_CACHE


def _load_embedder():
    ctx = _load_model()
    if ctx.get("matrix") is None:
        import numpy as np

        data = np.load(_EMB_PATH, allow_pickle=False)
        ctx["matrix"] = data["vectors"].astype(np.float32)
        ctx["terms"] = [str(x) for x in data["terms"]]
    return ctx


def embed_texts(texts, batch_size: int = 32):
    """Return L2-normalised embeddings (numpy array) for a list of strings."""
    import numpy as np

    ctx = _load_model()
    sess, tok = ctx["session"], ctx["tokenizer"]
    inputs = [i.name for i in sess.get_inputs()]
    outs = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start:start + batch_size]
        enc = tok.encode_batch(batch)
        L = max(len(e.ids) for e in enc)
        ids = np.zeros((len(enc), L), dtype=np.int64)
        mask = np.zeros((len(enc), L), dtype=np.int64)
        for k, e in enumerate(enc):
            n = min(len(e.ids), L)
            ids[k, :n] = e.ids[:n]
            mask[k, :n] = e.attention_mask[:n]
        feeds = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in inputs:
            feeds["token_type_ids"] = np.zeros((len(enc), L), dtype=np.int64)
        out = sess.run(None, feeds)[0]
        v = (out * mask[..., None]).sum(1) / np.clip(mask.sum(1, keepdims=True), 1, None)
        v = v / np.clip(np.linalg.norm(v, axis=1, keepdims=True), 1e-9, None)
        outs.append(v.astype(np.float32))
    return np.vstack(outs)


def semantic_terms(text: str, top_k: int = 3, min_score: float = 0.45):
    """Map an arbitrary-language query to canonical English terms via embeddings."""
    if not embeddings_available() or not text:
        return []
    try:
        import numpy as np

        ctx = _load_embedder()
        qv = embed_texts([text])[0]
        sims = ctx["matrix"] @ qv
        idx = np.argsort(-sims)[: max(top_k * 4, 12)]
        out = []
        used = set()
        for i in idx:
            sc = float(sims[i])
            if sc < min_score:
                break
            term = ctx["terms"][int(i)]
            if term in used:
                continue
            used.add(term)
            out.append({"term": term, "score": round(sc, 3)})
            if len(out) >= top_k:
                break
        return out
    except Exception:
        return []


def lexicon_stats() -> dict:
    lex = get_lexicon()
    langs = {}
    for lang, idx in lex.index.items():
        langs[lang] = len(idx)
    return {
        "entries": len(lex.entries),
        "languages": langs,
        "meta": lex.meta,
        "embeddings_available": embeddings_available(),
    }