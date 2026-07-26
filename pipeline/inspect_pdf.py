"""One-off probe: dump a few sample pages of raw/guide_2026_tp.pdf as text
(and any detected tables) so we can see how consistently it's structured
before designing a real extraction/diff pipeline against
tawjih_2026_master_database.csv.

Usage (from anywhere):
    pip install pdfplumber
    python pipeline/inspect_pdf.py
"""

from pathlib import Path

import pdfplumber

PDF_PATH = Path(__file__).resolve().parent.parent / "raw" / "guide_2026_tp.pdf"

with pdfplumber.open(PDF_PATH) as pdf:
    total = len(pdf.pages)
    print(f"Total pages: {total}\n")

    # First few pages, plus one from the middle, to see if formatting
    # drifts partway through the document.
    sample_indices = sorted(set([0, 1, 2, total // 2]))

    for i in sample_indices:
        if i >= total:
            continue
        page = pdf.pages[i]
        print(f"\n{'=' * 80}\nPAGE {i + 1}\n{'=' * 80}")
        text = page.extract_text()
        print(text if text else "(no extractable text on this page)")

        tables = page.extract_tables()
        if tables:
            print(f"\n--- {len(tables)} table(s) detected on this page ---")
            for t_idx, table in enumerate(tables):
                print(f"\n[table {t_idx}] {len(table)} rows x {len(table[0]) if table else 0} cols")
                for row in table[:5]:
                    print(row)
