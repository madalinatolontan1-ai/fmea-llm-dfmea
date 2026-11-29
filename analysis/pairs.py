import json, itertools
from scipy.stats import mannwhitneyu
r = json.load(open('six.json'))
ORDER = ['fable','opus','gpt','grok','gemini31','dsflash']
SH = {'fable':'Fable','opus':'Opus','gpt':'GPT-6','grok':'Grok','gemini31':'Gemini','dsflash':'DeepSeek'}
MET = [('vr','Verif.'),('mean_s','S'),('mean_o','O'),('mean_d','D'),('ap_h','AP=H')]
tests = []
for a, b in itertools.combinations(ORDER, 2):
    for k, _ in MET:
        x = [q[k] for q in r['runs'][a]]; y = [q[k] for q in r['runs'][b]]
        p = 1.0 if len(set(x+y)) == 1 else float(mannwhitneyu(x, y, alternative='two-sided').pvalue)
        tests.append(dict(a=a, b=b, metric=k, p=p))
def holm_into(sub, key):
    ps = [t['p'] for t in sub]; o = sorted(range(len(ps)), key=lambda i: ps[i]); mx = 0
    for k, i in enumerate(o): mx = max(mx, min(1, (len(ps)-k)*ps[i])); sub[i][key] = mx
holm_into(tests, 'p_holm_all75')
for k, _ in MET: holm_into([t for t in tests if t['metric']==k], 'p_holm')
json.dump(tests, open('pairs.json','w'), indent=1)
sig = {k: sum(1 for t in tests if t['metric']==k and t['p_holm']<0.05) for k,_ in MET}
print('per-metric Holm sig:', sig, '| all-75 Holm sig:', sum(1 for t in tests if t['p_holm_all75']<0.05))
L = [r'\begin{table}[t]', r'\caption{All pairs of models (exploratory): two-sided Mann--Whitney test per pair, Holm across the 15 pairs within each metric. Cells give $p_{\mathrm{Holm}}$; bold: $<0.05$. With Holm across all 75 tests instead, five cells stay below 0.05. Verif.: verifiable rate; S, O, D: mean rating per run; AP=H: share of rows with AP High.}',
     r'\label{tab:pairs}', r'\centering\footnotesize\setlength{\tabcolsep}{3pt}', r'\begin{tabular}{@{}lccccc@{}}', r'\toprule',
     'Pair & ' + ' & '.join(n for _, n in MET) + r' \\', r'\midrule']
T = {(t['a'], t['b'], t['metric']): t['p_holm'] for t in tests}
def f(p): s = '$<$0.001' if p < 0.001 else (f'{p:.3f}' if p < 0.1 else f'{p:.2f}'); return r'\textbf{' + s + '}' if p < 0.05 else s
for a, b in itertools.combinations(ORDER, 2):
    L.append(f"{SH[a]}--{SH[b]} & " + ' & '.join(f(T[(a,b,k)]) for k,_ in MET) + r' \\')
L += [r'\bottomrule', r'\end{tabular}', r'\end{table}']
open('tables/tab_pairs.tex','w').write('\n'.join(L)+'\n'); print('\n'.join(L))
