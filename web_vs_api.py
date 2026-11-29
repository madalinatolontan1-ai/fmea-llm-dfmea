"""Web interface vs API for three models: the 14 per-run metrics of the paper,
two-sided Mann-Whitney per metric and model, Holm across all 42 tests.
Usage: python analysis/web_vs_api.py <repo_root> analysis/web_vs_api.json"""
import sys, json, re, pathlib, statistics as st
from collections import Counter
ROOT = pathlib.Path(sys.argv[1]); OUT = pathlib.Path(sys.argv[2])
RUNS = ROOT / 'runs' if (ROOT / 'runs').is_dir() else ROOT   # run folders may sit at the repository root
sys.path[:0] = [str(ROOT), str(ROOT / 'pipeline')]
import lab.score as S
from lab.score import verifiability, citations
from lab.rescore import boundary_hit
from scipy.stats import mannwhitneyu
rv = S._load_checker()
PAIRS = {'opus': ('v6_chat/opus', 'v3_datasheet/opus'),
         'gemini31': ('v6_chat/gemini31', 'v3_datasheet/gemini31'),
         'dsflash': ('v6_chat/dsflash', 'v6_api/dsflash')}
METRICS = ['vr','mismatch','unverifiable','citation','ds_abstain','boundary','ncd9',
           'mean_s','mean_o','mean_d','s8','ap_h','rows','n_causes']

def metrics(md):
    rows, ap, f = rv(md.read_text(encoding='utf-8'), S._grounding_index)
    v = verifiability(rows); o = v['overall']; sl = v['slots']; c = citations(rows)
    ints = lambda k: [r[k] for r in rows if isinstance(r.get(k), int)]
    ini = [r for r in rows if str(r.get('state', '')).strip() == 'Initial']
    rev = [r for r in rows if str(r.get('state', '')).strip() == 'Revision']
    s = ints('s')
    causes = {(r.get('signal'), r.get('mode'), r['cause']) for r in ini if r.get('cause')}
    ncd9 = sum(1 for r in ini if 'none credited' in str(r.get('detection_ctrl', '')).lower()
               and isinstance(r.get('d'), int) and r['d'] <= 9)
    return dict(vr=v['verifiable_rate'], mismatch=o.get('mismatch', 0) / sl,
                unverifiable=o.get('unverifiable', 0) / sl, citation=c['citation_rate'],
                ds_abstain=c['abstention_rate'],
                boundary=sum(boundary_hit(r) for r in rev) / len(rev) if rev else 0,
                ncd9=ncd9 / len(ini) if ini else 0, mean_s=st.mean(s), mean_o=st.mean(ints('o')),
                mean_d=st.mean(ints('d')), s8=sum(x >= 8 for x in s) / len(s),
                ap_h=sum(a == 'H' for a in ap) / len(ap), rows=len(rows), n_causes=len(causes))

def holm(ps):
    o = sorted(range(len(ps)), key=lambda i: ps[i]); adj = [0] * len(ps); mx = 0
    for k, i in enumerate(o):
        mx = max(mx, min(1, (len(ps) - k) * ps[i])); adj[i] = mx
    return adj

tests = []
for m, (web, api) in PAIRS.items():
    W = [metrics(p) for p in sorted((RUNS / web).glob('run_*.md'))]
    A = [metrics(p) for p in sorted((RUNS / api).glob('run_*.md'))]
    for k in METRICS:
        a = [r[k] for r in W]; b = [r[k] for r in A]
        p = 1.0 if len(set(a + b)) == 1 else float(mannwhitneyu(a, b, alternative='two-sided').pvalue)
        tests.append(dict(model=m, metric=k, p=p, median_web=st.median(a), median_api=st.median(b)))
for t, a in zip(tests, holm([t['p'] for t in tests])):
    t['p_holm'] = a
OUT.write_text(json.dumps(tests, indent=1))
print(len(tests), 'tests; significant after Holm:', sum(t['p_holm'] < 0.05 for t in tests))
for t in sorted(tests, key=lambda t: t['p'])[:4]:
    print(f"{t['model']:9s} {t['metric']:13s} p={t['p']:.3f} p_holm={t['p_holm']:.2f} web={t['median_web']:.3f} api={t['median_api']:.3f}")
