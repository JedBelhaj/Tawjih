"""Every distinct formula_clean value used by an INFO-eligible program must
evaluate cleanly. The app's parse_and_eval_formula() silently falls back to
plain FG whenever eval() fails, which would quietly understate a program's
real T_score. This module surfaces those failures as test failures instead
of letting them hide behind the fallback.
"""

import pytest

import tawjih_core as core


def _load_info_formulas():
    master_df, formulas_df, _ = core.load_datasets()
    if master_df is None:
        return []
    info_df = core.prep_data(master_df, formulas_df, core.BAC_CODE, core.BAC_CONFIG["label_ar"])
    if info_df is None or info_df.empty:
        return []
    return sorted(info_df["formula_clean"].dropna().unique().tolist())


def pytest_generate_tests(metafunc):
    if "formula" not in metafunc.fixturenames:
        return
    formulas = _load_info_formulas()
    if not formulas:
        metafunc.parametrize(
            "formula",
            [pytest.param(None, marks=pytest.mark.skip(reason="no INFO formulas found (data files missing?)"))],
        )
    else:
        metafunc.parametrize("formula", formulas, ids=formulas)


def test_formula_parses_without_falling_back(formula, default_eval_variables):
    result = core.parse_and_eval_formula_strict(formula, default_eval_variables)
    assert result == result, f"formula {formula!r} evaluated to NaN"  # NaN != NaN
    assert result >= 0, f"formula {formula!r} evaluated to a negative score: {result}"
