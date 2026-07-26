"""
merge_capacity.py

Produces the final merged dataset from capacity_2026_extracted.csv
(source of truth -- manually spot-checked against the PDF) and
tawjih_scraped.csv (kept alongside as a reference column, not used to
override anything). Then runs a study/EDA pass over the merged output
to surface anything worth a second look before you build on top of it.

Run from the project root, AFTER validate_capacity_merge.py has come
back clean (or with only expected/informational findings):

    (.venv) PS orientation> python scripts/merge_capacity.py

Requirements: pandas.

WHY LEFT JOIN FROM CAPACITY, NOT OUTER
-------------------------------------------------------------
capacity_2026_extracted.csv is the 2026 program/quota list you're
actually trying to build -- every row in it is a program+bac_type
combination genuinely offered this year. tawjih-only rows (bac_types
the 2026 guide doesn't offer for a given program, or programs it drops
entirely) aren't part of that -- they're history, not current supply.
A left join keeps every capacity row and attaches orientation_score
where available; tawjih rows with no capacity match are silently
excluded, which is intentional here, not a bug.

WHY score_2025 IS KEPT AS-IS AND orientation_score IS JUST ALONG FOR
THE RIDE
-------------------------------------------------------------
You manually verified capacity_2026_extracted.csv's score_2025 values
against the source PDF and found errors in tawjih_scraped.csv instead.
So this script does NOT reconcile the ~166 rows where the two disagree
(see validate_capacity_merge.py's score agreement check) -- score_2025
is written through unchanged, orientation_score is attached purely for
reference/audit, and merged rows with no tawjih match get a blank
orientation_score (not 0 -- see the same blank-vs-zero reasoning
parse_capacity_2026.py uses for score_2025).

validate="1:1" ON THE MERGE
-------------------------------------------------------------
Both inputs are already confirmed duplicate-free on (program_code,
bac_type) by validate_capacity_merge.py, but validate="1:1" is kept
here anyway as a safety net -- if bac_type normalization is ever
extended and accidentally collapses two previously-distinct labels
into one, this will raise loudly instead of silently fanning out rows.
"""

import sys
from pathlib import Path

import pandas as pd

# --- paths -------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
FINAL_DIR = PROJECT_ROOT / "data" / "final"

CAPACITY_CSV = FINAL_DIR / "capacity_2026_extracted.csv"
TAWJIH_CSV = FINAL_DIR / "tawjih_scraped.csv"
OUTPUT_CSV = FINAL_DIR / "capacity_2026_merged.csv"
STUDY_TXT = FINAL_DIR / "capacity_2026_merged_study.txt"

REFERENCE_YEAR = 2025
MERGE_KEYS = ["program_code", "bac_type"]

# same normalization validate_capacity_merge.py uses -- keep these two
# dicts in sync (or better, factor into a shared constants.py so you're
# not hand-syncing three copies of this across scripts).
BAC_TYPE_NORMALIZE = {
    "العلوم التقنية": "علوم تقنية",
}


def load(path: Path, label: str) -> pd.DataFrame:
    if not path.exists():
        print(f"ERROR: {label} not found at {path}")
        sys.exit(1)
    df = pd.read_csv(path, dtype={"program_code": str})
    df["program_code"] = df["program_code"].str.strip()
    df["bac_type"] = df["bac_type"].astype(str).str.strip().replace(BAC_TYPE_NORMALIZE)
    return df


def merge(cap: pd.DataFrame, taw: pd.DataFrame) -> pd.DataFrame:
    taw_ref = taw[taw["year"] == REFERENCE_YEAR][MERGE_KEYS + ["orientation_score"]]
    merged = cap.merge(taw_ref, on=MERGE_KEYS, how="left", validate="1:1")
    return merged


# --- study / EDA -----------------------------------------------------------

def study(merged: pd.DataFrame, report: list) -> None:
    report.append(f"Merged dataset: {len(merged)} rows, columns: {list(merged.columns)}")

    # 1. bac_type distribution
    report.append(f"\nbac_type value counts:\n{merged['bac_type'].value_counts().to_string()}")

    # 2. formula field -- look for anything that doesn't start clean with
    #    (-)?FG, since that's the one thing parse_capacity_2026.py's
    #    regex assumes and we already found one violation (-FG+Max...).
    odd_formula = merged[~merged["formula"].astype(str).str.match(r"^-?FG")]
    if odd_formula.empty:
        report.append("\n[OK] every formula value starts with (-)FG as expected.")
    else:
        report.append(
            f"\n[CHECK] {len(odd_formula)} rows with a formula NOT starting in (-)FG "
            f"-- inspect these, may indicate a parsing artifact:"
        )
        report.append(odd_formula[["program_code", "bac_type", "formula"]].head(20).to_string(index=False))

    n_formulas = merged["formula"].nunique()
    report.append(f"\n{n_formulas} unique formula strings across {len(merged)} rows.")
    report.append("Top 15 most common formulas:")
    report.append(merged["formula"].value_counts().head(15).to_string())

    # formulas that look truncated (e.g. dangling operators/parens from a
    # line that wrapped across two lines in the PDF, same shape as the
    # -FG+Max((Ang bug) -- flag anything with unbalanced parens as a
    # signal worth a manual PDF check, not a hard error.
    def unbalanced_parens(s: str) -> bool:
        return str(s).count("(") != str(s).count(")")

    truncated = merged[merged["formula"].apply(unbalanced_parens)]
    if not truncated.empty:
        report.append(
            f"\n[CHECK] {len(truncated)} rows with unbalanced parentheses in `formula` "
            f"-- likely truncated by a PDF line wrap (same shape as the 10377 bug). "
            f"Formula is informational only (not part of the merge key), so this "
            f"doesn't affect correctness, but worth knowing about:"
        )
        report.append(truncated[["program_code", "bac_type", "formula"]].head(20).to_string(index=False))

    # 3. score_2025 -- nulls (blank = "-" in PDF, expected) and range sanity
    n_score_null = merged["score_2025"].isna().sum()
    report.append(f"\nscore_2025: {n_score_null} blank ('-' in PDF, no one admitted under that formula).")
    scored = merged["score_2025"].dropna()
    if not scored.empty:
        report.append(
            f"score_2025 range: min={scored.min():.2f}, max={scored.max():.2f}, "
            f"mean={scored.mean():.2f}, median={scored.median():.2f}"
        )
        # scores are typically on a ~0-200ish scale for these formulas;
        # anything outside a generous band is worth a look, not necessarily
        # wrong (weighted "Max(...)" formulas like 10377 can legitimately
        # score higher).
        suspicious = merged[(merged["score_2025"] < 0) | (merged["score_2025"] > 200)]
        if not suspicious.empty:
            report.append(
                f"[CHECK] {len(suspicious)} rows with score_2025 outside [0, 200] -- "
                f"may be legitimate (weighted formulas) but worth a glance:"
            )
            report.append(suspicious[["program_code", "bac_type", "formula", "score_2025"]].to_string(index=False))

    # 4. orientation_score -- how much of the merge actually got a tawjih
    #    reference value attached vs. not (expected: the 147 known
    #    capacity-only orphans from the validator, roughly)
    n_no_tawjih = merged["orientation_score"].isna().sum()
    report.append(
        f"\norientation_score: {n_no_tawjih} rows with no tawjih match "
        f"(no 2025 reference score attached) -- should roughly match the "
        f"'capacity rows with no tawjih match' count from validate_capacity_merge.py."
    )

    # 5. capacity_2026 -- distribution and zero/negative sanity
    cap_col = merged["capacity_2026"]
    report.append(
        f"\ncapacity_2026 range: min={cap_col.min()}, max={cap_col.max()}, "
        f"mean={cap_col.mean():.1f}, median={cap_col.median()}"
    )
    n_zero = (cap_col == 0).sum()
    n_neg = (cap_col < 0).sum()
    report.append(f"  {n_zero} rows with capacity_2026 == 0, {n_neg} rows negative (should be 0).")
    if n_neg:
        report.append("[PROBLEM] negative capacity values found -- investigate before using this file.")

    # 6. duplicate key check on the FINAL merged file (belt and suspenders --
    #    validate="1:1" in merge() would already have raised if this failed,
    #    but confirm here too since this is the file you'll actually use)
    dupes = merged[merged.duplicated(subset=MERGE_KEYS, keep=False)]
    if dupes.empty:
        report.append(f"\n[OK] no duplicate {MERGE_KEYS} rows in the merged output.")
    else:
        report.append(f"\n[PROBLEM] {len(dupes)} duplicate {MERGE_KEYS} rows in the merged output.")

    # 7. any wholly-empty rows (all of formula/score/capacity blank) --
    #    would indicate a program with no usable data at all
    empty_rows = merged[merged["formula"].isna() & merged["score_2025"].isna() & (merged["capacity_2026"].isna())]
    if not empty_rows.empty:
        report.append(f"\n[CHECK] {len(empty_rows)} rows with formula, score, AND capacity all blank.")


def main() -> int:
    cap = load(CAPACITY_CSV, "capacity_2026_extracted.csv")
    taw = load(TAWJIH_CSV, "tawjih_scraped.csv")

    merged = merge(cap, taw)
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(OUTPUT_CSV, index=False)

    report = [f"Wrote {len(merged)} rows to {OUTPUT_CSV.relative_to(PROJECT_ROOT)}\n"]
    study(merged, report)

    text = "\n".join(report)
    print(text)
    STUDY_TXT.write_text(text, encoding="utf-8")
    print(f"\n(study report also saved to {STUDY_TXT.relative_to(PROJECT_ROOT)})")

    return 0


if __name__ == "__main__":
    sys.exit(main())