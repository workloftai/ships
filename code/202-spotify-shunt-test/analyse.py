import json,sys
runs=[json.load(open(f)) for f in sys.argv[1:]]
rows=[r for run in runs for r in run]
arms=["A_full","B_digest","C_hybrid"]
print(f"files={len(rows)} questions={sum(len(r['qs']) for r in rows)}")
for a in arms:
    tin=sum(r['arms'][a]['main_in'] for r in rows)
    acc={t:[0,0] for t in ('nav','exact')}
    for r in rows:
        for q,ok in zip(r['qs'],r['arms'][a]['ok']):
            acc[q['type']][0]+=ok; acc[q['type']][1]+=1
    tot=sum(v[0] for v in acc.values()), sum(v[1] for v in acc.values())
    print(f"{a:9s} main_in={tin:7d} ({tin/len(rows):6.0f}/file) acc={tot[0]}/{tot[1]} nav={acc['nav'][0]}/{acc['nav'][1]} exact={acc['exact'][0]}/{acc['exact'][1]}")
rin=sum(r['reader_tokens']['in'] for r in rows); rout=sum(r['reader_tokens']['out'] for r in rows)
print(f"reader in={rin} out={rout}  lines/file={sum(r['lines'] for r in rows)/len(rows):.0f}")
print("C lines read/file:", sum(r['arms']['C_hybrid']['lines_read'] for r in rows)/len(rows))
for r in rows:
    print(f"{r['path'].split('/')[-1]:22s} {r['lines']:4d} " + " ".join(f"{a[0]}:{r['arms'][a]['main_in']:6d}/{sum(r['arms'][a]['ok'])}" for a in arms))
