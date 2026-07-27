"""
Framework-free data/formula logic for the Bac Info Tawjih tool.

Kept separate from app.py (which is Streamlit UI only) so the data loading,
FG/formula-eval logic can be unit-tested without spinning up Streamlit —
see tests/.
"""

import math
import re
from pathlib import Path

import numpy as np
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
INSTITUTION_GOVERNORATE_FILE = find_file(["institution_governorate.csv"])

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


def load_institution_governorates():
    """institution -> governorate lookup for the geographic bonus (see
    GEOGRAPHIC BONUS section below). Built by
    pipeline/derive_institution_governorate.py; returns None if that file
    hasn't been generated/adopted into data/ yet, in which case the
    geographic bonus simply doesn't apply to anything (fails open to "no
    bonus", never to a wrong bonus)."""
    if not INSTITUTION_GOVERNORATE_FILE:
        return None
    df = pd.read_csv(INSTITUTION_GOVERNORATE_FILE, encoding="utf-8-sig")
    df["institution"] = df["institution"].astype(str).str.strip()
    return df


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

# FG formulas for the other 6 bac tracks (todo item 7's generalization) — supplied
# 2026-07-27 by the user as a photo of the official MES orientation-guide table, not
# derived via this project's own PDF-validation pipeline the way INFO's formula was.
# Cross-checked before trusting it: every track's coefficients sum to 10 (the same
# invariant CLAUDE.md documents for INFO), the image's own INFO row
# (4MG+1.5M+1.5Algo+0.5SP+0.5STI+1F+1Ang) matches this already-validated BAC_CONFIG
# exactly, and the image's control-session averaging box ([(main*2)+control]/3)
# matches calculate_final_mark() exactly -- three independent corroborations the
# source is reliable. "Sp-sport" in the image is written as "SpSport" here, the
# internal code this project already uses everywhere else (OTHER_SUBJECT_DEFAULTS,
# parse_and_eval_formula_strict's own "Sp-sport" -> "SpSport" normalization).
BAC_CONFIGS = {
    "INFO": BAC_CONFIG,
    "LET": {
        "code": "LET",
        "label_ar": "الآداب",
        "label_en": "Arts & Literature (LET)",
        "terms": [("MG", 4.0), ("A", 1.5), ("PH", 1.5), ("HG", 1.0), ("F", 1.0), ("Ang", 1.0)],
    },
    "MATH": {
        "code": "MATH",
        "label_ar": "الرياضيات",
        "label_en": "Mathematics (MATH)",
        "terms": [("MG", 4.0), ("M", 2.0), ("SP", 1.5), ("SVT", 0.5), ("F", 1.0), ("Ang", 1.0)],
    },
    "EXP": {
        "code": "EXP",
        "label_ar": "العلوم التجريبية",
        "label_en": "Experimental Sciences (EXP)",
        "terms": [("MG", 4.0), ("M", 1.0), ("SP", 1.5), ("SVT", 1.5), ("F", 1.0), ("Ang", 1.0)],
    },
    "ECO": {
        "code": "ECO",
        "label_ar": "الاقتصاد والتصرف",
        "label_en": "Economics & Management (ECO)",
        "terms": [("MG", 4.0), ("Ec", 1.5), ("Ge", 1.5), ("M", 0.5), ("HG", 0.5), ("F", 1.0), ("Ang", 1.0)],
    },
    "TECH": {
        "code": "TECH",
        "label_ar": "العلوم التقنية",
        "label_en": "Technical Sciences (TECH)",
        "terms": [("MG", 4.0), ("TE", 1.5), ("M", 1.5), ("SP", 1.0), ("F", 1.0), ("Ang", 1.0)],
    },
    "SPORT": {
        "code": "SPORT",
        "label_ar": "الرياضة",
        "label_en": "Sport (SPORT)",
        "terms": [
            ("MG", 4.0), ("SB", 1.5), ("SpSport", 1.0), ("EP", 0.5),
            ("SP", 0.5), ("PH", 0.5), ("F", 1.0), ("Ang", 1.0),
        ],
    },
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

# Default marks per track, for the marks-entry UI. INFO uses the real student marks
# above; the other 6 tracks have no real student behind them (this app was built
# around one specific INFO student -- see the module docstring), so every subject
# their own formula references defaults to a neutral 10.0/20 (main and control) --
# a clearly-editable placeholder, not a guessed real mark.
DEFAULT_MARKS_BY_TRACK = {
    "INFO": {"main": DEFAULT_MAIN_MARKS, "control": DEFAULT_CONTROL_MARKS},
}
DEFAULT_MARKS_BY_TRACK.update({
    track: {
        "main": {code: 10.0 for code, _ in config["terms"]},
        "control": {code: 10.0 for code, _ in config["terms"]},
    }
    for track, config in BAC_CONFIGS.items() if track != "INFO"
})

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

# Superset of OTHER_SUBJECT_DEFAULTS also covering M/SP/STI/Algo -- used by
# build_eval_variables() to backfill ANY subject code missing from the
# student's own calculated_marks, not just the ones OTHER_SUBJECT_DEFAULTS
# historically listed. Those four used to be implicitly guaranteed present
# because INFO was the only supported bac track and its own BAC_CONFIG terms
# always included them; that guarantee broke once BAC_CONFIGS covered all 7
# tracks (found 2026-07-27 via test_bac_configs.py: a LET/MATH/EXP/ECO/TECH/
# SPORT student's calculated_marks has no STI/Algo, so build_eval_variables()'s
# "Info" alias -- which reads eval_variables["STI"] -- raised KeyError; M/SP
# are also missing for some tracks, e.g. LET has neither).
FULL_SUBJECT_DEFAULTS = {**OTHER_SUBJECT_DEFAULTS, "M": 10.0, "SP": 10.0, "STI": 10.0, "Algo": 10.0}

# Optional 3rd-foreign-language subject codes. A program's bonus formula
# referencing one of these only makes sense for a student who actually sat
# that language — unlike the OTHER_SUBJECT_DEFAULTS subjects, there's no
# neutral default mark to backfill.
OPTIONAL_LANGUAGE_SUBJECTS = {"ALL", "ESP", "IT"}

# Which of OPTIONAL_LANGUAGE_SUBJECTS this specific test student actually
# sat. Programs whose formula needs a different one are excluded from the
# eligible-programs table by prep_data() rather than given a fake bonus.
STUDENT_OPTIONAL_SUBJECTS = {"ESP"}


# =====================================================================
# GEOGRAPHIC BONUS (التنفيل الجغرافي, +7%)
# =====================================================================
# Real rule (per tawjih.tn / orientationtunisie.tn): a student gets +7% on
# their score for a program if that program's institution is in the
# student's home governorate (the governorate of the lycée where they sat
# the bac). If the specialization isn't offered there, they still get the
# bonus by requesting it at the nearest governorate that does offer it.
# Exempt programs (medicine, engineering-prep, applied ed-science, single-
# institution-nationwide programs) are already flagged via the source
# data's has_geographic_bonus column — nothing to derive there.
#
# The 24 governorates, Arabic name (as it's expected to appear inside
# institution/university strings) -> English label for the UI.
GOVERNORATES = {
    "تونس": "Tunis", "أريانة": "Ariana", "بن عروس": "Ben Arous", "منوبة": "Manouba",
    "نابل": "Nabeul", "زغوان": "Zaghouan", "بنزرت": "Bizerte", "باجة": "Béja",
    "جندوبة": "Jendouba", "الكاف": "Kef", "سليانة": "Siliana", "القيروان": "Kairouan",
    "القصرين": "Kasserine", "سيدي بوزيد": "Sidi Bouzid", "سوسة": "Sousse",
    "المنستير": "Monastir", "المهدية": "Mahdia", "صفاقس": "Sfax", "قابس": "Gabès",
    "مدنين": "Medenine", "تطاوين": "Tataouine", "قفصة": "Gafsa", "توزر": "Tozeur",
    "قبلي": "Kebili",
}

# Known delegation/city -> governorate, for institution names built around a
# city that isn't itself a governorate capital (e.g. "قصر هلال" -> المنستير).
# Shared with pipeline/derive_institution_governorate.py (imports this same
# dict rather than keeping its own copy) and with highlight_city_names()
# below, which uses it (plus GOVERNORATES) to find city-name substrings to
# call out in the UI/PDF export. Best-effort from general knowledge of
# Tunisia's administrative map -- NOT verified against an official
# delegation list (see that pipeline script's docstring for the caveat).
SECONDARY_CITY_TO_GOVERNORATE = {
    # Greater Tunis campuses
    "المنار": "تونس", "قرطاج": "تونس", "الكرم": "تونس", "باردو": "تونس",
    "المرسى": "تونس", "سيدي بوسعيد": "تونس", "منزه": "تونس",
    "رادس": "بن عروس", "حمام الأنف": "بن عروس", "المروج": "بن عروس",
    "مقرين": "بن عروس", "الزهراء": "بن عروس",
    "سكرة": "أريانة", "رواد": "أريانة",
    "دوار هيشر": "منوبة", "وادي الليل": "منوبة", "برج العامري": "منوبة", "طبربة": "منوبة",
    # Nabeul
    "قربة": "نابل", "قليبية": "نابل", "الحمامات": "نابل", "منزل تميم": "نابل",
    "قرمبالية": "نابل", "منزل بوزلفة": "نابل", "دار شعبان": "نابل", "الهوارية": "نابل",
    # Bizerte
    "منزل بورقيبة": "بنزرت", "ماطر": "بنزرت", "رأس الجبل": "بنزرت", "سجنان": "بنزرت",
    # Béja
    "مجاز الباب": "باجة", "تستور": "باجة", "نفزة": "باجة", "تبرسق": "باجة",
    # Jendouba
    "بوسالم": "جندوبة", "طبرقة": "جندوبة", "عين دراهم": "جندوبة", "فرنانة": "جندوبة",
    # Kef
    "الدهماني": "الكاف", "تاجروين": "الكاف",
    # Siliana
    "بوعرادة": "سليانة", "مكثر": "سليانة", "الروحية": "سليانة",
    # Kairouan
    "حفوز": "القيروان", "بوحجلة": "القيروان", "نصر الله": "القيروان", "الوسلاتية": "القيروان",
    # Kasserine
    "سبيطلة": "القصرين", "فريانة": "القصرين", "تالة": "القصرين", "فوسانة": "القصرين",
    # Sidi Bouzid
    "المكناسي": "سيدي بوزيد", "جلمة": "سيدي بوزيد", "بئر الحفي": "سيدي بوزيد",
    # Sousse
    "مساكن": "سوسة", "القلعة الكبرى": "سوسة", "القلعة الصغرى": "سوسة",
    "الحمام سوسة": "سوسة", "حمام سوسة": "سوسة", "أكودة": "سوسة", "النفيضة": "سوسة",
    "سيدي بوعلي": "سوسة",
    # Monastir
    "جمال": "المنستير", "قصر هلال": "المنستير", "موكنين": "المنستير", "البقالطة": "المنستير",
    "الساحلين": "المنستير", "طبلبة": "المنستير", "زرمدين": "المنستير",
    # Mahdia
    "الجم": "المهدية", "قصور الساف": "المهدية", "ملولش": "المهدية", "بومرداس": "المهدية",
    "الشابة": "المهدية", "سيدي علوان": "المهدية",
    # Sfax
    "ساقية الزيت": "صفاقس", "ساقية الدائر": "صفاقس", "جبنيانة": "صفاقس", "عقارب": "صفاقس",
    "بئر علي بن خليفة": "صفاقس", "الحنشة": "صفاقس", "المحرس": "صفاقس", "منزل شاكر": "صفاقس",
    "العامرة": "صفاقس", "كركنة": "صفاقس",
    # Gabès
    "مارث": "قابس", "المطوية": "قابس", "غنوش": "قابس", "منزل الحبيب": "قابس", "شنني": "قابس",
    # Medenine
    "بن قردان": "مدنين", "جربة": "مدنين", "حومة السوق": "مدنين", "ميدون": "مدنين",
    "أجيم": "مدنين", "جرجيس": "مدنين",
    # Tataouine
    "غمراسن": "تطاوين", "بئر الأحمر": "تطاوين", "ذهيبة": "تطاوين", "رمادة": "تطاوين",
    # Gafsa
    "المتلوي": "قفصة", "أم العرائس": "قفصة", "الرديف": "قفصة",
    # Tozeur
    "دقاش": "توزر", "نفطة": "توزر", "تمغزة": "توزر",
    # Kebili
    "دوز": "قبلي", "سوق الأحد": "قبلي",
}

_CITY_NAME_KEYWORDS = tuple(sorted(set(GOVERNORATES) | set(SECONDARY_CITY_TO_GOVERNORATE), key=len, reverse=True))


def split_city_name_segments(text):
    """Split `text` into (word_or_space, is_city_name) pairs, so a caller
    can highlight the words that reference a Tunisian governorate or
    delegation/city name (see GOVERNORATES / SECONDARY_CITY_TO_GOVERNORATE
    above) -- used by ui_cards.py to color city names in institution/
    university strings, and by export_saved_programs_pdf() below for the
    same purpose in the exported PDF.

    Splits on whitespace (keeping the whitespace as its own segments, so
    the original text can be reconstructed by joining) rather than on the
    exact matched substring -- a whole word is flagged as a city name if
    it *contains* a known keyword (e.g. "بمدنين" contains "مدنين"). This
    keeps every segment a single whitespace-delimited word, which matters
    for the PDF export: Arabic letters change glyph shape depending on
    their neighbors, so splitting a highlight color change in the middle
    of a word (rather than at a word boundary) would break that joining in
    a way a browser's own text layout wouldn't. This is a display concern
    only, not governorate classification -- see
    pipeline/derive_institution_governorate.py for the one-governorate-
    per-institution matching job, which has different requirements (must
    pick exactly one governorate, longest-keyword-first) and is unrelated
    to this despite touching the same two keyword lists."""
    text = "" if pd.isna(text) else str(text)
    if not text:
        return [(text, False)]
    tokens = re.findall(r"\S+|\s+", text)
    return [(tok, bool(tok.strip()) and any(kw in tok for kw in _CITY_NAME_KEYWORDS)) for tok in tokens]


# Governorate border graph (unordered edges), used only as a proxy for
# "nearest governorate" when a specialization isn't offered in the
# student's own governorate — real MES practice is based on actual
# distance to the institution, which this project has no data for.
# Approximate; not authoritative. Programs whose bonus eligibility relies
# on this fallback (rather than a direct home-governorate match) are
# flagged as approximate wherever they're surfaced to the student.
_GOVERNORATE_BORDERS = [
    ("تونس", "أريانة"), ("تونس", "بن عروس"), ("تونس", "منوبة"),
    ("أريانة", "بن عروس"), ("أريانة", "منوبة"), ("أريانة", "نابل"),
    ("بن عروس", "نابل"), ("بن عروس", "زغوان"),
    ("منوبة", "باجة"), ("منوبة", "زغوان"), ("منوبة", "بنزرت"),
    ("نابل", "زغوان"), ("نابل", "سوسة"),
    ("زغوان", "سوسة"), ("زغوان", "القيروان"), ("زغوان", "باجة"), ("زغوان", "سليانة"),
    ("بنزرت", "باجة"),
    ("باجة", "جندوبة"), ("باجة", "الكاف"), ("باجة", "سليانة"),
    ("جندوبة", "الكاف"),
    ("الكاف", "سليانة"), ("الكاف", "القصرين"),
    ("سليانة", "القيروان"), ("سليانة", "القصرين"),
    ("القيروان", "القصرين"), ("القيروان", "سيدي بوزيد"), ("القيروان", "سوسة"), ("القيروان", "المهدية"),
    ("القصرين", "سيدي بوزيد"), ("القصرين", "قفصة"),
    ("سيدي بوزيد", "قفصة"), ("سيدي بوزيد", "صفاقس"), ("سيدي بوزيد", "قابس"), ("سيدي بوزيد", "المهدية"),
    ("سوسة", "المهدية"), ("سوسة", "المنستير"),
    ("المنستير", "المهدية"),
    ("المهدية", "صفاقس"),
    ("صفاقس", "قابس"), ("صفاقس", "قفصة"),
    ("قابس", "قفصة"), ("قابس", "مدنين"),
    ("مدنين", "تطاوين"), ("مدنين", "قبلي"),
    ("قفصة", "توزر"), ("قفصة", "قبلي"),
    ("توزر", "قبلي"),
]

_adjacency_sets = {gov: set() for gov in GOVERNORATES}
for _a, _b in _GOVERNORATE_BORDERS:
    _adjacency_sets[_a].add(_b)
    _adjacency_sets[_b].add(_a)
# Sorted tuples, not sets: str hashing is randomized per-process, so a plain
# set would make BFS tie-breaks (see nearest_offering_governorate) vary
# between runs for no good reason.
GOVERNORATE_ADJACENCY = {gov: tuple(sorted(neighbors)) for gov, neighbors in _adjacency_sets.items()}

# This student's home governorate (governorate of the lycée where they sat
# the bac) — drives the geographic bonus. Same pattern as the ESP marks
# above: a placeholder until the real value is filled in.
# TODO: replace with the real home governorate.
STUDENT_GOVERNORATE = "مدنين"

# This student's real, official rank from the Ministry (رتبة المجموعة,
# a.k.a. "group"/FG rank — confirmed 2026-07-26 to be the same ranking as
# "rank by FG", not a separate metric) among all 9906 Bac Info candidates
# nationally. Unlike STUDENT_GOVERNORATE/ESP marks above, this isn't a
# placeholder — it's a real confirmed value, used to anchor
# add_rank_prediction_columns()'s rank estimate (see RANK-BASED ADMISSION
# PREDICTION below) since cross-checking the model against it found the
# curve's own absolute-position estimate ~2% off.
STUDENT_KNOWN_RANK = 7407


def nearest_offering_governorate(home_governorate, offering_governorates, adjacency=None):
    """BFS over the governorate border graph for the closest governorate
    (by hop count) in offering_governorates to home_governorate. Returns
    (governorate, is_exact_home_match) or (None, False) if unreachable/no
    offerings. is_exact_home_match is True only when home_governorate
    itself is one of the offerings (the "certain" case, per the real rule)."""
    if adjacency is None:
        adjacency = GOVERNORATE_ADJACENCY
    offering_governorates = {g for g in offering_governorates if pd.notna(g)}
    if not offering_governorates:
        return None, False
    if home_governorate in offering_governorates:
        return home_governorate, True

    from collections import deque

    visited = {home_governorate}
    queue = deque([home_governorate])
    while queue:
        current = queue.popleft()
        for neighbor in sorted(adjacency.get(current, ())):
            if neighbor in offering_governorates:
                return neighbor, False
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(neighbor)
    return None, False


def _governorate_series(df, institution_gov_df):
    """Row-wise institution governorate (aligned to df's index), or all-NaN
    if no institution->governorate mapping is available yet."""
    if institution_gov_df is None or institution_gov_df.empty:
        return pd.Series(pd.NA, index=df.index)
    merged = df[["institution"]].merge(
        institution_gov_df[["institution", "governorate"]], on="institution", how="left"
    )
    merged.index = df.index
    return merged["governorate"]


def add_geographic_bonus_columns(eligible_db_all_tracks, filtered_db, institution_gov_df,
                                  student_governorate, group_key="program_name"):
    """Adds `institution_governorate`, `geo_bonus_applies`, and
    `geo_bonus_is_approximate` to filtered_db.

    Rule implemented (see GEOGRAPHIC BONUS above): +7% applies if the row's
    institution is in the student's home governorate, or — if this
    specialization isn't offered there at all — the nearest governorate
    (via GOVERNORATE_ADJACENCY) that does offer it. `has_geographic_bonus`
    gates whether the rule applies to the program at all (it's the source
    data's own exemption list); this function only decides whether *this
    particular student* qualifies for it on *this particular row*.

    "Same specialization" is approximated as same `program_name` across
    eligible_db_all_tracks (all bac types, all institutions) — the source
    data has no more precise grouping key, so this is an assumption, not a
    verified mapping to the official guide's own specialization groupings.

    `geo_bonus_is_approximate` is True when eligibility came from the
    nearest-governorate fallback rather than a direct home-governorate
    match — GOVERNORATE_ADJACENCY is a border-graph proxy for real
    distance, so those rows are less certain and should be flagged as such
    wherever surfaced to the student.
    """
    filtered_db = filtered_db.copy()
    filtered_db["institution_governorate"] = _governorate_series(filtered_db, institution_gov_df)

    if "has_geographic_bonus" in filtered_db.columns:
        if filtered_db["has_geographic_bonus"].dtype == object:
            eligible_flag = filtered_db["has_geographic_bonus"].astype(str).str.strip().str.lower().isin(
                ["true", "1", "yes"]
            )
        else:
            eligible_flag = filtered_db["has_geographic_bonus"] == True  # noqa: E712
    else:
        eligible_flag = pd.Series(False, index=filtered_db.index)

    if institution_gov_df is None or institution_gov_df.empty:
        filtered_db["geo_bonus_applies"] = False
        filtered_db["geo_bonus_is_approximate"] = False
        return filtered_db

    all_eligible = eligible_db_all_tracks.copy()
    all_eligible["institution_governorate"] = _governorate_series(all_eligible, institution_gov_df)
    offering_by_group = (
        all_eligible.dropna(subset=["institution_governorate"])
        .groupby(group_key)["institution_governorate"]
        .agg(lambda s: frozenset(s))
    )
    reference_by_group = {
        group: nearest_offering_governorate(student_governorate, offerings)
        for group, offerings in offering_by_group.items()
    }

    def _row_bonus(row):
        if not eligible_flag.loc[row.name] or pd.isna(row["institution_governorate"]):
            return False, False
        ref = reference_by_group.get(row[group_key])
        if ref is None or ref[0] is None:
            return False, False
        ref_gov, is_exact = ref
        applies = row["institution_governorate"] == ref_gov
        return applies, (applies and not is_exact)

    bonus_results = filtered_db.apply(_row_bonus, axis=1, result_type="expand")
    filtered_db["geo_bonus_applies"] = bonus_results[0]
    filtered_db["geo_bonus_is_approximate"] = bonus_results[1]
    return filtered_db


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
    """True where a row has a real historical cutoff.

    Must be a positive check (== ELIGIBLE_WITH_CUTOFF), not a negative one
    (!= ELIGIBLE_NO_CUTOFF) -- status_code has a third value, NOT_ELIGIBLE
    (bug found 2026-07-27: program 34588 has status_code=NOT_ELIGIBLE and
    orientation_score=0 for every bac_code, but the old `!=
    ELIGIBLE_NO_CUTOFF` check treated NOT_ELIGIBLE as "has a score",
    wrongly marking it has_own_score=True and is_new=False). This was
    latent but harmless while eligibility came from the master DB's own
    is_eligible flag, since NOT_ELIGIBLE rows never reached this function
    at all; now that eligibility is sourced from formulas.csv (see
    _formulas_eligibility_mask()), a row can be NOT_ELIGIBLE per the
    master DB yet still eligible per formulas.csv, so the distinction
    matters."""
    if "status_code" in df.columns:
        return df["status_code"] == "ELIGIBLE_WITH_CUTOFF"
    return df["orientation_score"].fillna(0) > 0


def _master_is_eligible_mask(df):
    """The master DB's own is_eligible column -- unreliable (see
    _formulas_eligibility_mask's docstring) and only used as a fallback
    when formulas.csv can't be used to derive eligibility instead."""
    if df["is_eligible"].dtype == object:
        return df["is_eligible"].astype(str).str.lower().isin(["true", "1", "yes"])
    return df["is_eligible"] == True  # noqa: E712


def _formulas_eligibility_mask(app_db, formulas_df):
    """A row is eligible iff formulas.csv has an entry for its (3-digit
    program code, bac_code) pair -- NOT the master DB's own is_eligible /
    status_code columns.

    Confirmed unreliable 2026-07-27: program 34588 (بالمنستير, 3-digit
    "588") is marked is_eligible=False/NOT_ELIGIBLE for INFO in the
    master DB, yet formulas.csv has a real ("588", "FG", "INFO") entry --
    and checking every other 3-digit code the master DB marks eligible
    for INFO showed formulas.csv already covers all of them (plus 6 more
    it wrongly excludes: 159, 161, 391, 394, 396, 576). Since eligibility
    rules are structurally a property of the specialization (3-digit
    code + bac_code), not a specific institution, and every institution
    sharing a 3-digit code should share the same bac-type eligibility,
    formulas.csv's coverage is the trustworthy signal -- consistent with
    it already being the sole source of truth for formula *content* (see
    the comment below on discarding formula_clean).

    Falls back to _master_is_eligible_mask() if formulas_df isn't usable
    (None/empty) or app_db has no bac_code column to match against --
    there's nothing else to derive eligibility from in that case."""
    if formulas_df is None or formulas_df.empty or "bac_code" not in app_db.columns:
        return _master_is_eligible_mask(app_db)

    code_3digit = app_db["program_code"].astype(str).str[-3:].str.strip().str.zfill(3)
    bac_upper = app_db["bac_code"].astype(str).str.upper().str.strip()

    f_df = formulas_df.copy()
    bac_col = "bac_code" if "bac_code" in f_df.columns else "bac_type"
    f_code_3d = f_df["program_code_3digit"].astype(str).str.strip().str.zfill(3)
    f_bac_upper = f_df[bac_col].astype(str).str.upper().str.strip()
    valid_pairs = set(zip(f_code_3d, f_bac_upper))

    return pd.Series(
        [pair in valid_pairs for pair in zip(code_3digit, bac_upper)],
        index=app_db.index,
    )


def prep_data(app_db, formulas_df, selected_bac_code, fallback_label_ar=None, taken_optional_subjects=None,
              institution_gov_df=None, student_governorate=None):
    # Filter eligible programs for the selected bac code -- see
    # _formulas_eligibility_mask()'s docstring for why this is sourced
    # from formulas.csv rather than the master DB's own is_eligible /
    # status_code columns.
    eligible_mask = _formulas_eligibility_mask(app_db, formulas_df)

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

    filtered_db = add_geographic_bonus_columns(
        eligible_db,
        filtered_db,
        institution_gov_df,
        student_governorate if student_governorate is not None else STUDENT_GOVERNORATE,
    )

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

    for code, default_val in FULL_SUBJECT_DEFAULTS.items():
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


# =====================================================================
# RANK-BASED ADMISSION PREDICTION
# =====================================================================
# No source file has a per-student rank or the true size of the Bac Info
# applicant pool -- the national orientation algorithm doesn't publish
# that. This estimates rank from what the data does have: each program's
# capacity_2026 (used as a proxy for last year's capacity -- there's no
# capacity_2025 column) and its 2025 cutoff (orientation_score).
#
# Model: treat the whole INFO-eligible program menu as one waterfall --
# sort programs by cutoff descending and accumulate capacity. The
# cumulative capacity at a given cutoff level estimates how many students
# nationally scored at or above that cutoff. This is exactly the todo
# item's own description: "check whether there are still available seats
# left for the student's rank once higher-ranked students have taken
# their spots in higher-score programs/places".
#
# Known approximation: this pools cutoffs computed under different
# per-program bonus formulas as if they were one consistent scale. Bonus
# terms are secondary next to FG's ~0-200 range but do shift things
# slightly, so there's no single "your national rank" number -- rank is
# estimated separately per program, using that program's own formula
# score against the curve built from that program's own peers.


def build_rank_curve(filtered_db):
    """(orientation_score, cumulative_capacity) mesh across every row in
    filtered_db with a real historical cutoff (has_own_score), used as a
    piecewise-linear interpolation curve for rank estimation -- see the
    RANK-BASED ADMISSION PREDICTION note above for the model. Ties on
    orientation_score are collapsed to one point (combined cumulative
    capacity) so the mesh has strictly increasing x-values, and the
    result is sorted ascending by score (what np.interp expects)."""
    scored = filtered_db[filtered_db["has_own_score"]].copy()
    scored["capacity_2026"] = scored["capacity_2026"].fillna(0)
    scored = scored.sort_values("orientation_score", ascending=False)
    scored["cumulative_capacity"] = scored["capacity_2026"].cumsum()
    return (
        scored.groupby("orientation_score", as_index=False)["cumulative_capacity"]
        .max()
        .sort_values("orientation_score")
        .reset_index(drop=True)
    )


def estimate_rank(score, rank_curve):
    """Estimated rank (~ number of students scoring >= `score`), via
    linear interpolation over rank_curve's discrete cutoff points.

    Deliberately interpolated rather than a step function keyed on the
    sparse set of actual cutoff values (~190 points): a step function
    would let a score sitting strictly BELOW some program's cutoff still
    land in the same "band" as that cutoff and read as a coin-flip,
    contradicting a plain score-vs-cutoff comparison for that exact
    program. Linear interpolation is monotonically non-increasing in
    score by construction, so a higher score never estimates a worse
    rank than a lower one, and evaluating it at a program's own cutoff
    always reproduces that program's own rank_needed() exactly (cushion
    0, the coin-flip case) -- consistent with a cutoff being defined as
    the marginal/last-admitted student's score.

    Scores outside the observed cutoff range clamp to the nearest edge
    (np.interp's default) -- there's no data past the most/least
    competitive program on file to extrapolate further."""
    if rank_curve.empty:
        return None
    return float(np.interp(score, rank_curve["orientation_score"], rank_curve["cumulative_capacity"]))


def rank_needed(cutoff, rank_curve):
    """The rank a student needs to reach (numerically <=) to clear a given
    cutoff -- the same interpolation as estimate_rank(), kept as a
    separate name for readability at call sites (program's cutoff vs.
    student's score)."""
    return estimate_rank(cutoff, rank_curve)


# (min prediction_score, label) bands, checked highest-first. Thresholds
# are a judgment call, not derived from data -- tune freely.
PREDICTION_BANDS = [
    (70, "Safety"),
    (30, "Match"),
    (0, "Reach"),
]


def prediction_label(prediction_score):
    for threshold, label in PREDICTION_BANDS:
        if prediction_score >= threshold:
            return label
    return "Reach"


# Steepness constants for compute_prediction_score()'s two sigmoids --
# smaller = more gradual/forgiving (fewer hard 0s/100s, more Match-range
# results), larger = sharper cutoff nearer a hard threshold. Tuned by feel
# (2026-07-27, "too many 0s, not hopeful enough, a green margin still said
# Reach"), not derived from data -- adjust freely.
RANK_CUSHION_STEEPNESS = 0.8  # per one program-capacity's worth of rank cushion
SCORE_MARGIN_STEEPNESS = 0.08  # per one point of raw score-vs-cutoff margin


def _sigmoid(x):
    """Numerically stable logistic sigmoid -- math.exp(-x) overflows for
    large negative x (e.g. a new/small-capacity program with a big
    negative rank cushion), so never evaluate exp() on a large positive
    argument regardless of x's sign."""
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1.0 + z)


def compute_prediction_score(rank_cushion, capacity, score_margin, signal_mode="both"):
    """Blends two independent 0-100 signals:
      - rank-based: rank_cushion normalized by the program's own capacity
        (as before), through a sigmoid instead of a hard linear clip.
      - score-based: the plain score-vs-cutoff margin (safety_margin),
        through its own sigmoid.
    Averaging the two matters most when known_rank is a fixed value used
    across every program (see add_rank_prediction_columns): the rank
    signal alone is then blind to each program's own bonus formula, which
    is exactly why a program with a favorable formula and a genuinely
    positive score margin could still come back "Reach" from rank alone.
    The score-margin signal fixes that. Sigmoids (rather than a hard
    clip) mean extreme inputs approach but never slam into 0/100, so the
    overall spread leans more forgiving and lands more results in the
    Match range instead of piling up at the extremes.

    signal_mode (2026-07-27, user-facing "Prediction based on" setting in
    the Recommended Picks section -- see add_rank_prediction_columns):
    the rank-cushion signal has a known failure mode where it can
    completely dominate a genuinely positive score margin -- rank_needed
    comes from an aggregate curve that pools every program's cutoff onto
    one scale even though each program can use a different bonus formula,
    and dividing a resulting mismatch by a small program capacity
    amplifies it enough to saturate the sigmoid to ~0 regardless of a
    clearly-clearing score margin (confirmed 2026-07-27 on program 55566:
    capacity 47, +2.60 score margin, but a -1272 rank cushion still drove
    prediction_score down to ~28, "Reach"). Rather than trying to
    algorithmically fix that cross-formula scale-mixing (there's no clean
    fix without per-program formula-normalized rank data this project
    doesn't have), this lets the student pick which signal(s) they trust:
      - "both" (default): the blend above, unchanged.
      - "score": ignore the rank curve entirely, use only the direct
        score-vs-cutoff margin for this exact program's own formula.
      - "rank": ignore the score margin, use only the rank-cushion signal.
    """
    capacity = capacity if capacity and capacity > 0 else 1
    rank_component = 100 * _sigmoid(RANK_CUSHION_STEEPNESS * rank_cushion / capacity)
    score_component = 100 * _sigmoid(SCORE_MARGIN_STEEPNESS * score_margin)
    if signal_mode == "score":
        return score_component
    if signal_mode == "rank":
        return rank_component
    return (rank_component + score_component) / 2


def estimate_new_program_cutoffs(filtered_db):
    """Adds estimated_cutoff and cutoff_estimate_basis for is_new rows
    (has_own_score False for every bac type, per prep_data()) -- there's
    no way to distinguish a genuinely brand-new program from one that's
    simply never filled its seats (status_code only has
    ELIGIBLE_WITH_CUTOFF / ELIGIBLE_NO_CUTOFF / NOT_ELIGIBLE, confirmed by
    checking the actual data), so this is a theorized cutoff from
    comparable programs, not a real one.

    Blends two comparator groups, each the mean orientation_score of
    other (different program_code) rows with a real cutoff:
      - same institution (any specialization) -- captures institution-
        level reputation/location effects.
      - same program_name at other institutions -- captures how
        competitive this specific specialization is nationally.
    Averages whichever of the two groups are non-empty; falls back to
    the track-wide median cutoff if neither comparator group has any
    data (rare -- only for a specialization+institution combination with
    zero comparables anywhere in the track).

    Non-new rows get NaN/None -- there's nothing to estimate for a
    program that already has its own real cutoff."""
    filtered_db = filtered_db.copy()
    scored = filtered_db[filtered_db["has_own_score"]]
    track_median = scored["orientation_score"].median() if not scored.empty else None

    def _estimate(row):
        if not row["is_new"]:
            return pd.Series({"estimated_cutoff": pd.NA, "cutoff_estimate_basis": None})

        same_institution = scored[
            (scored["institution"] == row["institution"]) & (scored["program_code"] != row["program_code"])
        ]["orientation_score"]
        same_specialization = scored[
            (scored["program_name"] == row["program_name"]) & (scored["program_code"] != row["program_code"])
        ]["orientation_score"]

        components = []
        basis_parts = []
        if not same_institution.empty:
            components.append(same_institution.mean())
            basis_parts.append("institution")
        if not same_specialization.empty:
            components.append(same_specialization.mean())
            basis_parts.append("specialization")

        if components:
            return pd.Series({
                "estimated_cutoff": sum(components) / len(components),
                "cutoff_estimate_basis": "+".join(basis_parts),
            })
        if track_median is not None:
            return pd.Series({"estimated_cutoff": track_median, "cutoff_estimate_basis": "track_median_fallback"})
        return pd.Series({"estimated_cutoff": pd.NA, "cutoff_estimate_basis": None})

    estimates = filtered_db.apply(_estimate, axis=1)
    return pd.concat([filtered_db, estimates], axis=1)


def add_rank_prediction_columns(results_df, score_col="effective_score", known_rank=None, signal_mode="both"):
    """Adds estimated_rank, rank_needed, rank_cushion, prediction_score
    (0-100), and prediction_label to results_df.

    signal_mode: passed straight through to compute_prediction_score() --
    "both" (default, blends rank cushion and score margin), "score"
    (ignores the rank curve), or "rank" (ignores the score margin). See
    compute_prediction_score()'s docstring for why this exists.

    The core check, per program: sort every INFO-eligible program by
    cutoff (most competitive first), walk down accumulating seats -- that
    walk is rank_needed(). If the student's rank is numerically smaller
    (better) than a program's rank_needed, they'd have had a seat, since
    orientation admits by rank when raw scores for every candidate aren't
    available (which they never are here -- see the module note above).

    known_rank: an official rank the student actually has (e.g. published
    Ministry results). When given, it's used directly as estimated_rank
    for every program -- no per-program adjustment for how a specific
    program's bonus formula might shift that rank slightly, since
    guessing that shift would just be a second layer of approximation on
    top of an already-approximate curve. When not given, falls back to
    the curve-based estimate from the student's own score for that
    program (score_col).

    prediction_score (see compute_prediction_score()) blends a rank-based
    signal (cushion between rank_needed and the student's rank, normalized
    by the program's own capacity) with a score-based signal (plain
    score-vs-cutoff margin), each through its own sigmoid rather than a
    hard linear clip -- 50 is the coin-flip case on both axes. The
    score-margin signal matters most when known_rank is fixed across
    every program: the rank signal alone is then blind to a specific
    program's own bonus formula, which could otherwise show a positive
    score margin next to a "Reach" verdict.

    Rows with neither a real cutoff nor a theorized one (has_own_score
    False and no estimated_cutoff -- extremely rare, see
    estimate_new_program_cutoffs()) get NA / "No data".

    New programs (is_new True) use estimate_new_program_cutoffs()'s
    theorized cutoff instead of a real one, run through the exact same
    rank/capacity math -- prediction_is_speculative flags these so
    callers can mark them differently (e.g. a distinct icon) rather than
    presenting a guess as equally solid as a real historical prediction.
    """
    results_df = estimate_new_program_cutoffs(results_df)
    rank_curve = build_rank_curve(results_df)

    def _predict(row):
        if row["has_own_score"]:
            cutoff, speculative = row["orientation_score"], False
        elif pd.notna(row.get("estimated_cutoff")):
            cutoff, speculative = row["estimated_cutoff"], True
        else:
            cutoff, speculative = None, False

        if cutoff is None or rank_curve.empty:
            return pd.Series({
                "estimated_rank": pd.NA, "rank_needed": pd.NA, "rank_cushion": pd.NA,
                "prediction_score": pd.NA, "prediction_label": "No data",
                "prediction_is_speculative": False,
            })

        needed = rank_needed(cutoff, rank_curve)
        est_rank = known_rank if known_rank is not None else estimate_rank(row[score_col], rank_curve)
        cushion = needed - est_rank
        capacity = row["capacity_2026"] if pd.notna(row["capacity_2026"]) and row["capacity_2026"] > 0 else 1
        score_margin = row[score_col] - cutoff
        score_0_100 = compute_prediction_score(cushion, capacity, score_margin, signal_mode=signal_mode)
        return pd.Series({
            "estimated_rank": est_rank, "rank_needed": needed, "rank_cushion": cushion,
            "prediction_score": score_0_100, "prediction_label": prediction_label(score_0_100),
            "prediction_is_speculative": speculative,
        })

    predictions = results_df.apply(_predict, axis=1)
    return pd.concat([results_df, predictions], axis=1)


# =====================================================================
# RULE-BASED RECOMMENDER (todo item 6)
# =====================================================================
# Builds a shortlist per admission-chance band (Reach/Match/Safety, straight
# from prediction_label -- see RANK-BASED ADMISSION PREDICTION above) using
# score, marks-derived formula score, rank, and the student's own stated
# preferences. Not ML. Preferences never move a program between bands -- a
# student's declared interest doesn't change whether a program is
# realistically a reach for them.
#
# Two kinds of preference, applied in two different ways:
#   - HARD PRE-FILTERS, applied before banding and before any scoring, that
#     shrink the whole candidate pool: `considered_programs` (only these
#     program_name values are shown at all -- if empty/None, no
#     restriction) and `preferred_governorates` + governorate_mode (only
#     these governorates, or everywhere except them -- see
#     governorate_mode). Both fail *closed*: if the column needed to
#     verify the constraint isn't even available, every row is excluded
#     rather than the filter being silently skipped -- a constraint that
#     can't be verified must not be reported as satisfied. This design
#     (2026-07-27) replaced an earlier version where considered_programs
#     was only a same-band composite-score boost: real usage showed
#     students expect "these are the programs I'm considering" to mean
#     "don't show me anything else", not "nudge these up a little" --
#     the same lesson learned from governorate_mode's own inclusive/
#     exclusive boost-vs-filter redesign just before this one.
#   - COMPOSITE-SCORE INPUTS, that only reorder WITHIN a band (never
#     filter): `preferred_programs` (the student's top picks among
#     whatever considered_programs already narrowed things down to) and
#     `preferred_universities`. Raw preference_score (see below) is
#     normalized onto the same 0-100 scale as prediction_score and
#     blended into a single composite_score used to order picks
#     (2026-07-27, replacing an earlier lexicographic sort-by-preference-
#     then-prediction that let preference fully dominate prediction_score
#     regardless of magnitude). See PREDICTION_WEIGHT_IN_COMPOSITE for the
#     blend ratio.

# Default picks per band -- the 3 reach / 4 match / 3 safety split from
# todo item 7's 10-official-choice plan. Order matters: it's also the
# display order recommend_programs() returns.
RECOMMENDATION_BAND_COUNTS = {"Reach": 3, "Match": 4, "Safety": 3}

# Raw preference weights -- summed into preference_score (shown as-is in
# the UI for transparency), then normalized onto 0-100 for the composite
# blend (see MAX_PREFERENCE_SCORE / PREDICTION_WEIGHT_IN_COMPOSITE below).
# Preferred programs (the student's explicit top picks) get the stronger
# weight; university sits below it. Arbitrary, tune freely -- only their
# relative sizes matter, since they get normalized away regardless of
# scale. considered_programs/preferred_governorates are NOT here -- both
# are hard pre-filters, not preference-score contributors (see above).
PREFERRED_PROGRAM_WEIGHT = 10
UNIVERSITY_MATCH_WEIGHT = 5

# Highest possible raw preference_score, used to normalize it onto 0-100.
MAX_PREFERENCE_SCORE = PREFERRED_PROGRAM_WEIGHT + UNIVERSITY_MATCH_WEIGHT

# How much of the composite ranking score comes from prediction_score
# (admission chance) vs. the normalized preference_score, both on a 0-100
# scale. Kept above 0.5 so raw admission chance stays the dominant signal
# -- preference meaningfully moves the ranking within a band, but
# shouldn't be able to single-handedly outrank a much safer pick within
# that same band. Tune freely (2026-07-27, "blend both into one composite
# score" per explicit user request, replacing the lexicographic sort).
PREDICTION_WEIGHT_IN_COMPOSITE = 0.7


def _composite_score(preference_score, prediction_score):
    normalized_preference = 100 * preference_score / MAX_PREFERENCE_SCORE
    return (
        PREDICTION_WEIGHT_IN_COMPOSITE * prediction_score
        + (1 - PREDICTION_WEIGHT_IN_COMPOSITE) * normalized_preference
    )


def recommend_programs(
    results_df,
    considered_programs=None,
    preferred_programs=None,
    preferred_universities=None,
    preferred_governorates=None,
    governorate_mode="include",
    include_speculative=True,
    band_counts=None,
):
    """Rule-based recommender: shortlists programs per admission-chance
    band using prediction_label (already blends rank cushion and score
    margin, see add_rank_prediction_columns()) plus the student's own
    dropdown-selected preferences, blended into a single composite_score
    used to order picks within each band.

    Deliberately keeps recommendation_band == prediction_label's verdict:
    the composite-score preferences (preferred_programs,
    preferred_universities) can reorder candidates WITHIN a band (a
    preferred Match can surface before a less-preferred Match) but never
    move a program between bands -- a student's stated interest in a
    specific program doesn't make a Reach program a Safety one, it just
    makes it a more attractive Reach pick to actually spend one of their
    limited reach slots on. The hard pre-filters (considered_programs,
    preferred_governorates) are different: they shrink the candidate pool
    up front, before banding and before any scoring, so a band can
    legitimately end up with fewer picks than requested (or none) if the
    filtered pool doesn't have enough -- see band_counts below.

    Within a band, ranking uses composite_score = a weighted blend of
    prediction_score and a normalized preference_score (both 0-100, see
    PREDICTION_WEIGHT_IN_COMPOSITE) -- not a lexicographic sort. This
    matters: preference can shift a pick up or down the order by a
    meaningful amount, but prediction_score (admission chance) stays the
    dominant term, so a strongly preferred pick still can't automatically
    outrank a much safer one in the same band the way a pure
    preference-first sort would.

    considered_programs: a hard pre-filter (NOT a preference_score input),
    matched by exact equality against the `program_name` column -- which
    is also how the geographic bonus groups "same specialization across
    institutions" (see add_geographic_bonus_columns()), so this naturally
    keeps every institution offering a considered program, not just the
    one row the student happened to see. If given a non-empty list, only
    rows whose program_name is in it are considered at all -- "these are
    the only programs I want recommended". If empty/None (the default),
    no restriction -- the full eligible-program menu is considered, same
    as if this preference weren't set. Fails *closed* like
    preferred_governorates below: if `program_name` isn't even available
    to check, every row is excluded rather than the filter being silently
    skipped.

    preferred_programs: a composite-score input (not a filter) -- the
    student's top picks, meant to be a subset of whatever
    considered_programs already narrowed things down to (not enforced by
    this function itself; the caller, app.py, constrains the
    preferred-programs widget's own options to considered_programs).
    Contributes PREFERRED_PROGRAM_WEIGHT to preference_score, same
    matching rule as considered_programs (exact program_name equality).

    preferred_universities: plain (unranked) list matched against the
    `university` column -- contributes UNIVERSITY_MATCH_WEIGHT.

    preferred_governorates + governorate_mode: a hard location pre-filter
    (NOT a preference_score input), matched against
    `institution_governorate` (added by
    add_geographic_bonus_columns()/prep_data()), applied before banding.
      - governorate_mode="include" (default): only rows whose
        institution_governorate is in preferred_governorates are
        considered at all -- "show me only these governorates".
      - governorate_mode="exclude": the opposite -- rows whose
        institution_governorate is in preferred_governorates are dropped,
        every other governorate stays -- "show me anywhere except these".
      Fails *closed*: if institution_governorate isn't even available
      (e.g. data/institution_governorate.csv missing), every row is
      excluded -- a location constraint that can't be verified must not
      be reported as satisfied, whichever direction was asked for.

    include_speculative: whether rows whose prediction came from a
    theorized cutoff rather than real history are eligible at all (see
    estimate_new_program_cutoffs() / add_rank_prediction_columns()'s
    prediction_is_speculative flag). Default True keeps current behavior
    (a theorized cutoff is still run through the same rank/capacity math
    and can be recommended). Set False to only recommend from programs
    with a real historical cutoff -- useful since a theorized cutoff is,
    by definition, a guess from comparable programs, not this program's
    own track record.

    band_counts: how many picks per band (default RECOMMENDATION_BAND_COUNTS,
    the 3/4/3 split from todo item 7's 10-choice plan). If a band has
    fewer real candidates than requested (whether from the hard filters
    above narrowing the pool, or just genuinely few programs in that
    band), returns what's available rather than backfilling from another
    band -- backfilling would quietly change the reach/match/safety risk
    composition the student asked for.

    Rows with no admission-chance verdict at all (prediction_label
    "No data") are excluded -- there's nothing to rank them against."""
    if band_counts is None:
        band_counts = RECOMMENDATION_BAND_COUNTS

    candidates = results_df[results_df["prediction_label"] != "No data"].copy()

    if not include_speculative and "prediction_is_speculative" in candidates.columns:
        candidates = candidates[~candidates["prediction_is_speculative"]]

    if considered_programs:
        has_program_name_col = "program_name" in candidates.columns
        candidates = (
            candidates[candidates["program_name"].isin(considered_programs)]
            if has_program_name_col else candidates.iloc[0:0]
        )

    if preferred_governorates:
        has_governorate_col = "institution_governorate" in candidates.columns
        if not has_governorate_col:
            # Fail closed either direction: if we can't verify a row's
            # governorate at all, we can't certify it satisfies "only
            # these" OR "anywhere except these" -- so no row qualifies,
            # rather than silently skipping the filter and returning the
            # whole unfiltered pool under a location constraint that
            # wouldn't actually be true.
            candidates = candidates.iloc[0:0]
        elif governorate_mode == "exclude":
            candidates = candidates[~candidates["institution_governorate"].isin(preferred_governorates)]
        else:
            candidates = candidates[candidates["institution_governorate"].isin(preferred_governorates)]

    has_program_col = "program_name" in candidates.columns
    if preferred_programs and has_program_col:
        candidates["preferred_match"] = candidates["program_name"].isin(preferred_programs)
    else:
        candidates["preferred_match"] = False

    if preferred_universities and "university" in candidates.columns:
        candidates["university_match"] = candidates["university"].isin(preferred_universities)
    else:
        candidates["university_match"] = False

    candidates["preference_score"] = (
        candidates["preferred_match"].astype(int) * PREFERRED_PROGRAM_WEIGHT
        + candidates["university_match"].astype(int) * UNIVERSITY_MATCH_WEIGHT
    )
    candidates["composite_score"] = _composite_score(candidates["preference_score"], candidates["prediction_score"])

    picks = []
    for band, n in band_counts.items():
        band_rows = candidates[candidates["prediction_label"] == band].sort_values(
            by="composite_score", ascending=False
        )
        picks.append(band_rows.head(n))

    if not picks or all(p.empty for p in picks):
        empty = candidates.iloc[0:0].copy()
        empty["recommendation_band"] = empty.get("prediction_label")
        return empty

    recommended = pd.concat(picks)
    recommended["recommendation_band"] = recommended["prediction_label"]
    return recommended.reset_index(drop=True)


# ---------------------------------------------------------------------------
# SAVED-PROGRAMS PDF EXPORT (app_pages/saved.py) -- turns the student's saved/
# reordered program list into a PDF they can keep or print. Needs fpdf2
# (requirements.txt) plus its optional uharfbuzz dependency for text shaping:
# Arabic letters change glyph form depending on their neighbors and this text
# is right-to-left, neither of which a plain PDF library handles for free.
# fpdf2's set_text_shaping(True) (harfbuzz-backed) does both automatically,
# as long as the *logical* (un-reordered) Unicode string is passed straight
# through -- no manual reshaping/bidi step needed on top of it.
#
# No Arabic-capable font ships in this repo (fpdf2's built-in core fonts are
# Latin-1 only), so this reaches for a system font instead -- Tahoma/Arial
# from Windows Fonts, both confirmed present on this project's machine. If
# neither exists, it fails with a clear error rather than emitting garbled
# text.
# ---------------------------------------------------------------------------

_PDF_FONT_CANDIDATES = ("C:/Windows/Fonts/tahoma.ttf", "C:/Windows/Fonts/arial.ttf")
_PDF_CITY_HIGHLIGHT_RGB = (255, 224, 102)


def _pdf_line(pdf, text, size=10, bold=False):
    pdf.set_font("Body", style="B" if bold else "", size=size)
    pdf.multi_cell(0, 6, text=text, align="L", new_x="LMARGIN", new_y="NEXT")


def export_saved_programs_pdf(programs_df, last_score_year=None):
    """Render `programs_df` -- expected to already be in the caller's chosen
    display order (see saved.py's drag-and-drop reordering) -- as a PDF, one
    block per program: title, institution/university (with any city name
    called out via a highlighted chip line, same city detection as
    ui_cards.py's on-screen highlighting -- see split_city_name_segments()),
    cutoff/score/margin/capacity, and formula. Returns PDF bytes, ready for
    e.g. st.download_button.

    The institution/university line itself is rendered as one plain
    multi_cell() (full RTL handled by fpdf2's text shaping) rather than
    trying to color the city name inline within that line -- doing that
    would mean shaping each colored/uncolored fragment as a separate run,
    which (unlike a browser) fpdf2 has no layout engine to reconcile back
    into one properly-joined, correctly-ordered line. The separate
    highlighted chip line sidesteps that entirely: it's just the matched
    city word(s) on their own, which need no join to anything else."""
    from fpdf import FPDF

    if last_score_year is None:
        last_score_year = LAST_SCORE_YEAR

    font_path = next((p for p in _PDF_FONT_CANDIDATES if Path(p).exists()), None)
    if font_path is None:
        raise RuntimeError(
            "No Arabic-capable TTF font found (looked for Tahoma/Arial under C:/Windows/Fonts) -- "
            "PDF export needs a Unicode font file to render Arabic program/institution names."
        )

    pdf = FPDF()
    pdf.set_text_shaping(True)
    pdf.add_font(family="Body", fname=font_path)
    pdf.add_font(family="Body", style="B", fname=font_path)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    _pdf_line(pdf, "Tawjih -- My Chosen Programs", size=16, bold=True)
    _pdf_line(pdf, f"{len(programs_df)} program(s), in your chosen order.", size=10)
    pdf.ln(4)

    for rank, (_, row) in enumerate(programs_df.iterrows(), start=1):
        _pdf_line(pdf, f"{rank}. {row.get('program_name', '')}", size=13, bold=True)
        _pdf_line(pdf, f"{row.get('institution', '')} -- {row.get('university', '')}", size=10)

        cities = []
        for field in (row.get("institution"), row.get("university")):
            for seg, is_city in split_city_name_segments(field):
                if is_city and seg not in cities:
                    cities.append(seg)
        if cities:
            chip_text = " / ".join(cities)
            pdf.set_font("Body", size=9)
            pdf.set_fill_color(*_PDF_CITY_HIGHLIGHT_RGB)
            pdf.cell(pdf.get_string_width(chip_text) + 4, 6, text=chip_text, fill=True, new_x="LMARGIN", new_y="NEXT")

        cutoff = row.get("orientation_score")
        score_2025 = row.get("score_2025")
        your_score = row.get("effective_score")
        capacity = row.get("capacity_2026")
        cutoff_display = f"{cutoff:.1f}" if pd.notna(cutoff) else "-"
        score_2025_display = f"{score_2025:.1f}" if pd.notna(score_2025) else "-"
        your_score_display = f"{your_score:.1f}" if pd.notna(your_score) else "-"
        capacity_display = "-" if pd.isna(capacity) else str(int(capacity))
        _pdf_line(
            pdf,
            f"Code: {row.get('program_code', '')}  |  {last_score_year} cutoff: {cutoff_display}  |  "
            f"{last_score_year} score: {score_2025_display}  |  Your score: {your_score_display}  |  "
            f"Capacity: {capacity_display}",
            size=10,
        )
        _pdf_line(pdf, f"Formula: {row.get('formula_clean', 'FG')}", size=10)
        pdf.ln(4)

    return bytes(pdf.output())
