import pandas as pd
import numpy as np
import re
import json
from collections import Counter
from pathlib import Path

# =====================================================================
# CONFIGURATION
# =====================================================================
CSV_PATH = "tawjih_2026_master_database.csv"

# Known valid math/formula keywords to separate from actual subject codes
MATH_KEYWORDS = {"MAX", "MIN", "MAXIMUM", "MINIMUM", "FG", "MG", "M"}


def run_database_audit(csv_file_path=CSV_PATH):
    file = Path(csv_file_path)
    if not file.exists():
        print(f"❌ Error: File '{csv_file_path}' not found!")
        return

    print("=" * 65)
    print(f"🔍 TAWJIH DATABASE AUDIT REPORT: {file.name}")
    print("=" * 65)

    df = pd.read_csv(file)

    # -----------------------------------------------------------------
    # 1. OVERVIEW & SHAPE
    # -----------------------------------------------------------------
    print("\n📊 1. GENERAL SUMMARY")
    print(f"• Total Rows (Program-Bac Pairs): {len(df):,}")
    print(f"• Unique Programs (5-digit): {df['program_code'].nunique():,}")
    print(f"• Unique Institutions: {df['institution'].nunique():,}")
    print(f"• Bac Types Included: {df['bac_type'].nunique()} ({list(df['bac_type'].unique())})")

    # -----------------------------------------------------------------
    # 2. ELIGIBILITY & STATUS CODE BREAKDOWN
    # -----------------------------------------------------------------
    print("\n---------------------------------------------------------")
    print("🎯 2. ELIGIBILITY & STATUS CODE DISTRIBUTION")
    
    status_counts = df['status_code'].value_counts(dropna=False)
    for status, count in status_counts.items():
        pct = (count / len(df)) * 100
        print(f"  - {status:<22}: {count:>6,} ({pct:>5.1f}%)")

    eligibility_counts = df['is_eligible'].value_counts(dropna=False)
    print(f"\n• Overall Eligible Pairs   : {eligibility_counts.get(True, 0):,}")
    print(f"• Overall Ineligible Pairs : {eligibility_counts.get(False, 0):,}")

    # Breakdown by Bac Code
    print("\n📌 Status Breakdown by Bac Type:")
    pivot_status = pd.crosstab(df['bac_code'], df['status_code'], margins=True)
    print(pivot_status.to_string())

    # -----------------------------------------------------------------
    # 3. FORMULA & SUBJECT ANALYSIS (Key Check)
    # -----------------------------------------------------------------
    print("\n---------------------------------------------------------")
    print("🧮 3. FORMULA & UNIQUE SUBJECT ANALYSIS")

    all_tokens = []
    malformed_formulas = []
    
    # Extract tokens from non-null formulas
    formulas_series = df['formula_clean'].dropna()

    for idx, formula in formulas_series.items():
        if not isinstance(formula, str) or not formula.strip():
            continue
        
        # Clean out numbers, operators, parenthetical groupings, commas
        # Extract plain alphabetic variable tokens
        tokens = re.findall(r'[A-Za-z]+', formula)
        all_tokens.extend(tokens)

        # Flag formulas with unexpected characters (e.g. remaining Arabic or syntax errors)
        if re.search(r'[^\w\+\*\-\/\(\)\.\,]', formula):
            malformed_formulas.append((idx, formula))

    token_counts = Counter(all_tokens)
    
    print(f"• Total Formulas Analyzed: {len(formulas_series):,}")
    print(f"• Unique Variable Tokens Found ({len(token_counts)} total):")
    
    # Group tokens by subject vs formula keywords
    subjects_found = {k: v for k, v in token_counts.items() if k.upper() not in {"MAX", "MIN"}}
    math_funcs = {k: v for k, v in token_counts.items() if k.upper() in {"MAX", "MIN"}}

    print("\n  🏷️  Subject Variables Extracted:")
    for subj, count in sorted(subjects_found.items(), key=lambda x: x[1], reverse=True):
        print(f"     - {subj:<12} : present in {count:>5,} formulas")

    if math_funcs:
        print("\n  ⚙️  Formula Functions/Operators Detected:")
        for fn, count in math_funcs.items():
            print(f"     - {fn:<12} : present in {count:>5,} formulas")

    if malformed_formulas:
        print(f"\n⚠️ WARNING: Found {len(malformed_formulas)} formulas with potentially invalid characters:")
        for idx, form in malformed_formulas[:5]:
            print(f"   Row {idx}: {form}")
    else:
        print("\n✅ All formulas clean and free of non-alphanumeric syntax issues.")

    # -----------------------------------------------------------------
    # 4. SCORE MARGIN & SCORE DISTRIBUTION ANALYSIS
    # -----------------------------------------------------------------
    print("\n---------------------------------------------------------")
    print("📈 4. HISTORICAL CUTOFF SCORE STATS (orientation_score & score_2025)")

    # Score stats for ELIGIBLE programs WITH cutoffs
    cutoff_df = df[df['status_code'] == 'ELIGIBLE_WITH_CUTOFF']
    
    if not cutoff_df.empty:
        print("\n📊 Cutoff Score Summary (Established Programs):")
        score_stats = cutoff_df[['orientation_score', 'score_2025']].describe()
        print(score_stats.round(2).to_string())

        # Anomaly Detection
        out_of_bounds = cutoff_df[
            (cutoff_df['orientation_score'] < 50.0) | (cutoff_df['orientation_score'] > 220.0)
        ]
        if not out_of_bounds.empty:
            print(f"\n⚠️ WARNING: {len(out_of_bounds)} scores fell outside standard expectations (50 - 220):")
            print(out_of_bounds[['program_code', 'bac_code', 'orientation_score', 'score_2025']].head())
        else:
            print("\n✅ All historical cutoff scores lie within expected bounds (50 - 220).")
    else:
        print("⚠️ No ELIGIBLE_WITH_CUTOFF rows found.")

    # Check for ELIGIBLE_NO_CUTOFF (New / Unpopular Programs)
    no_cutoff_df = df[df['status_code'] == 'ELIGIBLE_NO_CUTOFF']
    print(f"\n🆕 Eligible Programs Without Cutoffs (New/Unfilled): {len(no_cutoff_df):,}")
    
    # Check for contamination (Score > 0 in ELIGIBLE_NO_CUTOFF or NOT_ELIGIBLE)
    score_leakage = df[
        (df['status_code'].isin(['ELIGIBLE_NO_CUTOFF', 'NOT_ELIGIBLE'])) &
        (df['orientation_score'] > 0)
    ]
    if not score_leakage.empty:
        print(f"❌ LOGIC ERROR: {len(score_leakage)} rows marked as NO_CUTOFF or NOT_ELIGIBLE have scores > 0!")
    else:
        print("✅ Zero-score logic verified: No score leakage in NEW or NOT_ELIGIBLE rows.")

    # -----------------------------------------------------------------
    # 5. DATA INTEGRITY & NULL CHECKS
    # -----------------------------------------------------------------
    print("\n---------------------------------------------------------")
    print("🧹 5. MISSING VALUES & NULL CONTAMINATION CHECK")

    null_summary = df.isnull().sum()
    null_summary = null_summary[null_summary > 0]
    
    if not null_summary.empty:
        print("Missing Values Per Column:")
        for col, n_null in null_summary.items():
            pct = (n_null / len(df)) * 100
            print(f"  - {col:<25} : {n_null:>6,} missing ({pct:>5.1f}%)")
    else:
        print("✅ Zero missing values across all columns.")

    # Ineligible contamination check (Ineligible rows must NOT have formulas)
    ineligible_formula_leak = df[
        (~df['is_eligible']) & 
        (df['formula_clean'].notnull() & (df['formula_clean'] != ''))
    ]
    if not ineligible_formula_leak.empty:
        print(f"❌ CONTAMINATION ERROR: {len(ineligible_formula_leak)} INELIGIBLE rows contain a formula!")
    else:
        print("✅ Formula isolation verified: 0 formula leakage on ineligible rows.")

    print("\n" + "=" * 65)
    print("🎉 AUDIT COMPLETE")
    print("=" * 65)


if __name__ == "__main__":
    run_database_audit()