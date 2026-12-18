#!/usr/bin/env python3
"""Curator-agent preflight and deterministic validator for sci-research lexicons.

Workflow:
  1. `gaps "<query>"` detects unmatched technical terms and active domain packs.
  2. A curator agent (or human) writes a domain pack JSON patch following
     lexicons/lexicon.schema.json.
  3. `validate patch.json` applies deterministic rules (schema-ish checks,
     normalization, ambiguity/abbreviation guards, source/confidence checks,
     conflict detection against the base lexicon).
  4. `install patch.json` validates and promotes the pack to lexicons/domains/.

The module itself contains no domain-specific keywords; all domain vocabulary
lives in JSON files under lexicons/.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEX_DIR = ROOT / "lexicons"
DOMAINS_DIR = LEX_DIR / "domains"
BASE_CONCEPTS = LEX_DIR / "concepts.json"

import research_planner as rp


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _base_concept_synonyms() -> dict:
    data = json.loads(BASE_CONCEPTS.read_text(encoding="utf-8"))
    out = {}
    for k, v in (data.get("concepts") or {}).items():
        syns = v.get("synonyms") if isinstance(v, dict) else v
        for s in (syns or []) + [k]:
            out.setdefault(_norm(s), _norm(k))
    return out


def detect_gaps(query: str) -> dict:
    translated, tr_meta = rp.translate_query(query)
    concepts, active_packs = rp._concepts_for_query(translated or query)
    rp._build_indexes(concepts)
    tokens = rp.tokenize(translated or query)
    # tokens covered by active concept synonyms
    covered = set()
    for ck, val in (concepts or {}).items():
        syns = list(val.get("synonyms") or []) if isinstance(val, dict) else list(val or [])
        for s in [ck] + syns:
            covered.update(rp.tokenize(s))
    missing = []
    for tok in tokens:
        if len(tok) < 3 or tok.isdigit():
            continue
        if tok in rp.STOPWORDS or tok in rp.INTENT_WORDS or tok in rp.GENERIC_ACADEMIC_WORDS:
            continue
        if tok in covered or rp._singularize(tok) in covered:
            continue
        if tok not in missing:
            missing.append(tok)
    return {
        "query": query,
        "translated_query": translated,
        "translation": tr_meta,
        "active_domain_packs": active_packs,
        "missing_technical_terms": missing,
        "needs_curation": bool(missing),
        "available_domain_packs": sorted(p.get("domain", "") for p in rp.DOMAIN_PACKS),
    }


def validate_patch(patch: dict) -> dict:
    errors, warnings = [], []
    if not isinstance(patch, dict):
        return {"valid": False, "errors": ["patch must be a JSON object"], "warnings": warnings}
    domain = _norm(patch.get("domain", ""))
    if not re.fullmatch(r"[a-z0-9_]+", domain):
        errors.append("domain must match ^[a-z0-9_]+$")
    for key in ("version", "description"):
        if not str(patch.get(key, "")).strip():
            errors.append(f"missing {key}")
    at = patch.get("activation_terms")
    if not isinstance(at, list) or not any(str(x).strip() for x in at):
        errors.append("activation_terms must be a non-empty list")
    concepts = patch.get("concepts")
    if not isinstance(concepts, dict) or not concepts:
        errors.append("concepts must be a non-empty object")
        concepts = {}
    base_syn = _base_concept_synonyms()
    seen_synonyms = {}
    for raw_key, val in concepts.items():
        key = _norm(raw_key)
        if not key:
            errors.append("empty concept key")
            continue
        if not isinstance(val, dict):
            errors.append(f"{key}: concept value must be an object")
            continue
        for req in ("category", "synonyms", "broad", "sources", "confidence"):
            if req not in val:
                errors.append(f"{key}: missing field {req}")
        syns = val.get("synonyms") or []
        if not isinstance(syns, list) or not any(str(s).strip() for s in syns):
            errors.append(f"{key}: synonyms must be a non-empty list")
            syns = []
        norm_syns = [_norm(s) for s in syns if str(s).strip()]
        if key not in norm_syns:
            warnings.append(f"{key}: canonical term is not in synonyms (will be auto-added)")
        for s in norm_syns:
            if len(s) < 2:
                errors.append(f"{key}: synonym too short or ambiguous: {s!r}")
            if s in seen_synonyms and seen_synonyms[s] != key:
                errors.append(f"{key}: synonym {s!r} conflicts with concept {seen_synonyms[s]!r}")
            seen_synonyms[s] = key
        conf = val.get("confidence", 0)
        if not isinstance(conf, (int, float)) or not (0.0 <= float(conf) <= 1.0):
            errors.append(f"{key}: confidence must be a number in [0,1]")
        elif float(conf) < 0.6:
            warnings.append(f"{key}: low confidence {conf} (will be treated as candidate)")
        sources = val.get("sources") or []
        if not isinstance(sources, list) or not sources:
            errors.append(f"{key}: sources must be a non-empty list")
        for ab in val.get("abbreviations") or []:
            if not isinstance(ab, dict) or not str(ab.get("term", "")).strip():
                errors.append(f"{key}: invalid abbreviation entry")
                continue
            if not isinstance(ab.get("requires_context"), list) or not ab.get("requires_context"):
                errors.append(f"{key}: abbreviation {ab.get('term')!r} requires_context must be non-empty")
            term = _norm(ab.get("term"))
            if term in seen_synonyms and seen_synonyms[term] != key:
                errors.append(f"{key}: abbreviation {term!r} conflicts with concept {seen_synonyms[term]!r}")
            seen_synonyms[term] = key
        for s in norm_syns:
            if s in base_syn and base_syn[s] != key:
                errors.append(f"{key}: synonym {s!r} conflicts with base concept {base_syn[s]!r}")
    return {"valid": not errors, "errors": errors, "warnings": warnings,
            "domain": domain, "n_concepts": len(concepts)}


def install_patch(path: Path, force: bool = False) -> dict:
    patch = json.loads(Path(path).read_text(encoding="utf-8"))
    report = validate_patch(patch)
    if not report["valid"]:
        return {"installed": False, **report}
    out = DOMAINS_DIR / f"{report['domain']}.json"
    if out.exists() and not force:
        return {"installed": False, "errors": [f"{out.name} exists (use --force)"], **report}
    DOMAINS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, out)
    return {"installed": True, "path": str(out), **report}


def main():
    ap = argparse.ArgumentParser(description="sci-research lexicon curator preflight/validator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gaps"); g.add_argument("query")
    v = sub.add_parser("validate"); v.add_argument("patch")
    i = sub.add_parser("install"); i.add_argument("patch"); i.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.cmd == "gaps":
        out = detect_gaps(a.query); print(json.dumps(out, ensure_ascii=False, indent=2)); sys.exit(0)
    elif a.cmd == "validate":
        out = validate_patch(json.loads(Path(a.patch).read_text(encoding="utf-8")))
        print(json.dumps(out, ensure_ascii=False, indent=2)); sys.exit(0 if out["valid"] else 1)
    elif a.cmd == "install":
        out = install_patch(Path(a.patch), force=a.force)
        print(json.dumps(out, ensure_ascii=False, indent=2)); sys.exit(0 if out.get("installed") else 1)


if __name__ == "__main__":
    main()
