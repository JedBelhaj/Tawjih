"""Programs requiring an optional 3rd-language subject (ALL/ESP/IT) the
student didn't take should be excluded rather than given a fake bonus mark
— see OPTIONAL_LANGUAGE_SUBJECTS / STUDENT_OPTIONAL_SUBJECTS in
tawjih_core.py."""

import tawjih_core as core


def test_formula_with_no_optional_subject_is_always_eligible():
    assert core.is_eligible_for_optional_subjects("FG+M", {"ESP"})
    assert core.is_eligible_for_optional_subjects("FG+(A+Ang+F)/3", set())


def test_formula_requiring_taken_subject_is_eligible():
    assert core.is_eligible_for_optional_subjects("FG+ESP", {"ESP"})


def test_formula_requiring_untaken_subject_is_not_eligible():
    assert not core.is_eligible_for_optional_subjects("FG+ALL", {"ESP"})
    assert not core.is_eligible_for_optional_subjects("FG+IT", {"ESP"})
    assert not core.is_eligible_for_optional_subjects("FG+ESP", set())


def test_info_df_excludes_untaken_optional_subject_programs(info_df):
    bad = info_df[
        ~info_df["formula_clean"].apply(lambda f: core.is_eligible_for_optional_subjects(f))
    ]
    assert bad.empty, (
        f"{len(bad)} INFO programs require an optional subject outside "
        f"STUDENT_OPTIONAL_SUBJECTS {core.STUDENT_OPTIONAL_SUBJECTS}: "
        f"{bad[['program_code', 'formula_clean']].to_dict('records')}"
    )
