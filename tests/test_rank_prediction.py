"""Checks for the rank-based admission prediction logic — see the
RANK-BASED ADMISSION PREDICTION section of tawjih_core.py for the model
this implements (there's no real applicant-rank data, so this is an
estimate built from cumulative program capacity, not ground truth)."""

import pandas as pd
import pytest

import tawjih_core as core


@pytest.fixture
def synthetic_filtered_db():
    # Three competitive tiers: 150/cap10, 120/cap20, 90/cap15. is_new False
    # throughout -- these tests are about the curve/known-rank math, not
    # new-program cutoff theorizing (see test_new_program_estimation.py),
    # and add_rank_prediction_columns() calls estimate_new_program_cutoffs()
    # internally so "institution"/"is_new" must exist on every row.
    return pd.DataFrame([
        {"program_code": 1, "orientation_score": 150.0, "capacity_2026": 10.0,
         "has_own_score": True, "is_new": False, "institution": "Inst1"},
        {"program_code": 2, "orientation_score": 120.0, "capacity_2026": 20.0,
         "has_own_score": True, "is_new": False, "institution": "Inst2"},
        {"program_code": 3, "orientation_score": 90.0, "capacity_2026": 15.0,
         "has_own_score": True, "is_new": False, "institution": "Inst3"},
        {"program_code": 4, "orientation_score": 0.0, "capacity_2026": 5.0,
         "has_own_score": False, "is_new": False, "institution": "Inst4"},
    ])


def test_build_rank_curve_ascending_with_correct_cumulative(synthetic_filtered_db):
    curve = core.build_rank_curve(synthetic_filtered_db)
    assert list(curve["orientation_score"]) == [90.0, 120.0, 150.0]
    assert list(curve["cumulative_capacity"]) == [45.0, 30.0, 10.0]


def test_estimate_rank_at_exact_cutoff_matches_rank_needed(synthetic_filtered_db):
    curve = core.build_rank_curve(synthetic_filtered_db)
    for cutoff in [90.0, 120.0, 150.0]:
        assert core.estimate_rank(cutoff, curve) == core.rank_needed(cutoff, curve)


def test_estimate_rank_is_monotonic_non_increasing(synthetic_filtered_db):
    curve = core.build_rank_curve(synthetic_filtered_db)
    scores = [50, 90, 100, 120, 135, 150, 170]
    ranks = [core.estimate_rank(s, curve) for s in scores]
    assert ranks == sorted(ranks, reverse=True), (
        f"a higher score must never estimate a worse (larger) rank: {list(zip(scores, ranks))}"
    )


def test_estimate_rank_interpolates_between_mesh_points(synthetic_filtered_db):
    curve = core.build_rank_curve(synthetic_filtered_db)
    # Halfway between 120 (cum 30) and 150 (cum 10) -> halfway between their
    # cumulative capacities.
    assert core.estimate_rank(135.0, curve) == pytest.approx(20.0)


def test_estimate_rank_clamps_outside_observed_range(synthetic_filtered_db):
    curve = core.build_rank_curve(synthetic_filtered_db)
    assert core.estimate_rank(200.0, curve) == pytest.approx(10.0)
    assert core.estimate_rank(10.0, curve) == pytest.approx(45.0)


def test_prediction_sign_matches_plain_score_comparison(synthetic_filtered_db):
    # This is the property the old step-function version violated: a rank-
    # based prediction must never disagree in sign with a plain
    # score-vs-cutoff comparison for the same program.
    results_df = synthetic_filtered_db.copy()
    results_df["program_name"] = ["P1", "P2", "P3", "P4"]
    for delta in [-30, -5, 0, 5, 30]:
        results_df["effective_score"] = results_df["orientation_score"] + delta
        predicted = core.add_rank_prediction_columns(results_df)
        for _, row in predicted[predicted["has_own_score"]].iterrows():
            score_margin = row["effective_score"] - row["orientation_score"]
            prediction_delta = row["prediction_score"] - 50
            assert score_margin * prediction_delta >= -1e-9, (
                f"sign mismatch at delta={delta}: score_margin={score_margin}, "
                f"prediction_score={row['prediction_score']}"
            )


def test_known_rank_is_used_directly_for_every_program(synthetic_filtered_db):
    # No per-program adjustment: every program with a real cutoff should
    # get exactly the known rank back as estimated_rank, regardless of
    # that program's own score/formula.
    results_df = synthetic_filtered_db.copy()
    results_df["program_name"] = ["P1", "P2", "P3", "P4"]
    results_df["effective_score"] = [150.0, 120.0, 90.0, 100.0]
    predicted = core.add_rank_prediction_columns(results_df, known_rank=25)
    scored = predicted[predicted["has_own_score"]]
    assert (scored["estimated_rank"] == 25).all()


def test_known_rank_drives_cushion_via_rank_needed_only(synthetic_filtered_db):
    # With a fixed known rank, cushion for program P is just
    # rank_needed(P) - known_rank -- i.e. exactly "count the seats down to
    # P, check if my rank still fits".
    results_df = synthetic_filtered_db.copy()
    results_df["program_name"] = ["P1", "P2", "P3", "P4"]
    results_df["effective_score"] = [150.0, 120.0, 90.0, 100.0]
    predicted = core.add_rank_prediction_columns(results_df, known_rank=25)
    curve = core.build_rank_curve(synthetic_filtered_db)
    for _, row in predicted[predicted["has_own_score"]].iterrows():
        expected_needed = core.rank_needed(row["orientation_score"], curve)
        assert row["rank_needed"] == pytest.approx(expected_needed)
        assert row["rank_cushion"] == pytest.approx(expected_needed - 25)


def test_add_rank_prediction_columns_no_data_for_unscored_rows(synthetic_filtered_db):
    results_df = synthetic_filtered_db.copy()
    results_df["program_name"] = ["P1", "P2", "P3", "P4"]
    results_df["effective_score"] = 100.0
    predicted = core.add_rank_prediction_columns(results_df)
    unscored = predicted[~predicted["has_own_score"]].iloc[0]
    assert pd.isna(unscored["estimated_rank"])
    assert pd.isna(unscored["prediction_score"])
    assert unscored["prediction_label"] == "No data"


def test_add_rank_prediction_columns_signal_mode_score_ignores_rank_curve(synthetic_filtered_db):
    # With signal_mode="score", a program whose own score comfortably
    # clears its cutoff should read well above 50 even under a known_rank
    # that would otherwise produce a terrible rank cushion for it.
    results_df = synthetic_filtered_db.copy()
    results_df["program_name"] = ["P1", "P2", "P3", "P4"]
    results_df["effective_score"] = [150.0, 120.0, 95.0, 100.0]  # program 3 clears its 90 cutoff by +5
    predicted = core.add_rank_prediction_columns(results_df, known_rank=9999, signal_mode="score")
    row3 = predicted[predicted["program_code"] == 3].iloc[0]
    assert row3["prediction_score"] > 50


def test_compute_prediction_score_is_50_at_both_boundaries():
    assert core.compute_prediction_score(0, 10, 0) == pytest.approx(50.0)


def test_compute_prediction_score_never_hits_hard_extremes():
    # Even a very bad rank cushion shouldn't slam all the way to 0 -- see
    # 2026-07-27 "too many 0s, not hopeful enough" feedback. Uses a
    # strong-but-plausible input (5x the program's own capacity worth of
    # cushion/margin) rather than an absurd one -- at extreme enough
    # magnitudes ANY sigmoid saturates to exactly 0.0/100.0 in float64
    # (1.0 + a sufficiently tiny number rounds back down to 1.0), which
    # would make this assertion meaningless regardless of the formula.
    very_bad = core.compute_prediction_score(-50, 10, -50)
    assert very_bad > 0.0
    very_good = core.compute_prediction_score(50, 10, 50)
    assert very_good < 100.0


def test_compute_prediction_score_lets_score_margin_offset_bad_rank_cushion():
    # A program a fixed known rank alone looks shaky for, but whose own
    # bonus formula gives a clearly positive score margin, should land
    # meaningfully above a pure-rank verdict -- this is the "green margin
    # said Reach" bug being fixed by blending in the score-margin signal.
    rank_only_bad = core.compute_prediction_score(-20, 10, -20)  # both bad
    mixed = core.compute_prediction_score(-20, 10, 40)  # bad rank, good margin
    assert mixed > rank_only_bad
    assert mixed >= 40  # reads as at least borderline-Match, not Reach


def test_compute_prediction_score_monotonic_in_both_inputs():
    lower = core.compute_prediction_score(-5, 10, -5)
    higher_cushion = core.compute_prediction_score(5, 10, -5)
    higher_margin = core.compute_prediction_score(-5, 10, 5)
    assert higher_cushion > lower
    assert higher_margin > lower


def test_compute_prediction_score_signal_mode_score_ignores_rank_cushion():
    # "score" mode should reproduce the raw score-margin sigmoid
    # regardless of how bad the rank cushion is -- this is the escape
    # hatch for the cross-formula scale-mixing failure mode confirmed
    # 2026-07-27 (program 55566: capacity 47, +2.60 score margin, -1272
    # rank cushion -- "both" mode read this as Reach despite a positive
    # score margin).
    score_only = core.compute_prediction_score(-1272, 47, 2.60, signal_mode="score")
    also_score_only_ignoring_cushion = core.compute_prediction_score(0, 47, 2.60, signal_mode="score")
    assert score_only == pytest.approx(also_score_only_ignoring_cushion)
    assert score_only > 50  # a positive margin should read better than a coin-flip


def test_compute_prediction_score_signal_mode_rank_ignores_score_margin():
    rank_only = core.compute_prediction_score(-20, 10, 500, signal_mode="rank")
    also_rank_only_ignoring_margin = core.compute_prediction_score(-20, 10, 0, signal_mode="rank")
    assert rank_only == pytest.approx(also_rank_only_ignoring_margin)


def test_compute_prediction_score_signal_mode_both_is_default_and_matches_blend():
    blended = core.compute_prediction_score(-20, 10, 40)
    explicit_both = core.compute_prediction_score(-20, 10, 40, signal_mode="both")
    assert blended == pytest.approx(explicit_both)


def test_prediction_label_bands():
    assert core.prediction_label(90) == "Safety"
    assert core.prediction_label(75) == "Safety"
    assert core.prediction_label(50) == "Match"
    assert core.prediction_label(35) == "Match"
    assert core.prediction_label(10) == "Reach"
    assert core.prediction_label(0) == "Reach"


def test_rank_prediction_on_real_data_smoke(info_df):
    # Real data, synthetic scores -- just checking prep_data()'s actual
    # output shape doesn't crash the prediction pipeline and keeps the
    # sign-consistency property from test_prediction_sign_matches_plain_score_comparison.
    results_df = info_df.copy()
    results_df["effective_score"] = results_df["orientation_score"].fillna(0) + 10
    predicted = core.add_rank_prediction_columns(results_df)
    scored_rows = predicted[predicted["has_own_score"]]
    if scored_rows.empty:
        pytest.skip("no INFO rows with a real cutoff in this data snapshot")
    assert (scored_rows["prediction_score"] >= 50 - 1e-9).all()


def test_rank_curve_estimate_stays_close_to_real_official_rank(info_df, default_fg):
    # Regression pin against real ground truth: this student's actual
    # official Ministry rank (STUDENT_KNOWN_RANK, confirmed 2026-07-26) is
    # 7407 out of 9906 Bac Info candidates, by FG. Cross-checking the raw
    # (unanchored) curve estimate at their real FG against that found it
    # ~2% off (7571 vs 7407) when this was written. A generous tolerance
    # here guards against the model drifting far off in the future (e.g.
    # a data update skewing capacity/cutoff figures) without being flaky
    # over small legitimate data changes.
    rank_curve = core.build_rank_curve(info_df)
    if rank_curve.empty:
        pytest.skip("no INFO rows with a real cutoff in this data snapshot")
    estimated = core.estimate_rank(default_fg, rank_curve)
    real = core.STUDENT_KNOWN_RANK
    assert estimated == pytest.approx(real, rel=0.2), (
        f"raw curve estimate {estimated} has drifted too far from the real official rank {real} "
        f"at FG={default_fg} -- investigate before trusting the model"
    )
