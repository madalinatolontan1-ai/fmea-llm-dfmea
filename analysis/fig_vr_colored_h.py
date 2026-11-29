import json, sys, statistics as st
import matplotlib; matplotlib.use('pdf')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
r=json.load(open(sys.argv[1])); OUT=sys.argv[2]
ORDER=['fable','opus','gpt','grok','gemini31','dsflash']
NAME={'fable':'Fable 5.1','opus':'Opus 5','gpt':'GPT-6 Astra','grok':'Grok 4.6','gemini31':'Gemini 3.1 Pro','dsflash':'DeepSeek V4.1-Flash'}
PAL=['#0072B2','#E69F00','#009E73','#CC79A7','#56B4E9','#D55E00','#F0E442','#7F7F7F']
plt.rcParams.update({'font.family':'serif','font.serif':['TeX Gyre Termes','Liberation Serif'],'font.size':8,'pdf.fonttype':42,
  'axes.edgecolor':'#52514e','axes.linewidth':0.6,'xtick.color':'#52514e','ytick.color':'#52514e'})
fig,ax=plt.subplots(figsize=(3.5,2.75))
W=0.065
for i,m in enumerate(ORDER):
    y0=len(ORDER)-1-i
    xs=[x['vr'] for x in r['runs'][m]]
    for k,v in enumerate(xs):
        ax.scatter(v, y0+(3.5-k)*W, s=14, color=PAL[k], edgecolor='white', linewidth=0.4, zorder=3)
    mu=st.mean(xs)
    ax.plot([mu,mu],[y0-4*W, y0+4*W], color='black', lw=1.6, zorder=4)
    ax.text(mu, y0+0.36, f'{mu:.2f}', ha='center', va='bottom', fontsize=6.5, fontweight='bold')
ax.set_yticks(range(len(ORDER))); ax.set_yticklabels([NAME[m] for m in reversed(ORDER)])
ax.set_ylim(-0.45, len(ORDER)-0.4); ax.set_xlim(-0.02,1.03)
ax.set_xticks([0,.2,.4,.6,.8,1.0]); ax.set_xticklabels(['0.0','0.2','0.4','0.6','0.8','1.0'])
ax.set_xlabel('Verifiable rate per run')
ax.xaxis.grid(True, color='#d9d8d4', lw=0.5); ax.set_axisbelow(True)
for sp in ('top','right','left'): ax.spines[sp].set_visible(False)
ax.tick_params(axis='y', length=0)
h=[Line2D([0],[0],ls='',marker='',label='Run:')]+[Line2D([0],[0],marker='o',ls='',color=PAL[k],markeredgecolor='white',markersize=4.5,label=str(k+1)) for k in range(8)]
h.append(Line2D([0],[0],color='black',lw=1.6,label='Mean of runs'))
ax.legend(handles=h, loc='lower center', bbox_to_anchor=(0.42,1.0), ncol=10, frameon=False,
          fontsize=6.5, handletextpad=0.1, columnspacing=0.7, handlelength=1.1)
fig.tight_layout(pad=0.3); fig.savefig(f'{OUT}/fig_verifiable_per_run.pdf')
