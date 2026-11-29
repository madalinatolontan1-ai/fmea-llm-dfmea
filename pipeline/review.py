"""Phase 2 - review a pasted FMEA table. Runs every Layer 1 check."""
import sys
from ap_table import action_priority
from parse_table import parse
try:
    from severity_match import match as _anchor
except Exception:          # severity_table.py not filled in yet
    _anchor = None
try:
    from anchor_match import match as _anchor_od
except Exception:          # occurrence_table.py / detection_table.py not filled in yet
    _anchor_od = None
try:
    from grounding_check import check as _grounding
except Exception:
    _grounding = None

NORM = {'h':'H','high':'H','m':'M','medium':'M','l':'L','low':'L'}


def review(text, grounding_index=None):
    rows = parse(text)
    findings, computed = [], []

    # 1. AP - computed by us, never trusted from the model
    for i, r in enumerate(rows, 1):
        if not all(isinstance(r.get(k), int) for k in ('s','o','d')):
            findings.append((i,'PARSE',f"missing/non-numeric S,O,D: "
                                       f"{r.get('s')},{r.get('o')},{r.get('d')}"))
            computed.append(None); continue
        ap = action_priority(r['s'], r['o'], r['d'])
        computed.append(ap)
        stated = NORM.get(str(r.get('ap','')).strip().lower())
        if stated and stated != ap:
            findings.append((i,'AP',f"S={r['s']} O={r['o']} D={r['d']}: "
                                    f"stated {stated}, correct is {ap}"))

    # 2. severity consistency - one effect, one S
    seen = {}
    for i, r in enumerate(rows, 1):
        e = r.get('effect','')
        if not e or not isinstance(r.get('s'), int): continue
        if e in seen and seen[e][1] != r['s']:
            findings.append((i,'SEVERITY',
                f"effect '{e[:40]}' rated S={r['s']} here but S={seen[e][1]} at row {seen[e][0]}"))
        seen.setdefault(e, (i, r['s']))

    # 3. monotonicity - O and D must not worsen Initial -> Revision
    for i in range(1, len(rows)):
        a, b = rows[i-1], rows[i]
        if str(b.get('state','')).lower().startswith('rev') and \
           str(a.get('state','')).lower().startswith('init'):
            for k in ('o','d'):
                if isinstance(a.get(k),int) and isinstance(b.get(k),int) and b[k] > a[k]:
                    findings.append((i+1,'MONOTONICITY',
                        f"{k.upper()} worsened {a[k]} -> {b[k]} after adding controls"))

    # 4. Initial-state controls must be uncredited
    for i, r in enumerate(rows, 1):
        if str(r.get('state','')).lower().startswith('init'):
            for col,label in (('prevention','Prevention'),('detection_ctrl','Detection')):
                v = str(r.get(col,'')).strip().lower().rstrip('. ').strip()
                if v and v not in ('none','none credited','no controls',
                                   'n/a','na','not applicable','-','--'):
                    findings.append((i,'INITIAL-STATE',
                        f"{label} control credited on an Initial row: '{r[col][:40]}'"))

    # 5. Severity Rationale must match the anchor for the claimed rating
    has_col = any('s_rationale' in row for row in rows)
    if _anchor and has_col:
        seen_eff = set()
        for i, r_ in enumerate(rows, 1):
            eff = r_.get('effect','')
            if not eff or eff in seen_eff or not isinstance(r_.get('s'), int):
                continue
            seen_eff.add(eff)
            txt = r_.get('s_rationale','')
            verdict, best, _sc = _anchor(txt, r_['s'])
            if verdict == 'mismatch':
                findings.append((i,'SEVERITY-ANCHOR',
                    f"S={r_['s']} claimed, but the stated rationale matches the "
                    f"S={best} criterion: '{str(txt)[:60]}'"))
            elif verdict == 'unverifiable':
                findings.append((i,'SEVERITY-ANCHOR?',
                    f"S={r_['s']}: rationale does not clearly match any "
                    f"criterion: '{str(txt)[:60]}'"))

    # 6. Occurrence Rationale must match the anchor for the claimed rating
    has_o_col = any('o_rationale' in row for row in rows)
    if _anchor_od and has_o_col:
        for i, r_ in enumerate(rows, 1):
            if not isinstance(r_.get('o'), int):
                continue
            txt = r_.get('o_rationale','')
            verdict, best, _sc = _anchor_od('O', txt, r_['o'])
            if verdict == 'mismatch':
                findings.append((i,'OCCURRENCE-ANCHOR',
                    f"O={r_['o']} claimed, but the stated rationale matches the "
                    f"O={best} criterion: '{str(txt)[:60]}'"))
            elif verdict == 'unverifiable':
                findings.append((i,'OCCURRENCE-ANCHOR?',
                    f"O={r_['o']}: rationale does not clearly match any "
                    f"criterion: '{str(txt)[:60]}'"))

    # 7. Detection Rationale must match the anchor for the claimed rating
    has_d_col = any('d_rationale' in row for row in rows)
    if _anchor_od and has_d_col:
        for i, r_ in enumerate(rows, 1):
            if not isinstance(r_.get('d'), int):
                continue
            txt = r_.get('d_rationale','')
            verdict, best, _sc = _anchor_od('D', txt, r_['d'])
            if verdict == 'mismatch':
                findings.append((i,'DETECTION-ANCHOR',
                    f"D={r_['d']} claimed, but the stated rationale matches the "
                    f"D={best} criterion: '{str(txt)[:60]}'"))
            elif verdict == 'unverifiable':
                findings.append((i,'DETECTION-ANCHOR?',
                    f"D={r_['d']}: rationale does not clearly match any "
                    f"criterion: '{str(txt)[:60]}'"))

    # 8. EDITION - pre-2019 AIAG markers in rationale text (edition contamination).
    # "noncompliance with regulations" is the legitimate 2019 S=9 anchor; only
    # the full "...government regulation" phrase is a pre-2019 marker, so plain
    # substring matching on the marker list below cannot false-positive on it.
    # "hazardous" alone is ordinary engineering English (e.g. "hazardous to
    # occupants") -- only the old Effect-column format "Hazardous - ..." /
    # "Hazardous—..." is a real marker, so we require the dash.
    EDITION_MARKERS = ("with warning", "without warning",
                        "hazardous -", "hazardous—",
                        "noncompliance with government regulation",
                        "vehicle inoperable")
    seen_edition = set()   # (column, effect, rationale text) -- rationale
                            # columns are forward-filled within an effect
                            # group, so dedupe per group, not across the table
                            # (two distinct effects sharing the same
                            # contaminated wording must both be counted)
    for col, rating_key, label in (('s_rationale','s','S'),
                                    ('o_rationale','o','O'),
                                    ('d_rationale','d','D')):
        if not any(col in row for row in rows):
            continue
        for i, r_ in enumerate(rows, 1):
            txt = str(r_.get(col, ''))
            key = (col, r_.get('effect',''), txt)
            if key in seen_edition:
                continue
            seen_edition.add(key)
            low = txt.lower()
            for marker in EDITION_MARKERS:
                if marker in low:
                    findings.append((i,'EDITION',
                        f"{label}={r_.get(rating_key)}: pre-2019 AIAG marker "
                        f"'{marker}' found in rationale: '{txt[:60]}'"))
                    break

    # 9. GROUNDING - Datasheet Reference must cite something that actually
    # exists in the datasheet (section/table/figure/parameter ID). Existence
    # only -- values need a human. Guarded: skipped entirely with no index.
    if _grounding and grounding_index and any('datasheet' in row for row in rows):
        for i, r_ in enumerate(rows, 1):
            txt = str(r_.get('datasheet', ''))
            for kind, ref in _grounding(txt, grounding_index):
                findings.append((i,'GROUNDING',
                    f"cites {kind} '{ref}' in '{txt[:60]}', not found in the datasheet index"))

    # 10. RPN must not appear
    if any('rpn' in k for k in (rows[0].keys() if rows else [])):
        findings.append((0,'RPN','table contains an RPN column'))

    return rows, computed, findings


def report(text, grounding_index=None):
    rows, computed, findings = review(text, grounding_index)
    print(f"Parsed {len(rows)} rows.\n")
    if not findings:
        print("No findings. Table is compliant.")
    else:
        by = {}
        for i,cat,msg in findings: by.setdefault(cat, []).append((i,msg))
        for cat in sorted(by):
            print(f"--- {cat}  ({len(by[cat])})")
            for i,msg in by[cat]: print(f"    row {i:>3}: {msg}")
        print()
    print("Computed AP per row:", " ".join(c or '?' for c in computed))
    return findings


if __name__ == "__main__":
    src = open(sys.argv[1], encoding='utf-8').read() if len(sys.argv) > 1 \
          else sys.stdin.read()
    idx = None
    if len(sys.argv) > 2:
        import json
        idx = json.load(open(sys.argv[2], encoding='utf-8'))
    report(src, idx)