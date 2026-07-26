"""Checks specific to the Bac Info track — the only one the app currently
serves (see todo.md item 2)."""

import pandas as pd
import pytest

import tawjih_core as core


def test_info_has_eligible_programs(info_df):
    assert len(info_df) > 0


def test_formulas_eligibility_mask_overrides_master_flag():
    # formulas.csv coverage wins even when the master DB's own is_eligible
    # flag disagrees -- see _formulas_eligibility_mask()'s docstring.
    app_db = pd.DataFrame([
        {"program_code": "10001", "bac_code": "INFO", "is_eligible": "False"},
        {"program_code": "10002", "bac_code": "INFO", "is_eligible": "True"},
    ])
    formulas_df = pd.DataFrame([
        {"program_code_3digit": "001", "formula": "FG", "bac_code": "INFO"},
    ])
    mask = core._formulas_eligibility_mask(app_db, formulas_df)
    assert list(mask) == [True, False]


def test_formulas_eligibility_mask_falls_back_without_formulas_df():
    app_db = pd.DataFrame([
        {"program_code": "10001", "bac_code": "INFO", "is_eligible": "False"},
        {"program_code": "10002", "bac_code": "INFO", "is_eligible": "True"},
    ])
    mask = core._formulas_eligibility_mask(app_db, None)
    assert list(mask) == [False, True]


def test_eligibility_sourced_from_formulas_csv_not_master_flag(master_df, formulas_df, info_df):
    # Regression pin (2026-07-27): program 34588 (كلية العلوم بالمنستير, 3-
    # digit "588") is marked is_eligible=False/NOT_ELIGIBLE for INFO in the
    # master DB, but formulas.csv has a real ("588", "FG", "INFO") entry.
    # prep_data() must trust formulas.csv, not the master DB's own flag --
    # see _formulas_eligibility_mask()'s docstring for the full
    # cross-check (formulas.csv covers every 3-digit code master marks
    # eligible for INFO, plus 6 more it wrongly excludes).
    row = master_df[master_df["program_code"].astype(str) == "34588"]
    if row.empty:
        pytest.skip("program 34588 not present in this data snapshot")
    assert (row["is_eligible"].astype(str).str.lower() == "false").all(), (
        "test assumption stale: program 34588 is no longer marked ineligible in the master DB"
    )
    assert "34588" in info_df["program_code"].astype(str).values, (
        "program 34588 has a real formulas.csv INFO entry and should be included in info_df "
        "despite the master DB's own is_eligible flag saying otherwise"
    )

    # Regression pin for the _row_has_score() status_code bug found right
    # after the above: 34588's status_code is NOT_ELIGIBLE (not
    # ELIGIBLE_NO_CUTOFF) with orientation_score 0 across every bac_code,
    # so it must read as having NO real score and therefore be is_new --
    # a `!= "ELIGIBLE_NO_CUTOFF"` check would wrongly say NOT_ELIGIBLE
    # "has a score".
    info_row = info_df[info_df["program_code"].astype(str) == "34588"].iloc[0]
    assert not info_row["has_own_score"], (
        "program 34588 has orientation_score 0 (status_code NOT_ELIGIBLE) -- has_own_score "
        "must be False, not True from a stale status_code check"
    )
    assert info_row["is_new"], (
        "program 34588 has no real cutoff for any bac_code -- it should be flagged is_new"
    )


def test_no_duplicate_program_codes(info_df):
    dupes = sorted(set(info_df["program_code"][info_df["program_code"].duplicated()]))
    assert not dupes, f"duplicate program_code(s) in the INFO-eligible set: {dupes}"


def test_formula_clean_never_blank(info_df):
    blank = info_df[
        info_df["formula_clean"].isna() | info_df["formula_clean"].isin(["", "nan", "None"])
    ]
    assert blank.empty, f"{len(blank)} INFO rows ended up with a blank formula_clean after prep_data()"


def test_new_programs_have_no_positive_cutoff(info_df):
    # is_new means the whole program has no cutoff for ANY bac type (see
    # prep_data()'s program_has_any_score), which implies this row's own
    # orientation_score must be absent/zero too — cross-check that holds.
    new_rows = info_df[info_df["is_new"]]
    bad = new_rows[new_rows["orientation_score"].fillna(0) > 0]
    assert bad.empty, (
        f"{len(bad)} programs flagged is_new but have a positive orientation_score: "
        f"{bad['program_code'].tolist()}"
    )


def test_is_new_implies_no_own_score(info_df):
    new_rows = info_df[info_df["is_new"]]
    assert not new_rows["has_own_score"].any(), (
        "is_new rows should never have has_own_score True: "
        f"{new_rows.loc[new_rows['has_own_score'], 'program_code'].tolist()}"
    )


def test_established_program_can_lack_score_for_one_bac_type(master_df):
    # A program isn't "new" just because THIS bac type's row has no cutoff —
    # only if every eligible bac type for that program_code lacks one. Find
    # a program with a mix (some bac types scored, some not) and confirm
    # prep_data() doesn't mark the unscored ones "new".
    eligible = master_df[master_df["is_eligible"].astype(str).str.lower().isin(["true", "1"])]
    has_score = core._row_has_score(eligible)
    per_program = eligible.assign(_has_score=has_score).groupby("program_code")["_has_score"]
    any_score = per_program.any()
    all_score = per_program.all()
    mixed = any_score[any_score & ~all_score]
    if mixed.empty:
        pytest.skip("no program in the current data mixes scored and unscored bac types")

    sample_program = mixed.index[0]
    rows_df = core.prep_data(master_df, None, core.BAC_CODE, core.BAC_CONFIG["label_ar"])
    sample_rows = rows_df[rows_df["program_code"] == sample_program]
    if sample_rows.empty:
        pytest.skip("sampled mixed-score program has no INFO row to check")
    for _, row in sample_rows.iterrows():
        if not row["has_own_score"]:
            assert not row["is_new"], (
                f"program {sample_program} has other bac types with real scores, so its "
                "INFO row shouldn't be flagged is_new just because INFO itself lacks one"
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
