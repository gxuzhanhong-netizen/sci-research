import sqlite3, re, json, csv
from pathlib import Path
BASE=Path(__file__).resolve().parent
DB=BASE/'library/library.sqlite3'
c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
rows=c.execute("select * from records").fetchall()

def norm(t):
    return re.sub(r'[^a-z0-9]+',' ', (t or '').lower()).strip()

# pre-dedupe near-identical titles: prefer journal/conference over arXiv/preprint, then higher score, then newer
def venue_rank(r):
    j=(r['journal'] or '').lower()
    if any(k in j for k in ['zenodo','osf','research square','authorea','ssrn','preprint']): return 0
    if 'arxiv' in j: return 1
    if r['doi']: return 3
    return 2

by_title={}
for r in rows:
    key=norm(r['title'])
    if not key: continue
    if key not in by_title or (venue_rank(r), r['score'] or 0, r['year'] or 0) > (venue_rank(by_title[key]), by_title[key]['score'] or 0, by_title[key]['year'] or 0):
        by_title[key]=r
rows=list(by_title.values())

BAD_VENUE=re.compile(r'zenodo|open science framework|osf\b|research square|authorea|ssrn|preprints?\.org|r foundation', re.I)
def basic_ok(r):
    if not r['title'] or len(r['title'])<18: return False
    if not r['year'] or r['year']<1990 or r['year']>2027: return False
    if BAD_VENUE.search(r['journal'] or ''): return False
    if not (r['doi'] or r['arxiv_id'] or r['url']): return False
    return True

# explicit foundational title/id matches
def is_foundation(r):
    t=(r['title'] or '').lower()
    pats=[
      'prisma 2020', 'prisma statement', 'preferred reporting items for systematic reviews',
      'grade: an emerging consensus', 'rob 2:', 'fair guiding principles', 'software citation principles',
      'rayyan', 'open source machine learning framework for efficient and transparent systematic reviews',
      'open source software for efficient and transparent reviews',
      'asreview lab v.2', 'opensscholar', 'openscholar:', 'paperqa', 'language agents achieve superhuman synthesis',
      'synthesizing scientific literature with retrieval-augmented language models',
      'litsearch:', 'assisting in writing wikipedia-like articles', 'nougat:', 'mineru:', 'docling technical report',
      'openalex:', 'semantic scholar open data platform', 'beir:', 'scidocbench', 'benchmarking table extraction',
      'grobid - information extraction', 'qlarify:', 'ai2 scholar qa', 'scirag:'
    ]
    return any(p in t for p in pats)

def T(r): return (r['title'] or '')
def A(r): return (r['abstract'] or '')
def TA(r): return T(r)+' '+A(r)

def theme_of(r):
    t=T(r).lower(); a=A(r).lower(); ta=t+' '+a
    if is_foundation(r): return 'foundations'
    # clinical diagnostic/epidemiology AI systematic reviews are off-topic unless about review methods/screening/extraction
    clinical=re.search(r'diagnostic accuracy|diagnostic performance|detection of|diagnosis of|prevalence of|survival|prognosis|randomi[sz]ed|clinical trial|patients|cancer|dental|orthodont|ophthalm|retina|cardiac|cardio|pregnan|obstetric|gynecol|surgery|surgical|pediatric|pediatrics', t)
    methodish=re.search(r'screen|abstract screen|title.and.abstract|data extraction|evidence synthesis|systematic review method|review automation|automation|language model|llm|large language|active learning|asreview|rayyan|elicit|machine learning|artificial intelligence|workflow|pipeline|agent|tool|framework|accuracy|feasibility|evaluation|recommendation', t)
    # screening / review automation
    if re.search(r'screen|abstract screening|title.and.abstract|data extraction|evidence synthesis|systematic review|literature review|meta-analysis', t) and re.search(r'automat|language model|llm|large language|active learning|asreview|rayyan|elicit|machine learning|artificial intelligence|agent|workflow|tool|pipeline|framework|extraction|screening|review method|recommendation|evaluation|accuracy|feasibility|validation|tutorial|prompt', t):
        if not clinical or (re.search(r'screen|extraction|automation|workflow|asreview|rayyan|elicit|review method|evidence synthesis|tutorial|prompt|benchmark|evaluation|accuracy|feasibility', t) and not re.search(r'diagnostic accuracy|diagnostic performance|detection of|diagnosis of|prevalence|survival|prognosis', t)):
            return 'screening'
    # RAG / scientific QA
    if re.search(r'retrieval[- ]augmented|\brag\b', t) and re.search(r'scien|scholar|citation|literature|academic|research|paper|evidence|document|attribution|question answer|biomedical|clinical decision|knowledge graph|multi-hop', t):
        return 'rag'
    # AI scientists / science agents / academic writing
    if re.search(r'ai scientist|autonomous|research agent|scientific agent|science agent|deep research|scientific discovery|scholarly writing|academic writing|scientific writing|writing assistant|literature synthesis|hypothesis generation|research assistant|scholarqa|openscholar|paperqa|storm\b|agentic', t) and re.search(r'scien|scholar|research|academic|literature|writing|discovery|hypothesis|agent|scholarqa|paperqa|storm', t):
        if not re.search(r'cyber|security|uav|drone|penetration|bug fixing|iot|fleet|freight|spacecraft|mining|game|military|attack', t):
            return 'ai_scientists'
    # PDF / document parsing
    if re.search(r'\bpdf\b|document|table|layout|formula|ocr|figure|page', t) and re.search(r'pars|extract|understand|benchmark|conversion|recogn|detection|layout|schema|markdown|vision|multimodal|evaluation|dataset', t) and re.search(r'scien|scholar|academic|document|pdf|table|formula|ocr|layout|page|markdown|bibliograph|reference', t):
        return 'pdf'
    # multi-hop / retrieval foundations
    if re.search(r'multi[- ]hop|multihop|iterative retrieval|agentic retrieval|query expansion|passage retrieval|dense retrieval|\bbm25\b|full[- ]text retrieval|retrieval agent|hybrid retrieval|retrieval benchmark|information retrieval', t):
        if not re.search(r'cyber|security|medical image|remote sensing|recommendation system', t):
            return 'multihop'
    # citation integrity / research integrity
    if re.search(r'citation|reference|hallucinat|fabricat|retract|plagiar|authorship|bibliograph|\bdoi\b|research integrity|academic integrity', t) and re.search(r'verif|accura|hallucinat|fabricat|retract|integrity|error|detect|audit|language model|llm|ai\b|generated|check|quality|risk|eval|benchmark|valid|fake|phantom|ghost|reliab', t):
        if not re.search(r'reference range|reference point|reference interval|reference frame|reference value|reference gene|reference strain|reference material', t):
            return 'citation_integrity'
    # reproducibility / research software
    if re.search(r'reproduc|research software|software citation|open[- ]source|workflow|container|\bfair\b|scientific software|research code|benchmark|software engineering|workflow provenance|computational reproducibility|open science', t):
        if re.search(r'reproduc|research software|software citation|open[- ]source|workflow|container|\bfair\b|scientific software|research code|benchmark|provenance|open science', t):
            return 'repro_software'
    # scholarly search infra
    if re.search(r'scholarly|academic|scientific|bibliographic|citation|little literature|literature', t) and re.search(r'search|retriev|database|index|metadata|coverage|query|discovery|recommend|platform|corpus|openalex|semantic scholar|pubmed|crossref', t):
        if not re.search(r'medical image|remote sensing|cancer|dental|clinical|patient', t):
            return 'search_infra'
    return None

buckets={}
for r in rows:
    if not basic_ok(r): continue
    th=theme_of(r)
    if th:
        buckets.setdefault(th,[]).append(r)

quotas={'foundations':28,'screening':48,'rag':40,'ai_scientists':40,'pdf':38,'multihop':32,'citation_integrity':36,'repro_software':25,'search_infra':23}
# order by score desc, with venue preference tiebreak
rowsout=[]
for th,q in quotas.items():
    cand=sorted(buckets.get(th,[]), key=lambda r: ((r['score'] or 0), venue_rank(r), r['year'] or 0), reverse=True)
    print(f"{th}: pool={len(cand)} quota={q}")
    for r in cand[:min(len(cand), q+10)]:
        print(f"  {r['score']:5.1f} {r['year']} | {r['title'][:110]} | {(r['journal'] or '')[:30]} | {r['doi'] or ''}")
    for r in cand[:q]:
        rowsout.append((th,r))
print('TOTAL SELECTED',len(rowsout),'unique ids',len(set(r['id'] for _,r in rowsout)))
# save all pool info
with open(BASE/'candidate_selection.json','w') as f:
    json.dump([{'theme':th,'id':r['id'],'title':r['title'],'year':r['year'],'journal':r['journal'],'doi':r['doi'],'arxiv_id':r['arxiv_id'],'score':r['score'],'abstract':r['abstract']} for th,r in rowsout], f, ensure_ascii=False, indent=1)
