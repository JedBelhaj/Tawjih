import streamlit as st
import pandas as pd
import re
from pathlib import Path

# =====================================================================
# 1. PAGE CONFIGURATION & GLOBAL STYLE
# =====================================================================
st.set_page_config(
    page_title="Tawjih Guidance Dashboard 2026",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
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
    .subject-card {
        border:1px solid rgba(255,255,255,0.08); border-left:3px solid rgba(8,145,178,0.55);
        border-radius:14px; padding:0.7rem 0.9rem; background: rgba(255,255,255,0.03);
        margin-bottom:0.6rem; transition: background 0.15s ease, border-color 0.15s ease;
    }
    .subject-card:hover {
        background: rgba(255,255,255,0.06); border-left-color:#67e8f9;
    }
    .formula-pill {
        display:inline-block; background:rgba(8,145,178,0.15); color:#67e8f9;
        border:1px solid rgba(8,145,178,0.4); border-radius:999px; padding:0.25rem 0.9rem;
        font-family: monospace; font-size:0.92rem;
    }
    .section-heading {
        font-size:1.02rem; font-weight:700; margin:0.2rem 0 0.6rem 0;
        border-bottom:2px solid rgba(37,99,235,0.35); padding-bottom:0.3rem;
    }
    .status-badge {
        display:inline-block; border-radius:999px; padding:0.15rem 0.7rem;
        font-size:0.85rem; font-weight:600;
    }
    .status-badge.yes { background:rgba(46,189,89,0.15); color:#2ebd59; border:1px solid rgba(46,189,89,0.4); }
    .status-badge.no { background:rgba(255,75,75,0.12); color:#ff6b6b; border:1px solid rgba(255,75,75,0.35); }
    .status-badge.neutral { background:rgba(255,255,255,0.06); color:#9ca3af; border:1px solid rgba(255,255,255,0.15); }
    .new-badge {
        display:inline-block; background:rgba(8,145,178,0.18); color:#67e8f9;
        border:1px solid rgba(8,145,178,0.45); border-radius:999px;
        padding:0.15rem 0.7rem; font-size:0.8rem; font-weight:700; margin-left:0.4rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero-banner">
        <h1>🎓 Tunisian Baccalaureate Tawjih Explorer 2026</h1>
        <p>Pick your bac track, enter your marks, and discover eligible university programs instantly.
        Powered by standardized formula maps and master orientation data.</p>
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
    st.error(f"❌ Missing Master Database File! Could not find `tawjih_2026_master_database.csv` or `master_db.csv`.")
    st.stop()


# Build fallback subject metadata dictionary from legend CSV if available
SUBJECT_META = {
    "MG":      {"native": "المعدل النهائي للباكالوريا", "label": "General Average (MG)"},
    "M":       {"native": "رياضيات", "label": "Mathematics"},
    "Algo":    {"native": "الخوارزميات والبرمجة", "label": "Algorithms"},
    "SP":      {"native": "علوم فيزيائية", "label": "Physics"},
    "STI":     {"native": "أنظمة وتكنولوجيات المعلوماتية", "label": "Information Systems & Tech."},
    "F":       {"native": "فرنسية", "label": "French"},
    "Ang":     {"native": "انڨليزية", "label": "English"},
    "A":       {"native": "عربية", "label": "Arabic"},
    "PH":      {"native": "فلسفة", "label": "Philosophy"},
    "HG":      {"native": "تاريخ وجغرافيا", "label": "History-Geography"},
    "EP":      {"native": "تربية بدنية", "label": "Physical Education"},
    "SB":      {"native": "العلوم البيولوجية", "label": "Biology"},
    "TE":      {"native": "التكنولوجيا", "label": "Technology"},
    "Ec":      {"native": "الاقتصاد", "label": "Economics"},
    "Ge":      {"native": "التصرف", "label": "Management"},
    "SVT":     {"native": "علوم الحياة والأرض", "label": "Life & Earth Sciences"},
    "SpSport": {"native": "اختصاص رياضي", "label": "Sport Specialty"},
}

if legend_raw is not None:
    for _, row in legend_raw.iterrows():
        code = str(row.get("subject_code", "")).strip()
        if code and code not in SUBJECT_META:
            name = str(row.get("subject_name", code)).strip()
            SUBJECT_META[code] = {"native": name, "label": name}

BAC_CONFIGS = {
    "INFO": {
        "code": "INFO",
        "label_ar": "علوم الإعلامية",
        "label_en": "Computer Science (INFO)",
        "terms": [("MG", 4.0), ("M", 1.5), ("Algo", 1.5), ("SP", 0.5), ("STI", 0.5), ("F", 1.0), ("Ang", 1.0)],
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
        "label_ar": "اقتصاد وتصرف",
        "label_en": "Economics & Management (ECO)",
        "terms": [("MG", 4.0), ("Ec", 1.5), ("Ge", 1.5), ("M", 0.5), ("HG", 0.5), ("F", 1.0), ("Ang", 1.0)],
    },
    "LET": {
        "code": "LET",
        "label_ar": "الآداب",
        "label_en": "Humanities (LET)",
        "terms": [("MG", 4.0), ("A", 1.5), ("PH", 1.5), ("HG", 1.0), ("F", 1.0), ("Ang", 1.0)],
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
        "terms": [("MG", 4.0), ("SB", 1.5), ("SpSport", 1.0), ("EP", 0.5), ("SP", 0.5), ("PH", 0.5), ("F", 1.0), ("Ang", 1.0)],
    },
}

# Defaults below for MG/M/Algo/SP/STI/F/Ang (the INFO track's terms) are the
# user's own actual bac marks, so the INFO form is pre-filled and doesn't
# need to be re-entered every time.
DEFAULT_MAIN_MARKS = {
    "MG": 9.16, "M": 7.25, "Algo": 8.5, "SP": 3.75, "STI": 10.4, "F": 8.0,
    "Ang": 15.0, "A": 10.0, "PH": 10.0, "EP": 15.0, "HG": 10.0, "SVT": 10.0,
    "SB": 10.0, "TE": 10.0, "Ec": 10.0, "Ge": 10.0, "SpSport": 12.0,
}

DEFAULT_CONTROL_MARKS = {
    "MG": 10.0, "M": 8.0, "Algo": 9.16, "SP": 3.75, "STI": 12.65, "F": 6.25, "Ang": 17.5,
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

    # Match bac_code directly or fallback to bac_type match
    if "bac_code" in app_db.columns:
        filtered_db = app_db[(app_db["bac_code"].astype(str).str.upper() == selected_bac_code) & eligible_mask].copy()
    else:
        target_ar = BAC_CONFIGS.get(selected_bac_code, {}).get("label_ar", "")
        filtered_db = app_db[(app_db["bac_type"] == target_ar) & eligible_mask].copy()

    if filtered_db.empty:
        return filtered_db

    filtered_db["program_code_3digit"] = filtered_db["program_code"].astype(str).str[-3:].str.strip().str.zfill(3)

    # Enrich / Merge formulas from formulas.csv if available
    if formulas_df is not None and not formulas_df.empty:
        f_df = formulas_df.copy()
        bac_col = "bac_code" if "bac_code" in f_df.columns else "bac_type"
        f_df["bac_match"] = f_df[bac_col].astype(str).str.upper().str.strip()
        f_df["code_3d"] = f_df["program_code_3digit"].astype(str).str.strip().str.zfill(3)

        # Subset for current bac
        sub_f = f_df[f_df["bac_match"] == selected_bac_code][["code_3d", "formula"]].drop_duplicates(subset=["code_3d"])
        
        filtered_db = filtered_db.merge(sub_f, left_on="program_code_3digit", right_on="code_3d", how="left")
        
        # Override missing formula_clean with formulas.csv formula
        if "formula" in filtered_db.columns:
            filtered_db["formula_clean"] = filtered_db["formula"].fillna(filtered_db.get("formula_clean", "FG"))
            filtered_db.drop(columns=["formula", "code_3d"], errors="ignore", inplace=True)

    # Standardize formula_clean default
    filtered_db["formula_clean"] = filtered_db["formula_clean"].fillna("FG")
    filtered_db["formula_clean"] = filtered_db["formula_clean"].apply(
        lambda x: "FG" if str(x).strip() in ["", "nan", "None"] else str(x).strip()
    )

    # Classify new programs
    if "status_code" in filtered_db.columns:
        filtered_db["is_new"] = filtered_db["status_code"] == "ELIGIBLE_NO_CUTOFF"
    else:
        filtered_db["is_new"] = filtered_db["orientation_score"].fillna(0) <= 0

    return filtered_db


# =====================================================================
# 3. SIDEBAR — BAC CODE SELECTOR
# =====================================================================
with st.sidebar:
    st.header("🎓 Track Selection")
    
    # Available Bac Codes from Master DB or fallback to full config keys
    if "bac_code" in app_db_raw.columns:
        available_codes = [c.upper() for c in app_db_raw["bac_code"].dropna().unique() if c.upper() in BAC_CONFIGS]
    else:
        available_codes = list(BAC_CONFIGS.keys())

    if not available_codes:
        available_codes = list(BAC_CONFIGS.keys())

    if "INFO" in available_codes:
        available_codes = ["INFO"] + [c for c in available_codes if c != "INFO"]

    selected_bac_code = st.selectbox(
        "Select Baccalaureate Track",
        options=available_codes,
        format_func=lambda c: f"{c} - {BAC_CONFIGS[c]['label_ar']} ({BAC_CONFIGS[c]['label_en']})",
        index=0,
        key="bac_code_select",
    )

    bac_config = BAC_CONFIGS[selected_bac_code]

    # University/Institution/Program filters are only valid for the track
    # they were built against — drop stale selections when the track changes
    # instead of leaving them silently mismatched against the new options.
    if st.session_state.get("_prev_bac_code") != selected_bac_code:
        for key in ["university_filter", "institution_filter", "program_filter"]:
            st.session_state.pop(key, None)
        st.session_state["_prev_bac_code"] = selected_bac_code

    st.success(f" Track: **{bac_config['label_en']}**")
    st.caption("FG formula for this track:")
    st.markdown(f'<span class="formula-pill">{formula_string(bac_config["terms"])}</span>', unsafe_allow_html=True)
    st.markdown("---")


# =====================================================================
# 4. MARKS INPUT & FG SCORE CALCULATOR
# =====================================================================
st.subheader(f"📊 Your Marks — {bac_config['label_en']}")

sat_control_session = st.toggle(
    "📝 I sat for the control / makeup session",
    value=True,
    key="global_control_toggle",
)

active_codes = [code for code, _ in bac_config["terms"]]
user_marks = {}

n_cols = 2
cols = st.columns(n_cols)

for i, code in enumerate(active_codes):
    meta = SUBJECT_META.get(code, {"native": code, "label": code})
    default_main = DEFAULT_MAIN_MARKS.get(code, 10.0)
    default_control = DEFAULT_CONTROL_MARKS.get(code, default_main)

    with cols[i % n_cols]:
        with st.container(border=True):
            st.markdown(f"**{meta['label']}** &nbsp;·&nbsp; {meta['native']}")
            if sat_control_session:
                mark_col1, mark_col2 = st.columns(2)
                with mark_col1:
                    main_val = st.number_input(
                        "Main", min_value=0.0, max_value=20.0,
                        value=float(default_main), step=0.25, key=f"{code}_main",
                    )
                with mark_col2:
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
FG = sum(coef * calculated_marks[code] for code, coef in bac_config["terms"])

# Prepare variable dictionary for dynamic program formula parsing
eval_variables = {
    "FG": FG, "fg": FG,
    "MG": FG, "Mg": FG, "mg": FG,
    "max": max, "MAX": max, "Max": max
}

for k, v in calculated_marks.items():
    eval_variables[k] = v
    eval_variables[k.upper()] = v
    eval_variables[k.lower()] = v

# Many programs' formulas award bonus points for a subject the selected bac
# track doesn't collect a mark for at all (e.g. an ECO-track formula using
# Arabic). Fall back to the standard default mark for those so the formula
# still evaluates instead of raising NameError and silently collapsing to FG.
for code, default_val in DEFAULT_MAIN_MARKS.items():
    if code not in calculated_marks:
        eval_variables.setdefault(code, default_val)
        eval_variables.setdefault(code.upper(), default_val)
        eval_variables.setdefault(code.lower(), default_val)

# Subject alias handling (formula_clean uses abbreviations that don't match SUBJECT_META codes)
if "STI" in eval_variables:
    eval_variables.setdefault("Info", eval_variables["STI"])
    eval_variables.setdefault("INFO", eval_variables["STI"])
elif "Algo" in eval_variables:
    eval_variables.setdefault("Info", eval_variables["Algo"])
    eval_variables.setdefault("INFO", eval_variables["Algo"])

if "A" in eval_variables:
    eval_variables.setdefault("AR", eval_variables["A"])
if "F" in eval_variables:
    eval_variables.setdefault("FR", eval_variables["F"])
if "Ge" in eval_variables:
    eval_variables.setdefault("GEST", eval_variables["Ge"])
if "Ec" in eval_variables:
    eval_variables.setdefault("ECO", eval_variables["Ec"])
if "Info" in eval_variables:
    eval_variables.setdefault("Inf", eval_variables["Info"])
if "SpSport" in eval_variables:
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


results_df = prep_data(app_db_raw, formulas_raw, selected_bac_code)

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
    st.markdown(f'<span class="formula-pill">{formula_string(bac_config["terms"])}</span>', unsafe_allow_html=True)
st.markdown("</div>", unsafe_allow_html=True)

st.markdown("---")


# =====================================================================
# 5. SEARCH & FILTER TAB
# =====================================================================
if results_df is None or results_df.empty:
    st.info(f"No eligible programs found in database for Bac track **{selected_bac_code}**.")
    st.stop()

tab_search, tab_detail = st.tabs(["🔍 Search Programs", "📄 Program Fiche Details"])

with tab_search:
    st.subheader("🔍 Filter Programs")
    st.caption(
        "**Reach** = programs whose last cutoff was above your score by up to this many points. "
        "**Safety** = programs whose last cutoff was below your score by up to this many points."
    )

    reset_clicked = st.button("↺ Reset Filters")
    if reset_clicked:
        for key in [
            "above_input", "below_input", "keyword_input", "id_input",
            "university_filter", "institution_filter", "program_filter",
            "sort_col", "sort_dir", "status_filter"
        ]:
            st.session_state.pop(key, None)
        st.rerun()

    col_id, col_kw = st.columns([1, 2])
    with col_id:
        id_input = st.text_input("Program Code (ID)", value="", placeholder="e.g. 11566 or 566", key="id_input")
    with col_kw:
        keyword_input = st.text_input("Keyword Search", value="", placeholder="e.g. 'INSAT', 'تونس', 'إعلامية'", key="keyword_input")

    col_above, col_below = st.columns(2)
    with col_above:
        above_input = st.number_input(
            "Max points ABOVE your score (Reach) — 0 = unlimited",
            min_value=0, max_value=50, value=10, key="above_input", disabled=bool(id_input)
        )
    with col_below:
        below_input = st.number_input(
            "Max points BELOW your score (Safety) — 0 = unlimited",
            min_value=0, max_value=100, value=25, key="below_input", disabled=bool(id_input)
        )

    base = results_df.dropna(subset=["T_score"]).copy()

    if id_input:
        df_search = base[base["program_code"].astype(str).str.contains(id_input, case=False, na=False)]
    else:
        df_established = base[~base["is_new"]]
        df_new = base[base["is_new"]]

        if above_input > 0:
            df_established = df_established[df_established["orientation_score"] <= df_established["T_score"] + above_input]
        if below_input > 0:
            df_established = df_established[df_established["orientation_score"] >= df_established["T_score"] - below_input]

        df_search = pd.concat([df_established, df_new])

    if keyword_input:
        mask = pd.Series(False, index=df_search.index)
        for col in df_search.columns:
            mask |= df_search[col].astype(str).str.contains(keyword_input, case=False, na=False, regex=False)
        df_search = df_search[mask]

    program_status_filter = st.multiselect(
        "Program status",
        options=["New (no prior cutoff)", "Established"],
        default=["New (no prior cutoff)", "Established"],
        key="status_filter",
    )

    if not program_status_filter:
        df_search = df_search.iloc[0:0]
    else:
        show_new = "New (no prior cutoff)" in program_status_filter
        show_established = "Established" in program_status_filter
        if show_new and not show_established:
            df_search = df_search[df_search["is_new"]]
        elif show_established and not show_new:
            df_search = df_search[~df_search["is_new"]]

    st.markdown("---")
    st.subheader("🎛️ Refine Selection")

    col_r1, col_r2, col_r3 = st.columns(3)
    with col_r1:
        university_options = sorted(df_search["university"].dropna().unique())
        selected_universities = st.multiselect("University", university_options, default=[], key="university_filter")

    df_refine = df_search[df_search["university"].isin(selected_universities)] if selected_universities else df_search

    with col_r2:
        institution_options = sorted(df_refine["institution"].dropna().unique())
        selected_institutions = st.multiselect("Institution", institution_options, default=[], key="institution_filter")

    df_refine = df_refine[df_refine["institution"].isin(selected_institutions)] if selected_institutions else df_refine

    with col_r3:
        program_options = sorted(df_refine["program_name"].dropna().unique())
        selected_programs = st.multiselect("Program Name", program_options, default=[], key="program_filter")

    df_display = df_refine[df_refine["program_name"].isin(selected_programs)] if selected_programs else df_refine

    st.markdown("---")
    st.subheader(f"📋 Results ({len(df_display)})")

    if df_display.empty:
        st.info("No programs match your active filters.")
        st.stop()

    col_sort1, col_sort2 = st.columns([2, 1])
    with col_sort1:
        sort_col = st.selectbox(
            "Sort by",
            options=["Safety Margin", "Your Score", f"{LAST_SCORE_YEAR} Cutoff Score", "Program Name", "Capacity"],
            index=0,
            key="sort_col",
        )
    with col_sort2:
        sort_dir = st.radio("Order", options=["Descending", "Ascending"], horizontal=True, key="sort_dir")

    table_cols = {
        "program_code": "Code",
        "program_name": "Program Name",
        "institution": "Institution",
        "capacity_2026": "Capacity",
        "formula_clean": "Formula",
        "orientation_score": f"{LAST_SCORE_YEAR} Cutoff Score",
        "T_score": "Your Score",
        "safety_margin": "Safety Margin",
    }

    master_view = df_display[list(table_cols.keys()) + ["is_new"]].rename(columns=table_cols)
    master_view = master_view.sort_values(by=sort_col, ascending=(sort_dir == "Ascending")).reset_index(drop=True)

    master_view[f"{LAST_SCORE_YEAR} Cutoff Score"] = master_view.apply(
        lambda r: "🆕 NEW" if r["is_new"] else f"{r[f'{LAST_SCORE_YEAR} Cutoff Score']:.2f}", axis=1
    )
    master_view["Safety Margin"] = master_view.apply(
        lambda r: "—" if r["is_new"] else f"{r['Safety Margin']:+.2f}", axis=1
    )
    master_view["Program Name"] = master_view.apply(
        lambda r: ("🆕 " if r["is_new"] else "") + str(r["Program Name"]), axis=1
    )
    master_view["Capacity"] = master_view["Capacity"].fillna(0).astype(int).astype(str).replace("0", "?")
    master_view = master_view.drop(columns=["is_new"])

    def style_margin_cells(val):
        try:
            clean_val = float(str(val).replace('+', '').strip())
            return "color: #2ebd59; font-weight: bold;" if clean_val >= 0 else "color: #ff4b4b; font-weight: bold;"
        except Exception:
            return ""

    styled_master = master_view.style.format({
        "Your Score": "{:.2f}",
    }).map(style_margin_cells, subset=["Safety Margin"])

    st.markdown("💡 *Click any row below to load its full details in the inspection tab.*")

    grid_response = st.dataframe(
        styled_master,
        use_container_width=True,
        hide_index=True,
        selection_mode="single-row",
        on_select="rerun",
    )

    selected_rows = grid_response.get("selection", {}).get("rows", [])

    if selected_rows:
        selected_code = master_view.iloc[selected_rows[0]]["Code"]
        prog = df_display[df_display["program_code"].astype(str) == str(selected_code)].iloc[0]
        st.session_state["_selected_program_code"] = str(selected_code)
    elif "_selected_program_code" in st.session_state and (
        df_display["program_code"].astype(str) == st.session_state["_selected_program_code"]
    ).any():
        prog = df_display[df_display["program_code"].astype(str) == st.session_state["_selected_program_code"]].iloc[0]
    else:
        prog = master_view.iloc[0]
        prog = df_display[df_display["program_code"].astype(str) == str(prog["Code"])].iloc[0]


# =====================================================================
# 6. DETAILED PROGRAM FICHE INSPECTOR TAB
# =====================================================================
with tab_detail:
    st.subheader("📄 Program Fiche Details")

    with st.container(border=True):
        new_badge = '<span class="new-badge">🆕 NEW PROGRAM</span>' if bool(prog.get("is_new")) else ""
        st.markdown(f"### {prog['program_name']}{new_badge}", unsafe_allow_html=True)
        st.markdown(f"**🏛️ Institution:** {prog['institution']} | {prog['university']}")
        st.markdown(f"**🧮 Formula Used:** `{prog.get('formula_clean', 'FG')}`")

        cap = prog.get('capacity_2026', '?')
        cap_display = int(cap) if pd.notna(cap) else '?'
        st.markdown(f"**🪑 2026 Capacity (Seats):** {cap_display}")
        st.markdown("---")

        is_eligible_7pc = False
        geo_val = prog.get("has_geographic_bonus")
        if pd.notna(geo_val):
            if isinstance(geo_val, bool) and geo_val:
                is_eligible_7pc = True
            elif str(geo_val).strip().lower() in ["نعم", "true", "1"]:
                is_eligible_7pc = True

        base_score = prog["T_score"]
        base_margin = prog["safety_margin"]

        col_info, col_base, col_bonus = st.columns([1.2, 2, 2])

        with col_info:
            st.metric(label="Program Code", value=prog["program_code"])
            last_score = prog.get('orientation_score')
            if pd.isna(last_score) or last_score <= 0:
                st.metric(label=f"{LAST_SCORE_YEAR} Cutoff Score", value="NEW")
            else:
                st.metric(label=f"{LAST_SCORE_YEAR} Cutoff Score", value=f"{last_score:.2f}")

        with col_base:
            st.markdown("**🔵 Standard Score (Base)**")
            st.metric(label="Your Calculated Score", value=f"{base_score:.2f}")
            if pd.isna(base_margin):
                st.metric(label="Safety Margin", value="—")
            else:
                st.metric(label="Safety Margin", value=f"{base_margin:+.2f}")

        with col_bonus:
            st.markdown("**✨ Geographic Bonus Score (+7%)**")
            if is_eligible_7pc:
                bonus_score = base_score * 1.07
                if pd.isna(prog.get("orientation_score")) or prog["orientation_score"] <= 0:
                    st.metric(label="Score (+7%)", value=f"{bonus_score:.2f}")
                    st.metric(label="Safety Margin (+7%)", value="—")
                else:
                    bonus_margin = bonus_score - prog["orientation_score"]
                    st.metric(label="Score (+7%)", value=f"{bonus_score:.2f}")
                    st.metric(label="Safety Margin (+7%)", value=f"{bonus_margin:+.2f}")
            else:
                st.metric(label="Score (+7%)", value="N/A")
                st.markdown(
                    '<span class="status-badge no">🔴 Not Eligible</span>'
                    '<br><small>Geographic bonus does not apply to this program.</small>',
                    unsafe_allow_html=True,
                )

        st.markdown("---")

        col_left, col_right = st.columns(2)
        with col_left:
            st.markdown("#### ℹ️ Academic Identity")
            st.markdown(f"**🔹 Degree Type:** {prog.get('degree_type', 'Not specified')}")
            st.markdown(f"**🔹 Duration (Years):** {prog.get('duration_years', 'Not specified')}")
            st.markdown(f"**🔹 Field of Study:** {prog.get('field_of_study', 'Not specified')}")
            st.markdown(f"**🔹 Specializations:** {prog.get('specialization', 'Not specified')}")

        with col_right:
            st.markdown("#### ⚠️ Conditions & Bonus Status")

            def render_status(val):
                if pd.isna(val):
                    return '<span class="status-badge neutral">⚪ Not specified</span>'
                is_yes = val if isinstance(val, bool) else ("نعم" in str(val).lower() or "true" in str(val).lower())
                return '<span class="status-badge yes">🟢 Yes</span>' if is_yes else '<span class="status-badge no">🔴 No</span>'

            st.markdown(f"**📍 Geographic Bonus 7%:** {render_status(geo_val)}", unsafe_allow_html=True)
            st.markdown(f"**📝 Prerequisite Test Required:** {render_status(prog.get('requires_prereq_test'))}", unsafe_allow_html=True)
            st.markdown(f"**🔒 Special Conditions:** {render_status(prog.get('has_special_conditions'))}", unsafe_allow_html=True)

        st.markdown("---")
        col_fut1, col_fut2 = st.columns(2)
        with col_fut1:
            st.markdown("#### 🚀 Academic Prospects")
            st.info(prog.get('academic_prospects') if pd.notna(prog.get('academic_prospects')) else 'No additional academic information provided.')
        with col_fut2:
            st.markdown("#### 💼 Career Prospects")
            st.success(prog.get('career_prospects') if pd.notna(prog.get('career_prospects')) else 'No additional career prospect information provided.')

        st.markdown("---")
        st.markdown("#### 📍 Other Institutions Offering the Same Program")

        other_places = results_df[
            results_df["T_score"].notna() &
            (results_df["program_code_3digit"] == prog["program_code_3digit"]) &
            (results_df["program_code"] != prog["program_code"])
        ].copy()

        if not other_places.empty:
            st.markdown(f"Options sharing the same 3-digit core code (**{prog['program_code_3digit']}**):")
            other_places["capacity_2026"] = other_places["capacity_2026"].fillna(0).astype(int).astype(str).replace("0", "?")

            alt_view = other_places[[
                "program_code", "institution", "university", "capacity_2026", "formula_clean", "orientation_score", "T_score", "safety_margin"
            ]].rename(columns={
                "program_code": "Code",
                "institution": "Institution",
                "university": "University",
                "capacity_2026": "Seats",
                "formula_clean": "Formula",
                "orientation_score": f"{LAST_SCORE_YEAR} Cutoff",
                "T_score": "Your Score",
                "safety_margin": "Safety Margin",
            }).sort_values(by="Safety Margin", ascending=False)

            alt_view[f"{LAST_SCORE_YEAR} Cutoff"] = alt_view[f"{LAST_SCORE_YEAR} Cutoff"].apply(
                lambda x: "NEW" if pd.isna(x) or x <= 0 else f"{x:.2f}"
            )

            styled_alt = alt_view.style.format({
                "Your Score": "{:.2f}",
                "Safety Margin": "{:+.2f}",
            }).map(style_margin_cells, subset=["Safety Margin"])

            st.dataframe(styled_alt, use_container_width=True, hide_index=True)
        else:
            st.markdown("ℹ️ *This program is unique to this institution (no alternative locations share this 3-digit core code).*")