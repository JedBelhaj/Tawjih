import pandas as pd
import re
from pathlib import Path

# =====================================================================
# 1. FILE CONFIGURATION
# =====================================================================
LEGEND_CSV = "data/final/subject_legend.csv"
FORMULAS_CSV = "data/final/formulas.csv"  # Save your formulas table under this name
MASTER_CSV = "tawjih_2026_master_database.csv"

# Universal Bac Normalization Dictionary (Arabic & French -> Standard Code)
BAC_NORMALIZER = {
    # Arabic
    "علوم الإعلامية": "INFO",
    "آداب": "LET",
    "رياضيات": "MATH",
    "علوم تجريبية": "EXP",
    "اقتصاد وتصرف": "ECO",
    "علوم تقنية": "TECH",
    "رياضة": "SPORT",
    
    # French / Latin
    "informatique": "INFO",
    "lettres": "LET",
    "mathematiques": "MATH",
    "mathématiques": "MATH",
    "sciences experimentales": "EXP",
    "sciences expérimentales": "EXP",
    "economie et gestion": "ECO",
    "économie et gestion": "ECO",
    "sciences techniques": "TECH",
    "sport": "SPORT",
    
    # Standard Codes (in case already normalized)
    "INFO": "INFO", "LET": "LET", "MATH": "MATH", 
    "EXP": "EXP", "ECO": "ECO", "TECH": "TECH", "SPORT": "SPORT"
}

def normalize_bac(bac_str):
    if pd.isna(bac_str):
        return "UNKNOWN"
    cleaned = str(bac_str).strip().lower()
    return BAC_NORMALIZER.get(cleaned, BAC_NORMALIZER.get(str(bac_str).strip(), str(bac_str).strip().upper()))


def run_audit():
    print("=" * 70)
    print("🔍 TAWJIH FORMULA & SUBJECT COVERAGE AUDIT")
    print("=" * 70)

    # Load Datasets
    for p in [LEGEND_CSV, FORMULAS_CSV, MASTER_CSV]:
        if not Path(p).exists():
            print(f"❌ Missing file: {p}")
            return

    df_legend = pd.read_csv(LEGEND_CSV)
    df_formulas = pd.read_csv(FORMULAS_CSV)
    df_master = pd.read_csv(MASTER_CSV)

    # -----------------------------------------------------------------
    # CHECK 1: SUBJECT LEGEND vs FORMULA TOKENS
    # -----------------------------------------------------------------
    print("\n📚 CHECK 1: Subject Codes in Legend vs Formulas")
    
    valid_subject_codes = set(df_legend['subject_code'].str.strip().unique())
    # Add standard global math keywords that aren't subject grades
    reserved_keywords = {"FG", "MG", "MAX", "MIN"}
    
    formula_tokens_found = set()
    for formula in df_formulas['formula'].dropna():
        tokens = re.findall(r'[A-Za-z]+', str(formula))
        formula_tokens_found.update(tokens)

    subject_tokens_used = formula_tokens_found - reserved_keywords
    missing_from_legend = subject_tokens_used - valid_subject_codes

    print(f"• Total unique subject codes listed in Legend: {len(valid_subject_codes)}")
    print(f"• Unique subject codes referenced in Formulas: {len(subject_tokens_used)}")

    if missing_from_legend:
        print(f"⚠️ WARNING: Found {len(missing_from_legend)} subject code(s) in formulas missing from {LEGEND_CSV}:")
        for code in sorted(missing_from_legend):
            print(f"   - '{code}'")
    else:
        print("✅ Success: All subject codes referenced in formulas exist in subject_legend.csv!")

    # -----------------------------------------------------------------
    # CHECK 2: MASTER CSV FORMULA COVERAGE
    # -----------------------------------------------------------------
    print("\n---------------------------------------------------------")
    print("🎯 CHECK 2: Program Formula Coverage in Master CSV")

    # Normalize Bac Types
    df_formulas['bac_norm'] = df_formulas['bac_type'].apply(normalize_bac)
    df_master['bac_norm'] = df_master['bac_type'].apply(normalize_bac)

    # Ensure 3-digit codes are strings and 3 characters long (e.g. "101")
    df_formulas['code_3d'] = df_formulas['program_code_3digit'].astype(str).str.strip().str.zfill(3)
    
    if 'program_code_3digit' in df_master.columns:
        df_master['code_3d'] = df_master['program_code_3digit'].astype(str).str.strip().str.zfill(3)
    else:
        df_master['code_3d'] = df_master['program_code'].astype(str).str.strip().str[-3:].str.zfill(3)

    # Filter for eligible master records
    if 'is_eligible' in df_master.columns:
        if df_master['is_eligible'].dtype == object:
            eligible_mask = df_master['is_eligible'].astype(str).str.lower().isin(['true', '1', 'yes'])
        else:
            eligible_mask = df_master['is_eligible'] == True
        df_master_eligible = df_master[eligible_mask].copy()
    else:
        df_master_eligible = df_master.copy()

    # Create composite lookup key: "CODE_3D | BAC_NORM"
    df_formulas['lookup_key'] = df_formulas['code_3d'] + " | " + df_formulas['bac_norm']
    df_master_eligible['lookup_key'] = df_master_eligible['code_3d'] + " | " + df_master_eligible['bac_norm']

    available_lookup_keys = set(df_formulas['lookup_key'].unique())
    
    # Check coverage
    df_master_eligible['has_formula'] = df_master_eligible['lookup_key'].isin(available_lookup_keys)
    
    total_eligible = len(df_master_eligible)
    matched_count = df_master_eligible['has_formula'].sum()
    missing_count = total_eligible - matched_count
    coverage_pct = (matched_count / total_eligible) * 100 if total_eligible > 0 else 0

    print(f"• Total Eligible Program-Bac pairs in Master DB: {total_eligible:,}")
    print(f"• Pairs with matching formula: {matched_count:,} ({coverage_pct:.1f}%)")
    print(f"• Pairs missing formula: {missing_count:,}")

    if missing_count > 0:
        print(f"\n❌ MISSING FORMULAS: {missing_count} pairs in Master DB have no matching formula in {FORMULAS_CSV}:")
        missing_df = df_master_eligible[~df_master_eligible['has_formula']][
            ['program_code', 'code_3d', 'bac_type', 'bac_norm', 'institution', 'program_name']
        ].drop_duplicates()
        
        print(missing_df.head(15).to_string(index=False))
        if len(missing_df) > 15:
            print(f"... and {len(missing_df) - 15} more rows.")
            
        # Export missing pairs for easy fix
        missing_df.to_csv("missing_formulas_report.csv", index=False, encoding="utf-8-sig")
        print("\n📄 Full list of missing pairs saved to: missing_formulas_report.csv")
    else:
        print("\n🎉 PERFECT COVERAGE! Every eligible program in the master DB has a matching formula!")

    # -----------------------------------------------------------------
    # CHECK 3: ORPHANED FORMULAS
    # -----------------------------------------------------------------
    print("\n---------------------------------------------------------")
    print("🔎 CHECK 3: Orphaned Formulas Check")
    
    master_lookup_keys = set(df_master_eligible['lookup_key'].unique())
    orphaned_formulas = df_formulas[~df_formulas['lookup_key'].isin(master_lookup_keys)]
    
    if not orphaned_formulas.empty:
        print(f"ℹ️ Found {len(orphaned_formulas)} formulas in {FORMULAS_CSV} that do not correspond to any active eligible program in the Master DB:")
        print(orphaned_formulas[['program_code_3digit', 'bac_type', 'formula']].head(10).to_string(index=False))
    else:
        print("✅ Zero orphaned formulas: All formulas match at least one program in the master DB.")

    print("\n" + "=" * 70)


if __name__ == "__main__":
    run_audit()