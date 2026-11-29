"""Generic AIAG/VDA anchor matcher for Severity, Occurrence and Detection.

Given a rationale written by a model and the rating it claims, decide whether
that text actually names the criterion for that rating.

Deterministic. Three-way verdict - ok / mismatch / unverifiable - so ambiguous
text is never reported as an error.

Defect history (all four found by adversarial checking, none self-reported):
  1. 'not' was in the stopword list, so D=8 "New test method; not proven"
     tokenised identically to "Proven test method". Negation is load-bearing.
  2. Pure containment of the anchor systematically favoured SHORT anchors: a
     generic sentence scored 0.62 against 8-token D=8 but 0.34 against
     21-token D=4, producing 22 false mismatches. Replaced with IDF-weighted
     F1 so verbose text cannot win by volume either.
  3. The distinctive-token gate took max() over a Python SET. Sets iterate in
     hash order and anchor tokens routinely tie on IDF, so max() returned a
     different token per interpreter run and the SAME INPUT PRODUCED DIFFERENT
     VERDICTS. Now the whole tied top tier is used, sorted.
"""
import math, re
from severity_table import DFMEA_SEVERITY
from occurrence_table import DFMEA_OCCURRENCE
from detection_table import DFMEA_DETECTION

# 'not' is deliberately absent - negation changes meaning
STOP = {'of','the','a','an','or','and','to','in','on','for','with','is','are',
        'be','by','at','as','that','this','it','its','from','but','such',
        'may','can','has','have','been','was','were','which','their','they'}

MATCH_FLOOR = 0.45   # below this we admit we cannot tell
MARGIN      = 0.12   # winner must beat the claimed rating by this much


def _text(entry):
    return " ".join(str(entry.get(k, '')) for k in ('criteria','maturity','opportunity'))


TABLES = {
    'S': {r: _text(v) for r, v in DFMEA_SEVERITY.items()},
    'O': {r: _text(v) for r, v in DFMEA_OCCURRENCE.items()},
    'D': {r: _text(v) for r, v in DFMEA_DETECTION.items()},
}


def _tok(text):
    return {w for w in re.findall(r"[a-z]+", str(text).lower())
            if w not in STOP and len(w) > 2}


def _build_idf(table):
    docs = [_tok(t) for t in table.values()]
    n = len(docs)
    vocab = set().union(*docs) if docs else set()
    return {w: math.log(n / sum(1 for d in docs if w in d)) + 1.0 for w in vocab}


_IDF = {k: _build_idf(v) for k, v in TABLES.items()}


def _score(kind, rating, toks):
    anchor = _tok(TABLES[kind][rating])
    if not anchor or not toks:
        return 0.0
    idf = _IDF[kind]
    inter  = anchor & toks
    hit    = sum(idf.get(w, 1.0) for w in inter)
    a_tot  = sum(idf.get(w, 1.0) for w in anchor)
    t_tot  = sum(idf.get(w, 1.0) for w in toks)
    recall    = hit / a_tot if a_tot else 0.0
    precision = hit / t_tot if t_tot else 0.0
    f1 = 2*recall*precision/(recall+precision) if (recall+precision) else 0.0
    # Distinctive-token gate: at least one of the anchor's most distinctive
    # terms must be present, else this is generic overlap, not a match.
    # Use the whole tied top tier, SORTED, so the gate is deterministic.
    top  = max(idf.get(w, 1.0) for w in anchor)
    tier = sorted(w for w in anchor if idf.get(w, 1.0) >= top - 1e-9)
    if not any(w in toks for w in tier):
        f1 *= 0.4
    return f1


def match(kind, rationale, claimed):
    """kind in {'S','O','D'} -> (verdict, best_rating, scores)"""
    t = _tok(rationale)
    if not t:
        return 'unverifiable', None, {}
    scores = {r: _score(kind, r, t) for r in TABLES[kind]}
    best = max(sorted(scores), key=lambda r: scores[r])   # sorted -> deterministic
    if scores[best] < MATCH_FLOOR:
        return 'unverifiable', best, scores
    if best == claimed:
        return 'ok', best, scores
    if scores[best] - scores.get(claimed, 0.0) < MARGIN:
        return 'unverifiable', best, scores
    return 'mismatch', best, scores
