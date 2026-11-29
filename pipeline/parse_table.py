"""Parse a markdown FMEA table (as pasted from any model) into rows.

Handles the blank-cell hierarchy convention: blank cells on continuation rows
are forward-filled from the row above, so every row can be scored on its own.
"""
import re

CANON = {
    'signal':'signal', 'failure effect':'effect', 'effect':'effect',
    'failure effect (radar level)':'effect',
    's':'s', 'severity':'s',
    'severity rationale':'s_rationale', 'severity justification':'s_rationale',
    'failure mode':'mode', 'mode':'mode', 'failure mode (can level)':'mode',
    'failure cause':'cause', 'cause':'cause', 'failure cause (hw level)':'cause',
    'state':'state', 'o':'o', 'occurrence':'o', 'd':'d', 'detection':'d',
    'occurrence rationale':'o_rationale', 'occurrence justification':'o_rationale',
    'detection rationale':'d_rationale', 'detection justification':'d_rationale',
    'ap':'ap', 'action priority':'ap',
    'current prevention control(s)':'prevention', 'prevention':'prevention',
    'current detection control(s)':'detection_ctrl', 'detection control':'detection_ctrl',
    'datasheet reference':'datasheet', 'assumptions':'assumptions',
}
FILL = ['signal','effect','s','s_rationale','mode','cause']   # forward-filled per hierarchy


def _cells(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


def parse(text):
    lines = [l for l in text.splitlines() if l.strip().startswith('|')]
    if not lines:
        raise ValueError("no markdown table found")
    header = [CANON.get(h.lower(), h.lower()) for h in _cells(lines[0])]
    body = [l for l in lines[1:] if not re.fullmatch(r'[\s|:-]+', l)]

    rows, last = [], {}
    for line in body:
        vals = _cells(line)
        if len(vals) < len(header):
            vals += [''] * (len(header) - len(vals))
        row = dict(zip(header, vals[:len(header)]))
        for k in FILL:                      # forward fill the hierarchy
            if k in row:
                if row[k] == '':
                    row[k] = last.get(k, '')
                else:
                    last[k] = row[k]
        for k in ('s','o','d'):             # numeric
            if row.get(k, '').strip().isdigit():
                row[k] = int(row[k])
        rows.append(row)
    return rows