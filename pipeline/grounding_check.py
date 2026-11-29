"""Verify Datasheet Reference citations against a pre-built datasheet index
(see datasheet_index.py). Existence only -- never checks whether the cited
value is correct; that needs a human.

Three-way, per the project's hard rule: a citation that clearly isn't in the
index is reported; a citation that is in the index is silently ok; free text
with nothing citation-shaped in it (including the canonical "Not in
datasheet -- general HW design practice.") is skipped silently rather than
guessed at.
"""
import re

SECTION_RE = re.compile(r'\bSec(?:tion)?\.?\s*(\d+(?:\.\d+){0,2})', re.I)
TABLE_RE = re.compile(r'\bTab(?:le)?\.?\s*(\d+-\d+)', re.I)
FIGURE_RE = re.compile(r'\bFig(?:ure)?\.?\s*(\d+-\d+)', re.I)
AC_PARAM_RE = re.compile(r'\bAC\s*(?:parameter|param\.?)?\s*#?\s*(\d{1,2})\b', re.I)
DC_PARAM_RE = re.compile(r'\bD(\d{1,2})\b')


def extract_refs(text):
    """Free text -> list of (kind, ref) citation-shaped substrings found."""
    refs = []
    for m in SECTION_RE.finditer(text):
        refs.append(('section', m.group(1)))
    for m in TABLE_RE.finditer(text):
        refs.append(('table', m.group(1)))
    for m in FIGURE_RE.finditer(text):
        refs.append(('figure', m.group(1)))
    for m in AC_PARAM_RE.finditer(text):
        refs.append(('ac', m.group(1)))
    for m in DC_PARAM_RE.finditer(text):
        refs.append(('dc', m.group(1)))
    return refs


def check(text, index):
    """-> list of (kind, ref) cited in text but absent from index.
    Empty list means either every citation checked out, or nothing in the
    text was citation-shaped (skip silently -- see module docstring)."""
    refs = extract_refs(str(text or ''))
    if not refs:
        return []
    missing = []
    for kind, ref in refs:
        if kind == 'dc':
            found = f"D{ref}" in index.get('dc_parameters', [])
        elif kind == 'ac':
            found = ref in index.get('ac_parameters', [])
        elif kind == 'table':
            found = ref in index.get('tables', {})
        elif kind == 'figure':
            found = ref in index.get('figures', {})
        else:  # section
            found = ref in index.get('sections', {})
        if not found:
            missing.append((kind, ref))
    return missing
