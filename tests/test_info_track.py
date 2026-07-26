"""Checks specific to the Bac Info track — the only one the app currently
serves (see todo.md item 2)."""

import pytest

import tawjih_core as core


def test_info_has_eligible_programs(info_df):
    assert len(info_df) > 0


def test_no_duplicate_program_codes(info_df):
    dupes = sorted(set(info_df["program_code"][info_df["program_code"].duplicated()]))
    assert not dupes, f"duplicate program_code(s) in the INFO-eligible set: {dupes}"


def test_formula_clean_never_blank(info_df):
    blank = info_df[
        info_df["formula_clean"].isna() | info_df["formula_clean"].isin(["", "nan", "None"])
    ]
    assert blank.empty, f"{len(blank)} INFO rows ended up with a blank formula_clean after prep_data()"


def test_new_programs_have_no_positive_cutoff(info_df):
    # is_new is derived from status_code == ELIGIBLE_NO_CUTOFF; cross-check
    # that it actually lines up with orientation_score being absent/zero,
    # since the app treats "is_new" rows as having no comparable safety margin.
    new_rows = info_df[info_df["is_new"]]
    bad = new_rows[new_rows["orientation_score"].fillna(0) > 0]
    assert bad.empty, (
        f"{len(bad)} programs flagged is_new but have a positive orientation_score: "
        f"{bad['program_code'].tolist()}"
    )


def test_formula_clean_is_sourced_only_from_formulas_csv(info_df, formulas_df):
    # formula_clean in the master DB is discarded by prep_data() — formulas.csv
    # is the sole source of truth (see comment in tawjih_core.prep_data()).
    # This pins that behavior: every INFO row's formula_clean must equal
    # formulas.csv's formula for that 3-digit code, or "FG" if the program
    # has no formulas.csv entry at all.
    if formulas_df is None or formulas_df.empty:
        pytest.skip("formulas.csv not available")

    f_info = formulas_df[formulas_df["bac_code"].astype(str).str.upper() == core.BAC_CODE].copy()
    f_info["code_3d"] = f_info["program_code_3digit"].astype(str).str.zfill(3)
    expected_by_code = dict(zip(f_info["code_3d"], f_info["formula"]))

    bad = []
    for _, row in info_df.iterrows():
        expected = expected_by_code.get(row["program_code_3digit"], "FG")
        if str(row["formula_clean"]).strip() != str(expected).strip():
            bad.append((row["program_code"], row["formula_clean"], expected))

    assert not bad, f"formula_clean doesn't match formulas.csv for: {bad[:20]}"
