"""Diff pipeline/pdf_extracted.csv (from extract_pdf_tables.py) against
data/tawjih_2026_master_database.csv, using program_code + bac_code as the
join key. The PDF (raw/guide_2026_tp.pdf) is the best available ground
truth for validating the master DB per todo item 3.

Also resolves the formula_clean-vs-formulas.csv conflict found earlier
(tests/test_info_track.py) by using the PDF's own formula as a tiebreaker
for every program where the two disagreed.

extract_pdf_tables.py already fixes the PDF's visual-vs-logical Arabic
ordering and decodes presentation-form glyphs (see reverse_arabic() there),
so bac_type_pdf arrives here already correctly ordered. This script's own
normalize_arabic() does a lighter pass on top — NFKC (harmless if already
normalized), alef-hamza unification, and a defensive "ال"-prefix strip per
word (e.g. TECH's "علوم تقنية" vs a hypothetical "العلوم التقنية" variant)
— purely for fuzzy-match robustness, not to fix ordering. The bac_code ->
label mapping itself is read from master DB at runtime, not hardcoded, so
it can't silently go stale.

compute_diff() is the reusable entry point (imported by
apply_pdf_corrections.py) — main() just calls it and writes/prints.

Usage:
    python pipeline/extract_pdf_tables.py   # re-run if pdf_extracted.csv predates
                                             # the reverse_arabic() fix, or is stale
    python pipeline/diff_pdf_vs_master.py

Outputs (all under pipeline/diff_output/):
    capacity_mismatches.csv
    score_value_mismatches.csv       -- both sides have a score, but it differs
    score_master_new_pdf_scored.csv  -- master says "new", PDF has a real cutoff
    score_pdf_new_master_scored.csv  -- PDF says "new", master has a score
    formula_conflicts_resolved.csv   -- formula_clean vs formulas.csv, PDF-adjudicated
    missing_in_pdf.csv               -- master rows with no PDF match
    missing_in_master.csv            -- PDF rows with no master match
Plus a summary printed to stdout.
"""

import re
import unicodedata
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER_PATH = PROJECT_ROOT / "data" / "tawjih_2026_master_database.csv"
FORMULAS_PATH = PROJECT_ROOT / "data" / "formulas.csv"
PDF_EXTRACT_PATH = Path(__file__).resolve().parent / "pdf_extracted.csv"
OUT_DIR = Path(__file__).resolve().parent / "diff_output"

SCORE_TOL = 0.05
ALEF_VARIANTS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا"})

# Same short-code aliases the app's own eval_variables uses (see
# build_eval_variables() in tawjih_core.py) — formulas.csv and the PDF don't
# always spell the same subject the same way (AR vs A, FR vs F, Info vs Inf,
# etc.), and without this a purely-cosmetic difference reads as a real
# three-way conflict. Order matters: INFO must be checked before ALL/A get a
# chance to touch it.
FORMULA_ALIAS_TOKENS = [
    ("INFO", "INF"), ("FR", "F"), ("AR", "A"), ("GEST", "GE"), ("ECO", "EC"), ("SPT", "SPSPORT"),
]


def normalize_arabic(text):
    if pd.isna(text):
        return None
    # NFKC first: collapses PDF-extracted Arabic presentation-form
    # codepoints (font glyph variants) back to standard Arabic letters —
    # without this, visually-identical text compares as different strings.
    s = unicodedata.normalize("NFKC", str(text)).translate(ALEF_VARIANTS).strip()
    words = s.split()
    stripped = [w[2:] if w.startswith("ال") and len(w) > 3 else w for w in words]
    return " ".join(stripped)


def norm_formula(f):
    if pd.isna(f):
        return None
    s = re.sub(r"\s+", "", str(f)).upper()
    for alias, canonical in FORMULA_ALIAS_TOKENS:
        # Lookaround instead of \b: \b treats digits as word chars too, so
        # it fails on digit-prefixed tokens like "2AR" (from "2A").
        s = re.sub(rf"(?<![A-Z]){alias}(?![A-Z])", canonical, s)
    return s


def nums_differ(a, b, tol=0.0):
    if pd.isna(a) and pd.isna(b):
        return False
    if pd.isna(a) or pd.isna(b):
        return True
    return abs(a - b) > tol


def build_bac_code_label_map(master_df):
    grouped = master_df.groupby("bac_code")["bac_type"].unique()
    bad = {code: labels for code, labels in grouped.items() if len(labels) != 1}
    if bad:
        raise ValueError(f"bac_code(s) with more than one bac_type label, can't build a clean map: {bad}")
    return {code: labels[0] for code, labels in grouped.items()}


def compute_diff():
    """Returns a dict with every piece of the diff, for reuse by
    apply_pdf_corrections.py as well as this module's own main()."""
    master_df = pd.read_csv(MASTER_PATH, encoding="utf-8-sig")
    formulas_df = pd.read_csv(FORMULAS_PATH, encoding="utf-8-sig")
    pdf_df = pd.read_csv(PDF_EXTRACT_PATH, encoding="utf-8-sig")

    master_df["program_code"] = master_df["program_code"].astype(str).str.strip()
    pdf_df["program_code"] = pdf_df["program_code"].astype(str).str.strip()

    # --- Resolve PDF's Arabic bac_type label to a bac_code -----------------
    bac_code_to_label = build_bac_code_label_map(master_df)
    label_norm_to_code = {normalize_arabic(label): code for code, label in bac_code_to_label.items()}

    pdf_df["bac_type_norm"] = pdf_df["bac_type_pdf"].apply(normalize_arabic)
    pdf_df["bac_code"] = pdf_df["bac_type_norm"].map(label_norm_to_code)

    unmapped = pdf_df[pdf_df["bac_code"].isna()]
    pdf_df = pdf_df.dropna(subset=["bac_code"])

    # A program+bac_code should be unique in both sources; if the PDF has
    # duplicates (e.g. from a page-break artifact), keep the first.
    pdf_dupes = pdf_df[pdf_df.duplicated(subset=["program_code", "bac_code"], keep=False)]
    pdf_df = pdf_df.drop_duplicates(subset=["program_code", "bac_code"], keep="first")

    # --- Merge ---------------------------------------------------------------
    merged = master_df.merge(
        pdf_df,
        on=["program_code", "bac_code"],
        how="outer",
        indicator=True,
    )

    missing_in_pdf = merged[merged["_merge"] == "left_only"]
    missing_in_master = merged[merged["_merge"] == "right_only"]
    both = merged[merged["_merge"] == "both"].copy()

    result = {
        "master_df": master_df,
        "formulas_df": formulas_df,
        "pdf_df": pdf_df,
        "unmapped": unmapped,
        "pdf_dupes": pdf_dupes,
        "missing_in_pdf": missing_in_pdf,
        "missing_in_master": missing_in_master,
        "both": both,
    }
    if both.empty:
        return result

    # --- Capacity mismatches --------------------------------------------------
    both["capacity_mismatch"] = both.apply(
        lambda r: nums_differ(r["capacity_2026"], r["capacity_2026_pdf"]), axis=1
    )

    # --- Score (orientation_score falls back to score_2025) ------------------
    # Master DB uses 0 (not just NaN) as its "no prior cutoff / new program"
    # sentinel — same convention tawjih_core.py's is_new logic relies on
    # (orientation_score.fillna(0) <= 0). Normalize 0/negative to NaN before
    # comparing, or every legitimately-new program falsely shows as a
    # mismatch against the PDF's blank/NaN "-" cell.
    raw_master_score = both["orientation_score"].fillna(both["score_2025"])
    both["master_score"] = raw_master_score.where(raw_master_score > 0)

    both_have_score = both["master_score"].notna() & both["score_2025_pdf"].notna()
    both["score_value_mismatch"] = both_have_score & both.apply(
        lambda r: nums_differ(r["master_score"], r["score_2025_pdf"], tol=SCORE_TOL), axis=1
    )
    both["master_new_pdf_has_score"] = both["master_score"].isna() & both["score_2025_pdf"].notna()
    both["pdf_new_master_has_score"] = both["master_score"].notna() & both["score_2025_pdf"].isna()

    # --- Placeholder rows (program_name literally "برنامج جديد 2026") --------
    both["is_placeholder_name"] = both["program_name"] == "برنامج جديد 2026"

    # --- Formula: resolve formula_clean vs formulas.csv using the PDF --------
    f_df = formulas_df.copy()
    f_df["code_3d"] = f_df["program_code_3digit"].astype(str).str.strip().str.zfill(3)
    f_df["bac_code"] = f_df["bac_code"].astype(str).str.upper().str.strip()
    f_df = f_df.drop_duplicates(subset=["code_3d", "bac_code"])
    both["code_3d"] = both["program_code"].astype(str).str[-3:].str.zfill(3)
    both = both.merge(
        f_df[["code_3d", "bac_code", "formula"]].rename(columns={"formula": "formula_csv"}),
        on=["code_3d", "bac_code"],
        how="left",
    )

    both["formula_clean_n"] = both["formula_clean"].apply(norm_formula)
    both["formula_csv_n"] = both["formula_csv"].apply(norm_formula)
    both["formula_pdf_n"] = both["formula_pdf"].apply(norm_formula)

    conflict_mask = (
        both["formula_clean_n"].notna()
        & both["formula_csv_n"].notna()
        & (both["formula_clean_n"] != both["formula_csv_n"])
    )

    def resolve(row):
        if row["formula_pdf_n"] is None:
            return "pdf_missing"
        if row["formula_pdf_n"] == row["formula_clean_n"]:
            return "formula_clean_correct"
        if row["formula_pdf_n"] == row["formula_csv_n"]:
            return "formulas_csv_correct"
        return "neither_matches_pdf"

    both["formula_resolution"] = None
    both.loc[conflict_mask, "formula_resolution"] = both[conflict_mask].apply(resolve, axis=1)

    result["both"] = both
    result["capacity_mismatches"] = both[both["capacity_mismatch"]]
    result["value_mismatches"] = both[both["score_value_mismatch"]]
    result["master_new_pdf_scored"] = both[both["master_new_pdf_has_score"]]
    result["pdf_new_master_scored"] = both[both["pdf_new_master_has_score"]]
    result["placeholder_rows"] = both[both["is_placeholder_name"]]
    result["conflicts"] = both[conflict_mask]
    return result


def main():
    OUT_DIR.mkdir(exist_ok=True)
    d = compute_diff()

    print(f"PDF rows whose bac_type couldn't be mapped to a bac_code: {len(d['unmapped'])}")
    if not d["unmapped"].empty:
        print(d["unmapped"]["bac_type_pdf"].value_counts().to_string())
        d["unmapped"].to_csv(OUT_DIR / "unmapped_bac_type.csv", index=False, encoding="utf-8-sig")

    if not d["pdf_dupes"].empty:
        print(f"\nWARNING: {len(d['pdf_dupes'])} PDF rows are duplicate (program_code, bac_code) pairs — keeping first occurrence.")
        d["pdf_dupes"].to_csv(OUT_DIR / "pdf_duplicate_keys.csv", index=False, encoding="utf-8-sig")

    d["missing_in_pdf"].to_csv(OUT_DIR / "missing_in_pdf.csv", index=False, encoding="utf-8-sig")
    d["missing_in_master"].to_csv(OUT_DIR / "missing_in_master.csv", index=False, encoding="utf-8-sig")

    both = d["both"]
    if both.empty:
        print(
            "\nERROR: 0 rows matched on (program_code, bac_code) between master DB and the "
            "PDF extract. Nothing to diff — check the bac_type mapping above before trusting "
            "missing_in_pdf.csv/missing_in_master.csv (right now they'd just show everything)."
        )
        return

    capacity_cols = ["program_code", "bac_code", "program_name", "capacity_2026", "capacity_2026_pdf", "institution"]
    d["capacity_mismatches"][capacity_cols].to_csv(OUT_DIR / "capacity_mismatches.csv", index=False, encoding="utf-8-sig")

    score_cols = ["program_code", "bac_code", "program_name", "master_score", "score_2025_pdf", "institution"]
    d["value_mismatches"][score_cols].to_csv(OUT_DIR / "score_value_mismatches.csv", index=False, encoding="utf-8-sig")
    d["master_new_pdf_scored"][score_cols].to_csv(OUT_DIR / "score_master_new_pdf_scored.csv", index=False, encoding="utf-8-sig")
    d["pdf_new_master_scored"][score_cols].to_csv(OUT_DIR / "score_pdf_new_master_scored.csv", index=False, encoding="utf-8-sig")

    d["placeholder_rows"][["program_code", "bac_code", "program_name", "institution_university_pdf", "degree_track_pdf"]].to_csv(
        OUT_DIR / "placeholder_rows.csv", index=False, encoding="utf-8-sig"
    )

    conflicts = d["conflicts"]
    conflicts[[
        "program_code", "bac_code", "program_name", "formula_clean", "formula_csv", "formula_pdf", "formula_resolution",
    ]].rename(columns={"formula_resolution": "resolution"}).to_csv(
        OUT_DIR / "formula_conflicts_resolved.csv", index=False, encoding="utf-8-sig"
    )

    print(f"\nMaster DB rows: {len(d['master_df'])}")
    print(f"PDF-extracted rows (after bac_code mapping + de-dup): {len(d['pdf_df'])}")
    print(f"Matched on (program_code, bac_code): {len(both)}")
    print(f"In master but missing from PDF: {len(d['missing_in_pdf'])}")
    print(f"In PDF but missing from master: {len(d['missing_in_master'])}")

    print(f"\nCapacity mismatches (capacity_2026 vs PDF): {len(d['capacity_mismatches'])}")
    print(f"Score: both sides have a score but differ by >{SCORE_TOL}: {len(d['value_mismatches'])}")
    print(f"Score: master says 'new' (0/NaN) but PDF has a real prior cutoff: {len(d['master_new_pdf_scored'])}")
    print(f"Score: PDF says 'new' (blank) but master has a score: {len(d['pdf_new_master_scored'])}")
    print(f"\nPlaceholder-named rows ('برنامج جديد 2026'): {len(d['placeholder_rows'])}")

    print(f"\nformula_clean vs formulas.csv conflicts: {len(conflicts)}")
    if not conflicts.empty:
        print(conflicts["formula_resolution"].value_counts().to_string())

    print(f"\nAll detail CSVs written to: {OUT_DIR}")


if __name__ == "__main__":
    main()
