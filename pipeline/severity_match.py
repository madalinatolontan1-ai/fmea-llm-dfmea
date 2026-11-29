"""Match a stated Severity rationale against the AIAG/VDA anchor for that rating.

Deterministic: IDF-weighted token overlap against the criteria text in
severity_table.py. Deliberately three-way - ok / mismatch / unverifiable -
so an ambiguous rationale is never reported as an error.
"""
import math, re
from severity_table import DFMEA_SEVERITY

STOP = {'of','the','a','an','or','and','to','in','on','for','with','is','are',
        'be','by','at','as','that','this','it','its','from','vehicle'}

MATCH_FLOOR = 0.50   # below this, we admit we cannot tell
MARGIN      = 0.15   # winner must beat the claimed rating by this much


def _tok(text):
    return {w for w in re.findall(r"[a-z]+", str(text).lower())
            if w not in STOP and len(w) > 2}


def _idf():
    docs = [_tok(v["criteria"]) for v in DFMEA_SEVERITY.values()]
    n = len(docs)
    vocab = set().union(*docs) if docs else set()
    return {w: math.log(n / sum(1 for d in docs if w in d)) + 1.0 for w in vocab}


_IDF = _idf()


def _score(rating, text_tokens):
    anchor = _tok(DFMEA_SEVERITY[rating]["criteria"])
    if not anchor:
        return 0.0
    hit   = sum(_IDF.get(w, 1.0) for w in anchor & text_tokens)
    total = sum(_IDF.get(w, 1.0) for w in anchor)
    return hit / total if total else 0.0


def match(rationale, claimed):
    """-> (verdict, best_rating, scores)
    verdict in {'ok', 'mismatch', 'unverifiable'}"""
    t = _tok(rationale)
    if not t:
        return 'unverifiable', None, {}
    scores = {r: _score(r, t) for r in DFMEA_SEVERITY}
    best = max(scores, key=scores.get)
    if scores[best] < MATCH_FLOOR:
        return 'unverifiable', best, scores
    if best == claimed:
        return 'ok', best, scores
    if scores[best] - scores.get(claimed, 0.0) < MARGIN:
        return 'unverifiable', best, scores
    return 'mismatch', best, scores
