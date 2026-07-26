"""Apply PDF-validated corrections to COPIES of the master database and
formulas.csv — never overwrites the originals.

Built on diff_pdf_vs_master.compute_diff(); see that module's docstring for
how the join/normalization/resolution logic works. This script only decides
WHAT TO DO with each already-computed discrepancy:

  capacity_mismatch                     -> capacity_2026 = PDF value
  score_value_mismatch                  -> orientation_score/score_2025 = PDF value
  master_new_pdf_has_score              -> orientation_score/score_2025 = PDF value
                                            (also flips status_code off ELIGIBLE_NO_CUTOFF)
  is_placeholder_name ("برنامج جديد 2026") -> program_name/institution/university/
                                            duration_years best-effort parsed from PDF
                                            text — flagged needs_review=True, since
                                            reconstructing structured fields from a
                                            jumbled multi-line PDF cell isn't 100%
                                            reliable (see split_institution_university /
                                            extract_program_name)
  missing_in_master (20 rows)           -> appended as new rows, same best-effort
                                            parsing, also flagged needs_review=True
  formula conflict where formulas.csv
  was the wrong one (formula_clean_correct
  or neither_matches_pdf)               -> formulas.csv's formula = PDF's formula
                                            (safe to trust literally — the app's own
                                            eval_variables already knows every alias
                                            spelling the PDF uses, e.g. AR/FR/Inf)

Deliberately left untouched (see the diff summary for why):
  pdf_new_master_has_score (1 row)      -- negligible, unclear which side is stale
  missing_in_pdf (5 rows)               -- program 10377 is a different credential
                                            type (Baccalauréus vs Licence), plausibly
                                            outside this PDF's scope, not an error

Usage:
    python pipeline/diff_pdf_vs_master.py   # if diff_output/ is stale
    python pipeline/apply_pdf_corrections.py

Outputs:
    data/tawjih_2026_master_database.corrected.csv
    data/formulas.corrected.csv
    pipeline/corrections_log.csv   -- every change made, old -> new, with a
                                       needs_review flag; review this before
                                       adopting the corrected files
"""

import re
from pathlib import Path

import pandas as pd

import diff_pdf_vs_master as diffmod

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER_OUT = PROJECT_ROOT / "data" / "tawjih_2026_master_database.corrected.csv"
FORMULAS_OUT = PROJECT_ROOT / "data" / "formulas.corrected.csv"
LOG_OUT = Path(__file__).resolve().parent / "corrections_log.csv"

UNIVERSITY_PAREN_RE = re.compile(r"\(([^()]*)\)")
DEGREE_NAME_RE = re.compile(r"(الإجازة[^\n]*|الباكالوريوس[^\n]*|المرحلة التحضيرية[^\n]*|الشهادة[^\n]*)")
DURATION_RE = re.compile(r"(\d+)\s*سنوات")


def split_institution_university(text):
    """institution_university_pdf mixes both in one cell, university in the
    last parenthesis (e.g. "...بتونس(جامعة تونس)"). Works regardless of the
    "\\n"-joined line order, which can end up swapped by reverse_arabic()
    reversing a whole multi-line cell — we just strip the parenthetical out
    globally rather than relying on line position."""
    if pd.isna(text) or not str(text).strip():
        return None, None
    s = str(text)
    matches = UNIVERSITY_PAREN_RE.findall(s)
    university = matches[-1].strip() if matches else None
    institution = UNIVERSITY_PAREN_RE.sub("", s)
    institution = re.sub(r"\s+", " ", institution.replace("\n", " ")).strip()
    return (institution or None), (university or None)


def extract_program_name(text):
    if pd.isna(text) or not str(text).strip():
        return None
    s = str(text)
    m = DEGREE_NAME_RE.search(s)
    candidate = m.group(1) if m else s
    cleaned = re.sub(r"\s+", " ", candidate.replace("\n", " ")).strip()
    return cleaned or None


def extract_duration_years(text):
    if pd.isna(text):
        return None
    m = DURATION_RE.search(str(text))
    return float(m.group(1)) if m else None


def main():
    d = diffmod.compute_diff()
    master_df = d["master_df"].copy()
    formulas_df = d["formulas_df"].copy()
    both = d["both"]

    if both.empty:
        print("compute_diff() found 0 matched rows — nothing to correct. Run diff_pdf_vs_master.py first to debug why.")
        return

    log_rows = []

    def log(program_code, bac_code, field, old, new, reason, needs_review):
        log_rows.append({
            "program_code": program_code, "bac_code": bac_code, "field": field,
            "old_value": old, "new_value": new, "reason": reason, "needs_review": needs_review,
        })

    master_df = master_df.set_index(["program_code", "bac_code"], drop=False)

    def apply_fix(program_code, bac_code, field, new_value, reason, needs_review=False):
        key = (program_code, bac_code)
        if pd.isna(new_value):
            return
        old_value = master_df.at[key, field]
        if old_value == new_value:
            return
        master_df.at[key, field] = new_value
        log(program_code, bac_code, field, old_value, new_value, reason, needs_review)

    # --- Capacity ------------------------------------------------------------
    for _, row in both[both["capacity_mismatch"]].iterrows():
        apply_fix(row["program_code"], row["bac_code"], "capacity_2026", row["capacity_2026_pdf"], "capacity_mismatch")

    # --- Score -----------------------------------------------------------------
    score_rows = both[both["score_value_mismatch"] | both["master_new_pdf_has_score"]]
    for _, row in score_rows.iterrows():
        pc, bc = row["program_code"], row["bac_code"]
        apply_fix(pc, bc, "orientation_score", row["score_2025_pdf"], "score_corrected_from_pdf")
        apply_fix(pc, bc, "score_2025", row["score_2025_pdf"], "score_corrected_from_pdf")
        if master_df.at[(pc, bc), "status_code"] == "ELIGIBLE_NO_CUTOFF":
            apply_fix(pc, bc, "status_code", "ELIGIBLE_WITH_CUTOFF", "score_corrected_from_pdf")

    # --- Placeholder names ("برنامج جديد 2026") ---------------------------------
    for _, row in both[both["is_placeholder_name"]].iterrows():
        pc, bc = row["program_code"], row["bac_code"]
        institution, university = split_institution_university(row["institution_university_pdf"])
        program_name = extract_program_name(row["degree_track_pdf"])
        duration = extract_duration_years(row["degree_track_pdf"])
        apply_fix(pc, bc, "program_name", program_name, "placeholder_name_replaced", needs_review=True)
        apply_fix(pc, bc, "institution", institution, "placeholder_name_replaced", needs_review=True)
        apply_fix(pc, bc, "university", university, "placeholder_name_replaced", needs_review=True)
        apply_fix(pc, bc, "duration_years", duration, "placeholder_name_replaced", needs_review=True)

    master_df = master_df.reset_index(drop=True)

    # --- Add rows entirely missing from master DB -------------------------------
    new_rows = []
    for _, row in d["missing_in_master"].iterrows():
        institution, university = split_institution_university(row["institution_university_pdf"])
        program_name = extract_program_name(row["degree_track_pdf"])
        duration = extract_duration_years(row["degree_track_pdf"])
        score = row["score_2025_pdf"] if pd.notna(row["score_2025_pdf"]) else None
        new_row = {col: None for col in master_df.columns}
        new_row.update({
            "program_code": row["program_code"],
            "bac_code": row["bac_code"],
            "bac_type": row["bac_type_pdf"],
            "program_name": program_name,
            "institution": institution,
            "university": university,
            "duration_years": duration,
            "specialization": row["specializations_pdf"],
            "is_eligible": True,
            "status_code": "ELIGIBLE_WITH_CUTOFF" if score else "ELIGIBLE_NO_CUTOFF",
            "formula_clean": row["formula_pdf"],
            "capacity_2026": row["capacity_2026_pdf"],
            "score_2025": score,
            "orientation_score": score,
        })
        new_rows.append(new_row)
        log(row["program_code"], row["bac_code"], "*row*", None, "(new row)", "row_added_from_pdf", True)

    if new_rows:
        master_df = pd.concat([master_df, pd.DataFrame(new_rows)], ignore_index=True)

    # --- Formula corrections (formulas.csv) -------------------------------------
    formulas_df["code_3d"] = formulas_df["program_code_3digit"].astype(str).str.strip().str.zfill(3)
    formulas_df["bac_code_n"] = formulas_df["bac_code"].astype(str).str.upper().str.strip()
    formulas_df = formulas_df.drop_duplicates(subset=["code_3d", "bac_code_n"], keep="first")
    formulas_df = formulas_df.set_index(["code_3d", "bac_code_n"], drop=False)

    formula_fix_mask = both["formula_resolution"].isin(["formula_clean_correct", "neither_matches_pdf"])
    for _, row in both[formula_fix_mask].iterrows():
        key = (row["code_3d"], row["bac_code"])
        if key not in formulas_df.index:
            continue
        old = formulas_df.at[key, "formula"]
        new = row["formula_pdf"]
        if pd.isna(new) or old == new:
            continue
        formulas_df.at[key, "formula"] = new
        log(row["program_code"], row["bac_code"], "formulas.csv:formula", old, new, f"formula_{row['formula_resolution']}", False)

    formulas_df = formulas_df.reset_index(drop=True).drop(columns=["code_3d", "bac_code_n"])

    # --- Write outputs -----------------------------------------------------------
    master_df.to_csv(MASTER_OUT, index=False, encoding="utf-8-sig")
    formulas_df.to_csv(FORMULAS_OUT, index=False, encoding="utf-8-sig")
    log_df = pd.DataFrame(log_rows)
    log_df.to_csv(LOG_OUT, index=False, encoding="utf-8-sig")

    print(f"Corrected master DB written to: {MASTER_OUT}")
    print(f"  {len(master_df)} rows (was {len(d['master_df'])}, +{len(new_rows)} added)")
    print(f"Corrected formulas.csv written to: {FORMULAS_OUT}")
    print(f"Full change log written to: {LOG_OUT} ({len(log_df)} changes)")
    if not log_df.empty:
        print("\nChanges by field:")
        print(log_df["field"].value_counts().to_string())
        print(f"\nChanges flagged needs_review=True (best-effort text reconstruction): {int(log_df['needs_review'].sum())}")

    print(
        "\nNOTE: originals under data/ were NOT modified. Review "
        f"{LOG_OUT.name} (especially needs_review=True rows), then decide whether "
        "to rename the .corrected.csv files over the originals yourself."
    )


if __name__ == "__main__":
    main()
