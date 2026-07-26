"""
Framework-free data/formula logic for the Bac Info Tawjih tool.

Kept separate from app.py (which is Streamlit UI only) so the data loading,
FG/formula-eval logic can be unit-tested without spinning up Streamlit —
see tests/.
"""

import re
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent


def find_file(filenames):
    candidate_dirs = [
        PROJECT_ROOT,
        PROJECT_ROOT / "data",
        PROJECT_ROOT / "data" / "final",
        PROJECT_ROOT / "data" / "cleaned",
        PROJECT_ROOT / "data" / "chosen",
    ]
    for name in filenames:
        for d in candidate_dirs:
            p = d / name
            if p.exists():
                return p
    return None


MASTER_DB_FILE = find_file(["tawjih_2026_master_database.csv", "master_db.csv"])
FORMULAS_FILE = find_file(["formulas.csv", "formulas_normalized.csv"])
LEGEND_FILE = find_file(["subject_legend.csv", "subjects.csv"])

LAST_SCORE_YEAR = 2025
BAC_CODE = "INFO"

# Same physical university appears under several near-duplicate spellings in
# the source data (extra whitespace, or the city name with "جامعة" dropped),
# which fragments the University filter. Canonicalize to one label each.
UNIVERSITY_ALIASES = {
    "قابس": "جامعة قابس",
    "قفصة": "جامعة قفصة",
    "منوبة": "جامعة منوبة",
}


def normalize_university(name):
    if pd.isna(name):
        return name
    cleaned = re.sub(r"\s+", " ", str(name)).strip()
    return UNIVERSITY_ALIASES.get(cleaned, cleaned)


def load_datasets():
    master_df = pd.read_csv(MASTER_DB_FILE, encoding="utf-8-sig") if MASTER_DB_FILE else None
    formulas_df = pd.read_csv(FORMULAS_FILE, encoding="utf-8-sig") if FORMULAS_FILE else None
    legend_df = pd.read_csv(LEGEND_FILE, encoding="utf-8-sig") if LEGEND_FILE else None
    if master_df is not None and "university" in master_df.columns:
        master_df["university"] = master_df["university"].apply(normalize_university)
    return master_df, formulas_df, legend_df


# Subject metadata (native name + label) — fallback table plus anything
# extra found in subject_legend.csv.
BASE_SUBJECT_META = {
    "MG":      {"native": "المعدل النهائي للباكالوريا", "label": "General Average (MG)"},
    "M":       {"native": "رياضيات", "label": "Mathematics"},
    "Algo":    {"native": "الخوارزميات والبرمجة", "label": "Algorithms"},
    "SP":      {"native": "علوم فيزيائية", "label": "Physics"},
    "STI":     {"native": "أنظمة وتكنولوجيات المعلوماتية", "label": "Information Systems & Tech."},
    "F":       {"native": "فرنسية", "label": "French"},
    "Ang":     {"native": "انڨليزية", "label": "English"},
}


def build_subject_meta(legend_df):
    meta = dict(BASE_SUBJECT_META)
    if legend_df is not None:
        for _, row in legend_df.iterrows():
            code = str(row.get("subject_code", "")).strip()
            if code and code not in meta:
                name = str(row.get("subject_name", code)).strip()
                meta[code] = {"native": name, "label": name}
    return meta


BAC_CONFIG = {
    "code": "INFO",
    "label_ar": "علوم الإعلامية",
    "label_en": "Computer Science (INFO)",
    "terms": [("MG", 4.0), ("M", 1.5), ("Algo", 1.5), ("SP", 0.5), ("STI", 0.5), ("F", 1.0), ("Ang", 1.0)],
}

# The user's own real bac marks — the app always boots up pre-filled with
# these so it doesn't need to be re-entered every session. ESP (Spanish) is
# included because this student actually sat it as their optional 3rd
# foreign language — see OPTIONAL_LANGUAGE_SUBJECTS below.
# TODO: 10.0/10.0 for ESP are placeholders — replace with the real main/
# control Spanish marks.
DEFAULT_MAIN_MARKS = {
    "MG": 9.16, "M": 7.25, "Algo": 8.5, "SP": 3.75, "STI": 10.4, "F": 8.0, "Ang": 15.0,
    "ESP": 13.0,
}

DEFAULT_CONTROL_MARKS = {
    "MG": 10.0, "M": 8.0, "Algo": 9.16, "SP": 3.75, "STI": 12.65, "F": 6.25, "Ang": 17.5,
    "ESP": 13.0,
}

# Full mark set (all subject codes referenced by any program formula), used
# to backfill formula variables the INFO track itself doesn't collect —
# e.g. an ECO-track bonus formula referencing Arabic. Defaulted to a neutral
# 10.0 since these don't belong to this student's actual bac track.
#
# Deliberately excludes ALL/ESP/IT (the optional 3rd-language codes) — those
# aren't generic "doesn't apply to this student" subjects like Arabic or
# Economics; they're subjects a student either specifically took or didn't,
# and giving them a free filler mark would misrepresent real eligibility.
# ESP has a real tracked mark (DEFAULT_MAIN_MARKS/DEFAULT_CONTROL_MARKS)
# because this student took it; programs requiring ALL or IT are excluded
# entirely instead — see OPTIONAL_LANGUAGE_SUBJECTS / prep_data().
OTHER_SUBJECT_DEFAULTS = {
    "A": 10.0, "PH": 10.0, "EP": 10.0, "HG": 10.0, "SVT": 10.0,
    "SB": 10.0, "TE": 10.0, "Ec": 10.0, "Ge": 10.0, "SpSport": 10.0,
}

# Optional 3rd-foreign-language subject codes. A program's bonus formula
# referencing one of these only makes sense for a student who actually sat
# that language — unlike the OTHER_SUBJECT_DEFAULTS subjects, there's no
# neutral default mark to backfill.
OPTIONAL_LANGUAGE_SUBJECTS = {"ALL", "ESP", "IT"}

# Which of OPTIONAL_LANGUAGE_SUBJECTS this specific test student actually
# sat. Programs whose formula needs a different one are excluded from the
# eligible-programs table by prep_data() rather than given a fake bonus.
STUDENT_OPTIONAL_SUBJECTS = {"ESP"}


def formula_subject_tokens(formula):
    return set(re.findall(r"[A-Za-z]+", str(formula).upper()))


def is_eligible_for_optional_subjects(formula, taken_optional_subjects=None):
    if taken_optional_subjects is None:
        taken_optional_subjects = STUDENT_OPTIONAL_SUBJECTS
    required = formula_subject_tokens(formula) & OPTIONAL_LANGUAGE_SUBJECTS
    return required.issubset(taken_optional_subjects)


def formula_string(terms):
    parts = [f"{coef:g}×{code}" for code, coef in terms]
    return "FG = " + " + ".join(parts)


def _row_has_score(df):
    """True where a row has a real historical cutoff, per the existing
    ELIGIBLE_NO_CUTOFF / 0-sentinel convention (see prep_data())."""
    if "status_code" in df.columns:
        return df["status_code"] != "ELIGIBLE_NO_CUTOFF"
    return df["orientation_score"].fillna(0) > 0


def prep_data(app_db, formulas_df, selected_bac_code, fallback_label_ar=None, taken_optional_subjects=None):
    # Filter eligible programs for the selected bac code
    if app_db["is_eligible"].dtype == object:
        eligible_mask = app_db["is_eligible"].astype(str).str.lower().isin(["true", "1", "yes"])
    else:
        eligible_mask = app_db["is_eligible"] == True

    # A program is genuinely "new" only if NONE of its eligible bac-type
    # rows (across all tracks) have a real historical cutoff — not just this
    # one bac_code's row. Some established programs only recently opened up
    # to a particular bac track, so that one (program, bac_code) row has no
    # cutoff yet even though the program itself has plenty of history.
    eligible_db = app_db[eligible_mask]
    row_has_score = _row_has_score(eligible_db)
    program_has_any_score = (
        eligible_db.assign(_has_score=row_has_score).groupby("program_code")["_has_score"].any()
    )

    if "bac_code" in app_db.columns:
        filtered_db = app_db[(app_db["bac_code"].astype(str).str.upper() == selected_bac_code) & eligible_mask].copy()
    else:
        filtered_db = app_db[(app_db["bac_type"] == fallback_label_ar) & eligible_mask].copy()

    if filtered_db.empty:
        return filtered_db

    filtered_db["program_code_3digit"] = filtered_db["program_code"].astype(str).str[-3:].str.strip().str.zfill(3)

    # formulas.csv is the sole source of truth for bonus formulas — the
    # master DB's own formula_clean column is unreliable (~120+ INFO
    # programs where the two disagreed) and is intentionally discarded here
    # rather than used as a fallback.
    filtered_db.drop(columns=["formula_clean"], errors="ignore", inplace=True)

    if formulas_df is not None and not formulas_df.empty:
        f_df = formulas_df.copy()
        bac_col = "bac_code" if "bac_code" in f_df.columns else "bac_type"
        f_df["bac_match"] = f_df[bac_col].astype(str).str.upper().str.strip()
        f_df["code_3d"] = f_df["program_code_3digit"].astype(str).str.strip().str.zfill(3)

        sub_f = f_df[f_df["bac_match"] == selected_bac_code][["code_3d", "formula"]].drop_duplicates(subset=["code_3d"])

        filtered_db = filtered_db.merge(sub_f, left_on="program_code_3digit", right_on="code_3d", how="left")
        filtered_db["formula_clean"] = filtered_db["formula"]
        filtered_db.drop(columns=["formula", "code_3d"], errors="ignore", inplace=True)
    else:
        filtered_db["formula_clean"] = None

    filtered_db["formula_clean"] = filtered_db["formula_clean"].fillna("FG")
    filtered_db["formula_clean"] = filtered_db["formula_clean"].apply(
        lambda x: "FG" if str(x).strip() in ["", "nan", "None"] else str(x).strip()
    )

    # Drop programs whose bonus formula requires an optional 3rd-language
    # subject this student didn't take — see OPTIONAL_LANGUAGE_SUBJECTS.
    filtered_db = filtered_db[
        filtered_db["formula_clean"].apply(
            lambda f: is_eligible_for_optional_subjects(f, taken_optional_subjects)
        )
    ].copy()

    filtered_db["has_own_score"] = _row_has_score(filtered_db)
    filtered_db["is_new"] = ~filtered_db["program_code"].map(program_has_any_score).fillna(False)

    return filtered_db


def calculate_final_mark(main, control=None):
    return main if control is None else (2 * main + control) / 3


def compute_fg(calculated_marks, terms):
    return sum(coef * calculated_marks[code] for code, coef in terms)


def build_eval_variables(calculated_marks, fg):
    """Variable dictionary for dynamic program-formula parsing.

    Mirrors every alias program formulas are known to use (case variants,
    plus the handful of non-obvious short codes like AR/FR/GEST/ECO/Spt) so
    parse_and_eval_formula() doesn't NameError and silently collapse to FG.
    """
    eval_variables = {
        "FG": fg, "fg": fg,
        "MG": fg, "Mg": fg, "mg": fg,
        "max": max, "MAX": max, "Max": max,
    }

    for k, v in calculated_marks.items():
        eval_variables[k] = v
        eval_variables[k.upper()] = v
        eval_variables[k.lower()] = v

    for code, default_val in OTHER_SUBJECT_DEFAULTS.items():
        eval_variables.setdefault(code, default_val)
        eval_variables.setdefault(code.upper(), default_val)
        eval_variables.setdefault(code.lower(), default_val)

    eval_variables.setdefault("Info", eval_variables["STI"])
    eval_variables.setdefault("INFO", eval_variables["STI"])
    eval_variables.setdefault("AR", eval_variables["A"])
    eval_variables.setdefault("FR", eval_variables["F"])
    eval_variables.setdefault("GEST", eval_variables["Ge"])
    eval_variables.setdefault("ECO", eval_variables["Ec"])
    eval_variables.setdefault("Inf", eval_variables["Info"])
    eval_variables.setdefault("Spt", eval_variables["SpSport"])

    return eval_variables


class FormulaEvalError(Exception):
    """Raised by parse_and_eval_formula_strict when a formula fails to evaluate."""


def parse_and_eval_formula(formula, variables):
    """Lenient version used by the app: falls back to FG on any failure."""
    if pd.isna(formula) or not str(formula).strip():
        return variables.get("FG", None)

    try:
        return parse_and_eval_formula_strict(formula, variables)
    except FormulaEvalError:
        return variables.get("FG", None)


def parse_and_eval_formula_strict(formula, variables):
    """Strict version used by tests: raises FormulaEvalError instead of
    silently falling back, so a broken formula shows up as a test failure
    rather than quietly masquerading as a plain FG score."""
    f_str = str(formula).strip()
    f_str = f_str.replace("Sp-sport", "SpSport").replace("SP-SPORT", "SpSport")
    f_str = re.sub(r'(\d+(?:\.\d+)?)([a-zA-Z]+)', r'\1*\2', f_str)
    f_str = f_str.replace("|", ",")

    try:
        return float(eval(f_str, {"__builtins__": {}}, variables))
    except Exception as exc:
        raise FormulaEvalError(f"formula {formula!r} (parsed as {f_str!r}) failed: {exc}") from exc
