import streamlit as st
import pandas as pd

import tawjih_core as core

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


@st.cache_data
def load_datasets_cached():
    return core.load_datasets()


@st.cache_data
def load_institution_governorates_cached():
    return core.load_institution_governorates()


app_db_raw, formulas_raw, legend_raw = load_datasets_cached()
institution_gov_raw = load_institution_governorates_cached()

if app_db_raw is None:
    st.error("❌ Missing Master Database File! Could not find `tawjih_2026_master_database.csv` or `master_db.csv`.")
    st.stop()

SUBJECT_META = core.build_subject_meta(legend_raw)


# =====================================================================
# 2. MARKS INPUT & FG SCORE CALCULATOR
# =====================================================================
st.subheader(f"📊 Your Marks — {core.BAC_CONFIG['label_en']}")
st.caption("Formula for this track:")
st.markdown(f'<span class="formula-pill">{core.formula_string(core.BAC_CONFIG["terms"])}</span>', unsafe_allow_html=True)

sat_control_session = st.toggle(
    "📝 I sat for the control / makeup session",
    value=True,
    key="global_control_toggle",
)

active_codes = [code for code, _ in core.BAC_CONFIG["terms"]]
user_marks = {}

n_cols = 4
cols = st.columns(n_cols)

for i, code in enumerate(active_codes):
    meta = SUBJECT_META.get(code, {"native": code, "label": code})
    default_main = core.DEFAULT_MAIN_MARKS.get(code, 10.0)
    default_control = core.DEFAULT_CONTROL_MARKS.get(code, default_main)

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

st.markdown("---")
st.subheader("🌐 Optional Subject")
st.caption(
    "Some programs' bonus formulas require an optional 3rd foreign language mark. "
    "Programs that need one you didn't take are excluded from the table below rather "
    "than given a fake bonus."
)

for code in sorted(core.STUDENT_OPTIONAL_SUBJECTS):
    meta = SUBJECT_META.get(code, {"native": code, "label": code})
    default_main = core.DEFAULT_MAIN_MARKS.get(code, 10.0)
    default_control = core.DEFAULT_CONTROL_MARKS.get(code, default_main)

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

st.markdown("---")
st.subheader("🗺️ Home Governorate")
st.caption(
    "Drives the +7% geographic bonus (التنفيل الجغرافي): programs whose institution is in "
    "your home governorate get +7% on your score. If a program isn't offered in your own "
    "governorate, the bonus still applies at the nearest governorate that does offer it — "
    "those cases are marked 'approx.' below since 'nearest' is estimated from a governorate "
    "border map, not real travel distance."
)
governorate_options = list(core.GOVERNORATES.keys())
student_governorate = st.selectbox(
    "Governorate of the lycée where you sat the bac",
    options=governorate_options,
    index=governorate_options.index(core.STUDENT_GOVERNORATE),
    format_func=lambda g: f"{g} — {core.GOVERNORATES[g]}",
    key="student_governorate",
)
if institution_gov_raw is None:
    st.warning(
        "⚠️ No institution→governorate mapping found (data/institution_governorate.csv). "
        "The geographic bonus won't be applied to any program until that file exists — see "
        "pipeline/derive_institution_governorate.py."
    )

calculated_marks = {sub: core.calculate_final_mark(*marks) for sub, marks in user_marks.items()}
FG = core.compute_fg(calculated_marks, core.BAC_CONFIG["terms"])
eval_variables = core.build_eval_variables(calculated_marks, FG)

results_df = core.prep_data(
    app_db_raw, formulas_raw, core.BAC_CODE, core.BAC_CONFIG["label_ar"],
    institution_gov_df=institution_gov_raw, student_governorate=student_governorate,
)

if results_df is not None and not results_df.empty:
    results_df["T_score"] = results_df["formula_clean"].apply(lambda f: core.parse_and_eval_formula(f, eval_variables))
    # The score actually used for admission includes the geographic bonus
    # where it applies — see GEOGRAPHIC BONUS in tawjih_core.py.
    results_df["effective_score"] = results_df["T_score"] * results_df["geo_bonus_applies"].map({True: 1.07, False: 1.0})
    results_df["safety_margin"] = results_df["effective_score"] - results_df["orientation_score"]
    results_df.loc[~results_df["has_own_score"], "safety_margin"] = pd.NA

st.markdown('<div class="fg-card">', unsafe_allow_html=True)
fg_col1, fg_col2 = st.columns([1, 2])
with fg_col1:
    st.metric(label="🧮 Your Global Formula Score (FG)", value=f"{FG:.2f} / 20")
with fg_col2:
    st.caption("Active formula:")
    st.markdown(f'<span class="formula-pill">{core.formula_string(core.BAC_CONFIG["terms"])}</span>', unsafe_allow_html=True)
st.markdown("</div>", unsafe_allow_html=True)

st.markdown("---")


# =====================================================================
# 3. ALL ELIGIBLE PROGRAMS TABLE
# =====================================================================
if results_df is None or results_df.empty:
    st.info(f"No eligible programs found in database for Bac track **{core.BAC_CODE}**.")
    st.stop()

st.subheader(f"📋 All Eligible Programs — {core.BAC_CONFIG['label_en']} ({len(results_df)})")
st.caption(
    "Every program the database marks eligible for Bac Info, sorted by safety margin "
    "(your score minus last year's cutoff). 'Your Score' already includes the +7% geographic "
    "bonus wherever it applies to you (see the Geo Bonus column). Positive margin = you'd have "
    "cleared it in 2025; negative = you'd have missed it. 🆕 = the whole program has no cutoff "
    "history yet for any bac type. '—' = the program itself isn't new, but this specific bac "
    "type doesn't have a cutoff to compare against."
)

table_cols = {
    "program_code": "Code",
    "program_name": "Program Name",
    "institution": "Institution",
    "university": "University",
    "capacity_2026": "Capacity",
    "formula_clean": "Formula",
    "orientation_score": f"{core.LAST_SCORE_YEAR} Cutoff Score",
    "effective_score": "Your Score",
    "safety_margin": "Safety Margin",
    "requires_prereq_test": "Prereq Test",
    "has_special_conditions": "Special Conditions",
}

table_df = results_df.dropna(subset=["T_score"]).copy()
view = table_df[list(table_cols.keys()) + ["is_new", "has_own_score", "geo_bonus_applies", "geo_bonus_is_approximate"]].rename(columns=table_cols)
view = view.sort_values(by="Safety Margin", ascending=False, na_position="last").reset_index(drop=True)

# "NEW" means the whole program has no historical cutoff for any bac type.
# A program that's established but just doesn't have a cutoff for THIS bac
# type yet (has_own_score False, is_new False) shows "—" instead — it's not
# a new program, there's just nothing to compare this track's score against.
view[f"{core.LAST_SCORE_YEAR} Cutoff Score"] = view.apply(
    lambda r: "🆕 NEW" if r["is_new"] else (
        f"{r[f'{core.LAST_SCORE_YEAR} Cutoff Score']:.2f}" if r["has_own_score"] else "—"
    ),
    axis=1,
)
view["Safety Margin"] = view.apply(
    lambda r: "—" if not r["has_own_score"] else f"{r['Safety Margin']:+.2f}", axis=1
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


view["Prereq Test"] = view["Prereq Test"].apply(to_yes_no)
view["Special Conditions"] = view["Special Conditions"].apply(to_yes_no)


def geo_bonus_label(row):
    if not row["geo_bonus_applies"]:
        return "—"
    return "✅ (approx.)" if row["geo_bonus_is_approximate"] else "✅"


view["Geo Bonus 7%"] = view.apply(geo_bonus_label, axis=1)
view = view.drop(columns=["is_new", "has_own_score", "geo_bonus_applies", "geo_bonus_is_approximate"])

final_col_order = [
    "Code", "Program Name", "Institution", "University", "Capacity", "Formula",
    f"{core.LAST_SCORE_YEAR} Cutoff Score", "Your Score", "Safety Margin", "Geo Bonus 7%",
    "Prereq Test", "Special Conditions",
]
view = view[final_col_order]


def style_margin_cells(val):
    try:
        clean_val = float(str(val).replace('+', '').strip())
        return "color: #2ebd59; font-weight: bold;" if clean_val >= 0 else "color: #ff4b4b; font-weight: bold;"
    except Exception:
        return ""


styled_view = view.style.format({"Your Score": "{:.2f}"}).map(style_margin_cells, subset=["Safety Margin"])

st.dataframe(styled_view, use_container_width=True, hide_index=True, height=700)
