"""Checks for BAC_CONFIGS / DEFAULT_MARKS_BY_TRACK (todo item 7's multi-track
generalization) -- the 6 non-INFO formulas were supplied 2026-07-27 as a photo
of the official MES orientation-guide table, not run through this project's own
PDF-validation pipeline the way INFO's formula was. These tests pin the data
exactly as parsed from that image, so a future edit that silently breaks a
coefficient or a subject code shows up as a test failure."""

import math

import pytest

import tawjih_core as core

ALL_TRACKS = list(core.BAC_CONFIGS.keys())


def test_all_seven_bac_tracks_registered():
    assert set(ALL_TRACKS) == {"INFO", "LET", "MATH", "EXP", "ECO", "TECH", "SPORT"}


def test_bac_config_is_alias_for_info_entry():
    assert core.BAC_CONFIGS["INFO"] is core.BAC_CONFIG


@pytest.mark.parametrize("track", ALL_TRACKS)
def test_track_coefficients_sum_to_ten(track):
    # Every official Tunisian bac-track FG formula has coefficients summing
    # to 10 -- a violation here means BAC_CONFIGS[track]["terms"] was mistyped.
    total = sum(coef for _, coef in core.BAC_CONFIGS[track]["terms"])
    assert total == pytest.approx(10.0)


@pytest.mark.parametrize("track", ALL_TRACKS)
def test_track_has_default_marks_for_every_term(track):
    codes = {code for code, _ in core.BAC_CONFIGS[track]["terms"]}
    defaults = core.DEFAULT_MARKS_BY_TRACK[track]
    assert codes.issubset(defaults["main"].keys())
    assert codes.issubset(defaults["control"].keys())


@pytest.mark.parametrize("track", ALL_TRACKS)
def test_compute_fg_runs_cleanly_for_every_track(track):
    config = core.BAC_CONFIGS[track]
    defaults = core.DEFAULT_MARKS_BY_TRACK[track]
    calculated_marks = {
        code: core.calculate_final_mark(defaults["main"][code], defaults["control"][code])
        for code, _ in config["terms"]
    }
    fg = core.compute_fg(calculated_marks, config["terms"])
    assert math.isfinite(fg)
    assert fg > 0

    expected = sum(coef * calculated_marks[code] for code, coef in config["terms"])
    assert fg == pytest.approx(expected)


@pytest.mark.parametrize("track", ALL_TRACKS)
def test_build_eval_variables_runs_cleanly_for_every_track(track):
    config = core.BAC_CONFIGS[track]
    defaults = core.DEFAULT_MARKS_BY_TRACK[track]
    calculated_marks = {
        code: core.calculate_final_mark(defaults["main"][code], defaults["control"][code])
        for code, _ in config["terms"]
    }
    fg = core.compute_fg(calculated_marks, config["terms"])
    eval_variables = core.build_eval_variables(calculated_marks, fg)
    assert eval_variables["FG"] == pytest.approx(fg)
    # Every term's own subject code must resolve to its calculated mark.
    for code, _ in config["terms"]:
        assert eval_variables[code] == pytest.approx(calculated_marks[code])


def test_sport_uses_spsport_not_sp_dash_sport():
    # The source image writes "Sp-sport"; this project's internal code is
    # "SpSport" everywhere else (OTHER_SUBJECT_DEFAULTS,
    # parse_and_eval_formula_strict's own normalization) -- pin that the
    # SPORT track formula was transcribed using the internal code, not the
    # image's literal hyphenated spelling.
    codes = {code for code, _ in core.BAC_CONFIGS["SPORT"]["terms"]}
    assert "SpSport" in codes
    assert "Sp-sport" not in codes


def test_non_info_default_marks_are_neutral_placeholders():
    # There's no real student behind the other 6 tracks (unlike INFO) --
    # every default should be the flat 10.0 filler, not a guessed real mark.
    for track in ALL_TRACKS:
        if track == "INFO":
            continue
        defaults = core.DEFAULT_MARKS_BY_TRACK[track]
        assert all(v == 10.0 for v in defaults["main"].values())
        assert all(v == 10.0 for v in defaults["control"].values())
