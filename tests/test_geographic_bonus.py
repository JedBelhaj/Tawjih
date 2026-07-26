"""Checks for the geographic bonus (التنفيل الجغرافي, +7%) logic — see the
GEOGRAPHIC BONUS section of tawjih_core.py for the rule this implements."""

import pandas as pd
import pytest

import tawjih_core as core


def test_governorate_adjacency_is_symmetric():
    for gov, neighbors in core.GOVERNORATE_ADJACENCY.items():
        for neighbor in neighbors:
            assert gov in core.GOVERNORATE_ADJACENCY[neighbor], (
                f"{gov} lists {neighbor} as a neighbor, but not vice versa"
            )


def test_all_governorates_have_at_least_one_neighbor():
    # An isolated governorate would mean a typo in _GOVERNORATE_BORDERS, not
    # a real geographic fact -- Tunisia's governorate graph is connected.
    isolated = [gov for gov, neighbors in core.GOVERNORATE_ADJACENCY.items() if not neighbors]
    assert not isolated, f"governorates with no adjacency entries: {isolated}"


def test_nearest_offering_governorate_prefers_home():
    gov, is_exact = core.nearest_offering_governorate("صفاقس", {"صفاقس", "قابس"})
    assert gov == "صفاقس"
    assert is_exact is True


def test_nearest_offering_governorate_falls_back_to_neighbor():
    # قابس borders صفاقس directly in GOVERNORATE_ADJACENCY.
    gov, is_exact = core.nearest_offering_governorate("قابس", {"صفاقس"})
    assert gov == "صفاقس"
    assert is_exact is False


def test_nearest_offering_governorate_no_offerings():
    gov, is_exact = core.nearest_offering_governorate("صفاقس", set())
    assert gov is None
    assert is_exact is False


def test_nearest_offering_governorate_unreachable_is_none():
    gov, is_exact = core.nearest_offering_governorate("صفاقس", {"قابس"}, adjacency={})
    assert gov is None
    assert is_exact is False


@pytest.fixture
def synthetic_eligible_db():
    # "برنامج أ" is offered at two institutions in different governorates;
    # "برنامج ب" is offered at one institution but is exempt from the bonus
    # (has_geographic_bonus False) -- e.g. medicine-style exemption.
    return pd.DataFrame([
        {"program_code": 1, "program_name": "برنامج أ", "institution": "معهد الشرقية",
         "bac_code": "INFO", "has_geographic_bonus": True},
        {"program_code": 2, "program_name": "برنامج أ", "institution": "معهد الجنوب",
         "bac_code": "INFO", "has_geographic_bonus": True},
        {"program_code": 3, "program_name": "برنامج ب", "institution": "معهد الوسط",
         "bac_code": "INFO", "has_geographic_bonus": False},
    ])


@pytest.fixture
def synthetic_institution_gov():
    return pd.DataFrame([
        {"institution": "معهد الشرقية", "governorate": "صفاقس"},
        {"institution": "معهد الجنوب", "governorate": "قابس"},
        {"institution": "معهد الوسط", "governorate": "سوسة"},
    ])


def test_geo_bonus_applies_at_home_institution(synthetic_eligible_db, synthetic_institution_gov):
    result = core.add_geographic_bonus_columns(
        synthetic_eligible_db, synthetic_eligible_db, synthetic_institution_gov,
        student_governorate="قابس",
    )
    home_row = result[result["institution"] == "معهد الجنوب"].iloc[0]
    away_row = result[result["institution"] == "معهد الشرقية"].iloc[0]
    assert home_row["geo_bonus_applies"]
    assert not home_row["geo_bonus_is_approximate"]
    assert not away_row["geo_bonus_applies"]


def test_geo_bonus_falls_back_to_nearest_when_not_offered_at_home(
    synthetic_eligible_db, synthetic_institution_gov
):
    # المهدية doesn't offer "برنامج أ" at all; صفاقس is the nearest
    # governorate that does (direct border), so that row gets the bonus
    # flagged as approximate rather than a certain home-governorate match.
    result = core.add_geographic_bonus_columns(
        synthetic_eligible_db, synthetic_eligible_db, synthetic_institution_gov,
        student_governorate="المهدية",
    )
    sfax_row = result[result["institution"] == "معهد الشرقية"].iloc[0]
    gabes_row = result[result["institution"] == "معهد الجنوب"].iloc[0]
    assert sfax_row["geo_bonus_applies"]
    assert sfax_row["geo_bonus_is_approximate"]
    assert not gabes_row["geo_bonus_applies"]


def test_geo_bonus_never_applies_to_exempt_programs(synthetic_eligible_db, synthetic_institution_gov):
    # "برنامج ب" has has_geographic_bonus False -- even a perfect home-
    # governorate match must not get the bonus.
    result = core.add_geographic_bonus_columns(
        synthetic_eligible_db, synthetic_eligible_db, synthetic_institution_gov,
        student_governorate="سوسة",
    )
    row = result[result["institution"] == "معهد الوسط"].iloc[0]
    assert not row["geo_bonus_applies"]


def test_geo_bonus_fails_open_without_institution_mapping(synthetic_eligible_db):
    # No institution_gov_df at all (pipeline/derive_institution_governorate.py
    # hasn't been run/adopted yet) must never crash and must never invent a
    # bonus -- see load_institution_governorates()'s docstring.
    result = core.add_geographic_bonus_columns(
        synthetic_eligible_db, synthetic_eligible_db, None, student_governorate="قابس",
    )
    assert not result["geo_bonus_applies"].any()


def test_prep_data_includes_geo_bonus_columns_without_crashing(master_df, formulas_df):
    # Real data, no institution_governorate.csv adopted yet in this repo
    # checkout -- prep_data() must still run and produce well-formed (all
    # False) geo bonus columns rather than erroring out.
    df = core.prep_data(master_df, formulas_df, core.BAC_CODE, core.BAC_CONFIG["label_ar"])
    if df is None or df.empty:
        pytest.skip("no INFO-eligible rows found in master database")
    assert "geo_bonus_applies" in df.columns
    assert "geo_bonus_is_approximate" in df.columns
    if core.load_institution_governorates() is None:
        assert not df["geo_bonus_applies"].any()
