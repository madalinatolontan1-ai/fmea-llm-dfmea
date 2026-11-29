import json
r = json.load(open('six.json')); ov = json.load(open('overlap.json')); cv = json.load(open('models_vs.json'))
ORDER = ['fable','opus','gpt','grok','gemini31','dsflash']
NAME = {'fable':'Fable 5.1','opus':'Opus 5','gpt':'GPT-6 Astra','grok':'Grok 4.6','gemini31':'Gemini 3.1 Pro','dsflash':'DeepSeek V4.1-Flash'}
SH = {'fable':'Fable','opus':'Opus','gpt':'GPT-6','grok':'Grok','gemini31':'Gemini','dsflash':'DeepSeek'}
S = r['summary']; K = {x['metric']: x for x in r['kruskal']}
T = {}
# primary
L = [r'\begin{table}[t]', r'\caption{Verifiable rate per run and model: mean with bootstrap 95\% CI ($10^4$ resamples), median [min--max] and SD. Pairwise tests in Table~\ref{tab:pairs}.}',
     r'\label{tab:primary}', r'\centering\footnotesize\setlength{\tabcolsep}{3pt}', r'\begin{tabular}{@{}lccc@{}}', r'\toprule',
     r'Model & Mean [95\% CI] & Median [min--max] & SD \\', r'\midrule']
for m in ORDER:
    s = S[m]['vr']; ci = r['ci'][m]
    L.append(f"{SH[m]} & {s['mean']:.3f} [{ci[0]:.2f}--{ci[1]:.2f}] & {s['median']:.3f} [{s['min']:.2f}--{s['max']:.2f}] & {s['sd']:.3f} \\\\")
L += [r'\bottomrule', r'\end{tabular}', r'\end{table}']; T['primary'] = L
# metrics table*
def fm(x, d=3): return f'{x:.{d}f}'
def cell(m, k, d=3, cnt=False):
    s = S[m][k]; f = (lambda x: f'{x:g}' if x == int(x) else f'{x:.1f}') if cnt else (lambda x: fm(x, d))
    v = f(s['median'])
    return v + (f" ({f(s['mean'])})" if f(s['mean']) != v else '')
rows = [('Verifiable rate','vr',3,False), (r'\quad mismatch','mismatch',3,False), (r'\quad unverifiable','unverifiable',3,False),
        ('Datasheet citation rate','citation',3,False), (r"``Not in datasheet'' rate",'ds_abstain',3,False),
        ('Boundary, share of Revision rows','boundary',3,False), (r'NC-D ($D\leq 9$), share of Initial rows','ncd9',3,False),
        ('Mean S','mean_s',2,False), ('Mean O','mean_o',2,False), ('Mean D','mean_d',2,False),
        (r'Share of rows with $S\geq 8$','s8',3,False), ('Share of rows with AP = High','ap_h',3,False),
        ('Rows per table','rows',0,True), ('Causes per table','n_causes',0,True)]
L = [r'\begin{table*}[t]', r'\caption{All metrics per model: median of runs, with the mean in brackets where it differs from the median. Last two columns: Kruskal--Wallis test across the six models, Holm across the 14 metrics, and effect size $\varepsilon^2$.}',
     r'\label{tab:metrics}', r'\centering\footnotesize\setlength{\tabcolsep}{3.5pt}', r'\begin{tabular}{@{}lcccccccc@{}}', r'\toprule',
     'Metric & ' + ' & '.join(NAME[m] for m in ORDER) + r' & $p_{\mathrm{Holm}}$ & $\varepsilon^2$ \\', r'\midrule']
for lab, k, d, cnt in rows:
    kk = K[k]; ph = kk['p_holm']; pst = '$<$0.001' if ph < 0.001 else (f'{ph:.4f}' if 0.04 < ph < 0.06 else f'{ph:.3f}')
    L.append(lab + ' & ' + ' & '.join(cell(m, k, d, cnt) for m in ORDER) + f" & {pst} & {max(kk['eps2'],0):.2f} \\\\")
L += [r'\bottomrule', r'\end{tabular}', r'\end{table*}']; T['metrics'] = L
# NC-D
PO = r['pooled']
L = [r'\begin{table}[t]', r"\caption{NC-D is a per-run policy. Runs in which a model rated Initial rows marked ``None credited'' at $D\leq 9$, with the share of Initial rows flagged in each such run; and Initial rows rated $D=10$ (all runs).}",
     r'\label{tab:ncd}', r'\centering\footnotesize\setlength{\tabcolsep}{3pt}', r'\begin{tabular}{@{}l>{\raggedright\arraybackslash}p{3.6cm}c@{}}', r'\toprule',
     r'Model & Runs with $D\leq 9$ policy (shares) & Initial rows $D=10$ \\', r'\midrule']
for m in ORDER:
    p = PO[m]; n = r['n'][m]; sh = p['ncd_shares']
    txt = f"{p['ncd_runs']} of {n}" + (f" ({', '.join(f'{x:.2f}' for x in sh)})" if 0 < len(sh) < n else (' (all 1.00)' if len(sh) == n else ''))
    L.append(f"{SH[m]} & {txt} & {p['ini_d10']}/{p['ini_n']} \\\\")
L += [r'\bottomrule', r'\end{tabular}', r'\end{table}']; T['ncd'] = L
# overlap
L = [r'\begin{table}[t]', r'\caption{Cause overlap: mean best-match token Jaccard similarity between the causes of one run and those of another run under the same failure mode; pairs of runs of the same model, and pairs with runs of the other five models.}',
     r'\label{tab:overlap}', r'\centering\footnotesize', r'\begin{tabular}{@{}lcc@{}}', r'\toprule', r'Model & Same model [min--max] & Other models \\', r'\midrule']
for m in ORDER:
    o = ov[m]; L.append(f"{SH[m]} & {o['within']:.3f} [{o['within_min']:.2f}--{o['within_max']:.2f}] & {o['across']:.3f} \\\\")
L += [r'\bottomrule', r'\end{tabular}', r'\end{table}']; T['overlap'] = L
# validation (chat vs API)
CV = {x['model']: x for x in cv['chat_vs_api']}; CS = cv['summary']
L = [r'\begin{table}[t]', r"\caption{Validation of the API channel: verifiable rate per run in the vendors' chat applications versus the API, same prompt, eight runs each. Median [min--max]; two-sided Mann--Whitney $U$, Holm across the three models.}",
     r'\label{tab:validation}', r'\centering\footnotesize\setlength{\tabcolsep}{2.5pt}', r'\begin{tabular}{@{}lcccc@{}}', r'\toprule',
     r'Model & Chat & API & $U$ & $p_{\mathrm{Holm}}$ \\', r'\midrule']
for m in ['opus','gemini31','dsflash']:
    c = CS[f'{m}|chat']['vr']; a = CS[f'{m}|api']['vr']; x = CV[m]
    L.append(f"{SH[m]} & {c['median']:.3f} [{c['min']:.2f}--{c['max']:.2f}] & {a['median']:.3f} [{a['min']:.2f}--{a['max']:.2f}] & {x['U']:.1f} & {x['p_holm']:.2f} \\\\")
L += [r'\bottomrule', r'\end{tabular}', r'\end{table}']; T['validation'] = L
for k, v in T.items(): open(f'tables/tab_{k}.tex', 'w').write('\n'.join(v) + '\n')
print('\n'.join(T['primary'])); print('\n'.join(T['metrics'])); print('\n'.join(T['ncd'])); print('\n'.join(T['overlap'])); print('\n'.join(T['validation']))
