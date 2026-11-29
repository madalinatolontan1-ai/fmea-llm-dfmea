"""Web interface vs API (3 models) and model-vs-model pairwise tests.
Usage: python analysis/models_vs.py <repo_root> analysis/models_vs.json"""
import sys, json, pathlib, statistics as st, itertools
from collections import Counter
ROOT = pathlib.Path(sys.argv[1]); OUT = pathlib.Path(sys.argv[2])
RUNS = ROOT / 'runs' if (ROOT / 'runs').is_dir() else ROOT   # run folders may sit at the repository root
sys.path[:0] = [str(ROOT), str(ROOT / 'pipeline')]
import lab.score as S
from lab.score import verifiability
from lab.rescore import boundary_hit
from scipy.stats import mannwhitneyu, kruskal
rv = S._load_checker()
SETS = {('opus','chat'):'v6_chat/opus', ('opus','api'):'v3_datasheet/opus',
        ('gemini31','chat'):'v6_chat/gemini31', ('gemini31','api'):'v3_datasheet/gemini31',
        ('dsflash','chat'):'v6_chat/dsflash', ('dsflash','api'):'v6_api/dsflash'}
M = ['opus','gemini31','dsflash']; CH = ['chat','api']
runs = {}
for key, d in SETS.items():
    L = []
    for md in sorted((RUNS/d).glob('run_*.md')):
        rows, ap, f = rv(md.read_text(encoding='utf-8'), S._grounding_index)
        ints = lambda k, rs: [r[k] for r in rs if isinstance(r.get(k), int)]
        ini = [r for r in rows if str(r.get('state','')).strip()=='Initial']
        rev = [r for r in rows if str(r.get('state','')).strip()=='Revision']
        nc9 = sum(1 for r in ini if 'none credited' in str(r.get('detection_ctrl','')).lower() and isinstance(r.get('d'),int) and r['d']<=9)
        s = ints('s',rows)
        L.append(dict(run=md.stem, rows=len(rows), vr=verifiability(rows)['verifiable_rate'],
            mean_s=st.mean(s), mean_o=st.mean(ints('o',rows)), mean_d=st.mean(ints('d',rows)),
            s8=sum(x>=8 for x in s)/len(s),
            ap_h=sum(a=='H' for a in ap)/len(ap), ap_m=sum(a=='M' for a in ap)/len(ap), ap_l=sum(a=='L' for a in ap)/len(ap),
            ap_defects=sum(1 for x in f if x[1]=='AP'),
            ini_o=st.mean(ints('o',ini)), ini_d=st.mean(ints('d',ini)), rev_o=st.mean(ints('o',rev)), rev_d=st.mean(ints('d',rev)),
            ncd9=nc9/len(ini) if ini else 0, boundary=sum(boundary_hit(r) for r in rev)/len(rev) if rev else 0))
    runs[key] = L
def holm(ps):
    o = sorted(range(len(ps)), key=lambda i: ps[i]); adj=[0]*len(ps); m=0
    for k,i in enumerate(o): m=max(m,min(1,(len(ps)-k)*ps[i])); adj[i]=m
    return adj
def summ(x): return dict(median=st.median(x), mean=st.mean(x), sd=st.stdev(x), min=min(x), max=max(x))
METRICS = ['vr','mean_s','mean_o','mean_d','s8','ap_h','ap_m','ap_l','ini_d','rev_o','rev_d']
res = {'n': {f'{m}|{c}': len(runs[(m,c)]) for m in M for c in CH}, 'summary': {}, 'chat_vs_api': [], 'kruskal': [], 'pairwise': []}
for m in M:
    for c in CH:
        res['summary'][f'{m}|{c}'] = {k: summ([r[k] for r in runs[(m,c)]]) for k in METRICS + ['rows','ncd9','boundary','ap_defects']}
# 1) re-check chat vs API (primary)
for m in M:
    a=[r['vr'] for r in runs[(m,'chat')]]; b=[r['vr'] for r in runs[(m,'api')]]
    t=mannwhitneyu(a,b,alternative='two-sided'); res['chat_vs_api'].append(dict(model=m,U=float(t.statistic),p=float(t.pvalue)))
for x,a in zip(res['chat_vs_api'], holm([x['p'] for x in res['chat_vs_api']])): x['p_holm']=a
# 2) model vs model: Kruskal-Wallis per channel; family = metrics x channels
FAM = ['vr','mean_s','mean_o','mean_d','s8','ap_h']
for c in CH:
    for k in FAM:
        g=[[r[k] for r in runs[(m,c)]] for m in M]; t=kruskal(*g); n=sum(map(len,g))
        res['kruskal'].append(dict(channel=c,metric=k,H=float(t.statistic),p=float(t.pvalue),eps2=float((t.statistic-len(g)+1)/(n-len(g)))))
for x,a in zip(res['kruskal'], holm([x['p'] for x in res['kruskal']])): x['p_holm']=a
# 3) pairwise Mann-Whitney between models, same family scope
for c in CH:
    for k in FAM:
        for m1,m2 in itertools.combinations(M,2):
            a=[r[k] for r in runs[(m1,c)]]; b=[r[k] for r in runs[(m2,c)]]
            p=1.0 if len(set(a+b))==1 else float(mannwhitneyu(a,b,alternative='two-sided').pvalue)
            res['pairwise'].append(dict(channel=c,metric=k,a=m1,b=m2,p=p,med_a=st.median(a),med_b=st.median(b)))
for x,a in zip(res['pairwise'], holm([x['p'] for x in res['pairwise']])): x['p_holm']=a
OUT.write_text(json.dumps(res, indent=1)); print('ok', res['n'])
