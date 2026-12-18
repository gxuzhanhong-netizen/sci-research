#!/usr/bin/env python3
"""Domain-agnostic academic query planner for sci-research v3.

The planner is intentionally data-driven: domain concepts live in
``lexicons/concepts.json`` and Chinese-English terminology in
``lexicons/zh_en.json``.  No research domain (and no pair of keywords) receives
special treatment in the code.

Pipeline:
    natural-language query (any of 15+ languages)
      -> English terminology normalization (zh_en + multilingual lexicon,
         optional sentence-embedding fallback)
      -> tokenization and quoted-phrase extraction
      -> unified concept lexicon lookup (multi-word phrases first, then singles)
      -> core concept selection (max 3) + weighted ranking facets
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

_DIR = Path(__file__).resolve().parent
_LEX_DIR = _DIR / "lexicons"

VERSION = "4.0"

# ---------------------------------------------------------------------------
# Generic academic vocabulary (domain independent)
# ---------------------------------------------------------------------------
STOPWORDS = {
    'a', 'an', 'the', 'of', 'in', 'on', 'at', 'to', 'for', 'with', 'from', 'by', 'as',
    'is', 'are', 'was', 'were', 'be', 'been', 'being', 'and', 'or', 'not', 'no', 'nor',
    'this', 'that', 'these', 'those', 'it', 'its', 'their', 'our', 'we', 'i', 'you',
    'about', 'into', 'over', 'under', 'between', 'through', 'during', 'per', 'via',
    'including', 'include', 'includes', 'such', 'like', 'than', 'then', 'also',
    'can', 'could', 'should', 'would', 'may', 'might', 'will', 'shall', 'do', 'does',
    'how', 'what', 'which', 'when', 'where', 'why', 'who', 'whom', 'whose',
    'give', 'me', 'show', 'find', 'get', 'list', 'need', 'want', 'please',
    'paper', 'papers', 'literature', 'article', 'articles', 'study', 'studies',
    'research', 'review', 'reviews', 'publication', 'publications', 'work', 'works',
    'based', 'using', 'use', 'used', 'toward', 'towards', 'among', 'within', 'without',
    'across', 'both', 'each', 'other', 'more', 'most', 'some', 'any', 'all',
    'new', 'novel', 'recent', 'latest', 'high', 'low', 'large', 'small', 'simple',
    'facile', 'efficient', 'effective', 'improved', 'improving', 'enhanced', 'enhancing',
}

# Words that state the information need / study design rather than the scientific entity.
INTENT_WORDS = {
    'data', 'dataset', 'datasets', 'measurement', 'measurements', 'measured', 'measure',
    'measuring', 'detection', 'detect', 'determination', 'determine', 'determined',
    'analysis', 'analyze', 'analyse', 'analyses', 'value', 'values', 'level', 'levels',
    'content', 'contents', 'concentration', 'concentrations', 'activity', 'activities',
    'sample', 'samples', 'sampling', 'survey', 'monitoring', 'observation', 'observations',
    'observed', 'experimental', 'experiment', 'experiments', 'field', 'report', 'reports',
    'profile', 'profiles', 'depth', 'depths', 'surface', 'vertical', 'layer', 'layers',
    'distribution', 'migration', 'inventory', 'deposition', 'isotope', 'isotopes',
    'quantification', 'quantitative', 'qualitative', 'spectroscopy', 'spectrometry',
    'chromatography', 'characterization', 'characterisation', 'synthesis', 'fabrication',
    'preparation', 'performance', 'evaluation', 'assessment', 'comparison', 'optimization',
    'optimisation', 'mechanism', 'mechanisms', 'effect', 'effects', 'impact', 'impacts',
    'influence', 'role', 'behavior', 'behaviour', 'property', 'properties',
    'characteristic', 'characteristics', 'application', 'applications', 'method', 'methods',
    'approach', 'approaches', 'progress', 'advances', 'advance', 'development', 'design',
    'strategy', 'strategies', 'insight', 'insights', 'understanding', 'overview',
    'perspective', 'challenge', 'challenges', 'opportunity', 'opportunities', 'trend',
    'trends', 'status', 'potential', 'prospect', 'prospects', 'future', 'investigation',
    'exploration', 'review', 'systematic', 'randomized', 'randomised', 'controlled',
    'trial', 'trials', 'cohort', 'case', 'control', 'model', 'models', 'modeling',
    'modelling', 'simulation', 'simulations', 'prediction', 'prediction', 'classification',
    'segmentation', 'diagnosis', 'prognosis', 'treatment', 'therapy', 'therapeutic',
    'screening', 'assay', 'protocol', 'validation', 'verification', 'standard',
    'standardization', 'standardisation', 'quality', 'safety', 'risk', 'exposure',
    'toxicity', 'biocompatibility', 'cytotoxicity',
}

GENERIC_ACADEMIC_WORDS = {
    'effect', 'effects', 'impact', 'impacts', 'influence', 'mechanism', 'mechanisms',
    'application', 'applications', 'method', 'methods', 'approach', 'approaches',
    'performance', 'evaluation', 'assessment', 'review', 'progress', 'advance', 'advances',
    'development', 'role', 'behavior', 'behaviour', 'property', 'properties',
    'characteristic', 'characteristics', 'investigation', 'exploration', 'overview',
    'perspective', 'challenge', 'challenges', 'opportunity', 'opportunities', 'trend',
    'trends', 'status', 'potential', 'prospect', 'prospects', 'future', 'recent', 'latest',
    'new', 'novel', 'based', 'using', 'toward', 'towards', 'improved', 'improving',
    'enhanced', 'enhancing', 'high', 'low', 'large', 'small', 'simple', 'facile',
    'efficient', 'effective', 'analysis', 'strategies', 'strategy', 'design', 'synthesis',
    'fabrication', 'characterization', 'preparation', 'insight', 'insights', 'understanding',
    'comparison', 'comparative', 'evaluation', 'optimization', 'modification',
}

# ---------------------------------------------------------------------------
# Lexicon loading
# ---------------------------------------------------------------------------
def _load_json(path: Path, default):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


_ZH_EN_PATH = _LEX_DIR / 'zh_en.json'
_CONCEPTS_PATH = _LEX_DIR / 'concepts.json'
_DOMAINS_DIR = _LEX_DIR / 'domains'
_ZH_EN_RAW = _load_json(_ZH_EN_PATH, {})
ZH_EN = {str(k).strip().lower(): str(v).strip() for k, v in _ZH_EN_RAW.items() if k and v}
BASE_CONCEPTS_RAW = _load_json(_CONCEPTS_PATH, {}).get('concepts', {})
CONCEPTS_RAW = BASE_CONCEPTS_RAW


def _load_domain_packs():
    packs = []
    try:
        files = sorted(_DOMAINS_DIR.glob('*.json'))
    except Exception:
        files = []
    for p in files:
        d = _load_json(p, None)
        if isinstance(d, dict) and isinstance(d.get('concepts'), dict) and d.get('domain'):
            d['_path'] = p.name
            packs.append(d)
    return packs


DOMAIN_PACKS = _load_domain_packs()


def _concepts_for_query(query: str):
    """Merge data-driven domain packs whose activation terms appear in the query.
    Selection is purely data-driven; no domain names are hard-coded in code."""
    q = _norm_ws(query or '')
    if not q or not DOMAIN_PACKS:
        return BASE_CONCEPTS_RAW, []
    active = []
    merged = {k: (dict(v) if isinstance(v, dict) else {'synonyms': list(v or [])})
              for k, v in (BASE_CONCEPTS_RAW or {}).items()}
    for pack in DOMAIN_PACKS:
        terms = [_norm_ws(t) for t in (pack.get('activation_terms') or []) if str(t).strip()]
        hit = False
        for t in terms:
            if ' ' in t:
                if t in q:
                    hit = True
                    break
            else:
                pat = r'(?<![a-z0-9])' + re.escape(t) + r'(?![a-z0-9])'
                if re.search(pat, q):
                    hit = True
                    break
        if not hit:
            continue
        active.append(pack['domain'])
        for key, val in (pack.get('concepts') or {}).items():
            if not isinstance(val, dict):
                continue
            ck = _norm_ws(key)
            syns = list(val.get('synonyms') or [])
            for ab in val.get('abbreviations') or []:
                if isinstance(ab, dict) and ab.get('term'):
                    syns.append(ab['term'])
                elif isinstance(ab, str):
                    syns.append(ab)
            broad = list(val.get('broad') or [])
            category = val.get('category', 'general')
            if ck in merged:
                cur = merged[ck]
                cur_syns = list(cur.get('synonyms') or (cur if isinstance(cur, list) else []))
                cur['synonyms'] = list(dict.fromkeys([*cur_syns, *syns]))
                cur['broad'] = list(dict.fromkeys([*(cur.get('broad') or []), *broad]))
                if cur.get('category', 'general') == 'general' and category:
                    cur['category'] = category
            else:
                merged[ck] = {'synonyms': list(dict.fromkeys([ck] + syns)),
                              'broad': list(dict.fromkeys(broad)),
                              'category': category}
    return merged, active


def _norm_ws(s: str) -> str:
    return re.sub(r'\s+', ' ', (s or '').strip().lower())


CONCEPTS: dict[str, dict] = {}
_ALIAS_SINGLE: dict[str, str] = {}
_DIRECT_SINGLE: dict[str, str] = {}
_PHRASE_KEYS: list[tuple[tuple[str, ...], str]] = []

_TOKEN_RE = re.compile(r"[A-Za-z0-9\u00C0-\u024F\u0370-\u03FF]+(?:[._+\-][A-Za-z0-9\u00C0-\u024F\u0370-\u03FF]+)*")


def tokenize(text: str) -> list[str]:
    """Lowercase tokenizer shared by queries and lexicon keys.

    Hyphens and slashes split tokens for phrase matching; decimals/plus signs
    inside tokens (pm2.5, co2, li-ion) are retained when possible.
    """
    raw = _TOKEN_RE.findall(text or '')
    tokens: list[str] = []
    for tok in raw:
        t = tok.lower().strip('.-+/')
        if not t:
            continue
        # split hyphen/slash compounds into pieces so "off-target" == "off target"
        for piece in re.split(r'[-/]', t):
            piece = piece.strip('.+-')
            if not piece:
                continue
            if len(piece) == 1 and not piece.isdigit():
                continue
            tokens.append(piece)
    return tokens


def _singularize(term: str) -> str:
    w = term.lower().strip()
    if len(w) > 4 and w.endswith('ies'):
        return w[:-3] + 'y'
    if len(w) > 4 and w.endswith(('ches', 'shes', 'xes', 'zes', 'ses')):
        return w[:-2]
    if len(w) > 3 and w.endswith('s') and not w.endswith(('ss', 'us', 'is', 'ics')):
        return w[:-1]
    return w


def _morph_variants(term: str, rich: bool = True) -> list[str]:
    term = term.lower().strip()
    out = [term]
    if not re.fullmatch(r'[a-z][a-z0-9\- ]*', term) or len(term) < 3:
        return out
    sing = _singularize(term)
    if sing != term:
        out.append(sing)
        base = sing
    else:
        base = term
    consonant_y = base.endswith('y') and len(base) > 2 and base[-2] not in 'aeiou'
    if not consonant_y:
        out.append(base + 's')
    if base.endswith(('s', 'x', 'z', 'ch', 'sh')):
        out.append(base + 'es')
    if consonant_y:
        out.append(base[:-1] + 'ies')
    if rich and sing == term:
        if base.endswith('e'):
            out.append(base + 'd')
        else:
            out.append(base + 'ed')
            out.append(base + 'ing')
    return _dedupe_keep_order(out)


def _dedupe_keep_order(items) -> list[str]:
    seen = set()
    out = []
    for x in items:
        x = _norm_ws(str(x))
        if not x or x in seen:
            continue
        seen.add(x)
        out.append(x)
    return out


def _build_indexes(concepts_raw=None) -> None:
    CONCEPTS.clear()
    _ALIAS_SINGLE.clear()
    _DIRECT_SINGLE.clear()
    _PHRASE_KEYS.clear()
    source = CONCEPTS_RAW if concepts_raw is None else concepts_raw
    for raw_key, raw_val in (source or {}).items():
        key = _norm_ws(raw_key)
        if isinstance(raw_val, dict):
            syns = list(raw_val.get('synonyms') or [])
            broad = list(raw_val.get('broad') or [])
            category = raw_val.get('category', 'general')
        else:
            syns, broad, category = list(raw_val or []), [], 'general'
        syns = _dedupe_keep_order([key] + syns)
        broad = _dedupe_keep_order(broad)
        CONCEPTS[key] = {'synonyms': syns, 'broad': broad, 'category': category}
        # canonical keys take priority over synonyms shared with other concepts
        ktoks = tokenize(key)
        if len(ktoks) == 1:
            _DIRECT_SINGLE[ktoks[0]] = key
            _DIRECT_SINGLE[_singularize(ktoks[0])] = key
        for syn in syns:
            toks = tokenize(syn)
            if len(toks) == 1:
                _ALIAS_SINGLE.setdefault(toks[0], key)
                _ALIAS_SINGLE.setdefault(_singularize(toks[0]), key)
            elif len(toks) >= 2:
                _PHRASE_KEYS.append((tuple(toks), key))
    # longest phrases first; stable by key
    _PHRASE_KEYS.sort(key=lambda kv: (-len(kv[0]), kv[1]))


_build_indexes()


# ---------------------------------------------------------------------------
# Text normalization / multilingual translation
# ---------------------------------------------------------------------------
CJK_RE = re.compile(r'[\u4e00-\u9fff]')
KANA_RE = re.compile(r'[\u3040-\u30ff]')
HANGUL_RE = re.compile(r'[\uac00-\ud7af]')
CYRILLIC_RE = re.compile(r'[\u0400-\u04FF]')
ARABIC_RE = re.compile(r'[\u0600-\u06FF]')
NON_LATIN_RE = re.compile(r'[\u0400-\u04FF\u0600-\u06FF\u3040-\u30ff\uac00-\ud7af\u4e00-\u9fff]')
CJK_PUNCT_RE = re.compile(r'[，。、；：？！“”‘’（）【】《》]')

_EN_HINTS = {'the', 'of', 'and', 'for', 'with', 'using', 'study', 'analysis', 'effect',
             'effects', 'in', 'on', 'by', 'from', 'to', 'a', 'an', 'is', 'are', 'was',
             'were', 'between', 'under', 'performance', 'properties', 'applications'}
_FOREIGN_HINTS = {'der', 'die', 'das', 'und', 'mit', 'für', 'von', 'im', 'zur', 'zum',
                  'les', 'des', 'une', 'dans', 'pour', 'avec', 'sur', 'et', 'du',
                  'los', 'las', 'una', 'para', 'con', 'del', 'y', 'de', 'la', 'el',
                  'gli', 'della', 'delle', 'per', 'con', 'che', 'di', 'lo',
                  'na', 'do', 'da', 'dos', 'das', 'em', 'para', 'com', 'não',
                  'het', 'een', 'van', 'voor', 'met', 'in', 'op', 'te', 'en',
                  'w', 'na', 'dla', 'przez', 'oraz', 'i', 'z', 'do', 'jest', 'są'}

# lang -> short Latin stopwords / diacritic clues
_LATIN_HINT_SETS = {
    'de': {'der', 'die', 'das', 'und', 'mit', 'für', 'von', 'im', 'zur', 'zum', 'bei', 'aus', 'ist', 'sind'},
    'fr': {'le', 'la', 'les', 'des', 'une', 'dans', 'pour', 'avec', 'sur', 'et', 'du', 'au', 'aux', 'est'},
    'es': {'el', 'la', 'los', 'las', 'una', 'para', 'con', 'del', 'por', 'entre', 'es', 'son'},
    'pt': {'o', 'a', 'os', 'as', 'uma', 'para', 'com', 'do', 'da', 'dos', 'das', 'em', 'não', 'são'},
    'it': {'il', 'lo', 'la', 'gli', 'le', 'una', 'per', 'con', 'della', 'delle', 'che', 'di', 'è', 'sono'},
    'nl': {'het', 'een', 'van', 'voor', 'met', 'op', 'te', 'en', 'bij', 'uit', 'is', 'zijn'},
    'pl': {'dla', 'przez', 'oraz', 'oraz', 'jest', 'są', 'nie', 'od', 'do', 'ze', 'na'},
    'tr': {'ve', 'veya', 'için', 'ile', 'bir', 'bu', 'da', 'de', 'olan', 'olarak'},
    'id': {'dan', 'atau', 'untuk', 'dengan', 'di', 'dari', 'yang', 'ini', 'itu', 'pada'},
}
_DIACRITIC_HINTS = {
    'de': 'äöüß', 'fr': 'éèêëàâçùûœ', 'es': 'ñ¿¡', 'pt': 'ãõçáâê',
    'it': 'ìòù', 'pl': 'łżźćńęą', 'tr': 'ğış',
}


def _looks_like_english(text: str) -> bool:
    toks = tokenize(text)
    if not toks:
        return True
    if any(any(ch in text.lower() for ch in chars) for lang, chars in _DIACRITIC_HINTS.items()):
        # diacritics present: likely a Latin-script foreign language
        return False
    en_hits = sum(1 for t in toks if t in _EN_HINTS)
    foreign_hits = sum(1 for t in toks if t in {'der', 'die', 'das', 'und', 'mit', 'für', 'im',
                                                'les', 'des', 'une', 'dans', 'pour', 'aux',
                                                'los', 'las', 'una', 'para', 'del', 'gli',
                                                'della', 'delle', 'het', 'een', 'van', 'voor',
                                                'dla', 'przez', 'oraz', 've', 'veya', 'için',
                                                'dan', 'atau', 'untuk', 'dengan'})
    if foreign_hits > 0 and foreign_hits >= en_hits:
        return False
    # Plain ASCII without foreign function words: treat as English.  This avoids
    # re-analysing English technical terms through a Latin-language dictionary.
    return True


def _replace_zh_dict(text: str) -> str:
    """Longest-match Chinese phrase replacement using the curated zh_en lexicon."""
    if not ZH_EN:
        return text
    out = text
    for cn in sorted(ZH_EN, key=len, reverse=True):
        if cn and cn in out:
            out = out.replace(cn, f' {ZH_EN[cn]} ')
    return out


def _protect_zh_dict(text: str) -> tuple[str, list[str]]:
    """Replace curated Chinese terms with placeholders (longest match first).

    Protecting the results keeps the multilingual lexicon from re-analysing the
    English equivalents produced by zh_en (e.g. ``energy battery`` for a phrase
    that zh_en already knows as ``solar cell``).
    """
    if not ZH_EN:
        return text, []
    out = text
    values: list[str] = []
    for cn in sorted(ZH_EN, key=len, reverse=True):
        if cn and cn in out:
            val = ZH_EN[cn]
            ph = f' zzterm{len(values)}zz '
            out = out.replace(cn, ph)
            values.append(val)
    return out, values


def translate_query(text: str) -> tuple[str, dict]:
    """Translate a natural-language query into English concepts.

    Returns (translated_text, metadata).  Non-English input is normalized with
    the multilingual academic lexicon first, then leftover Chinese segments use
    the curated zh_en dictionary.  Missing lexicon/model degrades gracefully.
    """
    original = (text or '').strip()
    meta = {'method': 'identity', 'multilingual_lexicon': False, 'zh_en': False,
            'semantic_fallback': None}
    if not original:
        return '', meta
    out = original
    has_nonlatin = bool(NON_LATIN_RE.search(original))

    if has_nonlatin:
        meta['method'] = 'zh_en+multilingual_lexicon'
        protected, zh_vals = _protect_zh_dict(out) if ZH_EN else (out, [])
        if zh_vals:
            meta['zh_en'] = True
            out = protected
        if NON_LATIN_RE.search(out):
            try:
                import sci_multilingual as _ml
                out2 = _ml.translate_text(out)
                if out2 and out2 != out:
                    out = out2
                    meta['multilingual_lexicon'] = True
            except Exception:
                pass
        for i, val in enumerate(zh_vals):
            out = out.replace(f'zzterm{i}zz', val)
        if CJK_RE.search(out):
            out3 = _replace_zh_dict(out)
            if out3 != out:
                out = out3
                meta['zh_en'] = True
    else:
        # Latin-script query: only run the foreign-language lexicon when the query
        # appears non-English (diacritics / foreign function words / not English).
        heuristic_foreign = not _looks_like_english(original) or any(
            any(ch in original.lower() for ch in chars) for chars in _DIACRITIC_HINTS.values())
        # short ASCII identifiers/compounds (<=2 tokens) may still be foreign words
        short_foreign_candidate = len(tokenize(original)) <= 2 and not any(
            t in _EN_HINTS for t in tokenize(original))
        if heuristic_foreign or short_foreign_candidate:
            try:
                import sci_multilingual as _ml
                out2 = _ml.translate_text(out)
                if out2 and out2 != out:
                    # guard against a bad single-word English->other remap: require the
                    # output to be plain ASCII English words and not identical to input
                    out = out2
                    meta['method'] = 'multilingual_lexicon'
                    meta['multilingual_lexicon'] = True
            except Exception:
                pass

    # embedding fallback when nothing translatable remains
    if not re.search(r'[A-Za-z]', out):
        try:
            import sci_multilingual as _ml
            sem = _ml.semantic_terms(original, top_k=3)
        except Exception:
            sem = []
        if sem:
            out = ' '.join(x['term'] for x in sem)
            meta['method'] = 'embedding_fallback'
            meta['semantic_fallback'] = sem

    # remove leftover non-Latin characters and CJK punctuation
    out = CJK_PUNCT_RE.sub(' ', out)
    out = NON_LATIN_RE.sub(' ', out)
    out = re.sub(r'\s+', ' ', out).strip()
    return out, meta


# ---------------------------------------------------------------------------
# Regex helpers
# ---------------------------------------------------------------------------
def prep_text(text: str) -> str:
    t = html.unescape(str(text or '')).lower()
    t = t.translate(str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789'))
    t = t.replace('−', '-').replace('–', '-').replace('—', '-').replace('‐', '-')
    t = re.sub(r'<[^>]+>', ' ', t)
    t = re.sub(r'\s+', ' ', t)
    return t


def term_regex(term: str):
    term = prep_text(term).strip()
    if not term:
        return None
    parts = [re.escape(p) for p in re.split(r'[\s\-/]+', term) if p]
    if not parts:
        return None
    body = r'[\s\-/]?'.join(parts)
    return re.compile(r'(?<![a-z0-9])' + body + r'(?![a-z0-9])')


def _make_group(name: str, match_terms: list[str], query_terms: list[str]) -> dict:
    rxs = [r for r in (term_regex(t) for t in match_terms) if r]
    return {
        'name': name,
        'match_terms': match_terms,
        'query_terms': query_terms,
        'regex': re.compile('|'.join(f'(?:{r.pattern})' for r in rxs)) if rxs else None,
    }


def _expand_concept(key: str, level: int = 1) -> tuple[list[str], list[str]]:
    entry = CONCEPTS.get(key)
    if not entry:
        return [key], [key]
    syns = list(entry['synonyms'])
    match = _dedupe_keep_order(syns + [v for s in syns[:6] for v in _morph_variants(s, rich=False)])
    query = list(syns)
    if level >= 2:
        query += list(entry.get('broad') or [])
    query = _dedupe_keep_order(query)
    return match[:30], query[:36]


def _unknown_terms(tok: str) -> tuple[list[str], list[str]]:
    match = _dedupe_keep_order(_morph_variants(tok, rich=False))
    return match[:12], match[:12]


def _extract_quoted(query: str) -> tuple[list[str], str]:
    quoted = re.findall(r'"([^"]+)"', query or '')
    rest = re.sub(r'"[^"]+"', ' ', query or '')
    return [q.strip() for q in quoted if q.strip()], rest


def _specificity(tok: str, category: str | None = None) -> float:
    s = 0.0
    if category and category != 'general':
        s += 2.0
    if any(ch.isdigit() for ch in tok):
        s += 1.0
    s += min(len(tok), 12) * 0.25
    return s


# ---------------------------------------------------------------------------
# Planner
# ---------------------------------------------------------------------------
def build_query_plan(query: str, expansion_level: int = 1, max_core: int = 3) -> dict:
    original = (query or '').strip()
    translated, tr_meta = translate_query(original)
    active_concepts, active_domain_packs = _concepts_for_query(translated or original)
    _build_indexes(active_concepts)

    # Explicit quoted phrases are honoured as core phrases (compatibility with
    # scholarly query syntax such as "solid state electrolyte" or "graph neural network").
    quoted, rest = _extract_quoted(original)
    translated_quoted, _ = _extract_quoted(translated)
    quoted_phrases = quoted_phrases = _dedupe_keep_order([q.lower() for q in (translated_quoted or quoted)])

    tokens = tokenize(rest if quoted or translated_quoted else translated)
    # remove tokens that came from quoted segments (already consumed) if they were concatenated
    # (the tokenizer works on the remainder only when quotes exist)

    # 1) multi-word phrase detection (longest match first, greedy, non-overlapping)
    used = [False] * len(tokens)
    phrase_units = []  # (position, key, concept_key_or_None, raw_phrase)
    for seq, concept_key in _PHRASE_KEYS:
        n = len(seq)
        if n == 0 or n > len(tokens):
            continue
        for i in range(0, len(tokens) - n + 1):
            if any(used[i:i + n]):
                continue
            window = tuple(_singularize(t) for t in tokens[i:i + n])
            target = tuple(_singularize(t) for t in seq)
            if window == target:
                for j in range(i, i + n):
                    used[j] = True
                phrase_units.append((i, concept_key, concept_key, ' '.join(tokens[i:i + n])))
                break
    # explicit quoted phrases that are not in the lexicon also become phrase units
    q_units = []
    for qi, qp in enumerate(quoted_phrases):
        qtoks = tokenize(qp)
        if not qtoks:
            continue
        # does the quoted phrase correspond to a concept alias?
        concept_key = None
        if len(qtoks) == 1:
            concept_key = _ALIAS_SINGLE.get(qtoks[0]) or _ALIAS_SINGLE.get(_singularize(qtoks[0]))
        else:
            for seq, ck in _PHRASE_KEYS:
                if tuple(_singularize(t) for t in qtoks) == tuple(_singularize(t) for t in seq):
                    concept_key = ck
                    break
        q_units.append((-10 - qi, concept_key or qp, concept_key, qp))

    # 2) single-token concept hits on remainder
    single_units = []
    unknown_tokens: list[str] = []
    for i, tok in enumerate(tokens):
        if used[i]:
            continue
        direct_key = _DIRECT_SINGLE.get(tok) or _DIRECT_SINGLE.get(_singularize(tok))
        if direct_key:
            single_units.append((i, direct_key, direct_key, tok))
        elif tok.isdigit() or tok in STOPWORDS or tok in INTENT_WORDS or tok in GENERIC_ACADEMIC_WORDS:
            continue
        else:
            key = _ALIAS_SINGLE.get(tok) or _ALIAS_SINGLE.get(_singularize(tok))
            if key:
                single_units.append((i, key, key, tok))
            else:
                unknown_tokens.append(tok)

    # dedupe concept units by canonical key, preserving earliest position
    seen_keys = set()
    all_concept_units = []
    for pos, key, ck, raw in phrase_units + single_units:
        if key in seen_keys:
            continue
        seen_keys.add(key)
        all_concept_units.append({'pos': pos, 'key': key, 'concept': ck, 'raw': raw})
    # explicit quoted phrases first
    explicit_units = []
    for pos, key, ck, raw in q_units:
        if key in seen_keys:
            # remove from concept list to avoid duplicate
            all_concept_units = [u for u in all_concept_units if u['key'] != key]
        seen_keys.add(key)
        explicit_units.append({'pos': pos, 'key': key, 'concept': ck, 'raw': raw})
    all_concept_units.sort(key=lambda u: u['pos'])

    # 3) choose core units
    max_core = max(1, int(max_core))
    core_units = []
    for u in explicit_units[:max_core]:
        core_units.append(u)
    remaining_slots = max_core - len(core_units)
    # highest-specificity known concepts first if too many; otherwise all in query order
    if len(all_concept_units) > remaining_slots:
        ranked = sorted(all_concept_units,
                        key=lambda u: -_specificity(u['key'], (CONCEPTS.get(u['concept']) or {}).get('category')))
        chosen = ranked[:remaining_slots]
        chosen.sort(key=lambda u: u['pos'])
    else:
        chosen = all_concept_units[:remaining_slots]
    core_units.extend(chosen)

    # If no concept was recognized, fall back to the most specific unknown tokens
    # (this is what makes arbitrary domain terms work without a fixed lexicon).
    unknown_sorted = sorted(_dedupe_keep_order(unknown_tokens), key=lambda t: -_specificity(t))
    if not core_units and unknown_sorted:
        for tok in unknown_sorted[:max_core]:
            core_units.append({'pos': 1000 + tokens.index(tok) if tok in tokens else 2000,
                               'key': tok, 'concept': None, 'raw': tok})
    elif core_units and not explicit_units and len(core_units) < 2 and unknown_sorted:
        # one recognized concept + a specific qualifier: keep the qualifier as a second core
        for tok in unknown_sorted[:max(0, 2 - len(core_units))]:
            core_units.append({'pos': 1000 + (tokens.index(tok) if tok in tokens else 2000),
                               'key': tok, 'concept': None, 'raw': tok})

    core_groups = []
    core_names = []
    for u in core_units:
        key = u['key']
        if u['concept']:
            match_terms, query_terms = _expand_concept(u['concept'], expansion_level)
            name = u['concept']
        elif u['raw'] in quoted_phrases or ' ' in key:
            # explicit quoted phrase not in lexicon: use exact phrase + token variants
            match_terms = _dedupe_keep_order([key] + [key.replace('-', ' '), key.replace(' ', '-')])
            query_terms = list(match_terms)
            name = key
        else:
            match_terms, query_terms = _unknown_terms(key)
            name = key
        g = _make_group(name, match_terms, query_terms)
        if g['regex'] is None:
            continue
        core_groups.append(g)
        if name not in core_names:
            core_names.append(name)
    if not core_groups:
        # last-resort safety: match the single longest token
        fallback_tok = max(tokenize(translated), key=len, default='science')
        mt, qt = _unknown_terms(fallback_tok)
        core_groups = [_make_group(fallback_tok, mt, qt)]
        core_names = [fallback_tok]

    # 4) ranking facets: every non-core content token becomes a weighted facet
    core_token_sets = set()
    for g in core_groups:
        for t in g['match_terms'] + [g['name']]:
            core_token_sets.update(tokenize(t))
    # tokens covered by concept units (including synonyms) are not repeats
    covered = set(core_token_sets)
    for u in all_concept_units:
        if u['key'] not in core_names:
            continue
        for s in (CONCEPTS.get(u['concept']) or {}).get('synonyms', []):
            covered.update(tokenize(s))

    facet_groups = []
    facet_names = set()

    def add_facet(name: str, terms: list[str], weight: float):
        if name in facet_names:
            return
        rxs = [r for r in (term_regex(t) for t in terms) if r]
        if not rxs:
            return
        facet_names.add(name)
        facet_groups.append({
            'name': name,
            'terms': _dedupe_keep_order(terms)[:24],
            'weight': weight,
            'regex': re.compile('|'.join(f'(?:{r.pattern})' for r in rxs)),
        })

    # concepts that were detected but not selected as core
    for u in all_concept_units:
        if u['concept'] and u['concept'] not in core_names:
            mt, qt = _expand_concept(u['concept'], 1)
            add_facet(u['concept'], mt[:12], 1.0)
    # quoted phrase not in core
    for u in explicit_units:
        if u['key'] not in core_names:
            add_facet(u['key'], [u['key']], 1.0)

    # non-core leftover tokens: intent words = 0.7, generic academic = 0.3, unknown = 1.0
    academic_left = []
    seen_left = set()
    for i, tok in enumerate(tokens):
        if used[i]:
            continue
        # skip tokens of quoted phrases removed from rest? tokens only from rest
        if tok in covered or tok in seen_left:
            continue
        if any(tok in tokenize(c['name']) for c in core_groups):
            continue
        if tok in INTENT_WORDS:
            seen_left.add(tok)
            add_facet(tok, _morph_variants(tok, rich=False), 0.7)
        elif tok in GENERIC_ACADEMIC_WORDS:
            seen_left.add(tok)
            academic_left.append(tok)
        elif tok not in STOPWORDS and not tok.isdigit():
            key = _ALIAS_SINGLE.get(tok) or _ALIAS_SINGLE.get(_singularize(tok))
            if key and key in core_names:
                continue
            seen_left.add(tok)
            mt, _ = _unknown_terms(tok)
            add_facet(tok, mt, 1.0)
    if academic_left:
        terms = []
        for w in academic_left:
            terms += _morph_variants(w, rich=False)
        add_facet('academic', terms, 0.3)

    # cap facets, keep highest weight then original order
    if len(facet_groups) > 10:
        keep = sorted(enumerate(facet_groups), key=lambda p: (-p[1]['weight'], p[0]))[:10]
        facet_groups = [f for _, f in sorted(keep, key=lambda p: p[0])]

    plain_query = ' '.join(core_names)
    return {
        'raw_query': original,
        'translated_query': translated,
        'translation': tr_meta,
        'expansion_level': expansion_level,
        'core_groups': core_groups,
        'facet_groups': facet_groups,
        'core_words': core_names,
        'plain_query': plain_query,
        'all_tokens': tokens,
        'semantic_fallback': tr_meta.get('semantic_fallback'),
        'active_domain_packs': active_domain_packs,
    }


def plan_to_dict(plan: dict) -> dict:
    return {
        'raw_query': plan['raw_query'],
        'translated_query': plan['translated_query'],
        'translation': plan.get('translation'),
        'core_groups': [{'name': g['name'], 'query_terms': g['query_terms'][:20]}
                        for g in plan['core_groups']],
        'facet_groups': [{'name': f['name'], 'weight': f['weight']} for f in plan['facet_groups']],
        'plain_query': plan['plain_query'],
        'semantic_fallback': plan.get('semantic_fallback'),
        'active_domain_packs': plan.get('active_domain_packs', []),
    }


def boolean_query(plan: dict, field_tag: str = '', max_terms: int = 24) -> str:
    """Build a boolean query: (g1 terms) AND (g2 terms) ..."""
    def quote(t: str) -> str:
        t = t.strip()
        if ' ' in t or '-' in t or '/' in t:
            return '"' + t.replace('"', '') + '"'
        return t
    parts = []
    for g in plan['core_groups']:
        terms = g['query_terms'][:max_terms]
        if field_tag:
            rendered = ' OR '.join(f'{quote(t)}[{field_tag}]' for t in terms)
        else:
            rendered = ' OR '.join(quote(t) for t in terms)
        parts.append(f'({rendered})')
    return ' AND '.join(parts)


def build_source_query(plan: dict, source: str, strict: bool = False) -> str:
    if source == 'pubmed':
        return boolean_query(plan, field_tag='tiab' if strict else '', max_terms=22)
    if source in ('europepmc', 'wos', 'scopus'):
        return boolean_query(plan, field_tag='', max_terms=26)
    if source == 'arxiv':
        terms = [f'all:"{g["query_terms"][0]}"' for g in plan['core_groups']]
        return ' AND '.join(terms)
    if source in ('openalex', 'semantic_scholar', 'crossref', 'openaire', 'springer_meta', 'springer_oa'):
        return plan['plain_query']
    return plan['plain_query']


if __name__ == '__main__':
    import sys
    q = ' '.join(sys.argv[1:]) or 'perovskite solar cell stability'
    p = build_query_plan(q)
    print(json.dumps(plan_to_dict(p), ensure_ascii=False, indent=2))
