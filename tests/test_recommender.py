"""Checks for the rule-based recommender (todo item 6) -- see the
RULE-BASED RECOMMENDER section of tawjih_core.py. Not ML: a shortlist per
admission-chance band (Reach/Match/Safety, straight from prediction_label).
Two preferences are HARD PRE-FILTERS applied before any scoring:
considered_programs (only these program_name values shown at all -- or no
restriction if empty) and preferred_governorates + governorate_mode
("include" only these / "exclude" these). Both fail closed if the column
needed to check them is missing. The other two preferences
(preferred_programs, preferred_universities) are COMPOSITE-SCORE inputs
that only reorder WITHIN a band, never filter or cross bands. This split
(2026-07-27) replaced an earlier version where considered_programs and
governorate_mode="inclusive" were both soft boosts -- real usage showed
students expect "these are the programs/locations I want" to mean "don't
show me anything else", not "nudge these up a little". Band membership
itself is the one thing no preference can ever change."""

import pandas as pd
import pytest

import tawjih_core as core


@pytest.fixture
def synthetic_predicted_db():
    # Two rows per band plus one "No data" row, so band_counts=1 forces a
    # real choice between candidates and lets us check the composite-score
    # comparisons.
    return pd.DataFrame([
        {"program_code": 1, "program_name": "Info A", "institution": "Inst X",
         "university": "Uni X", "institution_governorate": "تونس",
         "field_of_study": "Informatique", "specialization": "Réseaux",
         "effective_score": 100.0, "orientation_score": 90.0,
         "prediction_score": 20.0, "prediction_label": "Reach"},
        {"program_code": 2, "program_name": "Info B", "institution": "Inst Y",
         "university": "Uni Y", "institution_governorate": "صفاقس",
         "field_of_study": "Gestion", "specialization": "Finance",
         "effective_score": 95.0, "orientation_score": 90.0,
         "prediction_score": 15.0, "prediction_label": "Reach"},
        {"program_code": 3, "program_name": "Info C", "institution": "Inst X",
         "university": "Uni X", "institution_governorate": "تونس",
         "field_of_study": "Informatique", "specialization": "Web",
         "effective_score": 100.0, "orientation_score": 95.0,
         "prediction_score": 50.0, "prediction_label": "Match"},
        {"program_code": 4, "program_name": "Info D", "institution": "Inst Z",
         "university": "Uni Z", "institution_governorate": "صفاقس",
         "field_of_study": "Gestion", "specialization": "RH",
         "effective_score": 95.0, "orientation_score": 95.0,
         "prediction_score": 55.0, "prediction_label": "Match"},
        {"program_code": 5, "program_name": "Info E", "institution": "Inst X",
         "university": "Uni X", "institution_governorate": "تونس",
         "field_of_study": "Informatique", "specialization": "Data",
         "effective_score": 150.0, "orientation_score": 90.0,
         "prediction_score": 80.0, "prediction_label": "Safety"},
        {"program_code": 6, "program_name": "Info F", "institution": "Inst Z",
         "university": "Uni Z", "institution_governorate": "صفاقس",
         "field_of_study": "Gestion", "specialization": "Compta",
         "effective_score": 140.0, "orientation_score": 90.0,
         "prediction_score": 90.0, "prediction_label": "Safety"},
        {"program_code": 7, "program_name": "Info G", "institution": "Inst W",
         "university": "Uni W", "institution_governorate": "قابس",
         "field_of_study": "Droit", "specialization": "Public",
         "effective_score": None, "orientation_score": None,
         "prediction_score": None, "prediction_label": "No data"},
    ])


def test_recommend_programs_respects_band_counts(synthetic_predicted_db):
    recommended = core.recommend_programs(synthetic_predicted_db, band_counts={"Reach": 1, "Match": 1, "Safety": 1})
    assert len(recommended) == 3
    assert set(recommended["recommendation_band"]) == {"Reach", "Match", "Safety"}
    assert (recommended.groupby("recommendation_band").size() == 1).all()


def test_recommend_programs_never_moves_a_row_between_bands(synthetic_predicted_db):
    recommended = core.recommend_programs(synthetic_predicted_db, band_counts={"Reach": 2, "Match": 2, "Safety": 2})
    assert (recommended["recommendation_band"] == recommended["prediction_label"]).all()


def test_recommend_programs_excludes_no_data_rows(synthetic_predicted_db):
    recommended = core.recommend_programs(synthetic_predicted_db, band_counts={"Reach": 2, "Match": 2, "Safety": 2})
    assert 7 not in set(recommended["program_code"])


def test_recommend_programs_picks_best_prediction_score_without_preferences(synthetic_predicted_db):
    # No preferences given -> preference_score is 0 for everyone, so
    # composite_score collapses to prediction_score. Program 2 (score 15)
    # should lose to program 1 (score 20) for the single Reach slot.
    recommended = core.recommend_programs(synthetic_predicted_db, band_counts={"Reach": 1, "Match": 0, "Safety": 0})
    assert list(recommended["program_code"]) == [1]


def test_recommend_programs_considered_programs_hard_filters_to_selection(synthetic_predicted_db):
    # considered_programs is a hard pre-filter, not a boost: selecting
    # only "Info B" must exclude program 1 (Info A) from the Reach band
    # entirely, even though program 1 has the better raw prediction_score
    # -- the opposite of what a mere ranking boost would do.
    recommended = core.recommend_programs(
        synthetic_predicted_db, considered_programs=["Info B"], band_counts={"Reach": 5, "Match": 0, "Safety": 0}
    )
    assert list(recommended["program_code"]) == [2]


def test_recommend_programs_considered_programs_empty_means_no_restriction(synthetic_predicted_db):
    # Empty considered_programs (the default) means no restriction at all
    # -- same as if it weren't passed.
    recommended = core.recommend_programs(
        synthetic_predicted_db, considered_programs=[], band_counts={"Reach": 1, "Match": 0, "Safety": 0}
    )
    assert list(recommended["program_code"]) == [1]


def test_recommend_programs_considered_programs_fails_closed_without_column(synthetic_predicted_db):
    # Same fail-closed principle as location: if program_name isn't even
    # available to check, considered_programs can't verify anything
    # qualifies, so nothing does.
    minimal = synthetic_predicted_db.drop(columns=["program_name"])
    recommended = core.recommend_programs(minimal, considered_programs=["Info B"])
    assert recommended.empty


def test_recommend_programs_preferred_outweighs_within_considered_pool(synthetic_predicted_db):
    # considered_programs narrows the Match band down to just Info C and
    # Info D. Program 4 has the better raw prediction_score (55 vs 50),
    # but promoting program 3 to "preferred" should still flip this small
    # a prediction gap in the composite score.
    recommended = core.recommend_programs(
        synthetic_predicted_db,
        considered_programs=["Info C", "Info D"],
        preferred_programs=["Info C"],
        band_counts={"Reach": 0, "Match": 1, "Safety": 0},
    )
    assert list(recommended["program_code"]) == [3]


def test_recommend_programs_preference_never_promotes_across_bands(synthetic_predicted_db):
    # Program 2 (Reach, considered+preferred) must never appear ahead of
    # or instead of a Safety pick just because it's preferred -- band
    # membership always wins over preference.
    recommended = core.recommend_programs(
        synthetic_predicted_db, preferred_programs=["Info B"], band_counts={"Reach": 0, "Match": 0, "Safety": 1}
    )
    assert list(recommended["recommendation_band"]) == ["Safety"]
    assert 2 not in set(recommended["program_code"])


def test_recommend_programs_no_backfill_when_band_short_on_candidates(synthetic_predicted_db):
    # Only 2 real Reach candidates exist; asking for 5 should return just
    # those 2, not backfill from Match/Safety.
    recommended = core.recommend_programs(synthetic_predicted_db, band_counts={"Reach": 5, "Match": 0, "Safety": 0})
    assert len(recommended) == 2
    assert (recommended["recommendation_band"] == "Reach").all()


def test_recommend_programs_missing_columns_do_not_error(synthetic_predicted_db):
    # No location preference here -- see the dedicated fail-closed tests
    # below for what happens when institution_governorate is both
    # missing AND requested.
    minimal = synthetic_predicted_db.drop(
        columns=["field_of_study", "specialization", "university", "institution_governorate"]
    )
    recommended = core.recommend_programs(
        minimal, considered_programs=["Info A"], preferred_programs=["Info A"],
    )
    assert not recommended.empty


def test_recommend_programs_empty_when_no_candidates():
    empty_df = pd.DataFrame(columns=["program_code", "prediction_label", "prediction_score"])
    recommended = core.recommend_programs(empty_df)
    assert recommended.empty
    assert "recommendation_band" in recommended.columns


def test_recommend_programs_university_preference_can_flip_a_small_prediction_gap(synthetic_predicted_db):
    # Program 2 has the worse Reach prediction_score (a 5-point gap) but
    # is at the preferred university -- small enough for the composite
    # score to still favor it, same as a program preference would.
    recommended = core.recommend_programs(
        synthetic_predicted_db, preferred_universities=["Uni Y"], band_counts={"Reach": 1, "Match": 0, "Safety": 0}
    )
    assert list(recommended["program_code"]) == [2]
    assert recommended.iloc[0]["university_match"] == True  # noqa: E712


def test_recommend_programs_governorate_include_filters_to_selected_only(synthetic_predicted_db):
    # governorate_mode="include": only صفاقس rows should even be
    # considered, across every band -- program 1/3/5 (تونس) must be gone
    # entirely, not just deprioritized.
    recommended = core.recommend_programs(
        synthetic_predicted_db, preferred_governorates=["صفاقس"], governorate_mode="include",
        band_counts={"Reach": 5, "Match": 5, "Safety": 5},
    )
    assert set(recommended["program_code"]).issubset({2, 4, 6})
    assert not set(recommended["program_code"]) & {1, 3, 5}


def test_recommend_programs_governorate_include_can_leave_a_band_empty(synthetic_predicted_db):
    # If "include" excludes every candidate in a band, that band comes
    # back empty rather than backfilled from elsewhere.
    recommended = core.recommend_programs(
        synthetic_predicted_db, preferred_governorates=["قابس"], governorate_mode="include",
        band_counts={"Reach": 3, "Match": 3, "Safety": 3},
    )
    assert recommended.empty


def test_recommend_programs_governorate_exclude_removes_only_selected(synthetic_predicted_db):
    # governorate_mode="exclude": صفاقس rows should be dropped, but تونس
    # rows (and any other governorate) stay -- the opposite of "include".
    recommended = core.recommend_programs(
        synthetic_predicted_db, preferred_governorates=["صفاقس"], governorate_mode="exclude",
        band_counts={"Reach": 5, "Match": 5, "Safety": 5},
    )
    assert set(recommended["program_code"]).issubset({1, 3, 5})
    assert not set(recommended["program_code"]) & {2, 4, 6}


def test_recommend_programs_governorate_include_fails_closed_without_column(synthetic_predicted_db):
    # Location is a hard constraint. If institution_governorate isn't even
    # available to check (e.g. the geo pipeline output hasn't been
    # generated), "include" can't verify ANY row satisfies "only these
    # governorates" -- the correct, honest answer is zero candidates, not
    # silently skipping the filter and returning the whole pool under an
    # "include" label that wouldn't actually be true.
    minimal = synthetic_predicted_db.drop(columns=["institution_governorate"])
    recommended = core.recommend_programs(minimal, preferred_governorates=["تونس"], governorate_mode="include")
    assert recommended.empty


def test_recommend_programs_governorate_exclude_fails_closed_without_column(synthetic_predicted_db):
    # Same fail-closed principle applies in the other direction: without
    # institution_governorate, "exclude" can't verify any row is safely
    # NOT in the excluded governorates either, so nothing qualifies.
    minimal = synthetic_predicted_db.drop(columns=["institution_governorate"])
    recommended = core.recommend_programs(minimal, preferred_governorates=["تونس"], governorate_mode="exclude")
    assert recommended.empty


def test_composite_score_collapses_to_prediction_score_with_no_preference():
    assert core._composite_score(0, 42.0) == pytest.approx(0.7 * 42.0)


def test_composite_score_at_max_preference_matches_documented_blend():
    # Max possible preference_score is MAX_PREFERENCE_SCORE itself, which
    # normalizes to exactly 100. MAX_PREFERENCE_SCORE only sums the
    # composite-score inputs (preferred program + university) --
    # considered_programs/location aren't among them, since both are hard
    # pre-filters, not preference_score contributors.
    assert core._composite_score(core.MAX_PREFERENCE_SCORE, 0.0) == pytest.approx(0.3 * 100)


def test_recommend_programs_large_prediction_gap_survives_full_preference_boost():
    # Even maxing out every composite-score preference weight (preferred
    # program + university, the highest possible preference_score) can't
    # flip a large enough prediction_score gap -- normalized preference
    # tops out at 100, worth at most 0.3*100=30 composite points, so a
    # 50-point raw prediction gap must still win on prediction_score
    # alone. This is the property a pure preference-first sort (the
    # previous implementation) would violate. considered_programs is
    # deliberately NOT used here -- it's a hard filter now, and would
    # remove "Safe Pick" from the comparison entirely rather than boost
    # "Maxed Preference Pick".
    df = pd.DataFrame([
        {"program_code": 1, "program_name": "Safe Pick", "institution": "I1",
         "university": "U1", "prediction_score": 90.0, "prediction_label": "Safety"},
        {"program_code": 2, "program_name": "Maxed Preference Pick", "institution": "I2",
         "university": "U2", "prediction_score": 40.0, "prediction_label": "Safety"},
    ])
    recommended = core.recommend_programs(
        df,
        preferred_programs=["Maxed Preference Pick"],
        preferred_universities=["U2"],
        band_counts={"Reach": 0, "Match": 0, "Safety": 1},
    )
    assert list(recommended["program_code"]) == [1]


def test_recommend_programs_small_prediction_gap_can_be_flipped_by_strong_preference():
    # A 5-point prediction gap is small enough that a maxed-out preference
    # boost (worth up to 30 composite points) should flip the order.
    df = pd.DataFrame([
        {"program_code": 1, "program_name": "Slightly Safer", "institution": "I1",
         "university": "U1", "prediction_score": 90.0, "prediction_label": "Safety"},
        {"program_code": 2, "program_name": "Preferred Pick", "institution": "I2",
         "university": "U2", "prediction_score": 85.0, "prediction_label": "Safety"},
    ])
    recommended = core.recommend_programs(
        df,
        preferred_programs=["Preferred Pick"],
        preferred_universities=["U2"],
        band_counts={"Reach": 0, "Match": 0, "Safety": 1},
    )
    assert list(recommended["program_code"]) == [2]


def test_recommend_programs_include_speculative_default_keeps_theorized_rows():
    df = pd.DataFrame([
        {"program_code": 1, "program_name": "Real History", "prediction_score": 40.0,
         "prediction_label": "Reach", "prediction_is_speculative": False},
        {"program_code": 2, "program_name": "New Program", "prediction_score": 80.0,
         "prediction_label": "Safety", "prediction_is_speculative": True},
    ])
    recommended = core.recommend_programs(df, band_counts={"Reach": 1, "Match": 0, "Safety": 1})
    assert set(recommended["program_code"]) == {1, 2}


def test_recommend_programs_include_speculative_false_drops_theorized_rows():
    df = pd.DataFrame([
        {"program_code": 1, "program_name": "Real History", "prediction_score": 40.0,
         "prediction_label": "Reach", "prediction_is_speculative": False},
        {"program_code": 2, "program_name": "New Program", "prediction_score": 80.0,
         "prediction_label": "Safety", "prediction_is_speculative": True},
    ])
    recommended = core.recommend_programs(
        df, include_speculative=False, band_counts={"Reach": 1, "Match": 0, "Safety": 1}
    )
    assert set(recommended["program_code"]) == {1}


def test_recommend_programs_on_real_data_smoke(info_df, default_fg):
    # Real data, synthetic scores -- just checking the recommender doesn't
    # crash against prep_data()'s actual output shape and returns a sane
    # band split.
    results_df = info_df.copy()
    results_df["effective_score"] = results_df["orientation_score"].fillna(0) + 5
    predicted = core.add_rank_prediction_columns(results_df)
    recommended = core.recommend_programs(predicted, considered_programs=["الإجازة في تكنولوجيات الإعلامية"])
    if recommended.empty:
        pytest.skip("no INFO rows with a real prediction in this data snapshot")
    assert set(recommended["recommendation_band"]).issubset({"Reach", "Match", "Safety"})
    assert (recommended["recommendation_band"] == recommended["prediction_label"]).all()
