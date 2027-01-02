import sqlite3, re, json
from pathlib import Path
BASE=Path(__file__).resolve().parent
c=sqlite3.connect(BASE/'library/library.sqlite3'); c.row_factory=sqlite3.Row
rows={r['id']:r for r in c.execute('select * from records')}

def norm(t): return re.sub(r'[^a-z0-9]+',' ',t.lower()).strip()

CURATED=[
'e0e22b5f07b5','7950641026d3','96eb2152e1ac','c695f64721ca','20a6d9e03806','c1f2d138a1e5','746350f7cedd',
'bb46ef60925d','46418fb0d26a','273cd21cbe28','4398e12d7e56','fac9a093a6ee','cd4d80c6f07d',
'cee5a2d8f739','1cee82a287d3','f11c1e06a85e','59259f0cee69','693fe7c9b1a3','50c3357f68d7','df24488416b2',
'79e7fafb0ca2','48e43a1f1120','9217e676e882','2febbdd4a024','aefaaf39a119','bbb5712a6086','9fa9fd0345e7',
'2bddf87c2a8c','ad7130776cfe','65e79b18cedf','48d445a41d68','85563ad37378','6f0793a8edb7','a6951849eac2',
'eeec3b0db13f' if False else 'eeec3b0db13f'
]
# verify ids
for i in CURATED:
    if i not in rows: print('MISSING CURATED',i)
CURATED=[i for i in CURATED if i in rows]

BANNED=re.compile(r'zenodo|open science framework|\bosf\b|research square|authorea|ssrn|preprints?\.org|medrxiv|biorxiv|figshare|hal\b',re.I)
def usable(r):
    if not r or not r['title'] or len(r['title'])<18: return False
    if not r['year'] or r['year']<1990 or r['year']>2027: return False
    if BANNED.search(r['journal'] or ''): return False
    if not (r['doi'] or r['arxiv_id'] or r['url']): return False
    if re.search(r'\b(correction|erratum|retraction statement|retraction notice|peer review #|faculty opinions|editorial|comment on|reply to|author response)\b', r['title'], re.I): return False
    return True

seen=set(CURATED)
selected=[]
for i in CURATED:
    selected.append(('foundations',rows[i])); seen.add(i); seen.add(norm(rows[i]['title']))

THEMES={
 'screening': dict(
   inc=r'(screen|screening|abstract screening|title.and.abstract|title/abstract|data extraction|full.text screening|evidence synthesis|review automation|literature screening|systematic review|meta-analysis|scoping review|evidence extraction)',
   req=r'(language model|llm|large language|gpt|chatgpt|asreview|rayyan|elicit|active learning|machine learning|artificial intelligence|automat|agent|agentic|workflow|pipeline|prompt|tutorial|framework|tool|benchmark|accuracy|efficiency|feasibility|validation|evaluation|human-in-the-loop|decision|stopping|search strateg|reporting|bias assessment|evidence synthesis|data extraction|screening)',
   ban=r'(diagnostic accuracy|diagnostic performance|detection of|diagnosis of|prevalence|prognosis|survival|randomi[sz]ed|clinical trial|patients|breast cancer|cervical cancer|lung cancer|tumor|tumour|orthodont|ophthalm|retina|cardiac|cardio|pregnan|obstetric|gynecol|surgery|surgical|pediatric|fracture|colonoscopy|heart failure|epilepsy|autism|depression|anxiety|diabetes|stroke|alzheimer|parkinson|hiv|anemia|digital pathology|radiology|imaging|mammograph|\becg\b|\beeg\b|wearable|carcinoma|lesion|polyp|disease|dentist|dental|obesity|nutrition|physical activity|smoking|telehealth|mental health|speech emotion|labour market|water conservation|bees|mathematics|ophthalmic|ophthalmology|dental|oral|maxillofacial|orthopaedic|orthopedic|cardiovascular|pulmon|asthma|copd|kidney|liver|hepat|gastro|urolog|neurolog|psychiat)',
   quota=48),
 'rag': dict(
   inc=r'(retrieval[- ]augmented|\brag\b)',
   req=r'(scien|scholar|academic|literature|citation|paper|research|evidence|document|attribution|biomedical literature|scientific literature|knowledge graph)',
   ban=r'(medical question|clinical|patient|radiology|ophthalm|cancer|tumou?r|dental|surgery|heart failure|alzheimer|parkinson|diabetes|stroke|depression|anxiety|covid|hiv|anemia|legal|amharic|agricultur|aviation|spine|inborn|viral protein|protein function|product recommendation|customer|finance|financial|educational|school|textbook)',
   quota=34),
 'agents': dict(
   inc=r'(ai scientist|autonomous|research agent|scientific agent|science agent|deep research|scientific discovery|scholarly writing|academic writing|scientific writing|research assistant|literature synthesis|hypothesis generation|agentic|research automation|scientific research)',
   req=r'(scien|scholar|research|academic|literature|writing|discovery|hypothesis|paper|evidence|agent)',
   ban=r'(cyber|security|uav|drone|attack|fleet|freight|spacecraft|space exploration|mining|game|military|penetration|bug fixing|red team|firmware|enterprise resource|surgical|clinical|patient|ophthalm|medical education|diagnosis|robot|autonomous vehicle|self-driving|power grid|battery|manufactur|industrial|chemistry|drug discovery|materials|protein|genom|weather|climate|irrigation|groundwater|biology|biomedical|metabolomics|neuroscience|physics|quantum|remote sensing|energy|finance|legal)',
   quota=34),
 'pdf': dict(
   inc=r'(\bpdf\b|document|table|layout|formula|ocr|figure|page)',
   req=r'(scien|scholar|academic|document|\bpdf\b|table|formula|ocr|layout|page|markdown|bibliograph|reference)',
   ban=r'(watermark|financial|medical|clinical|patient|radiology|handwritten|Arabic|Chinese|multilingual|geoscience|protein|chemical reaction|enzyme|financial|invoice|receipt|layoutlm|ui\b|screen)',
   quota=32),
 'retrieval': dict(
   inc=r'(multi[- ]hop|multihop|iterative retrieval|iterative evidence retrieval|agentic retrieval|query expansion|passage retrieval|dense retrieval|\bbm25\b|full[- ]text retrieval|retrieval agent|hybrid retrieval|retrieval benchmark|information retrieval|retrieval-augmented|retrieval augmented)',
   req=r'(retriev|question answering|\bqa\b|benchmark|search)',
   ban=r'(legal|clinical|medical|patient|amharic|finance|agricultur|aviation|remote sensing|recommender|recommendation system|software fault|source code|code search|product|e-commerce|fashion|image retrieval|video retrieval|multimodal|table|sql|text-to-sql|conversational|dialogue)',
   quota=24),
 'integrity': dict(
   inc=r'(citation|reference|hallucinat|fabricat|retract|plagiar|authorship|bibliograph|\bdoi\b|research integrity|academic integrity|scholarly communication)',
   req=r'(verif|accura|hallucinat|fabricat|retract|integrity|error|detect|audit|language model|llm|\bai\b|generated|check|quality|risk|eval|benchmark|valid|fake|phantom|ghost|reliab|trust)',
   ban=r'(reference range|reference point|reference interval|reference frame|reference value|reference gene|reference strain|reference material|reference dose|diagnostic accuracy of|clinical|patient|dental|oral|maxillofacial|radiology|anatomy|otolaryng|spine surgery|conjunctivitis|medical education|health professions|vision-language|multimodal|image|jailbreak|adversarial|fine-tuning|reward|alignment)',
   quota=32),
 'repro': dict(
   inc=r'(reproduc|research software|software citation|open[- ]source|workflow|container|\bfair\b|scientific software|research code|benchmark|software engineering|provenance|open science|computational reproducibility)',
   req=r'(reproduc|research software|software|open[- ]source|workflow|container|\bfair\b|benchmark|provenance|open science|pipeline|code|data|audit|transparen)',
   ban=r'(clinical|patient|cancer|tumou?r|dental|medical image|eeg|bci|bioimage|astronom|biomolecular|bio-macromolecular|openebench|embeddings|retrieval|medical|health|disease|drug|genom|proteom|climate|hydrolog|flood|remote sensing|spectral|sensor|satellite|robot|battery|solar|photovoltaic|quantum|neural network optimization|federated)',
   quota=24),
 'search_infra': dict(
   inc=r'(scholarly|academic|scientific|bibliographic|citation|literature|openalex|semantic scholar|pubmed|crossref|google scholar|scopus|web of science)',
   req=r'(search|retriev|database|index|metadata|coverage|query|discovery|recommend|platform|corpus|openalex|semantic scholar|pubmed|crossref|google scholar|scopus|web of science|bibliometric|scientometric)',
   ban=r'(medical image|remote sensing|cancer|dental|clinical|patient|ophthalm|diagnosis|imaging|radiology|surgery|hiv|covid|diabetes|mental health|nursing|education)',
   quota=20),
 'meth_llm': dict(
   inc=r'(large language model|llm|generative ai|chatgpt|gpt-4|language model)',
   req=r'(systematic review|literature review|meta-analysis|evidence|research|scientific|scholarly|academic|writing|review|bibliograph|reference|citation)',
   ban=r'(clinical|patient|cancer|tumou?r|dental|orthodont|ophthalm|radiology|surgery|anatomy|medical education|health|disease|diagnosis|nursing|pharmacy|toxicology|microbiology|exam|student|physician|doctor|hospital|vaccine|hiv|covid|diabetes|depression|anxiety|autism|stroke|alzheimer|parkinson|cardiac|obesity|nutrition|dentistry|oral|maxillofacial|orthopaedic|orthopedic|pediatric|pediatrics|gynecol|obstetric|pregnan|kidney|liver|hepat|gastro|urolog|neurolog|psychiat|ophthalmology|dermatolog|pathology|cystoscopy|colonoscopy|endoscop|radiography|ultrasound|mri|ct\b|ecg|eeg)',
   quota=24),
}
# assign totals: curated 34 + 48+34+34+32+24+32+24+20+24 = 306; trim later to 300 by dropping lowest score from largest buckets? We'll choose quotas sum 300 after seeing curated count
print('curated count',len(CURATED))

def pick(theme,cfg):
    pat=re.compile(cfg['inc'],re.I); req=re.compile(cfg['req'],re.I); ban=re.compile(cfg['ban'],re.I)
    cand=[]
    for r in rows.values():
        if r['id'] in seen or not usable(r): continue
        t=r['title']
        if not pat.search(t) or not req.search(t) or ban.search(t): continue
        # scoring: base relevance + keyword bonuses
        s=(r['score'] or 0)*0.25 + min((r['times_cited'] or 0),2000)**0.5*0.35
        tl=t.lower()
        bonus_terms=['scientific literature','systematic review','systematic reviews','meta-analysis','evidence synthesis','citation','reference','retrieval-augmented','multi-hop','iterative','pdf','document','benchmark','large language model','llm','academic writing','scientific writing','reproduc','research software','fair','asreview','rayyan','elicit','screening','data extraction','openalex','semantic scholar','prisma','audit','reliability','validation','evaluation']
        for b in bonus_terms:
            if b in tl: s+=1.2
        if r['doi']: s+=0.8
        if re.search(r'^arxiv',r['journal'] or '',re.I): s-=0.5
        cand.append((s,r))
    cand.sort(key=lambda x:x[0], reverse=True)
    return [r for _,r in cand[:cfg['quota']]], [ (round(s,1),r['title'][:100]) for s,r in cand[:cfg['quota']+15]]

buckets_out={}
for name,cfg in THEMES.items():
    picked,debug=pick(name,cfg)
    print(f"\n### {name} picked {len(picked)}")
    for r in picked:
        print(f" {r['id']} {r['year']} | {r['title'][:120]} | {(r['journal'] or '')[:26]} | {r['doi'] or r['arxiv_id'] or ''}")
        seen.add(r['id']); seen.add(norm(r['title']))
    buckets_out[name]=picked

# Save selected
out=[]
for th,r in selected:
    out.append({'theme':th,'id':r['id'],'title':r['title'],'year':r['year'],'journal':r['journal'],'doi':r['doi'],'arxiv_id':r['arxiv_id'],'authors':r['authors'],'abstract':r['abstract'],'url':r['url'],'score':r['score']})
for th,picks in buckets_out.items():
    for r in picks:
        out.append({'theme':th,'id':r['id'],'title':r['title'],'year':r['year'],'journal':r['journal'],'doi':r['doi'],'arxiv_id':r['arxiv_id'],'authors':r['authors'],'abstract':r['abstract'],'url':r['url'],'score':r['score']})
print('\nTOTAL',len(out),'unique',len(set(x['id'] for x in out)))
with open(BASE/'selected_300_draft.json','w') as f: json.dump(out,f,ensure_ascii=False,indent=1)
