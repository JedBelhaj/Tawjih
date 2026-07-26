"""
validate_capacity_merge.py

Sanity-checks data/final/capacity_2026_extracted.csv (output of
parse_capacity_2026.py) against tawjih_scraped.csv BEFORE you commit to
merging them, and reports anything that would make the merge wrong or
silently drop/duplicate rows.

Run from the project root:

    (.venv) PS orientation> python scripts/validate_capacity_merge.py

Requirements: pandas.

WHAT THIS CHECKS AND WHY
-------------------------------------------------------------
1. bac_type VALUE MISMATCH -- capacity_2026_extracted.csv's bac_type
   column comes from ARABIC_LABELS in parse_capacity_2026.py. One
   confirmed spelling difference from tawjih_scraped.csv is fixed by
   BAC_TYPE_NORMALIZE below (tawjih uses the definite article on
   "Sciences Techniques", capacity doesn't). If a NEW spelling mismatch
   shows up here, add it to BAC_TYPE_NORMALIZE rather than treating it
   as a real orphan cluster.

2. DUPLICATE KEYS -- the merge is keyed on (program_code, bac_type). If
   either file has more than one row per key, a plain pandas merge
   silently fans out into duplicate rows instead of erroring.

3. program_code FORMAT -- both files are read with dtype=str
   specifically so a leading zero (if any codes have one) doesn't get
   silently dropped by being read as an int, which would break the
   merge key for those codes without any error.

4. ORPHANS -- rows on each side with no counterpart on the other side.
   Reported as deduplicated unique program_codes (not one line per
   bac_type) so you can actually search/grep them. For tawjih-only
   orphans, this script also greps guide_2026_tp.txt for each code and
   prints the surrounding block, so you can tell at a glance whether:
     (a) the code isn't in the guide text at all (page missing from the
         extraction, or it belongs to a different companion guide), or
     (b) the code IS in the guide with clean-looking rows, meaning it's
         a genuine partial bac_type coverage difference, not a bug.

5. SCORE AGREEMENT -- for rows that DO match on (program_code,
   bac_type), score_2025 (from the capacity guide, authoritative --
   confirmed correct by manual spot-check) and orientation_score (from
   tawjih_scraped.csv, filtered to REFERENCE_YEAR) describe the same
   historical fact. Mismatches are reported but NOT treated as
   something to reconcile here -- score_2025 wins at merge time
   regardless of what this check finds. orientation_score can
   legitimately be 0 for three different reasons (bac_type ineligible
   for the program, eligible but nobody enrolled, or the program is new)
   -- this script does not try to distinguish those; that's deferred to
   later analysis, not blocked on here.

6. capacity_2026 SANITY -- flags negative values (a parsing bug) and
   reports (informationally, not as an error) how many rows have a
   capacity of exactly 0.

Nothing here modifies either CSV -- this only reads and reports.
"""

import re
import sys
from pathlib import Path

import pandas as pd

# --- paths -------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
FINAL_DIR = PROJECT_ROOT / "data" / "final"
EXTRACTED_DIR = PROJECT_ROOT / "data" / "extracted"

CAPACITY_CSV = FINAL_DIR / "capacity_2026_extracted.csv"
TAWJIH_CSV = FINAL_DIR / "tawjih_scraped.csv"                # edit to match your path
GUIDE_TXT = EXTRACTED_DIR / "guide_2026_tp.txt"               # same source parse_capacity_2026.py reads
REPORT_TXT = FINAL_DIR / "capacity_merge_validation_report.txt"

REFERENCE_YEAR = 2025    # must match parse_capacity_2026.py's REFERENCE_YEAR
SCORE_TOLERANCE = 0.02   # allowed float drift before flagging a mismatch

MERGE_KEYS = ["program_code", "bac_type"]

# --- confirmed spelling differences between the two files' bac_type
# --- column. tawjih uses the definite article on Sciences Techniques,
# --- capacity doesn't -- fold both to capacity's spelling before
# --- anything else runs, so real orphans aren't drowned out by a label
# --- mismatch. Add to this dict if you find another one via the
# --- bac_type overlap check below.
BAC_TYPE_NORMALIZE = {
    "العلوم التقنية": "علوم تقنية",
}

# --- a bare line of exactly 5 digits marks the start of a new program's
# --- group of bac-type rows in the guide text -- same convention
# --- parse_capacity_2026.py uses to track current_code.
CODE_LINE_PATTERN = re.compile(r"^\d{5}$")


def load(path: Path, label: str) -> pd.DataFrame:
    if not path.exists():
        print(f"ERROR: {label} not found at {path}")
        print("Edit the path constant at the top of this script to match your setup.")
        sys.exit(1)
    df = pd.read_csv(path, dtype={"program_code": str})
    df["program_code"] = df["program_code"].str.strip()
    df["bac_type"] = df["bac_type"].astype(str).str.strip().replace(BAC_TYPE_NORMALIZE)
    return df


def load_guide_text(path: Path) -> list:
    if not path.exists():
        return []
    return [l.strip() for l in path.read_text(encoding="utf-8").splitlines()]


def find_code_context(code: str, lines: list, max_lines: int = 15) -> str:
    """Return the raw block for `code`: from its standalone code line
    down to the next standalone code line (or up to max_lines) -- i.e.
    exactly what parse_capacity_2026.py saw for that program, so you can
    tell at a glance whether an orphan is a missing page/section or a
    genuine partial bac_type coverage difference."""
    for i, line in enumerate(lines):
        if line == code:
            block = [line]
            for j in range(i + 1, min(i + 1 + max_lines, len(lines))):
                if CODE_LINE_PATTERN.match(lines[j]):
                    break
                if lines[j]:
                    block.append(lines[j])
            return "\n".join(block)
    return "(code not found as a standalone line in guide text)"


def check_duplicates(df: pd.DataFrame, keys: list, label: str, report: list) -> None:
    dupes = df[df.duplicated(subset=keys, keep=False)].sort_values(keys)
    if dupes.empty:
        report.append(f"[OK] {label}: no duplicate {keys} rows ({len(df)} rows total).")
    else:
        n_keys = dupes.drop_duplicates(subset=keys).shape[0]
        report.append(
            f"[PROBLEM] {label}: {len(dupes)} rows across {n_keys} duplicate {keys} "
            f"combinations -- a merge on these keys will fan out. First few:"
        )
        report.append(dupes.head(10).to_string(index=False))


def check_program_code_format(df: pd.DataFrame, label: str, report: list) -> None:
    bad = df[~df["program_code"].str.fullmatch(r"\d{5}")]
    if bad.empty:
        report.append(f"[OK] {label}: all program_code values are 5 digits.")
    else:
        report.append(
            f"[PROBLEM] {label}: {len(bad)} rows with a program_code that isn't exactly "
            f"5 digits (possible leading-zero loss or stray whitespace). Examples: "
            f"{bad['program_code'].unique()[:10].tolist()}"
        )


def check_bactype_overlap(cap: pd.DataFrame, taw_ref: pd.DataFrame, report: list) -> None:
    cap_types = set(cap["bac_type"].unique())
    taw_types = set(taw_ref["bac_type"].unique())
    only_cap = cap_types - taw_types
    only_taw = taw_types - cap_types
    shared = cap_types & taw_types

    report.append(f"\nbac_type values -- capacity file: {sorted(cap_types)}")
    report.append(f"bac_type values -- tawjih file (year={REFERENCE_YEAR}): {sorted(taw_types)}")

    if only_cap or only_taw:
        report.append(
            f"[PROBLEM] bac_type values that still don't overlap after applying "
            f"BAC_TYPE_NORMALIZE -- capacity-only: {sorted(only_cap)}, "
            f"tawjih-only: {sorted(only_taw)}. Add a mapping to BAC_TYPE_NORMALIZE "
            f"at the top of this script and re-run."
        )
    else:
        report.append(f"[OK] both files use exactly the same {len(shared)} bac_type values.")


def check_merge(cap: pd.DataFrame, taw_ref: pd.DataFrame, report: list) -> pd.DataFrame:
    merged = cap.merge(taw_ref, on=MERGE_KEYS, how="outer", indicator=True, suffixes=("_cap", "_taw"))

    cap_only = merged[merged["_merge"] == "left_only"]
    taw_only = merged[merged["_merge"] == "right_only"]
    both = merged[merged["_merge"] == "both"]

    report.append(f"\nMerge on {MERGE_KEYS}, tawjih filtered to year={REFERENCE_YEAR}:")
    report.append(f"  matched on both sides: {len(both)}")
    report.append(f"  capacity rows with no tawjih match: {len(cap_only)}")
    report.append(f"  tawjih rows with no capacity match: {len(taw_only)}")

    if not cap_only.empty:
        report.append(f"  capacity-only rows, by bac_type:\n    {cap_only['bac_type'].value_counts().to_dict()}")
        cap_only_codes = sorted(cap_only["program_code"].unique())
        report.append(f"  capacity-only unique program_codes ({len(cap_only_codes)}): {cap_only_codes}")

    if not taw_only.empty:
        report.append(f"  tawjih-only rows, by bac_type:\n    {taw_only['bac_type'].value_counts().to_dict()}")
        taw_only_codes = sorted(taw_only["program_code"].unique())
        report.append(f"  tawjih-only unique program_codes ({len(taw_only_codes)}): {taw_only_codes}")

        guide_lines = load_guide_text(GUIDE_TXT)
        if guide_lines:
            report.append(f"\n  PDF context for tawjih-only codes (from {GUIDE_TXT.name}):")
            for code in taw_only_codes:
                context = find_code_context(code, guide_lines)
                report.append(f"\n  --- {code} ---\n{context}")
        else:
            report.append(f"  [INFO] {GUIDE_TXT.name} not found at {GUIDE_TXT} -- skipping PDF context lookup.")

    return both


def check_score_agreement(both: pd.DataFrame, report: list) -> None:
    def classify(row):
        cap_score = row["score_2025"]
        taw_score = row["orientation_score"]
        if pd.isna(cap_score):
            if pd.isna(taw_score) or float(taw_score) == 0.0:
                return "ok_blank"
            return "PROBLEM_blank_but_taw_nonzero"
        if pd.isna(taw_score):
            return "PROBLEM_cap_has_score_taw_missing"
        return "ok_match" if abs(float(cap_score) - float(taw_score)) <= SCORE_TOLERANCE else "PROBLEM_mismatch"

    both = both.copy()
    both["score_check"] = both.apply(classify, axis=1)
    report.append(f"\nScore agreement (score_2025 vs orientation_score, year={REFERENCE_YEAR}):")
    report.append(f"  {both['score_check'].value_counts().to_dict()}")
    report.append(
        "  NOTE: score_2025 (capacity/PDF) is the confirmed source of truth for the merge "
        "-- mismatches below are informational only, not blocking."
    )

    problems = both[both["score_check"].str.startswith("PROBLEM")]
    if not problems.empty:
        report.append(f"[INFO] {len(problems)} rows where score_2025 and orientation_score disagree:")
        cols = ["program_code", "bac_type", "score_2025", "orientation_score", "score_check"]
        for _, row in problems.head(20).iterrows():
            report.append(f"    {row[cols].to_dict()}")
        if len(problems) > 20:
            report.append(f"    ... and {len(problems) - 20} more rows not shown")
    else:
        report.append("[OK] no score disagreements beyond tolerance.")


def check_capacity_values(cap: pd.DataFrame, report: list) -> None:
    neg = cap[cap["capacity_2026"] < 0]
    zero = cap[cap["capacity_2026"] == 0]
    if neg.empty:
        report.append("\n[OK] no negative capacity_2026 values.")
    else:
        report.append(f"\n[PROBLEM] {len(neg)} rows with a negative capacity_2026 value -- likely a parsing bug.")
    if not zero.empty:
        report.append(
            f"[INFO] {len(zero)} rows with capacity_2026 == 0 -- worth a spot-check, but may be "
            f"legitimate (a formula/bac_type offered no seats this year)."
        )


def main() -> int:
    cap = load(CAPACITY_CSV, "capacity_2026_extracted.csv")
    taw = load(TAWJIH_CSV, "tawjih_scraped.csv")
    taw_ref = taw[taw["year"] == REFERENCE_YEAR].copy()

    report = []
    report.append(f"capacity_2026_extracted.csv: {len(cap)} rows")
    report.append(
        f"tawjih_scraped.csv: {len(taw)} rows total, {len(taw_ref)} for year={REFERENCE_YEAR} "
        f"({sorted(taw['year'].unique())} years present overall)"
    )

    check_duplicates(cap, MERGE_KEYS, "capacity_2026_extracted.csv", report)
    check_duplicates(taw_ref, MERGE_KEYS, f"tawjih_scraped.csv (year={REFERENCE_YEAR})", report)
    check_program_code_format(cap, "capacity_2026_extracted.csv", report)
    check_program_code_format(taw, "tawjih_scraped.csv", report)
    check_bactype_overlap(cap, taw_ref, report)
    both = check_merge(cap, taw_ref, report)
    check_score_agreement(both, report)
    check_capacity_values(cap, report)

    n_problems = sum(1 for line in report if line.strip().startswith("[PROBLEM]"))
    report.append(f"\n{'=' * 60}")
    report.append(
        f"{n_problems} problem categor{'y' if n_problems == 1 else 'ies'} flagged above."
        if n_problems else "No problems found."
    )

    text = "\n".join(report)
    print(text)
    REPORT_TXT.parent.mkdir(parents=True, exist_ok=True)
    REPORT_TXT.write_text(text, encoding="utf-8")
    print(f"\n(report also saved to {REPORT_TXT.relative_to(PROJECT_ROOT)})")

    return 0


if __name__ == "__main__":
    sys.exit(main())