import json, sys
import matplotlib; matplotlib.use('pdf')
import matplotlib.pyplot as plt
r = json.load(open(sys.argv[1])); OUT = sys.argv[2]
ORDER = ['fable','opus','gpt','grok','gemini31','dsflash']
NAME = {'fable':'Fable 5.1','opus':'Opus 5','gpt':'GPT-6 Astra','grok':'Grok 4.6','gemini31':'Gemini 3.1 Pro','dsflash':'DeepSeek V4.1-Flash'}
C1, INK, MUTED, GRID = '#2a78d6', '#0b0b0b', '#52514e', '#d9d8d4'
plt.rcParams.update({'font.family':'serif','font.serif':['TeX Gyre Termes','Liberation Serif'],'font.size':8,'axes.edgecolor':MUTED,
    'xtick.color':MUTED,'axes.linewidth':0.6,'ytick.major.width':0,'pdf.fonttype':42})
def strip(key, fname, xlabel, xlim, labels=True, median=True):
    fig, ax = plt.subplots(figsize=(3.5, 2.0))
    for i, m in enumerate(ORDER):
        y = len(ORDER)-1-i; xs = sorted(x[key] for x in r['runs'][m])
        groups = {}
        for x in xs: groups.setdefault(round(x, 2), []).append(x)
        for k, g in groups.items():
            ax.scatter([k], [y], s=16, facecolor=C1, edgecolor='white', linewidth=0.4, zorder=3, alpha=0.9)
            if labels and len(g) > 1:
                ax.text(k + (0.022 if k < 0.6 else -0.022), y + 0.22, f'×{len(g)}', ha='center', va='bottom', fontsize=6, color=MUTED)
        n = len(xs); med = xs[n//2] if n % 2 else (xs[n//2-1] + xs[n//2]) / 2
        if median: ax.plot([med, med], [y-0.25, y+0.25], color=INK, lw=1.2, zorder=4)
    ax.set_yticks(range(len(ORDER))); ax.set_yticklabels([NAME[m] for m in reversed(ORDER)])
    ax.set_xlim(*xlim); ax.set_ylim(-0.6, len(ORDER)-0.4); ax.set_xlabel(xlabel)
    ax.xaxis.grid(True, color=GRID, lw=0.5); ax.set_axisbelow(True)
    for s in ('top','right','left'): ax.spines[s].set_visible(False)
    fig.tight_layout(pad=0.3); fig.savefig(f'{OUT}/{fname}')
strip('vr', 'fig_verifiable_per_run.pdf', 'Verifiable rate per run', (-0.03, 1.05), labels=False)
strip('ncd9', 'fig_ncd_policy.pdf', 'NC-D share of Initial rows, per run', (-0.05, 1.08), median=False)
# AP shares, mean of runs
H, M, L = '#1f4e99', '#6f9ad6', '#c9daf2'
fig, ax = plt.subplots(figsize=(3.5, 1.9))
for i, m in enumerate(ORDER):
    y = len(ORDER)-1-i; S = r['summary'][m]
    vals = [S['ap_h']['mean'], S['ap_m']['mean'], S['ap_l']['mean']]; left = 0
    for v, col, tc, lab in zip(vals, (H, M, L), ('white', INK, INK), ('High', 'Medium', 'Low')):
        ax.barh(y, v, left=left, color=col, edgecolor='white', linewidth=1.0, height=0.62, label=lab if i == 0 else None)
        if v >= 0.03: ax.text(left + v/2, y, f'{v*100:.0f}', ha='center', va='center', fontsize=6.5 if v >= 0.09 else 5.5, color=tc)
        left += v
ax.set_yticks(range(len(ORDER))); ax.set_yticklabels([NAME[m] for m in reversed(ORDER)])
ax.set_xlim(0, 1); ax.set_xlabel('Rows per computed Action Priority (%, mean of runs)')
ax.set_xticks([0, .25, .5, .75, 1]); ax.set_xticklabels(['0', '25', '50', '75', '100'])
for s in ('top','right','left'): ax.spines[s].set_visible(False)
ax.legend(loc='lower center', bbox_to_anchor=(0.4, 1.0), ncol=3, frameon=False, handlelength=1.0, columnspacing=1.0)
fig.tight_layout(pad=0.3); fig.savefig(f'{OUT}/fig_ap_shares.pdf')
