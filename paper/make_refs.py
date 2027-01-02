import json, re, sqlite3, unicodedata
from pathlib import Path
BASE=Path(__file__).resolve().parent
sel=json.load(open(BASE/'selected_300.json'))
conn=sqlite3.connect(BASE/'library/library.sqlite3'); conn.row_factory=sqlite3.Row

def clean(s):
    if s is None: return ''
    s=str(s)
    s=unicodedata.normalize('NFKC',s)
    for a,b in [('‐','-'),('‑','-'),('‒','-'),('–','-'),('—','-'),('‘',"'"),('’',"'"),('“','"'),('”','"'),('…','...'),('\u00a0',' ')]:
        s=s.replace(a,b)
    s=re.sub(r'\s+',' ',s).strip()
    return s

def esc(s):
    s=clean(s)
    s=s.replace('\\','\\textbackslash{}')
    for ch in ['&','%','#','_']:
        s=s.replace(ch,'\\'+ch)
    # escape $ unless it appears to be math; safest replace all with \$
    s=s.replace('$','\\$')
    s=s.replace('{','\\{').replace('}','\\}')
    s=s.replace('~','\\textasciitilde{}')
    return s

def parse_authors(a):
    if not a: return []
    a=clean(a)
    try:
        obj=json.loads(a)
        if isinstance(obj,list): return [clean(x) for x in obj if clean(x)]
    except Exception: pass
    # fallback split semicolon/comma if plausible
    return [clean(x) for x in re.split(r';| and ',a) if clean(x)]

entries=[]; mapping=[]
for idx,item in enumerate(sel,1):
    r=conn.execute('select * from records where id=?',(item['id'],)).fetchone()
    assert r, item['id']
    key=f'ref{idx:03d}'
    authors=parse_authors(r['authors'])
    if len(authors)>10: auth=' and '.join(authors[:10])+' and others'
    elif authors: auth=' and '.join(authors)
    else: auth='Anonymous'
    title=esc(r['title'])
    # venue
    journal=clean(r['journal'] or '')
    if not journal:
        if r['arxiv_id']: journal='arXiv'
        elif r['url']: journal='Online'
        else: journal=''
    yr=str(r['year']) if r['year'] else 'nd'
    fields=[f'author = {{{auth}}}', f'title = {{{{{title}}}}}', f'year = {{{yr}}}']
    if journal: fields.append(f'journal = {{{esc(journal)}}}')
    if r['doi']: fields.append(f'doi = {{{clean(r["doi"])}}}')
    if r['arxiv_id'] and ('arxiv' in (r['journal'] or '').lower() or not r['doi']):
        fields.append(f'eprint = {{{clean(r["arxiv_id"])}}}')
    if r['url']: fields.append(f'url = {{{clean(r["url"])}}}')
    entry='@article{'+key+',\n  '+',\n  '.join(fields)+'\n}\n'
    entries.append(entry)
    mapping.append({'key':key,'theme':item['theme'],'id':r['id'],'title':r['title'],'year':r['year'],'journal':r['journal'],'doi':r['doi'],'authors':authors,'first_author':authors[0] if authors else 'Anonymous'})

with open(BASE/'refs.bib','w',encoding='utf-8') as f: f.write('\n'.join(entries))
with open(BASE/'refs_map.json','w',encoding='utf-8') as f: json.dump(mapping,f,ensure_ascii=False,indent=1)
print('entries',len(entries))
from collections import Counter
print(Counter(x['theme'] for x in mapping))
print('missing authors',sum(1 for x in mapping if len(x['authors'])==0))
print('first 3 keys', [m['key']+' '+m['title'][:60] for m in mapping[:3]])
print('last 3 keys', [m['key']+' '+m['title'][:60] for m in mapping[-3:]])
