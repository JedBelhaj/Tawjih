import pandas as pd
from pathlib import Path

FORMULAS_CSV = "data/final/formulas.csv"
REPORT_CSV = "missing_formulas_report.csv"

def patch_formulas():
    if not Path(REPORT_CSV).exists():
        print(f"❌ Error: '{REPORT_CSV}' not found. Please run formula_coverage.py first!")
        return

    # Load missing report and existing formulas
    df_missing = pd.read_csv(REPORT_CSV)
    df_formulas = pd.read_csv(FORMULAS_CSV)

    # Deduplicate missing entries by 3-digit code and bac type
    missing_pairs = df_missing[['code_3d', 'bac_type']].drop_duplicates().copy()
    
    # Format new rows to match formulas.csv schema
    new_rows = pd.DataFrame({
        'program_code_3digit': missing_pairs['code_3d'],
        'formula': 'FG',
        'bac_type': missing_pairs['bac_type']
    })

    # Append new rows and save
    df_updated = pd.concat([df_formulas, new_rows], ignore_index=True)
    df_updated.to_csv(FORMULAS_CSV, index=False, encoding="utf-8-sig")

    print(f"✅ Successfully added {len(new_rows)} missing 'FG' formulas to {FORMULAS_CSV}!")

if __name__ == "__main__":
    patch_formulas()