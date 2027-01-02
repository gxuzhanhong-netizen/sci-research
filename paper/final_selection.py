import sqlite3, re, json
from pathlib import Path
BASE=Path(__file__).resolve().parent
c=sqlite3.connect(BASE/'library/library.sqlite3'); c.row_factory=sqlite3.Row
recs={r['id']:r for r in c.execute('select * from records')}

def ids(s): return [x.strip() for x in s.replace('\n',' ').split(',') if x.strip()]

A=ids('''e0e22b5f07b5,3e7369125bf6,872a5a516b11,7950641026d3,96eb2152e1ac,c695f64721ca,20a6d9e03806,c902412d84f6,13134afb1e04,6144970c58b4,e32ed93d272d,c1f2d138a1e5,746350f7cedd,23f02b221d3b,bcb70ac7fff0,e8f29f12e248,3cf852704ee0,23299cb7f2fa,d271bdf6eba1,e6382b1302cf,57df2c09ae0d,bb46ef60925d,88bd69b2e278,46418fb0d26a,b232d07032bc,273cd21cbe28,4398e12d7e56,fac9a093a6ee,cd4d80c6f07d,bbb5712a6086,4b4bfa0f4b15,90f208765cbd,9fc64f8ac846,364327533b57,7421b3fac48d,8a8900934ce8''')
B=ids('''fc5e70ea2bb1,4ced7dd13f33,0306794d4b73,04b16ff3d7b9,72f2080fbcd6,46af2e2dea79,1a2e3cd5f9b9,091861b0585f,ba03649eaa24,a1898627d12d,e78f308f90c9,6ed796128c1b,e47924caf6e0,f432179f48b1,44d80db04c0d,d44cc07e4924,a64b05474ded,6da3fff1e5b7,f922418320db,d42d7a07241d,6004e01377f5,2ee767fe68be,c94cfff76b39,03023e2260c1,8c06f3210f22,2339d046ea6a,13bcaa9fd6cb,73caff24c1b8,93c55c5dbd18,ef56073b85c7,71e34edd4f09,3c2a7a386f62,521b9d1b6b55,d57db5971e6c,01f832790733,0317b5d47634,b18b0471988b,ae1217b05e4f,df080e1d0525,a35ae086b901,53e42077c24a,5698d8efa8d2,8ea3c9384e1e,eddc57c5bcfb,b659cd4813d6,4399ba5b36c8,f8cd8638b099,9ae03f6b942b,b2e59994262b,bf3f6fb51e0b,5697a4a18e08,ab450a7dc640,08d7322314d5,bfd1a4c50930,d246bcb74a58,8c522f2b9b2b,8230314bc2a7,7ddb42616401,5d31a31bf86e,5db09e00a4e3,a6e0fe0bc3c6,97e511df2e7c,3f7e552437b7,b596fb481938,85142bccf03e,e9576dcffcec,cc71b2348fc8,2d21a022ce9b,8e67e74a2659''')
C=ids('''cee5a2d8f739,1cee82a287d3,f11c1e06a85e,59259f0cee69,693fe7c9b1a3,50c3357f68d7,df24488416b2,2bddf87c2a8c,e719d2bf1791,3ff4d5eea212,a11401b24def,5b2495b1aaf0,4e10c1138e0a,2a89e4148ad3,2b4482a5d364,579104d788d7,6f9e4e0979d0,5f8e5ee9031b,dc1782265ba8,6f7e77f365b2,736ec23c57a7,ae7bd77a0b1a,26a9bfeb124c,7aeb8d7da92e,631362ee834,71b17c5eaa5c''')
D=ids('''65e79b18cedf,63a5b811dc14,7cefed1f7b7f,48d445a41d68,ec1b90d08cfd,968e8c428353,b87d7d338fc4,b3bac6a0e082,b3eecc112686,4dd2ece2dcd0,8030a06082df,023cfcf9b63f,a4029d2bd83b,5248e0d8dcd9,00d35cf3e79c,d1f097c3a0c4,c085648b3047,f3e517b26196,83b70abdeb66,378e4bff2ac2,ac1d46b6b074,6481eb0a9bc7,113194d3ee87,db6df82261cb,6a6a8f91402c,9459cfec6ddf,05847c292651,63a389e4b75c,28d1ab318282,1ef58a0948c4''')
E=ids('''79e7fafb0ca2,48e43a1f1120,9217e676e882,2febbdd4a024,aefaaf39a119,4d1a31b341d8,58ff1374759d,488bdf490878,ed31c593fdb9,ad18f192ae32,c34428424fba,c7e994b62ca2,c30e615bbd89,3982c3e0d69e,18b4e2e8a49a,c10efd5f9d49,316a564d994a,b4988171878b,5f082486adc2,16ea5c8a38a9,2b19c6afdb31,f155397517f9,a6951849eac2,9de3280562c2,6248ddcb8708,6947375ecd2c,85563ad37378,6f0793a8edb7,22706b7d58a5,7da1565e818a''')
F=ids('''9fa9fd0345e7,000f9188bf06,00593314673b,403d085fbe08,f635d20d197a,d43b14b325b8,eefc8eb25a12,1a3f23c2748f,2fcb1aeb389e,abc2e1e9c70f,c8468ad01ba2,5f8e5ee9031b,dc1782265ba8,6f7e77f365b2,736ec23c57a7,ae7bd77a0b1a,579104d788d7,2b4482a5d364,631362ee834,71b17c5eaa5c''')
G=ids('''36424bc555a9,ea71e3251c36,190be6558058,c58921ce3231,d6b1cbe4fd9b,bdc0b0b82edf,67d29e6ad3d6,6ad636b54631,b79fbe418776,9967dbd077be,882416174cca,9ac2e372e01d,708c769442dc,382b755c7867,4a9d6a84a079,11ac83053f74,f689bf292468,9da211bb5ff2,7cd639c66d99,57725a6223b1,02550b212144,1144b7b52266,a07b700ade53,cc029e99200d,7d947940ee6f,0fb6c06f572a,32acee3956d3,102b1d51d3ac''')
H=ids('''869c54508a9c,9fd92f114c1c,db7f1801925f,4ea3a1c836d4,ee3c09856217,c60365eed116,68fa52e9f6b3,0417e6079c94,cc8f94b1be74,4823717bfd20,41fe5b4a5b69,5a5225299c46,ed4d29a39446,5da8a3ac282e,faa6112faf3d,b185ace4490f,60b958c18542,952aa994a84c,2ce7c86c27d3,8a0000000000''')
I=ids('''eeec3b0db13f,7b36a841df66,7cfd04382a60,5d3490fd3077,7c902772bcea,07e43a2d529e,d8778224a5e7,04f96e7fab82,cc4a39ab3a75,f0f0abf6dd47,aa8719ab315d,002c6f337008,7b4e9e587a07,c8dc0236d101,e87fd69fae1b,9b6a1dd0102d,68afc81d1fe7,61f435bfee4b,2d76b20eceba,3a410a1e54fe''')
BUCKETS={'foundations':A,'screening':B,'rag':C,'agents':D,'pdf':E,'retrieval':F,'integrity':G,'repro':H,'search_infra':I}
# validate
missing=[]
for th,lst in BUCKETS.items():
    for i in lst:
        if i not in recs: missing.append((th,i))
print('MISSING:',missing)
print('raw counts', {k:len(v) for k,v in BUCKETS.items()}, 'sum',sum(len(v) for v in BUCKETS.values()))
def norm(t):
    t=re.sub(r'^(the|a|an)\s+','',t.lower())
    return re.sub(r'[^a-z0-9]+',' ',t).strip()
selected=[]; seen_ids=set(); seen_titles={}
for th,lst in BUCKETS.items():
    for i in lst:
        if i not in recs: continue
        key=norm(recs[i]['title'])
        if i in seen_ids or key in seen_titles: continue
        seen_ids.add(i); seen_titles[key]=i
        selected.append((th,recs[i]))
print('deduped',len(selected))

# Reserve curated IDs to fill to 300
RESERVE=ids('''ab98788216b2,0cb09b49bfae,4d1a31b341d8,1aedd95519d4,8675fadfe61c,f448c5ea15dc,c664ea8f3a1e,797f9917cdcf,5f4d4da88cbb,d246bcb74a58,3f7e552437b7,5db09e00a4e3,a6e0fe0bc3c6,97e511df2e7c,378e4bff2ac2,c085648b3047,0fb6c06f572a,32acee3956d3,102b1d51d3ac,f3e517b26196,4b8bfa0f4b15,60b958c18542,952aa994a84c,faa6112faf3d,b185ace4490f,2ce7c86c27d3,61f435bfee4b,2d76b20eceba,3a410a1e54fe,8a8900934ce8,c902412d84f6,364327533b57,9fc64f8ac846,1a8084bab642,2ce7c86c27d3''')
# plus extra fallbacks from vetted list
RESERVE += ids('''aa8719ab315d,3982c3e0d69e,58ff1374759d,488bdf490878,ed31c593fdb9,ad18f192ae32,c34428424fba,c7e994b62ca2,c30e615bbd89,18b4e2e8a49a,c10efd5f9d49,316a564d994a,b4988171878b,16ea5c8a38a9,7da1565e818a,6947375ecd2c,85563ad37378,6f0793a8edb7,22706b7d58a5''')
RESERVE += ids('''f1a1dd4bdf3c,44c3d5fff8d7,881f8c6986ed,8d649b25b4fd,0132780cb7a3,b1b7f52bdd53,62f943b8b485,a343684281c8,2d27a3d526ad,9a6def738b02,f84d5877cfa6,16763f2e7b49,8e8114348dd2,d51aebd02788,5599e761d416,6ed0e0b3bba3,ad4729be3605,b83647c40056,6572db2e1b70,8bef97290ecc,531874311079,a84dffce5943,b548027b2037,c1f1361ebcc8,b65554b75d05,d634e2479abb''')
for i in RESERVE:
    if len(selected)>=300: break
    if i in recs and i not in seen_ids and norm(recs[i]['title']) not in seen_titles:
        th='reserve' if not any(i in v for v in BUCKETS.values()) else 'reserve'
        seen_ids.add(i); seen_titles[norm(recs[i]['title'])]=i; selected.append((th,recs[i]))
print('after reserve',len(selected))

# If over 300, trim from end of largest buckets (screening first) keeping curated foundations
if len(selected)>300:
    # preserve order, remove from buckets with most items beyond min
    counts={}
    for th,r in selected: counts[th]=counts.get(th,0)+1
    need=len(selected)-300
    keep=[]; removed=[]
    for th,r in reversed(selected):
        if need>0 and th not in ('foundations','rag','agents','pdf','integrity','search_infra') and counts[th]>10:
            removed.append((th,r)); counts[th]-=1; need-=1
        else: keep.append((th,r))
    selected=list(reversed(keep))
    print('trimmed',len(removed),'remaining',len(selected))
print('FINAL',len(selected),'unique ids',len(set(r['id'] for _,r in selected)))
with open(BASE/'selected_300.json','w') as f:
    json.dump([{'theme':th,'id':r['id'],'title':r['title'],'year':r['year'],'journal':r['journal'],'doi':r['doi'],'arxiv_id':r['arxiv_id'],'authors':r['authors'],'abstract':r['abstract'],'url':r['url'],'score':r['score']} for th,r in selected],f,ensure_ascii=False,indent=1)
for th,r in selected:
    print(f"{th[:4]} | {r['year']} | {r['title'][:105]} | {(r['journal'] or '')[:22]} | {r['doi'] or r['arxiv_id'] or ''}")
