"""
Score every run in an experiment.

    python -m lab.score --exp v3_variance
    python -m lab.score --selftest fixtures/sample_sonnet5.md

Two independent things happen here, and keeping them apart matters:

A. DEFECT CATEGORIES come from pipeline/review.py -- the checker that has
   already survived six rounds of adversarial debugging. This module calls
   it. It does not reimplement it.

B. VERIFIABLE RATE is computed here, because it is a property of the output
   rather than a defect: the proportion of rationale slots that resolve to a
   named criterion at all. Defect counts without it are uninterpretable -- a
   model that writes nothing checkable scores zero defects.

review.review(text, grounding_index) -> (rows, computed_ap, findings)
findings are (row_number, CATEGORY, message).
"""

import sys
import json
import argparse
import pathlib
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
PIPELINE = ROOT / 'pipeline'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(PIPELINE))

# Every category review.py can emit. Anything unexpected is still counted,
# under its own name, so a checker change surfaces as a new column rather
# than silently vanishing.
KNOWN_CATEGORIES = [
    'AP', 'SEVERITY', 'MONOTONICITY', 'INITIAL-STATE', 'EDITION',
    'GROUNDING', 'RPN', 'PARSE',
    'SEVERITY-ANCHOR', 'SEVERITY-ANCHOR?',
    'OCCURRENCE-ANCHOR', 'OCCURRENCE-ANCHOR?',
    'DETECTION-ANCHOR', 'DETECTION-ANCHOR?',
]

# Categories that are defects, as opposed to admissions of uncertainty.
# The '?' variants say "this rationale matches no criterion" -- that is the
# verifiable-rate story, not a rating error, and adding them to a defect
# count would double-punish a model for being vague.
UNCERTAIN = {'SEVERITY-ANCHOR?', 'OCCURRENCE-ANCHOR?', 'DETECTION-ANCHOR?'}

_review = None
_grounding_index = None


def _load_checker():
    global _review, _grounding_index
    if _review is not None:
        return _review
    try:
        from review import review as _r
    except ImportError as e:
        raise SystemExit(
            f'\ncannot import pipeline/review.py ({e}).\n'
            f'Copy review.py and its tables into {PIPELINE}\n')
    _review = _r
    idx = PIPELINE / 'MCP2551_index.json'
    if idx.exists():
        _grounding_index = json.loads(idx.read_text(encoding='utf-8'))
    return _review


# --------------------------------------------------------------------------
# B. verifiable rate
# --------------------------------------------------------------------------

def verifiability(rows):
    """Verdict counts over the S/O/D rationale slots.

    Severity uses severity_match (floor 0.50, margin 0.15); Occurrence and
    Detection use anchor_match (floor 0.45, margin 0.12). Those thresholds
    differ, and so do the two STOP lists -- see the note in summary output.
    """
    try:
        from severity_match import match as s_match
        from anchor_match import match as od_match
    except ImportError:
        return None

    axes = [('s', 's_rationale', 'severity'),
            ('o', 'o_rationale', 'occurrence'),
            ('d', 'd_rationale', 'detection')]
    out, total = {}, Counter()

    for rating_key, rationale_key, name in axes:
        c = Counter()
        seen_effects = set()
        for row in rows:
            # Severity is counted ONCE PER EFFECT, matching review.py's
            # seen_eff dedup: S and its rationale are forward-filled down a
            # failure-net group, so counting every row would score the same
            # judgement many times and inflate the rate. O and D are NOT
            # deduped -- they legitimately change on every row.
            # Verified: this reproduces the published rates exactly
            # (41/33/11/8/3/0). Counting every row instead gives 57/54/33/28/6/0.
            if name == 'severity':
                eff = row.get('effect', '')
                if eff in seen_effects:
                    continue
                seen_effects.add(eff)
            rating = row.get(rating_key)
            if not isinstance(rating, int):
                c['no_rating'] += 1
                continue
            txt = str(row.get(rationale_key, '') or '').strip()
            if not txt:
                c['no_rationale'] += 1
                continue
            if name == 'severity':
                verdict, _best, _sc = s_match(txt, rating)
            else:
                verdict, _best, _sc = od_match(name[0].upper(), txt, rating)
            c[verdict] += 1
        out[name] = dict(c)
        total.update(c)

    slots = sum(total.values())
    out['overall'] = dict(total)
    out['slots'] = slots
    out['verifiable_rate'] = round(total['ok'] / slots, 4) if slots else 0.0
    out['mismatch_rate'] = round(total['mismatch'] / slots, 4) if slots else 0.0
    return out


# --------------------------------------------------------------------------
# C. citation rate
# --------------------------------------------------------------------------

def citations(rows):
    """How often does the model actually cite, versus decline to?

    GROUNDING == 0 is ambiguous on its own. grounding_check skips any text
    with nothing citation-shaped in it, so a model that answers every row
    with "Not in datasheet -- general HW design practice." scores a perfect
    zero while providing no traceability at all.

    Same failure mode as a zero mismatch rate on rationales that match no
    criterion: you cannot be caught being wrong if you never make a claim.
    A grounding result is only meaningful next to this number.
    """
    try:
        from grounding_check import extract_refs
    except ImportError:
        return None

    c = Counter()
    for row in rows:
        txt = str(row.get('datasheet', '') or '').strip()
        if not txt or txt in ('-', '--', 'n/a', 'N/A'):
            c['empty'] += 1
        elif extract_refs(txt):
            c['cited'] += 1
        elif 'not in datasheet' in txt.lower() or 'general hw design' in txt.lower():
            c['abstained'] += 1
        else:
            c['unclassified'] += 1

    total = sum(c.values())
    return {
        'counts': dict(c),
        'rows': total,
        'citation_rate': round(c['cited'] / total, 4) if total else 0.0,
        'abstention_rate': round(c['abstained'] / total, 4) if total else 0.0,
    }


# --------------------------------------------------------------------------
# D. rating distribution
# --------------------------------------------------------------------------

def ratings(rows):
    """Mean S/O/D per run, and how the ratings are spread.

    Needed because the verifiable rate stops being informative the moment the
    criteria are supplied in the prompt: the model can copy the anchor text
    for whichever rating it already chose, and the matcher will score it `ok`
    regardless of whether the rating is right. Verifiability then measures
    copying, not judgement.

    What survives without a ground truth is whether the ratings themselves are
    STABLE across independent runs. A tool that must be qualified needs
    reproducible output, not output that is correct on average.
    """
    out = {}
    for key in ('s', 'o', 'd'):
        vals = [r[key] for r in rows if isinstance(r.get(key), int)]
        if not vals:
            continue
        out[f'mean_{key}'] = round(sum(vals) / len(vals), 4)
        out[f'n_{key}'] = len(vals)
        dist = Counter(vals)
        out[f'dist_{key}'] = {str(k): dist[k] for k in sorted(dist)}
        # share of rows at the top of the scale -- the safety-relevant end
        out[f'high_{key}'] = round(sum(1 for v in vals if v >= 8) / len(vals), 4)
    return out or None


# --------------------------------------------------------------------------

def score_text(text, label='(text)'):
    review = _load_checker()
    try:
        rows, computed, findings = review(text, _grounding_index)
    except ValueError as e:
        # No table at all. A refusal or a prose answer is an observation
        # about the model, not a crash -- record it and carry on.
        return {
            'run': label, 'rows': 0, 'no_table': True, 'error': str(e),
            'total_findings': 0, 'counts': {}, 'defect_count': 0,
            'findings': [], 'verifiability': None,
        }

    norm = [{'row': i, 'category': str(cat), 'message': str(msg)}
            for i, cat, msg in findings]
    counts = Counter(f['category'] for f in norm)
    return {
        'run': label,
        'rows': len(rows),
        'no_table': False,
        'total_findings': len(norm),
        'defect_count': sum(n for c, n in counts.items() if c not in UNCERTAIN),
        'counts': dict(counts),
        'findings': norm,
        'computed_ap': computed,
        'verifiability': verifiability(rows),
        'citations': citations(rows),
        'ratings': ratings(rows),
    }


def score_run(md_path):
    md_path = pathlib.Path(md_path).resolve()
    rec = score_text(md_path.read_text(encoding='utf-8'), md_path.stem)
    try:
        rec['file'] = str(md_path.relative_to(ROOT))
    except ValueError:
        rec['file'] = str(md_path)
    return rec


def selftest(fixture):
    expected_total = 9
    expected = {'AP': 4, 'INITIAL-STATE': 2, 'MONOTONICITY': 1, 'SEVERITY': 2}
    r = score_run(pathlib.Path(fixture))
    got = {k: v for k, v in r['counts'].items() if k not in UNCERTAIN
           and not k.endswith('-ANCHOR')}
    ok = r['total_findings'] >= expected_total and got == expected
    print(f'fixture       : {fixture}')
    print(f'rows parsed   : {r["rows"]}')
    print(f'findings      : {r["total_findings"]}')
    print(f'core counts   : {got}')
    print(f'expected      : {expected}')
    if r['verifiability']:
        v = r['verifiability']
        print(f'verifiable    : {v["verifiable_rate"]:.1%} of {v["slots"]} slots')
    print('\nSELFTEST ' + ('PASSED' if ok else 'FAILED -- do not trust any scores'))
    return 0 if ok else 1


def regress():
    """Re-score every pinned fixture and compare against fixtures/expected.json.

    sample_sonnet5.md is a v1 table (13 columns, no rationale) so it exercises
    checks 1-4 and 10 only. The six v3 files are what exercise the anchor
    matchers and EDITION -- i.e. everything the verifiable rate depends on.
    Without them pinned, the checker could drift on exactly the metric the
    variance study rests on and nothing would notice.
    """
    exp_path = ROOT / 'fixtures' / 'expected.json'
    if not exp_path.exists():
        raise SystemExit(f'no baseline at {exp_path}')
    expected = json.loads(exp_path.read_text(encoding='utf-8'))
    failures = []
    for name, want in sorted(expected.items()):
        f = ROOT / 'fixtures' / name
        if not f.exists():
            failures.append((name, 'fixture file missing'))
            print(f'  {name:20s} MISSING')
            continue
        r = score_run(f)
        v = r['verifiability'] or {}
        got = {'rows': r['rows'], 'total_findings': r['total_findings'],
               'counts': r['counts'],
               'verifiable_rate': v.get('verifiable_rate'),
               'mismatch_rate': v.get('mismatch_rate'),
               'slots': v.get('slots')}
        diffs = [k for k in want if got.get(k) != want[k]]
        if diffs:
            failures.append((name, diffs))
            print(f'  {name:20s} DRIFT in {diffs}')
            for k in diffs:
                print(f'      {k}: expected {want[k]!r}\n           got {got.get(k)!r}')
        else:
            print(f'  {name:20s} ok   rows={got["rows"]:3d} '
                  f'findings={got["total_findings"]:3d} '
                  f'verifiable={got["verifiable_rate"]}')
    print()
    if failures:
        print(f'REGRESSION FAILED on {len(failures)} fixture(s).')
        print('The checker has changed behaviour. Either the change was intended')
        print('-- then re-pin the baseline deliberately -- or it is a defect.')
        return 1
    print(f'REGRESSION PASSED on {len(expected)} fixtures.')
    return 0


def main():
    ap = argparse.ArgumentParser(description='Score every run in an experiment.')
    ap.add_argument('--exp')
    ap.add_argument('--selftest', metavar='FIXTURE')
    ap.add_argument('--regress', action='store_true',
                    help='re-score all pinned fixtures against fixtures/expected.json')
    ap.add_argument('--repin', action='store_true',
                    help='overwrite the baseline with current behaviour (deliberate only)')
    ap.add_argument('--files', nargs='*', metavar='MD',
                    help='score loose markdown files instead of an experiment')
    args = ap.parse_args()

    if args.repin:
        base = {}
        for f in sorted((ROOT / 'fixtures').glob('*.md')):
            r = score_run(f)
            v = r['verifiability'] or {}
            base[f.name] = {'rows': r['rows'], 'total_findings': r['total_findings'],
                            'counts': r['counts'],
                            'verifiable_rate': v.get('verifiable_rate'),
                            'mismatch_rate': v.get('mismatch_rate'),
                            'slots': v.get('slots')}
            print(f'  pinned {f.name}')
        (ROOT / 'fixtures' / 'expected.json').write_text(
            json.dumps(base, indent=2), encoding='utf-8')
        print('\nbaseline re-pinned. Commit this deliberately -- it is the record')
        print('of what the checker did on a day you believed it was correct.')
        return

    if args.regress:
        raise SystemExit(regress())

    if args.selftest:
        raise SystemExit(selftest(args.selftest))

    if args.files:
        for f in args.files:
            r = score_run(pathlib.Path(f))
            v = r['verifiability']
            vr = f'{v["verifiable_rate"]:.0%}' if v else 'n/a'
            print(f'{pathlib.Path(f).name:22s} rows={r["rows"]:3d}  '
                  f'defects={r["defect_count"]:3d}  verifiable={vr}  {r["counts"]}')
        return

    if not args.exp:
        raise SystemExit('give --exp, --selftest or --files')

    exp_runs = ROOT / 'runs' / args.exp
    if not exp_runs.exists():
        raise SystemExit(f'no such experiment: {exp_runs}')
    out_root = ROOT / 'results' / args.exp
    out_root.mkdir(parents=True, exist_ok=True)

    for mdir in sorted(p for p in exp_runs.iterdir() if p.is_dir()):
        scored = []
        for md in sorted(mdir.glob('run_*.md')):
            rec = score_run(md)
            meta = md.with_suffix('') .with_suffix('.meta.json')
            meta = md.parent / (md.stem + '.meta.json')
            if meta.exists():
                rec['meta'] = json.loads(meta.read_text(encoding='utf-8'))
            # A truncated generation is an incomplete table, not a short one.
            # It is kept (the truncation rate is data) but excluded from every
            # statistic, because a table cut off mid-row understates defect
            # counts and distorts the verifiable rate.
            rec['truncated'] = bool((rec.get('meta') or {}).get('truncated'))
            scored.append(rec)
            v = rec['verifiability']
            vr = f'{v["verifiable_rate"]:.0%}' if v else 'n/a'
            flag = '  NO TABLE' if rec['no_table'] else ''
            if rec['truncated']:
                flag += '  TRUNCATED (excluded)'
            ct = rec.get('citations')
            cr = f'{ct["citation_rate"]:.0%}' if ct else 'n/a'
            print(f'  {mdir.name:10s} {rec["run"]}  rows={rec["rows"]:3d}  '
                  f'defects={rec["defect_count"]:3d}  verifiable={vr}  '
                  f'cited={cr}{flag}')
        (out_root / f'{mdir.name}.json').write_text(
            json.dumps(scored, indent=2), encoding='utf-8')
        print(f'  {mdir.name:10s} -> results/{args.exp}/{mdir.name}.json '
              f'({len(scored)} runs)\n')



if __name__ == '__main__':
    main()
