"""
parse_capacity_2026.py

Parses a raw-text extraction of the 2026 "capacity guide" (dalil taqat
al-istiaab -- guide_2026_tp.pdf, main round university orientation 2026)
and pulls out (program_code, bac_type, formula, last-entered score,
allocated capacity) rows into a CSV. Meant to enrich tawjih_scraped.csv
with a capacity/quota column (and cross-check its existing
orientation_score values for the reference year along the way).

Run from the project root (the folder containing data/ and scripts/):

    (.venv) PS orientation> python scripts/parse_capacity_2026.py

Requirements: none beyond the standard library.

WHY THIS ISN'T JUST parse_formulas.py WITH A NEW INPUT PATH
-------------------------------------------------------------
Same publisher, same table columns (branch/degree, institution+university,
code, bac type, score formula, allocated capacity) as the older formulas
guide -- but three differences meant a new script was simpler than
bolting onto the old one:

1. THE 5-DIGIT CODE IS ON ITS OWN LINE, not embedded in the same line as
   the row's text. It appears once, on a line by itself, immediately
   before the (up to 5) bac-type rows that belong to that program:

       10101
       99.87 78 FG+AR ...
       - 1 FG+AR ...
       ...
       11101
       97.07 120 FG+AR ...

   So `current_code` is now set by a dedicated "line is exactly 5 digits"
   check, not extracted mid-row via regex.

2. EACH DATA ROW CARRIES TWO NUMBERS, not one. Reading the column
   headers in order, the row format is:

       <last-entered score for REFERENCE_YEAR, or "-"> <capacity> FG+... <bac-type words...> [institution/program text, first row of group only]

   You confirmed the first number is the last-admitted student's score
   for REFERENCE_YEAR (what tawjih_scraped.csv calls orientation_score)
   -- kept here mainly as a cross-check. The second number is
   CAPACITY_YEAR's allocated seats for that specific (program, bac_type,
   formula) combination -- the new data this script exists to extract.

3. THE SOURCE TEXT USES ARABIC PRESENTATION-FORM CODEPOINTS (U+FB50-FDFF
   / U+FE70-FEFF -- isolated/contextual glyph forms), not the standard
   Arabic block (U+0600-06FF) the older formulas guide used. Same
   underlying bac-type words, different font subsetting. normalize_word()
   below runs unicodedata.normalize("NFKC", ...) FIRST to fold these back
   to standard-block letters before the old strip-and-fold logic runs --
   without this step every word normalizes to an empty string and
   nothing matches.

STILL TRUE FROM THE OLD SCRIPT (see parse_formulas.py for the original
reasoning -- only lightly adapted here):
- Bac-type word ORDER in the extracted text isn't reliable, so matching
  is done on an unordered, normalized word-SET, not an exact phrase.
- Rows carry trailing text after the bac-type words (institution name,
  "(AMD) 3 years", continuation lines wrapping onto the next line, etc.).
  match_bactype() matches the longest known word-set as a *prefix* of
  the captured words and ignores everything after it.
- Page markers don't reset `current_code` -- state is meant to carry
  across a page break. If a page is missing from the extraction, rows
  right after the gap could silently inherit the wrong code; spot-check
  after any gap in your page range, same caveat as before.

BAC-TYPE OUTPUT LABELS -- READ THIS BEFORE MERGING
-------------------------------------------------------------
tawjih_scraped.csv stores bac_type as Arabic text (e.g. "رياضيات"), not
the French labels (Lettres, Mathematiques, ...) the rest of this
project's pipeline (cutoffs.csv) uses. So -- unlike parse_formulas.py --
this script outputs bac_type as an Arabic label, via the ARABIC_LABELS
dict below. I could only verify "رياضيات" (Mathematiques) against the
sample rows you shared; the other six are my best-guess standard
spelling. Before merging, run something like:

    df["bac_type"].unique()

on tawjih_scraped.csv and compare against ARABIC_LABELS.values() below
-- fix any mismatch (extra/missing spaces, alternate spelling, definite
article) directly in the dict, then re-run.

THE "-" SCORE
-------------------------------------------------------------
A "-" score (nobody was admitted under that specific formula/bac-type at
that institution) is written to the CSV as a BLANK cell, not 0.00 --
even though tawjih_scraped.csv apparently uses 0.00 for the same
situation. That's a deliberate choice, not an oversight: collapsing
"nobody entered" into 0.00 silently at parse time hides the distinction
from anyone reading capacity_2026_extracted.csv on its own. Decide
during the merge step whether to .fillna(0) to match tawjih_scraped.csv's
convention.
"""

import csv
import re
import sys
import unicodedata
from pathlib import Path

# --- paths -------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXTRACTED_DIR = PROJECT_ROOT / "data" / "extracted"
OUTPUT_DIR = PROJECT_ROOT / "data" / "final"

INPUT_TXT = EXTRACTED_DIR / "guide_2026_tp.txt"   # edit to match your filename
REFERENCE_YEAR = 2025   # the "last entered score" column is for this year
CAPACITY_YEAR = 2026    # the capacity/quota column is for this year

OUTPUT_CSV = OUTPUT_DIR / "capacity_2026_extracted.csv"
UNMATCHED_TXT = OUTPUT_DIR / "capacity_2026_unmatched_lines.txt"


# --- known bac-type tokens. Keys are the word (or short phrase) as it
# --- actually comes out of extraction -- word ORDER doesn't matter for
# --- matching (see normalize_word/word-set logic below), only which
# --- words are present. Carried over as-is from parse_formulas.py's
# --- BAC_TYPE_TOKENS since both guides get reversed the same way --
# --- only the codepoint range differs (see module docstring point 3),
# --- which normalize_word() now handles.
# --- Extend as you discover new variants via UNMATCHED_TXT.
BAC_TYPE_TOKENS = {
    "بادآ": "Lettres",
    "تايضاير": "Mathematiques",
    "ةيبيرجت مولع": "Sciences Experimentales",
    "فرصتو داصتقإ": "Économie et Gestion",
    "داصتقإ": "Économie et Gestion",  # occasionally extracted without "فرصتو"
    "ةيملاعلإا مولع": "Informatique",
    "ةينقتلا مولعلا": "Sciences Techniques",
    "ةضاير": "Sport",
}

# --- Arabic labels written to the output CSV, so it joins cleanly
# --- against tawjih_scraped.csv's bac_type column (which is Arabic, not
# --- French). VERIFY these against your actual CSV -- see module
# --- docstring. Only "Mathematiques" -> "رياضيات" is confirmed against
# --- your sample.
ARABIC_LABELS = {
    "Lettres": "آداب",
    "Mathematiques": "رياضيات",
    "Sciences Experimentales": "علوم تجريبية",
    "Économie et Gestion": "اقتصاد وتصرف",
    "Informatique": "علوم الإعلامية",
    "Sciences Techniques": "علوم تقنية",
    "Sport": "رياضة",
}


def normalize_word(word: str) -> str:
    """Fold Arabic presentation-form glyphs (what this PDF's font
    subsetting produces) back to standard Arabic block letters via NFKC,
    THEN strip anything that isn't an Arabic letter, THEN fold common
    letter-shape variants (alef/hamza forms, ta marbuta, alef maksura) --
    same as parse_formulas.py, plus the NFKC step this source needs."""
    word = unicodedata.normalize("NFKC", word)
    word = re.sub(r"[^\u0600-\u06FF]", "", word)
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه")):
        word = word.replace(a, b)
    return word


def to_wordset(text: str) -> frozenset:
    words = [normalize_word(w) for w in text.split()]
    return frozenset(w for w in words if w)


BAC_TYPE_WORDSETS = {to_wordset(token): label for token, label in BAC_TYPE_TOKENS.items()}
_KNOWN_LENGTHS = sorted({len(ws) for ws in BAC_TYPE_WORDSETS}, reverse=True)


def match_bactype(text: str):
    """Return the bac-type label matching the START of `text`, ignoring
    trailing words (institution name, duration, continuation-line text,
    etc.) -- identical approach to parse_formulas.py's match_bactype."""
    words = [normalize_word(w) for w in text.split()]
    words = [w for w in words if w]

    for length in _KNOWN_LENGTHS:
        if length > len(words):
            continue
        candidate = frozenset(words[:length])
        label = BAC_TYPE_WORDSETS.get(candidate)
        if label:
            return label
    return None


# --- a bare line of exactly 5 digits marks the start of a new program's
# --- group of (up to 5) bac-type rows -- see point 1 in module docstring.
CODE_LINE_PATTERN = re.compile(r"^\d{5}$")

# --- a data row: <score or "-">, <capacity>, FG-formula token, then
# --- whatever's left (bac-type words, optionally followed by trailing
# --- institution/program text on the first row of a group).
DATA_ROW_PATTERN = re.compile(
    r"^(-|\d+(?:\.\d+)?)\s+(\d+)\s+(-?FG\S*)[()\*\s]+(.+)$"
)


def parse_file(input_path: Path):
    text = input_path.read_text(encoding="utf-8")
    lines = text.splitlines()

    # rows[(code, bac_type)] = (formula, score, capacity)
    rows = {}
    conflicts = []
    unmatched = []

    current_code = None  # most recent standalone 5-digit code line seen,
                          # carried onto the rows that follow it

    for line in lines:
        line = line.strip()
        if not line or line.startswith("====="):
            continue

        if CODE_LINE_PATTERN.match(line):
            current_code = line
            continue

        match = DATA_ROW_PATTERN.match(line)
        if not match:
            if "FG" in line:
                unmatched.append(f"[FG present but row pattern didn't match] {line}")
            # else: silently skip -- institution/program-name continuation
            # text, table header/boilerplate, page-footer numbers, the
            # bare "2025" year label, etc. None of that carries a code
            # or a formula, so there's nothing to recover here.
            continue

        score_raw, capacity_raw, formula, bactype_middle = match.groups()

        if current_code is None:
            unmatched.append(f"[no code context yet -- likely first line(s) of file/page] {line}")
            continue

        bactype = match_bactype(bactype_middle)
        if bactype is None:
            unmatched.append(f"[unrecognized bac-type words: {bactype_middle!r}] {line}")
            continue

        score = None if score_raw == "-" else float(score_raw)
        capacity = int(capacity_raw)

        key = (current_code, bactype)
        value = (formula, score, capacity)
        if key in rows and rows[key] != value:
            conflicts.append((key, rows[key], value, line))
        else:
            rows[key] = value

    return rows, conflicts, unmatched


def write_csv(rows: dict, output_path: Path):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    score_col = f"score_{REFERENCE_YEAR}"
    capacity_col = f"capacity_{CAPACITY_YEAR}"
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["program_code", "bac_type", "formula", score_col, capacity_col])
        for (code, bactype_fr), (formula, score, capacity) in sorted(rows.items()):
            bactype_ar = ARABIC_LABELS.get(bactype_fr, bactype_fr)
            score_out = "" if score is None else score
            writer.writerow([code, bactype_ar, formula, score_out, capacity])


def write_unmatched(unmatched: list, output_path: Path):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(f"{len(unmatched)} unmatched candidate lines "
                f"(contain 'FG' or a recognized row shape, but couldn't be fully parsed)\n")
        f.write("Extend BAC_TYPE_TOKENS in parse_capacity_2026.py if these reveal new token variants.\n\n")
        for line in unmatched:
            f.write(line + "\n")


def main() -> int:
    if not INPUT_TXT.exists():
        print(f"ERROR: input file not found: {INPUT_TXT.relative_to(PROJECT_ROOT)}")
        print("Edit INPUT_TXT at the top of this script to match your extracted filename.")
        return 1

    rows, conflicts, unmatched = parse_file(INPUT_TXT)

    write_csv(rows, OUTPUT_CSV)
    write_unmatched(unmatched, UNMATCHED_TXT)

    n_dash = sum(1 for (_f, score, _c) in rows.values() if score is None)

    print(f"Parsed {len(rows)} (program_code, bac_type) -> (formula, score, capacity) rows.")
    print(f"  -> saved to {OUTPUT_CSV.relative_to(PROJECT_ROOT)}")
    print(f"  {n_dash} of those rows had a '-' score (written blank, not 0.0 -- "
          f"see module docstring)")
    print(f"{len(unmatched)} unmatched lines written to "
          f"{UNMATCHED_TXT.relative_to(PROJECT_ROOT)} for manual review.")

    if conflicts:
        print(f"\nWARNING: {len(conflicts)} conflicting (formula, score, capacity) found for the "
              f"same (code, bac_type) -- first occurrence was kept:")
        for (key, old, new, line) in conflicts:
            print(f"  code={key[0]} bac_type={key[1]}: kept {old}, saw {new} in line:\n    {line}")

    return 0


if __name__ == "__main__":
    sys.exit(main())