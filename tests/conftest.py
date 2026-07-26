import pytest

import tawjih_core as core


@pytest.fixture(scope="session")
def datasets():
    master_df, formulas_df, legend_df = core.load_datasets()
    if master_df is None:
        pytest.skip("master database CSV not found under data/")
    return master_df, formulas_df, legend_df


@pytest.fixture(scope="session")
def master_df(datasets):
    return datasets[0]


@pytest.fixture(scope="session")
def formulas_df(datasets):
    return datasets[1]


@pytest.fixture(scope="session")
def legend_df(datasets):
    return datasets[2]


@pytest.fixture(scope="session")
def info_df(master_df, formulas_df):
    df = core.prep_data(master_df, formulas_df, core.BAC_CODE, core.BAC_CONFIG["label_ar"])
    if df is None or df.empty:
        pytest.skip("no INFO-eligible rows found in master database")
    return df


@pytest.fixture(scope="session")
def default_calculated_marks():
    return {
        code: core.calculate_final_mark(core.DEFAULT_MAIN_MARKS[code], core.DEFAULT_CONTROL_MARKS[code])
        for code in core.DEFAULT_MAIN_MARKS
    }


@pytest.fixture(scope="session")
def default_fg(default_calculated_marks):
    return core.compute_fg(default_calculated_marks, core.BAC_CONFIG["terms"])


@pytest.fixture(scope="session")
def default_eval_variables(default_calculated_marks, default_fg):
    return core.build_eval_variables(default_calculated_marks, default_fg)
