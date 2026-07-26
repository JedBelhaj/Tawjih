import streamlit as st
import pandas as pd
import re
from pathlib import Path

# =====================================================================
# 1. PAGE CONFIGURATION & GLOBAL STYLE
# =====================================================================
st.set_page_config(
    page_title="Tawjih Bac Info Tester",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .stApp { background: linear-gradient(180deg,#0e1117 0%,#0e1117 100%); }
    .hero-banner {
        background: linear-gradient(120deg,#1e3a8a 0%,#2563eb 45%,#0891b2 100%);
        padding: 1.6rem 2rem; border-radius: 18px; margin-bottom: 1.2rem;
        box-shadow: 0 6px 24px rgba(0,0,0,0.25);
    }
    .hero-banner h1 { color:white; margin-bottom:0.2rem; font-size:1.9rem; }
    .hero-banner p { color:#dbeafe; margin:0; font-size:0.98rem; }
    .fg-card {
        background: rgba(37,99,235,0.10); border:1px solid rgba(37,99,235,0.35);
        border-radius:16px; padding:1rem 1.3rem;
    }
    .formula-pill {
        display:inline-block; background:rgba(8,145,178,0.15); color:#67e8f9;
        border:1px solid rgba(8,145,178,0.4); border-radius:999px; padding:0.25rem 0.9rem;
        font-family: monospace; font-size:0.92rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero-banner">
        <h1>🎓 Tawjih — Bac Info Testing Table</h1>
        <p>Internal testing UI for a single Bac Info (علوم الإعلامية) student: enter marks,
        see every eligible program with its cutoff and your safety margin.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

PROJECT_ROOT = Path(__file__).resolve().parent

# File Finders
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


# =====================================================================
# 2. DATA LOADING & PREPARATION
# =====================================================================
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


@st.cache_data
def load_datasets():
    master_df = pd.read_csv(MASTER_DB_FILE, encoding="utf-8-sig") if MASTER_DB_FILE else None
    formulas_df = pd.read_csv(FORMULAS_FILE, encoding="utf-8-sig") if FORMULAS_FILE else None
    legend_df = pd.read_csv(LEGEND_FILE, encoding="utf-8-sig") if LEGEND_FILE else None
    if master_df is not None and "university" in master_df.columns:
        master_df["university"] = master_df["university"].apply(normalize_university)
    return master_df, formulas_df, legend_df

app_db_raw, formulas_raw, legend_raw = load_datasets()

if app_db_raw is None:
    st.error("❌ Missing Master Database File! Could not find `tawjih_2026_master_database.csv` or `master_db.csv`.")
    st.stop()


# Subject metadata (native name + label) — fallback table plus anything
# extra found in subject_legend.csv.
SUBJECT_META = {
    "MG":      {"native": "المعدل النهائي للباكالوريا", "label": "General Average (MG)"},
    "M":       {"native": "رياضيات", "label": "Mathematics"},
    "Algo":    {"native": "الخوارزميات والبرمجة", "label": "Algorithms"},
    "SP":      {"native": "علوم فيزيائية", "label": "Physics"},
    "STI":     {"native": "أنظمة وتكنولوجيات المعلوماتية", "label": "Information Systems & Tech."},
    "F":       {"native": "فرنسية", "label": "French"},
    "Ang":     {"native": "انڨليزية", "label": "English"},
}

if legend_raw is not None:
    for _, row in legend_raw.iterrows():
        code = str(row.get("subject_code", "")).strip()
        if code and code not in SUBJECT_META:
            name = str(row.get("subject_name", code)).strip()
            SUBJECT_META[code] = {"native": name, "label": name}

BAC_CONFIG = {
    "code": "INFO",
    "label_ar": "علوم الإعلامية",
    "label_en": "Computer Science (INFO)",
    "terms": [("MG", 4.0), ("M", 1.5), ("Algo", 1.5), ("SP", 0.5), ("STI", 0.5), ("F", 1.0), ("Ang", 1.0)],
}

# The user's own real bac marks — the app always boots up pre-filled with
# these so it doesn't need to be re-entered every session.
DEFAULT_MAIN_MARKS = {
    "MG": 9.16, "M": 7.25, "Algo": 8.5, "SP": 3.75, "STI": 10.4, "F": 8.0, "Ang": 15.0,
}

DEFAULT_CONTROL_MARKS = {
    "MG": 10.0, "M": 8.0, "Algo": 9.16, "SP": 3.75, "STI": 12.65, "F": 6.25, "Ang": 17.5,
}

# Full mark set (all subject codes referenced by any program formula), used
# to backfill formula variables the INFO track itself doesn't collect —
# e.g. an ECO-track bonus formula referencing Arabic. Defaulted to a neutral
# 10.0 since these don't belong to this student's actual bac track.
OTHER_SUBJECT_DEFAULTS = {
    "A": 10.0, "PH": 10.0, "EP": 10.0, "HG": 10.0, "SVT": 10.0,
    "SB": 10.0, "TE": 10.0, "Ec": 10.0, "Ge": 10.0, "SpSport": 10.0,
}


def formula_string(terms):
    parts = [f"{coef:g}×{code}" for code, coef in terms]
    return "FG = " + " + ".join(parts)


def prep_data(app_db, formulas_df, selected_bac_code):
    # Filter eligible programs for the selected bac code
    if app_db["is_eligible"].dtype == object:
        eligible_mask = app_db["is_eligible"].astype(str).str.lower().isin(["true", "1", "yes"])
    else:
        eligible_mask = app_db["is_eligible"] == True

    if "bac_code" in app_db.columns:
        filtered_db = app_db[(app_db["bac_code"].astype(str).str.upper() == selected_bac_code) & eligible_mask].copy()
    else:
        filtered_db = app_db[(app_db["bac_type"] == BAC_CONFIG["label_ar"]) & eligible_mask].copy()

    if filtered_db.empty:
        return filtered_db

    filtered_db["program_code_3digit"] = filtered_db["program_code"].astype(str).str[-3:].str.strip().str.zfill(3)

    # Enrich / Merge formulas from formulas.csv if available
    if formulas_df is not None and not formulas_df.empty:
        f_df = formulas_df.copy()
        bac_col = "bac_code" if "bac_code" in f_df.columns else "bac_type"
        f_df["bac_match"] = f_df[bac_col].astype(str).str.upper().str.strip()
        f_df["code_3d"] = f_df["program_code_3digit"].astype(str).str.strip().str.zfill(3)

        sub_f = f_df[f_df["bac_match"] == selected_bac_code][["code_3d", "formula"]].drop_duplicates(subset=["code_3d"])

        filtered_db = filtered_db.merge(sub_f, left_on="program_code_3digit", right_on="code_3d", how="left")

        if "formula" in filtered_db.columns:
            filtered_db["formula_clean"] = filtered_db["formula"].fillna(filtered_db.get("formula_clean", "FG"))
            filtered_db.drop(columns=["formula", "code_3d"], errors="ignore", inplace=True)

    filtered_db["formula_clean"] = filtered_db["formula_clean"].fillna("FG")
    filtered_db["formula_clean"] = filtered_db["formula_clean"].apply(
        lambda x: "FG" if str(x).strip() in ["", "nan", "None"] else str(x).strip()
    )

    if "status_code" in filtered_db.columns:
        filtered_db["is_new"] = filtered_db["status_code"] == "ELIGIBLE_NO_CUTOFF"
    else:
        filtered_db["is_new"] = filtered_db["orientation_score"].fillna(0) <= 0

    return filtered_db


# =====================================================================
# 3. MARKS INPUT & FG SCORE CALCULATOR
# =====================================================================
st.subheader(f"📊 Your Marks — {BAC_CONFIG['label_en']}")
st.caption("Formula for this track:")
st.markdown(f'<span class="formula-pill">{formula_string(BAC_CONFIG["terms"])}</span>', unsafe_allow_html=True)

sat_control_session = st.toggle(
    "📝 I sat for the control / makeup session",
    value=True,
    key="global_control_toggle",
)

active_codes = [code for code, _ in BAC_CONFIG["terms"]]
user_marks = {}

n_cols = 4
cols = st.columns(n_cols)

for i, code in enumerate(active_codes):
    meta = SUBJECT_META.get(code, {"native": code, "label": code})
    default_main = DEFAULT_MAIN_MARKS.get(code, 10.0)
    default_control = DEFAULT_CONTROL_MARKS.get(code, default_main)

    with cols[i % n_cols]:
        with st.container(border=True):
            st.markdown(f"**{meta['label']}**  \n{meta['native']}")
            if sat_control_session:
                main_val = st.number_input(
                    "Main", min_value=0.0, max_value=20.0,
                    value=float(default_main), step=0.25, key=f"{code}_main",
                )
                control_val = st.number_input(
                    "Control", min_value=0.0, max_value=20.0,
                    value=float(default_control), step=0.25, key=f"{code}_ctrl",
                )
            else:
                main_val = st.number_input(
                    "Mark", min_value=0.0, max_value=20.0,
                    value=float(default_main), step=0.25, key=f"{code}_main",
                )
                control_val = None
        user_marks[code] = (main_val, control_val)


def calculate_final_mark(main, control=None):
    return main if control is None else (2 * main + control) / 3


calculated_marks = {sub: calculate_final_mark(*marks) for sub, marks in user_marks.items()}
FG = sum(coef * calculated_marks[code] for code, coef in BAC_CONFIG["terms"])

# Prepare variable dictionary for dynamic program formula parsing
eval_variables = {
    "FG": FG, "fg": FG,
    "MG": FG, "Mg": FG, "mg": FG,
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

# Subject alias handling (formula_clean uses abbreviations that don't match SUBJECT_META codes)
eval_variables.setdefault("Info", eval_variables["STI"])
eval_variables.setdefault("INFO", eval_variables["STI"])
eval_variables.setdefault("AR", eval_variables["A"])
eval_variables.setdefault("FR", eval_variables["F"])
eval_variables.setdefault("GEST", eval_variables["Ge"])
eval_variables.setdefault("ECO", eval_variables["Ec"])
eval_variables.setdefault("Inf", eval_variables["Info"])
eval_variables.setdefault("Spt", eval_variables["SpSport"])


def parse_and_eval_formula(formula, variables):
    if pd.isna(formula) or not str(formula).strip():
        return variables.get("FG", None)

    f_str = str(formula).strip()
    f_str = f_str.replace("Sp-sport", "SpSport").replace("SP-SPORT", "SpSport")
    f_str = re.sub(r'(\d+(?:\.\d+)?)([a-zA-Z]+)', r'\1*\2', f_str)
    f_str = f_str.replace("|", ",")

    try:
        res = eval(f_str, {"__builtins__": {}}, variables)
        return float(res)
    except Exception:
        return variables.get("FG", None)


results_df = prep_data(app_db_raw, formulas_raw, BAC_CODE)

if results_df is not None and not results_df.empty:
    results_df["T_score"] = results_df["formula_clean"].apply(lambda f: parse_and_eval_formula(f, eval_variables))
    results_df["safety_margin"] = results_df["T_score"] - results_df["orientation_score"]
    results_df.loc[results_df["is_new"], "safety_margin"] = pd.NA

st.markdown('<div class="fg-card">', unsafe_allow_html=True)
fg_col1, fg_col2 = st.columns([1, 2])
with fg_col1:
    st.metric(label="🧮 Your Global Formula Score (FG)", value=f"{FG:.2f} / 20")
with fg_col2:
    st.caption("Active formula:")
    st.markdown(f'<span class="formula-pill">{formula_string(BAC_CONFIG["terms"])}</span>', unsafe_allow_html=True)
st.markdown("</div>", unsafe_allow_html=True)

st.markdown("---")


# =====================================================================
# 4. ALL ELIGIBLE PROGRAMS TABLE
# =====================================================================
if results_df is None or results_df.empty:
    st.info(f"No eligible programs found in database for Bac track **{BAC_CODE}**.")
    st.stop()

st.subheader(f"📋 All Eligible Programs — {BAC_CONFIG['label_en']} ({len(results_df)})")
st.caption(
    "Every program the database marks eligible for Bac Info, sorted by safety margin "
    "(your score minus last year's cutoff). Positive = you'd have cleared it in 2025; "
    "negative = you'd have missed it. 🆕 = no prior cutoff to compare against."
)

table_cols = {
    "program_code": "Code",
    "program_name": "Program Name",
    "institution": "Institution",
    "university": "University",
    "capacity_2026": "Capacity",
    "formula_clean": "Formula",
    "orientation_score": f"{LAST_SCORE_YEAR} Cutoff Score",
    "T_score": "Your Score",
    "safety_margin": "Safety Margin",
    "has_geographic_bonus": "Geo Bonus 7%",
    "requires_prereq_test": "Prereq Test",
    "has_special_conditions": "Special Conditions",
}

table_df = results_df.dropna(subset=["T_score"]).copy()
view = table_df[list(table_cols.keys()) + ["is_new"]].rename(columns=table_cols)
view = view.sort_values(by="Safety Margin", ascending=False, na_position="last").reset_index(drop=True)

view[f"{LAST_SCORE_YEAR} Cutoff Score"] = view.apply(
    lambda r: "🆕 NEW" if r["is_new"] else f"{r[f'{LAST_SCORE_YEAR} Cutoff Score']:.2f}", axis=1
)
view["Safety Margin"] = view.apply(
    lambda r: "—" if r["is_new"] else f"{r['Safety Margin']:+.2f}", axis=1
)
view["Program Name"] = view.apply(
    lambda r: ("🆕 " if r["is_new"] else "") + str(r["Program Name"]), axis=1
)
view["Capacity"] = view["Capacity"].fillna(0).astype(int).astype(str).replace("0", "?")


def to_yes_no(val):
    if pd.isna(val):
        return "?"
    is_yes = val if isinstance(val, bool) else ("نعم" in str(val).lower() or "true" in str(val).lower())
    return "Yes" if is_yes else "No"


view["Geo Bonus 7%"] = view["Geo Bonus 7%"].apply(to_yes_no)
view["Prereq Test"] = view["Prereq Test"].apply(to_yes_no)
view["Special Conditions"] = view["Special Conditions"].apply(to_yes_no)
view = view.drop(columns=["is_new"])


def style_margin_cells(val):
    try:
        clean_val = float(str(val).replace('+', '').strip())
        return "color: #2ebd59; font-weight: bold;" if clean_val >= 0 else "color: #ff4b4b; font-weight: bold;"
    except Exception:
        return ""


styled_view = view.style.format({"Your Score": "{:.2f}"}).map(style_margin_cells, subset=["Safety Margin"])

st.dataframe(styled_view, use_container_width=True, hide_index=True, height=700)
