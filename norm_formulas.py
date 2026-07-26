import pandas as pd
from pathlib import Path

# Path to your formulas CSV
FORMULAS_CSV = "data/cleaned/formulas.csv"  # Adjust path if located in 'data/final/formulas.csv'

# French / Latin string mapping to official 3-letter bac_code
BAC_CODE_MAP = {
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
    "علوم الإعلامية": "INFO",
    "آداب": "LET",
    "رياضيات": "MATH",
    "علوم تجريبية": "EXP",
    "اقتصاد وتصرف": "ECO",
    "علوم تقنية": "TECH",
    "رياضة": "SPORT"
}

def normalize_formulas_bac():
    file_path = Path(FORMULAS_CSV)
    if not file_path.exists():
        print(f"❌ Error: File '{FORMULAS_CSV}' not found!")
        return

    df = pd.read_csv(file_path)

    # Determine source column
    target_col = "bac_type" if "bac_type" in df.columns else "bac_code"

    # Map French/Arabic strings to standardized codes
    mapped = df[target_col].astype(str).str.strip().str.lower().map(BAC_CODE_MAP)

    # Fallback to original value if an unmapped entry occurs
    df['bac_code'] = mapped.fillna(df[target_col])

    # Drop old bac_type column if present and reorder columns
    if "bac_type" in df.columns:
        df = df.drop(columns=["bac_type"])

    # Ensure clean column ordering: program_code_3digit, formula, bac_code
    df = df[['program_code_3digit', 'formula', 'bac_code']]

    # Overwrite CSV with normalized structure
    df.to_csv(file_path, index=False, encoding="utf-8-sig")

    print(f"✅ Successfully converted '{target_col}' to standardized 'bac_code' in {file_path.name}!\n")
    print("📋 Updated Sample:")
    print(df.head(10).to_string(index=False))

if __name__ == "__main__":
    normalize_formulas_bac()