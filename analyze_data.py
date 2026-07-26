"""
Pure data-analysis / EDA script for everything in data/*.csv.

Read-only: profiles each CSV found in data/, then runs a handful of
cross-file consistency checks relevant to the Tawjih orientation dataset
(fiche_id linkage, formula/subject-code coverage, bac_code<->bac_type
mapping). Nothing here writes to any file.

Usage:
    python analyze_data.py
"""

import re
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent / "data"

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 200)


def section(title: str) -> None:
    print("\n" + "=" * 90)
    print(title)
    print("=" * 90)


def profile_csv(path: Path) -> pd.DataFrame:
    section(f"FILE: {path.name}")
    df = pd.read_csv(path, encoding="utf-8-sig")

    print(f"shape: {df.shape[0]} rows x {df.shape[1]} cols")

    print(f"\ncolumns & dtypes:\n{df.dtypes}")

    nulls = df.isna().sum()
    nulls = nulls[nulls > 0]
    print(f"\nnull counts (non-zero only):\n{nulls if len(nulls) else 'none'}")

    print(f"\nduplicate rows: {df.duplicated().sum()}")

    numeric_cols = df.select_dtypes(include="number").columns
    if len(numeric_cols):
        print(f"\nnumeric summary:\n{df[numeric_cols].describe()}")

    print("\nlow-cardinality columns (<=25 unique values):")
    for col in df.columns:
        nun = df[col].nunique(dropna=True)
        if nun <= 25:
            print(f"\n -- {col} ({nun} unique) --")
            print(df[col].value_counts(dropna=False))

    return df


def check_fiche_id_overlap(master: pd.DataFrame, fiche: pd.DataFrame) -> None:
    if "fiche_id" not in master.columns or "fiche_id" not in fiche.columns:
        return
    master_ids = set(master["fiche_id"].dropna().unique())
    fiche_ids = set(fiche["fiche_id"].dropna().unique())
    print(f"\nfiche_ids in master_database but missing from fiche_details: {len(master_ids - fiche_ids)}")
    print(f"fiche_ids in fiche_details but unused in master_database:    {len(fiche_ids - master_ids)}")


def check_formula_coverage(master: pd.DataFrame, formulas: pd.DataFrame) -> None:
    if "program_code" not in master.columns or "program_code_3digit" not in formulas.columns:
        return
    m = master.copy()
    m["code_3d"] = m["program_code"].astype(str).str[-3:].str.zfill(3)
    formula_3d = set(formulas["program_code_3digit"].astype(str).str.zfill(3).unique())
    missing = set(m["code_3d"].unique()) - formula_3d
    print(f"\nprogram 3-digit codes in master_database with no formulas.csv entry: {len(missing)}")


def check_formula_tokens(master: pd.DataFrame, legend: pd.DataFrame) -> None:
    if "formula_clean" not in master.columns or "subject_code" not in legend.columns:
        return

    known = set(legend["subject_code"].astype(str))
    known |= {c.upper() for c in known} | {c.lower() for c in known}
    known |= {"FG", "MG", "Max", "MAX", "max"}

    def unresolved(formula) -> frozenset:
        toks = set(re.findall(r"[A-Za-z]+", str(formula)))
        return frozenset(toks - known)

    unresolved_tokens = master["formula_clean"].apply(unresolved)
    broken = master[unresolved_tokens.apply(len) > 0]

    print(f"\nrows whose formula_clean has a token not in subject_legend: {len(broken)} / {len(master)}")
    if len(broken):
        print("\nbroken formula_clean value counts:")
        print(broken["formula_clean"].value_counts().head(20))
        all_bad = sorted({tok for toks in unresolved_tokens if toks for tok in toks})
        print(f"\nunresolved tokens seen: {all_bad}")


def check_bac_mapping(master: pd.DataFrame) -> None:
    if "bac_code" not in master.columns or "bac_type" not in master.columns:
        return
    print("\nbac_code <-> bac_type mapping:")
    print(master.groupby("bac_code")["bac_type"].unique())


def check_score_sentinels(master: pd.DataFrame) -> None:
    for col in ("orientation_score", "score_2025"):
        if col in master.columns:
            zero_or_missing = (master[col].fillna(0) <= 0).sum()
            print(f"\n{col} == 0 or missing: {zero_or_missing} / {len(master)}")


def main() -> None:
    if not DATA_DIR.exists():
        print(f"No data/ directory found at {DATA_DIR}")
        return

    csv_files = sorted(DATA_DIR.glob("*.csv"))
    if not csv_files:
        print(f"No CSV files found in {DATA_DIR}")
        return

    dfs = {path.stem: profile_csv(path) for path in csv_files}

    section("CROSS-FILE CHECKS")

    master = dfs.get("tawjih_2026_master_database")
    fiche = dfs.get("fiche_details")
    formulas = dfs.get("formulas")
    legend = dfs.get("subject_legend")

    if master is None:
        print("tawjih_2026_master_database.csv not found - skipping cross-file checks.")
    else:
        if fiche is not None:
            check_fiche_id_overlap(master, fiche)
        if formulas is not None:
            check_formula_coverage(master, formulas)
        if legend is not None:
            check_formula_tokens(master, legend)
        check_bac_mapping(master)
        check_score_sentinels(master)

    section("DONE")


if __name__ == "__main__":
    main()
