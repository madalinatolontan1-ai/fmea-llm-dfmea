import sys, json, re, pathlib, statistics as st, itertools
ROOT = pathlib.Path(sys.argv[1]); sys.path[:0] = [str(ROOT), str(ROOT/'pipeline')]
RUNS = ROOT / 'runs' if (ROOT / 'runs').is_dir() else ROOT   # run folders may sit at the repository root
import lab.score as S
rv = S._load_checker()
SETS = {'fable':'v3_datasheet/fable','opus':'v3_datasheet/opus','gpt':'v3_datasheet/gpt','grok':'v3_datasheet/grok','gemini31':'v3_datasheet/gemini31','dsflash':'v6_api/dsflash'}
TOK = re.compile(r'[a-z0-9]+'); STOP = set('the a an of to in on at for and or with from by due is are be as no not into its it this that pin'.split())
toks = lambda t: {w for w in TOK.findall(str(t).lower()) if w not in STOP and len(w) > 2}
jac = lambda a, b: len(a & b) / len(a | b) if a | b else 0.0
C = {}
for m, d in SETS.items():
    C[m] = []
    for md in sorted((RUNS/d).glob('run_*.md')):
        rows, ap, f = rv(md.read_text(encoding='utf-8'), S._grounding_index)
        C[m].append({(r.get('signal'), r.get('mode'), r['cause']): toks(r['cause']) for r in rows if str(r.get('state','')).strip()=='Initial' and r.get('cause')})
def pair(a, b):
    out = []
    for (s, mo, _), t in a.items():
        c = [tt for (s2, m2, _), tt in b.items() if m2 == mo]
        if c: out.append(max(jac(t, x) for x in c))
    return st.mean(out) if out else None
res = {}
for m in SETS:
    w = [pair(a, b) for i, a in enumerate(C[m]) for j, b in enumerate(C[m]) if i != j]
    x = [pair(a, b) for a in C[m] for m2 in SETS if m2 != m for b in C[m2]]
    w = [v for v in w if v is not None]; x = [v for v in x if v is not None]
    res[m] = dict(within=st.mean(w), across=st.mean(x), within_min=min(w), within_max=max(w))
print({m: {k: round(v,3) for k, v in r.items()} for m, r in res.items()})
json.dump(res, open(sys.argv[2], 'w'), indent=1)
