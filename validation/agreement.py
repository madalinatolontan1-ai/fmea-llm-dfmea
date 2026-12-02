"""Agreement on 100 rationale slots: analyzer vs. rater, and optionally rater vs. rater.

Sample: stratified by analyzer verdict (50 ok, 35 unverifiable, 15 mismatch),
drawn with random.Random(20261201) from the 3,195 slots of the 48 API runs.

  python validation/agreement.py validation/sample_100.csv
  python validation/agreement.py validation/sample_100.csv my_ratings.csv

The second file is a filled copy of rating_sheet_blank.csv (column
'matches_claimed_band' = yes / no / unclear). It is compared with the
analyzer and with the first rater; 'unclear' counts as 'no'."""
import csv, sys, random

def load(path):
    return {r['id']: r for r in csv.DictReader(open(path, encoding='utf-8'))}

def kappa(pairs):
    n = len(pairs); po = sum(a == b for a, b in pairs) / n
    pa = sum(a for a, _ in pairs) / n; pb = sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0

def report(name, pairs):
    n = len(pairs); rnd = random.Random(1)
    ks = sorted(kappa([pairs[rnd.randrange(n)] for _ in range(n)]) for _ in range(5000))
    print(f"{name}: agreement {sum(a == b for a, b in pairs)}/{n}, kappa {kappa(pairs):.2f} "
          f"(95% bootstrap CI {ks[125]:.2f}-{ks[4875]:.2f})")

ref = load(sys.argv[1])
ids = sorted(ref)
analyzer = {i: ref[i]['analyzer_verdict'] == 'ok' for i in ids}
rater1 = {i: ref[i]['human_matches_claimed_band'] == 'yes' for i in ids}
report('analyzer vs rater 1', [(analyzer[i], rater1[i]) for i in ids])

pop = {'ok': 960, 'unverifiable': 2046, 'mismatch': 189}
rate = {}
for v in pop:
    sub = [i for i in ids if ref[i]['analyzer_verdict'] == v]
    rate[v] = sum(rater1[i] for i in sub) / len(sub)
    print(f"  analyzer {v:13s} n={len(sub):2d}  rater 1 yes={sum(rater1[i] for i in sub)}")
print(f"  weighted rater-1 rate {sum(pop[v] * rate[v] for v in pop) / sum(pop.values()):.2f} "
      f"vs analyzer {pop['ok'] / sum(pop.values()):.2f}")

if len(sys.argv) > 2:
    new = load(sys.argv[2])
    rated = [i for i in ids if new.get(i, {}).get('matches_claimed_band', '').strip()]
    r2 = {i: new[i]['matches_claimed_band'].strip().lower() == 'yes' for i in rated}
    print(f"\nrater 2: {len(rated)} of {len(ids)} slots rated")
    if not rated: sys.exit("no ratings found in column matches_claimed_band")
    report('analyzer vs rater 2', [(analyzer[i], r2[i]) for i in rated])
    report('rater 1 vs rater 2', [(rater1[i], r2[i]) for i in rated])
