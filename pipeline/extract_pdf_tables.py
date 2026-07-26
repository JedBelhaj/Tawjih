"""Extract the per-program eligibility table from raw/guide_2026_tp.pdf into
a flat CSV, so it can be diffed against data/tawjih_2026_master_database.csv.

The PDF repeats the same 8-column table across all ~127 pages:
    col0  آخر مجموع موجه 2025   -> last year's cutoff score (orientation_score/score_2025)
    col1  طاقة الاستيعاب        -> this year's capacity (capacity_2026)
    col2  صيغة احتساب النقاط    -> formula
    col3  نوع البكالوريا        -> bac_type (Arabic label)
    col4  الرمز                -> program_code
    col5  التخصصات             -> specializations
    col6  المؤسسة والجامعة      -> institution + university
    col7  الإجازة / الشعبة      -> degree/track name

program_code / specializations / institution / degree (cols 4-7) only appear
on the first row of each program — later rows (one per additional eligible
bac type) leave them blank because the PDF merges those cells visually. This
script forward-fills them. A row is treated as real data (as opposed to a
page header/filler row) if col2 starts with "FG", which held for every data
row we've inspected so far.

Known extraction quirks, now handled explicitly rather than left to corrupt
the join key:
- This PDF's Arabic text extracts in VISUAL (left-to-right, page) order
  rather than LOGICAL (Arabic reading) order — confirmed by reversing a
  known bac_type cell and getting master DB's own label back out exactly.
  reverse_arabic() fixes this (reverse first, then NFKC, so presentation-
  form ligatures like ﻼ/ﻹ decompose in the right internal order; brackets
  are mirrored since their meaning flips with direction). Applied to every
  Arabic-bearing column (bac_type, specializations, institution, degree
  track) but never to formula_pdf (Latin) or to digits embedded in a mixed
  cell — see split_program_code, which only reverses the trailing note.
- Gender-split-quota programs (mostly officer/police academies) have the
  gender label concatenated into the program_code cell, e.g. "10797 إناث"
  (female) / "11797 ذكور" (male). split_program_code() separates the actual
  numeric code from that trailing note.
- A few Medicine-program rows have a "(+)" marker bleed from the adjacent
  degree-track footnote (a note that Literature-bac admits need an extra
  mandatory subject) into the bac_type cell instead. clean_bac_type() strips
  it and flags it via bac_type_plus_note rather than silently keeping a
  bac_type value that won't match anything in master DB.

Usage:
    pip install pdfplumber pandas
    python pipeline/extract_pdf_tables.py

Output: pipeline/pdf_extracted.csv, plus a summary printed to stdout.
"""

import re
import unicodedata
from pathlib import Path

import pandas as pd
import pdfplumber

PDF_PATH = Path(__file__).resolve().parent.parent / "raw" / "guide_2026_tp.pdf"
OUTPUT_PATH = Path(__file__).resolve().parent / "pdf_extracted.csv"

EXPECTED_COLS = 8

# A handful of programs (military/police academies) have separate rows per
# gender quota, and the PDF concatenates the gender label into the same
# cell as the program code, e.g. "10797 إناث" (female) / "11797 ذكور" (male).
CODE_WITH_NOTE_RE = re.compile(r"^\s*(\d{4,6})\s*(.*)$")

# This PDF's Arabic text extracts in VISUAL (left-to-right, page) order
# rather than LOGICAL (Arabic reading) order — confirmed by reversing a
# known cell and getting master DB's own label back out exactly. Reversal
# must happen BEFORE NFKC so presentation-form ligatures (ﻼ, ﻹ, ...) still
# decompose into their correct internal glyph order; bracket characters are
# mirrored since their meaning flips with direction. Only safe to apply to
# Arabic-only text — never to formula_pdf (Latin) or to digits embedded in
# a mixed cell (see split_program_code, which reverses only the note part).
BRACKET_MIRROR = str.maketrans({"(": ")", ")": "(", "[": "]", "]": "["})


def reverse_arabic(text):
    """Reverses each visual LINE independently and rejoins in the same
    (already-correct) top-to-bottom order — NOT a single reversal of the
    whole multi-line blob. pdfplumber's "\\n"-joined line order for a
    wrapped cell is already correct (that's a vertical/positional concern,
    unrelated to the horizontal visual-vs-logical issue); reversing the
    entire blob as one unit would also flip line order, which can split a
    parenthesis pair that spans two lines apart (e.g. "...(جامعة" ending
    one line and "تونس)" starting the next) into two unmatched halves."""
    if text is None:
        return None
    lines = str(text).split("\n")
    fixed_lines = []
    for line in lines:
        s = line[::-1].translate(BRACKET_MIRROR)
        s = unicodedata.normalize("NFKC", s).strip()
        if s:
            fixed_lines.append(s)
    return "\n".join(fixed_lines) or None


def is_data_row(row):
    if row is None or len(row) < 3:
        return False
    formula_cell = row[2]
    return bool(formula_cell) and str(formula_cell).strip().upper().startswith("FG")


def parse_num(value):
    if value is None:
        return None
    s = str(value).strip()
    if s in ("", "-", "–", "—"):
        return None
    s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def clean_text(value):
    if value is None:
        return None
    s = str(value).replace("\n", " ").strip()
    return s if s else None


def split_program_code(value):
    """Returns (digits, trailing_note_or_None). Some cells are just a code
    ("10101"); a few (gender-split quota programs) are "10797 إناث" — split
    those instead of letting the note corrupt the code. The digit prefix
    must NOT go through reverse_arabic (it's already correctly-ordered LTR
    digits); only the trailing Arabic note needs it."""
    text = clean_text(value)
    if text is None:
        return None, None
    m = CODE_WITH_NOTE_RE.match(text)
    if not m:
        return text, None
    digits, note = m.group(1), m.group(2).strip()
    return digits, (reverse_arabic(note) if note else None)


def clean_bac_type(value):
    """A handful of rows (Medicine programs admitting Literature-bac
    students under an extra prerequisite) have a "(+)" marker bleed into
    the bac_type cell from the adjacent degree-track footnote instead of
    staying in it. Strip it out but flag it — it likely corresponds to
    master DB's requires_prereq_test for that row. ("(+)" is a palindrome
    under reverse+bracket-mirror, so this check works the same regardless
    of extraction order.)"""
    text = reverse_arabic(value)
    if text is None:
        return None, False
    has_plus = "(+)" in text
    stripped = text.replace("(+)", "").strip()
    return (stripped or None), has_plus


def extract():
    rows = []
    anomalies = []

    # Forward-fill state, carried across tables/pages since a program's
    # bac-type rows can be split across a page break.
    current_program_code = None
    current_code_note = None
    current_specializations = None
    current_institution = None
    current_degree = None

    with pdfplumber.open(PDF_PATH) as pdf:
        total_pages = len(pdf.pages)
        for page_idx, page in enumerate(pdf.pages):
            page_num = page_idx + 1
            for table in page.extract_tables():
                if not table or len(table[0]) != EXPECTED_COLS:
                    continue

                for raw_row in table:
                    if not is_data_row(raw_row):
                        continue

                    score, capacity, formula, bac_type, code, spec, inst, degree = raw_row[:8]

                    code_digits, code_note = split_program_code(code)
                    if code_digits:
                        current_program_code = code_digits
                        current_code_note = code_note
                    if clean_text(spec):
                        current_specializations = reverse_arabic(spec)
                    if clean_text(inst):
                        current_institution = reverse_arabic(inst)
                    if clean_text(degree):
                        current_degree = reverse_arabic(degree)

                    if current_program_code is None:
                        anomalies.append(
                            f"page {page_num}: data row with no program_code available yet "
                            f"(forward-fill state empty): {raw_row}"
                        )
                        continue

                    bac_type_clean, bac_type_plus_note = clean_bac_type(bac_type)

                    rows.append({
                        "program_code": current_program_code,
                        "program_code_note": current_code_note,
                        "bac_type_pdf": bac_type_clean,
                        "bac_type_plus_note": bac_type_plus_note,
                        "formula_pdf": clean_text(formula),
                        "capacity_2026_pdf": parse_num(capacity),
                        "score_2025_pdf": parse_num(score),
                        "specializations_pdf": current_specializations,
                        "institution_university_pdf": current_institution,
                        "degree_track_pdf": current_degree,
                        "source_page": page_num,
                    })

    df = pd.DataFrame(rows)
    df.to_csv(OUTPUT_PATH, index=False, encoding="utf-8-sig")

    print(f"Total PDF pages: {total_pages}")
    print(f"Total data rows extracted: {len(df)}")
    print(f"Distinct program_code values: {df['program_code'].nunique() if not df.empty else 0}")
    print(f"Output written to: {OUTPUT_PATH}")

    print(f"\nAnomalies (rows dropped for lacking a program_code): {len(anomalies)}")
    for a in anomalies[:20]:
        print(f"  - {a}")

    if not df.empty:
        print("\nDistinct bac_type_pdf values and row counts:")
        print(df["bac_type_pdf"].value_counts(dropna=False).to_string())

        print("\nRows with a non-numeric-looking program_code (sanity check):")
        bad_codes = df[~df["program_code"].str.fullmatch(r"\d{4,6}", na=False)]
        print(f"  {len(bad_codes)} rows" + (f": {bad_codes['program_code'].unique().tolist()[:20]}" if len(bad_codes) else ""))

        print(f"\nRows with a program_code_note (e.g. gender-split quotas): {df['program_code_note'].notna().sum()}")
        if df["program_code_note"].notna().any():
            print(df.loc[df["program_code_note"].notna(), ["program_code", "program_code_note"]].drop_duplicates().head(10).to_string())

        print(f"\nRows with bac_type_plus_note (e.g. Medicine's extra-prerequisite footnote): {df['bac_type_plus_note'].sum()}")

        print("\nFirst 5 rows:")
        print(df.head(5).to_string())

        print("\nLast 5 rows:")
        print(df.tail(5).to_string())


if __name__ == "__main__":
    extract()
