"""Checks for new-program cutoff theorizing — see
estimate_new_program_cutoffs() in tawjih_core.py. There's no way to tell a
genuinely brand-new program apart from one that's simply never filled its
seats (status_code only has ELIGIBLE_WITH_CUTOFF / ELIGIBLE_NO_CUTOFF /
NOT_ELIGIBLE), so this is always a theorized cutoff from comparable
programs, never a real one."""

import pandas as pd
import pytest

import tawjih_core as core


@pytest.fixture
def synthetic_db_with_new_program():
    return pd.DataFrame([
        # New program: no cutoff of its own.
        {"program_code": "A", "program_name": "Prog X", "institution": "Inst1",
         "capacity_2026": 10.0, "orientation_score": 0.0, "has_own_score": False, "is_new": True},
        # Same institution as A, different specialization -> comparator group.
        {"program_code": "B", "program_name": "Prog Y", "institution": "Inst1",
         "capacity_2026": 20.0, "orientation_score": 100.0, "has_own_score": True, "is_new": False},
        # Same specialization as A, different institution -> comparator group.
        {"program_code": "C", "program_name": "Prog X", "institution": "Inst2",
         "capacity_2026": 15.0, "orientation_score": 140.0, "has_own_score": True, "is_new": False},
        # Unrelated program (no overlap with A on institution or name).
        {"program_code": "D", "program_name": "Prog Z", "institution": "Inst3",
         "capacity_2026": 30.0, "orientation_score": 80.0, "has_own_score": True, "is_new": False},
    ])


def test_blends_institution_and_specialization_comparators(synthetic_db_with_new_program):
    result = core.estimate_new_program_cutoffs(synthetic_db_with_new_program)
    row_a = result[result["program_code"] == "A"].iloc[0]
    assert row_a["estimated_cutoff"] == pytest.approx((100.0 + 140.0) / 2)
    assert row_a["cutoff_estimate_basis"] == "institution+specialization"


def test_non_new_rows_get_no_estimate(synthetic_db_with_new_program):
    result = core.estimate_new_program_cutoffs(synthetic_db_with_new_program)
    for code in ["B", "C", "D"]:
        row = result[result["program_code"] == code].iloc[0]
        assert pd.isna(row["estimated_cutoff"])
        assert row["cutoff_estimate_basis"] is None


def test_falls_back_to_track_median_with_no_comparators(synthetic_db_with_new_program):
    df = synthetic_db_with_new_program.copy()
    # Make A's institution/name unique so neither comparator group matches.
    df.loc[df["program_code"] == "A", ["program_name", "institution"]] = ["Prog Unique", "Inst Unique"]
    result = core.estimate_new_program_cutoffs(df)
    row_a = result[result["program_code"] == "A"].iloc[0]
    assert row_a["cutoff_estimate_basis"] == "track_median_fallback"
    assert row_a["estimated_cutoff"] == pytest.approx(
        df.loc[df["has_own_score"], "orientation_score"].median()
    )


def test_only_institution_comparator_available():
    df = pd.DataFrame([
        {"program_code": "A", "program_name": "Prog X", "institution": "Inst1",
         "capacity_2026": 10.0, "orientation_score": 0.0, "has_own_score": False, "is_new": True},
        {"program_code": "B", "program_name": "Prog Y", "institution": "Inst1",
         "capacity_2026": 20.0, "orientation_score": 100.0, "has_own_score": True, "is_new": False},
    ])
    result = core.estimate_new_program_cutoffs(df)
    row_a = result[result["program_code"] == "A"].iloc[0]
    assert row_a["cutoff_estimate_basis"] == "institution"
    assert row_a["estimated_cutoff"] == pytest.approx(100.0)


def test_prediction_uses_theorized_cutoff_and_flags_speculative(synthetic_db_with_new_program):
    results_df = synthetic_db_with_new_program.copy()
    results_df["effective_score"] = 130.0
    predicted = core.add_rank_prediction_columns(results_df)

    row_a = predicted[predicted["program_code"] == "A"].iloc[0]
    assert row_a["prediction_is_speculative"]
    assert row_a["prediction_label"] != "No data"

    row_b = predicted[predicted["program_code"] == "B"].iloc[0]
    assert not row_b["prediction_is_speculative"]
