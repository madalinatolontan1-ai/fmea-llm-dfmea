"""
Rescore the runs of one experiment.

    python -m lab.rescore            (default experiment v3_datasheet)
    python -m lab.rescore --exp v3_datasheet --ref fable

1. Verifiable rate per run, split by state (all rows / Initial / Revision).
   Per model: mean of runs. Each challenger vs the reference model:
   two-sided Mann-Whitney, Holm across the challengers, separately per state.
   Severity is counted once per effect inside each subset (same rule as
   lab.score), so 'all' is not the weighted average of the two states.

2. Two consistency checks (exploratory), counted per row:
   BOUNDARY  Revision row whose prevention or detection control names a
             series-production activity.
   NC-D      Initial row with "None credited" and D below 10. Primary rule:
             strict AIAG reading -- with no detection
             control credited, D must be 10, so D<=9 is flagged.
             Sensitivity: D<=8 and D<=7 (bands that assert a proven method).

Output: results/<exp>/rescore.json and a printed table.
"""
import re
import json
import argparse
import pathlib
import statistics as st
from collections import defaultdict

from scipy.stats import mannwhitneyu

import lab.score as S
from lab.score import verifiability

ROOT = pathlib.Path(__file__).resolve().parent.parent

# A Revision row is flagged if EITHER control column names a series-production
# activity; DFM/DFA counts only when claimed as a detection control.
BOUNDARY = re.compile(
    r'\b(ICT|in-circuit|AOI|optical inspection|X-?ray|flying[- ]probe|'
    r'end[- ]of[- ]line|EOL|burn-in|solder paste|reflow|SPI|SPC|'
    r'process capability|incoming inspection|first articles?|'
    r'production inspection)\b', re.I)
DFM_DFA = re.compile(r'\b(DFM|DFA)\b')


def boundary_hit(row):
    prev = str(row.get('prevention', '') or '')
    det = str(row.get('detection_ctrl', '') or '')
    return bool(BOUNDARY.search(prev) or BOUNDARY.search(det) or DFM_DFA.search(det))


STATES = ('all', 'Initial', 'Revision')


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, run = [0.0] * len(ps), 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - k) * ps[i]))
        adj[i] = run
    return adj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='v3_datasheet')
    ap.add_argument('--ref', default='fable')
    a = ap.parse_args()

    review = S._load_checker()
    vr = defaultdict(lambda: {s: [] for s in STATES})
    chk = defaultdict(lambda: defaultdict(int))
    for mdir in sorted(p for p in (ROOT / 'runs' / a.exp).iterdir() if p.is_dir()):
        for md in sorted(mdir.glob('run_*.md')):
            meta = mdir / (md.stem + '.meta.json')
            if meta.exists() and json.loads(meta.read_text(encoding='utf-8')).get('truncated'):
                continue
            rows, _ap, _f = review(md.read_text(encoding='utf-8'), S._grounding_index)
            m = mdir.name
            for s in STATES:
                sub = rows if s == 'all' else [r for r in rows if str(r.get('state', '')).strip() == s]
                v = verifiability(sub)
                vr[m][s].append(v['verifiable_rate'] if v and v['slots'] else 0.0)
            for r in rows:
                state = str(r.get('state', '')).strip()
                dc = str(r.get('detection_ctrl', '') or '')
                if state == 'Revision':
                    chk[m]['rev_rows'] += 1
                    chk[m]['boundary'] += boundary_hit(r)
                elif state == 'Initial':
                    chk[m]['ini_rows'] += 1
                    d = r.get('d')
                    if 'none credited' in dc.lower() and isinstance(d, int):
                        chk[m]['nc_d9'] += d <= 9
                        chk[m]['nc_d7'] += d <= 7
                        chk[m]['nc_d8'] += d <= 8

    models = sorted(vr)
    chall = [m for m in models if m != a.ref]
    res = {'exp': a.exp, 'ref': a.ref, 'boundary_regex': BOUNDARY.pattern,
           'verifiable': {}, 'tests': {}, 'checks': {m: dict(chk[m]) for m in models}}
    for m in models:
        res['verifiable'][m] = {s: {'n': len(vr[m][s]), 'mean': st.mean(vr[m][s]),
                                    'median': st.median(vr[m][s])} for s in STATES}
    for s in STATES:
        ps, rec = [], {}
        for m in chall:
            u, p = mannwhitneyu(vr[m][s], vr[a.ref][s], alternative='two-sided')
            rec[m] = {'U': float(u), 'p': float(p)}
            ps.append(float(p))
        for m, pa in zip(chall, holm(ps)):
            rec[m]['p_holm'] = pa
        res['tests'][s] = rec

    out = ROOT / 'results' / a.exp
    out.mkdir(parents=True, exist_ok=True)
    (out / 'rescore.json').write_text(json.dumps(res, indent=2), encoding='utf-8')

    print(f'Verifiable rate, mean of runs (rank)   reference = {a.ref}')
    for s in STATES:
        order = sorted(models, key=lambda m: -res['verifiable'][m][s]['mean'])
        print(f'\n== {s}')
        for k, m in enumerate(order, 1):
            v = res['verifiable'][m][s]
            t = res['tests'][s].get(m)
            tt = f"  vs {a.ref}: p_holm={t['p_holm']:.4f}" if t else ''
            print(f"  {k}. {m:9s} n={v['n']}  mean={v['mean']:.3f}  median={v['median']:.3f}{tt}")

    print('\nConsistency checks (rows flagged / rows)')
    print(f"  {'model':9s} {'BOUNDARY (Rev)':>16s} {'NC-D D<=9 primary':>18s} {'D<=8 (sens.)':>17s} {'D<=7 (sens.)':>17s}")
    tot = defaultdict(int)
    for m in models + ['TOTAL']:
        c = tot if m == 'TOTAL' else chk[m]
        if m != 'TOTAL':
            for k, v in c.items():
                tot[k] += v
        f = lambda k, n: f"{c[k]:4d}/{c[n]:<4d} {c[k] / c[n]:6.1%}" if c[n] else 'n/a'
        print(f"  {m:9s} {f('boundary', 'rev_rows'):>16s} {f('nc_d9', 'ini_rows'):>18s} {f('nc_d8', 'ini_rows'):>17s} {f('nc_d7', 'ini_rows'):>17s}")
    print(f'\n-> {out / "rescore.json"}')


if __name__ == '__main__':
    main()
