"""Pure formula/marks logic — no data files required."""

import math

import pytest

import tawjih_core as core


def test_calculate_final_mark_no_control():
    assert core.calculate_final_mark(14.0) == 14.0
    assert core.calculate_final_mark(14.0, None) == 14.0


def test_calculate_final_mark_with_control():
    # Tunisian rule: final subject mark = (2*main + control) / 3
    assert core.calculate_final_mark(10.0, 16.0) == pytest.approx((2 * 10.0 + 16.0) / 3)


def test_info_coefficients_sum_to_ten():
    # Every official Tunisian bac-track FG formula has coefficients summing
    # to 10 — a violation here means BAC_CONFIG["terms"] was mistyped.
    total = sum(coef for _, coef in core.BAC_CONFIG["terms"])
    assert total == pytest.approx(10.0)


def test_compute_fg_matches_hand_calculation(default_calculated_marks, default_fg):
    expected = sum(coef * default_calculated_marks[code] for code, coef in core.BAC_CONFIG["terms"])
    assert default_fg == pytest.approx(expected)


def test_default_fg_is_finite_and_positive(default_fg):
    assert math.isfinite(default_fg)
    assert default_fg > 0


def test_eval_variable_aliases_mirror_source_subjects(default_eval_variables):
    # These aliases exist because bonus formulas (mostly written against
    # other bac tracks) use short codes that don't match SUBJECT_META
    # codes directly — see build_eval_variables() in tawjih_core.py.
    assert default_eval_variables["Info"] == default_eval_variables["STI"]
    assert default_eval_variables["INFO"] == default_eval_variables["STI"]
    assert default_eval_variables["AR"] == default_eval_variables["A"]
    assert default_eval_variables["FR"] == default_eval_variables["F"]
    assert default_eval_variables["GEST"] == default_eval_variables["Ge"]
    assert default_eval_variables["ECO"] == default_eval_variables["Ec"]
    assert default_eval_variables["Spt"] == default_eval_variables["SpSport"]
