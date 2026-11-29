"""Build a JSON index of what actually exists in a datasheet PDF: section
numbers with titles, table numbers, figure numbers, and DC/AC parameter IDs.

Built once per component, saved to JSON, reused by review.py's GROUNDING
check. Existence only -- this never records or checks a value.

Usage: python datasheet_index.py <pdf_path> [out_json]
"""
import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

SECTION_RE = re.compile(r'^([1-9](?:\.\d+){1,2})\s+([A-Za-z].*)$')
TABLEFIG_RE = re.compile(r'^(TABLE|FIGURE)\s+(\d+-\d+):\s*(.+)$')
DC_PARAM_RE = re.compile(r'^D(\d{1,2})\b')
AC_PARAM_RE = re.compile(r'^(\d{1,2})\s?[A-Za-z]')


def build_index(pdf_path):
    reader = PdfReader(pdf_path)
    text = "\n".join(page.extract_text() or "" for page in reader.pages)

    sections, tables, figures = {}, {}, {}
    dc_params, ac_params = set(), set()
    current = None    # section number we're currently inside, for scoping
                       # DC/AC parameter tables to their own section body

    for raw in text.splitlines():
        line = raw.strip()

        m = SECTION_RE.match(line)
        if m:
            current = m.group(1)
            sections.setdefault(current, m.group(2).strip())
            continue

        m = TABLEFIG_RE.match(line)
        if m:
            target = tables if m.group(1) == 'TABLE' else figures
            target.setdefault(m.group(2), m.group(3).strip())
            continue

        # DC/AC parameter rows are bare "D<n> ..." / "<n> ..." lines with no
        # marker of their own -- only safe to read inside the DC/AC section,
        # else "D" and small integers collide with package-dimension tables
        # and pin-number diagrams elsewhere in the document.
        if current and current.startswith('2.2'):
            m = DC_PARAM_RE.match(line)
            if m:
                dc_params.add(f"D{m.group(1)}")
        elif current and current.startswith('2.3'):
            m = AC_PARAM_RE.match(line)
            if m:
                ac_params.add(m.group(1))

    return {
        "component": Path(pdf_path).stem,
        "sections": sections,
        "tables": tables,
        "figures": figures,
        "dc_parameters": sorted(dc_params, key=lambda x: int(x[1:])),
        "ac_parameters": sorted(ac_params, key=int),
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python datasheet_index.py <pdf_path> [out_json]")
    pdf_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 \
        else str(Path(pdf_path).with_suffix('')) + "_index.json"

    index = build_index(pdf_path)
    Path(out_path).write_text(json.dumps(index, indent=2), encoding='utf-8')

    print(f"wrote {out_path}")
    print(f"  {len(index['sections'])} sections, {len(index['tables'])} tables, "
          f"{len(index['figures'])} figures, {len(index['dc_parameters'])} DC params, "
          f"{len(index['ac_parameters'])} AC params")
