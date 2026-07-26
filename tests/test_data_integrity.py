"""General consistency checks against the raw master database, independent
of any single bac track."""

import pandas as pd
import pytest

import tawjih_core as core


def test_master_db_has_expected_columns(master_df):
    expected = {
        "program_code", "bac_code", "bac_type", "program_name", "institution",
        "university", "is_eligible", "status_code", "formula_clean",
        "capacity_2026", "score_2025", "orientation_score",
        "has_geographic_bonus", "fiche_id",
    }
    missing = expected - set(master_df.columns)
    assert not missing, f"master database is missing expected columns: {missing}"


def test_no_fully_duplicate_rows(master_df):
    dupes = int(master_df.duplicated().sum())
    assert dupes == 0, f"{dupes} fully-duplicate rows in the master database"


def test_bac_code_maps_to_a_single_bac_type_label(master_df):
    mapping = master_df.groupby("bac_code")["bac_type"].nunique()
    inconsistent = mapping[mapping > 1]
    assert inconsistent.empty, (
        f"bac_code(s) mapped to more than one bac_type label: {inconsistent.to_dict()}"
    )


def test_info_bac_type_label_matches_config(master_df):
    info_labels = sorted(
        master_df.loc[master_df["bac_code"].astype(str).str.upper() == core.BAC_CODE, "bac_type"].unique()
    )
    assert info_labels == [core.BAC_CONFIG["label_ar"]], (
        f"INFO bac_type label(s) in data {info_labels} != configured {core.BAC_CONFIG['label_ar']!r} "
        "(BAC_CONFIG['label_ar'] in tawjih_core.py, and the fallback matcher in prep_data(), "
        "both rely on this being exact)"
    )


def test_capacity_is_non_negative(master_df):
    bad = master_df[master_df["capacity_2026"].fillna(0) < 0]
    assert bad.empty, f"{len(bad)} rows with negative capacity_2026"


def test_scores_are_non_negative(master_df):
    for col in ("score_2025", "orientation_score"):
        bad = master_df[master_df[col].fillna(0) < 0]
        assert bad.empty, f"{len(bad)} rows with negative {col}"


def test_fiche_id_mostly_resolves(master_df):
    # fiche_id links master rows to data/fiche_details.csv; a small amount
    # of drift is expected but most rows should resolve.
    fiche_path = core.find_file(["fiche_details.csv"])
    if fiche_path is None:
        pytest.skip("fiche_details.csv not found")

    fiche_df = pd.read_csv(fiche_path, encoding="utf-8-sig")
    master_ids = set(master_df["fiche_id"].dropna().unique())
    fiche_ids = set(fiche_df["fiche_id"].dropna().unique())
    missing = master_ids - fiche_ids
    missing_ratio = len(missing) / len(master_ids) if master_ids else 0

    assert missing_ratio < 0.05, (
        f"{len(missing)}/{len(master_ids)} ({missing_ratio:.1%}) master fiche_ids "
        "have no matching row in fiche_details.csv"
    )
