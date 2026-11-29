"""Per-run metrics, Kruskal-Wallis, bootstrap CI and cause overlap for the six models.
Usage: python analysis/sixmodels.py <repo_root> analysis/six.json"""
import sys, json, re, pathlib, statistics as st, random, itertools
from collections import Counter
ROOT = pathlib.Path(sys.argv[1]); OUT = pathlib.Path(sys.argv[2])
RUNS = ROOT / 'runs' if (ROOT / 'runs').is_dir() else ROOT   # run folders may sit at the repository root
sys.path[:0] = [str(ROOT), str(ROOT / 'pipeline')]
import lab.score as S
from lab.score import verifiability, citations
from lab.rescore import boundary_hit
from scipy.stats import mannwhitneyu, kruskal
rv = S._load_checker()
SETS = {'fable':'v3_datasheet/fable','opus':'v3_datasheet/opus','gpt':'v3_datasheet/gpt','grok':'v3_datasheet/grok',
        'gemini31':'v3_datasheet/gemini31','dsflash':'v6_api/dsflash'}
SIX = ['fable','opus','gpt','grok','gemini31','dsflash']
TOK = re.compile(r'[a-z0-9]+')
STOP = set('the a an of to in on at for and or with from by due is are be as no not into its it this that pin'.split())
toks = lambda t: {w for w in TOK.findall(str(t).lower()) if w not in STOP and len(w) > 2}
jac = lambda a, b: len(a & b) / len(a | b) if a | b else 0.0
runs, causes, meta = {}, {}, {}
for m, d in SETS.items():
    runs[m], causes[m], meta[m] = [], [], []
    for md in sorted((RUNS/d).glob('run_*.md')):
        rows, ap, f = rv(md.read_text(encoding='utf-8'), S._grounding_index)
        v = verifiability(rows); o = v['overall']; sl = v['slots']; c = citations(rows)
        cnt = Counter(x[1] for x in f)
        ints = lambda k, rs: [r[k] for r in rs if isinstance(r.get(k), int)]
        ini = [r for r in rows if str(r.get('state','')).strip()=='Initial']
        rev = [r for r in rows if str(r.get('state','')).strip()=='Revision']
        nc = lambda t: sum(1 for r in ini if 'none credited' in str(r.get('detection_ctrl','')).lower() and isinstance(r.get('d'),int) and r['d']<=t)
        s = ints('s', rows)
        cz = {}
        for r in ini:
            if r.get('cause'): cz[(r.get('signal'), r.get('mode'), r['cause'])] = toks(r['cause'])
        causes[m].append(cz)
        runs[m].append(dict(run=md.stem, rows=len(rows), n_causes=len(cz), vr=v['verifiable_rate'],
            mismatch=o.get('mismatch',0)/sl, unverifiable=o.get('unverifiable',0)/sl, no_rationale=o.get('no_rationale',0)/sl,
            citation=c['citation_rate'], ds_abstain=c['abstention_rate'],
            boundary=sum(boundary_hit(r) for r in rev)/len(rev) if rev else 0,
            ncd9=nc(9)/len(ini) if ini else 0, ncd8=nc(8)/len(ini) if ini else 0, ncd7=nc(7)/len(ini) if ini else 0,
            ini_n=len(ini), ini_d10=sum(1 for r in ini if r.get('d')==10),
            mean_s=st.mean(s), mean_o=st.mean(ints('o',rows)), mean_d=st.mean(ints('d',rows)),
            s8=sum(x>=8 for x in s)/len(s), s8_n=sum(x>=8 for x in s), s_n=len(s),
            ap_h=sum(a=='H' for a in ap)/len(ap), ap_m=sum(a=='M' for a in ap)/len(ap), ap_l=sum(a=='L' for a in ap)/len(ap),
            AP=cnt.get('AP',0), MONO=cnt.get('MONOTONICITY',0), INIT=cnt.get('INITIAL-STATE',0), SEV=cnt.get('SEVERITY',0),
            EDITION=cnt.get('EDITION',0), GROUNDING=cnt.get('GROUNDING',0)))
        mj = md.with_suffix('.meta.json')
        if mj.exists():
            j = json.loads(mj.read_text(encoding='utf-8')); u = j.get('usage') or {}
            think = (u.get('output_tokens_details') or {}).get('thinking_tokens') or (u.get('completion_tokens_details') or {}).get('reasoning_tokens') or u.get('thoughtsTokenCount') or u.get('reasoning_tokens')
            meta[m].append(dict(req=j.get('model_requested'), rep=j.get('model_reported'), ts=j.get('timestamp'), effort=j.get('effort'), think=think, trunc=j.get('truncated')))
def holm(ps):
    o = sorted(range(len(ps)), key=lambda i: ps[i]); adj=[0]*len(ps); mx=0
    for k,i in enumerate(o): mx=max(mx,min(1,(len(ps)-k)*ps[i])); adj[i]=mx
    return adj
def boot(x, B=10000, seed=20260918):
    rnd = random.Random(seed); ms = sorted(st.mean(rnd.choices(x, k=len(x))) for _ in range(B))
    return ms[int(0.025*B)], ms[int(0.975*B)-1]
summ = lambda x: dict(median=st.median(x), mean=st.mean(x), sd=st.stdev(x), min=min(x), max=max(x))
METRICS = ['vr','mismatch','unverifiable','citation','ds_abstain','boundary','ncd9','mean_s','mean_o','mean_d','s8','ap_h','rows','n_causes']
res = {'n': {m: len(runs[m]) for m in SETS}, 'summary': {}, 'meta': {}, 'primary': [], 'ci': {}, 'kruskal': [], 'pooled': {}, 'overlap': {}, 'runs': {m: runs[m] for m in SIX}}
for m in SIX:
    res['summary'][m] = {k: summ([r[k] for r in runs[m]]) for k in METRICS + ['ap_m','ap_l','EDITION','GROUNDING','AP','MONO','INIT','SEV','no_rationale']}
    res['ci'][m] = boot([r['vr'] for r in runs[m]])
    R = runs[m]
    res['pooled'][m] = dict(s8_share=sum(r['s8_n'] for r in R)/sum(r['s_n'] for r in R), ini_n=sum(r['ini_n'] for r in R), ini_d10=sum(r['ini_d10'] for r in R),
        ncd_runs=sum(1 for r in R if r['ncd9']>0), ncd_shares=[round(r['ncd9'],2) for r in R if r['ncd9']>0],
        edition_runs=sum(1 for r in R if r['EDITION']>0), grounding_runs=sum(1 for r in R if r['GROUNDING']>0),
        mean_s_runs=[round(r['mean_s'],1) for r in R], rows_mean=st.mean(r['rows'] for r in R))
    res['meta'][m] = meta[m]
# model vs model (six), Kruskal-Wallis per metric, Holm across metrics
for k in METRICS:
    g = [[r[k] for r in runs[m]] for m in SIX]
    if len(set(sum(g, []))) == 1: res['kruskal'].append(dict(metric=k, H=0.0, p=1.0, eps2=0.0)); continue
    t = kruskal(*g); n = sum(map(len, g))
    res['kruskal'].append(dict(metric=k, H=float(t.statistic), p=float(t.pvalue), eps2=float((t.statistic-len(g)+1)/(n-len(g)))))
for x, a in zip(res['kruskal'], holm([x['p'] for x in res['kruskal']])): x['p_holm'] = a
# cause overlap
def best(cz, pool):
    out = []
    for (sig, mode, _), t in cz.items():
        cands = [tt for p in pool for (s2, m2, _), tt in p.items() if m2 == mode]
        if cands: out.append(max(jac(t, c) for c in cands))
    return st.mean(out) if out else 0.0
for m in SIX:
    within = [best(cz, [p for j, p in enumerate(causes[m]) if j != i]) for i, cz in enumerate(causes[m])]
    across = [best(cz, [p for m2 in SIX if m2 != m for p in causes[m2]]) for cz in causes[m]]
    res['overlap'][m] = dict(within=st.mean(within), across=st.mean(across))
OUT.write_text(json.dumps(res, indent=1)); print('ok', res['n'])
