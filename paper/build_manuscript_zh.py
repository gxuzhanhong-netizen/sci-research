import re, json
from pathlib import Path
BASE=Path(__file__).resolve().parent
def R(a,b): return [f'ref{i:03d}' for i in range(a,b+1)]
G={
'prisma_core': R(1,6),
'prisma_ext': R(7,11),
'bias_core': R(12,17),
'bias_tools': R(18,21)+[f'ref{i:03d}' for i in [35,36,272,273]],
'fair_software': [f'ref{i:03d}' for i in [22,23,24,25,231,245,246,247,287]],
'openinfra': [f'ref{i:03d}' for i in [22,23,24,25,231,245,246,247,287]],
'scholarly_index': [f'ref{i:03d}' for i in [26,27,248,251]],
'tools': R(28,30),
'reporting_meta': R(31,34),
'screen_active': R(37,43),
'screen_llm_overview': R(44,52),
'screen_llm_eval1': R(53,62),
'screen_llm_eval2': R(63,72),
'screen_prompt': R(73,86),
'data_extract1': R(87,95),
'data_extract2': R(96,105),
'rag_systems': R(106,119),
'rag_iter': R(120,127)+['ref297'],
'rag_bench': R(128,130),
'ir_classic': R(190,200),
'agents_systems': R(131,142)+['ref268'],
'agents_writing': R(143,150),
'agents_eval': R(151,159),
'agents_extra': ['ref296','ref299','ref300'],
'pdf_models': R(160,170),
'pdf_tables': R(171,180),
'pdf_bench': R(181,189),
'pdf_llm': [f'ref{i:03d}' for i in range(276,284)]+['ref298'],
'integrity_citation': R(201,212),
'integrity_ethics': R(213,228),
'repro1': R(229,238),
'repro2': R(239,244)+['ref274','ref275'],
'search_infra': R(248,267),
'search_meta': [f'ref{i:03d}' for i in list(range(284,287))+list(range(288,296))],
'writing_misc': R(269,271),
}
# coverage check
allkeys=set()
for k,v in G.items(): allkeys.update(v)
expected={f'ref{i:03d}' for i in range(1,301)}
print('missing from groups:', sorted(expected-allkeys))
print('extra in groups:', sorted(allkeys-expected))
tpl=(BASE/'manuscript_template_zh.tex').read_text()
ph=set(re.findall(r'@@([A-Za-z0-9_]+)@@',tpl))
print('placeholders used:',len(ph),'undefined:',sorted(ph-set(G)))
print('groups never used:',sorted(set(G)-ph))
used=set()
def repl(m):
    name=m.group(1)
    if name not in G:
        raise KeyError(name)
    keys=G[name]
    used.update(keys)
    return '\\citep{'+','.join(keys)+'}'
out=re.sub(r'@@([A-Za-z0-9_]+)@@',repl,tpl)
print('keys cited:',len(used),'uncited:',sorted(expected-used))
# write mapping with expansion for audit
(BASE/'manuscript_zh.tex').write_text(out,encoding='utf-8')
json.dump(G,open(BASE/'citation_groups_expanded_zh.json','w'),indent=1)
print('wrote manuscript_zh.tex chars',len(out))
