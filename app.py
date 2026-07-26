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

st.markdown("---")
st.subheader("🏅 Official Rank (optional)")
st.caption(
    "If you already have your official Ministry rank (رتبة المجموعة — the FG/group rank, not "
    "the average rank), entering it anchors the rank-based prediction to a real value instead "
    "of a purely estimated one. Cross-checking the estimate against a real official rank found "
    "it ~2% off in absolute terms — close, but this removes that error for you specifically."
)
use_known_rank = st.toggle("I have my official FG/group rank", value=True, key="use_known_rank")
known_rank = None
if use_known_rank:
    known_rank = st.number_input(
        "Official FG/group rank",
        min_value=1, value=core.STUDENT_KNOWN_RANK, step=1, key="known_rank_input",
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
    results_df = core.add_rank_prediction_columns(results_df, known_rank=known_rank)
    # New programs have no real cutoff, only a theorized one
    # (estimated_cutoff) — use it for the margin too, same as prediction.
    reference_cutoff = results_df["orientation_score"].where(results_df["has_own_score"], results_df["estimated_cutoff"])
    results_df["safety_margin"] = results_df["effective_score"] - reference_cutoff
    results_df.loc[reference_cutoff.isna(), "safety_margin"] = pd.NA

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
rank_basis_note = (
    "Prediction uses your real official rank directly against every program's estimated "
    "rank_needed (no per-program guessing)."
    if known_rank is not None else
    "Prediction is purely model-estimated from a cumulative-capacity curve — enter your "
    "official rank above for a more reliable prediction."
)
st.caption(
    "Every program the database marks eligible for Bac Info, sorted by predicted admission "
    "chance. 'Your Score' already includes the +7% geographic bonus wherever it applies to you "
    f"(see the Geo Bonus column). {rank_basis_note} There's no real per-program applicant-rank "
    "data published, so treat 'Prediction' as an approximation, not a guarantee (see RANK-BASED "
    "ADMISSION PREDICTION in tawjih_core.py for the model and its caveats). 🆕 = no bac type has "
    "a real cutoff history for this program — its cutoff/margin/prediction (marked 🔮/'est.') is "
    "theorized from comparable programs at the same institution and/or specialization, not real "
    "history. '—' = the program itself isn't new, but this specific bac type doesn't have a "
    "cutoff to compare against."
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
extra_cols = ["is_new", "has_own_score", "geo_bonus_applies", "geo_bonus_is_approximate",
              "prediction_score", "prediction_label", "prediction_is_speculative", "estimated_cutoff"]
view = table_df[list(table_cols.keys()) + extra_cols].rename(columns=table_cols)
view = view.sort_values(by="prediction_score", ascending=False, na_position="last").reset_index(drop=True)

# "NEW" means the whole program has no historical cutoff for any bac type.
# A program that's established but just doesn't have a cutoff for THIS bac
# type yet (has_own_score False, is_new False) shows "—" instead — it's not
# a new program, there's just nothing to compare this track's score against.
# New programs with a theorized cutoff (estimated_cutoff, see
# estimate_new_program_cutoffs()) show that instead of a blank "NEW", since
# there's usually enough comparable programs to guess from.
view[f"{core.LAST_SCORE_YEAR} Cutoff Score"] = view.apply(
    lambda r: (
        f"🆕 ~{r['estimated_cutoff']:.2f} (est.)" if r["is_new"] and pd.notna(r["estimated_cutoff"])
        else "🆕 NEW" if r["is_new"]
        else f"{r[f'{core.LAST_SCORE_YEAR} Cutoff Score']:.2f}" if r["has_own_score"] else "—"
    ),
    axis=1,
)
view["Safety Margin"] = view.apply(
    lambda r: "—" if pd.isna(r["Safety Margin"]) else f"{r['Safety Margin']:+.2f}", axis=1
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


def prediction_display(row):
    label = row["prediction_label"]
    if label == "No data":
        return "—"
    icon = "🔮" if row["prediction_is_speculative"] else {"Safety": "🟢", "Match": "🟡", "Reach": "🔴"}.get(label, "")
    suffix = " (est.)" if row["prediction_is_speculative"] else ""
    return f"{icon} {label} ({row['prediction_score']:.0f}){suffix}"


view["Prediction"] = view.apply(prediction_display, axis=1)
view = view.drop(columns=[
    "is_new", "has_own_score", "geo_bonus_applies", "geo_bonus_is_approximate",
    "prediction_score", "prediction_label", "prediction_is_speculative", "estimated_cutoff",
])

final_col_order = [
    "Code", "Program Name", "Institution", "University", "Capacity", "Formula",
    f"{core.LAST_SCORE_YEAR} Cutoff Score", "Your Score", "Safety Margin",
    "Prediction", "Geo Bonus 7%", "Prereq Test", "Special Conditions",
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


# =====================================================================
# 4. RULE-BASED RECOMMENDER
# =====================================================================
st.markdown("---")
st.subheader("🎯 Recommended Picks")
st.caption(
    "A rule-based shortlist across your predicted admission-chance bands (see the Prediction "
    "column above): 3 Reach + 4 Match + 3 Safety, matching the 10 official preference slots a "
    "Bac student gets. Two of the filters below are hard: 'considering' (left) and location "
    "narrow down which programs are shown at all, before anything else. The rest ('top picks' and "
    "preferred universities) only reorder candidates within a band — they never turn a Reach "
    "program into a Safety one, and never hide anything."
)

st.markdown("##### ⚙️ Prediction model settings (this section only)")
st.caption(
    "The rank-cushion signal can misfire for small-capacity programs — it maps this program's own "
    "(possibly bonus-boosted) cutoff onto a curve pooled from every program's cutoff regardless of "
    "formula, and dividing by a small capacity can amplify that mismatch enough to override a clearly "
    "positive score margin. If a Reach/Match verdict here looks wrong compared to your raw score vs. "
    "cutoff, try 'Score only'."
)
model_col1, model_col2 = st.columns(2)
with model_col1:
    signal_mode_label = st.radio(
        "Prediction based on", options=["Rank + Score (blended)", "Score only", "Rank only"],
        horizontal=True, key="recommender_signal_mode",
    )
    signal_mode = {"Rank + Score (blended)": "both", "Score only": "score", "Rank only": "rank"}[signal_mode_label]
with model_col2:
    include_new_programs = st.checkbox(
        "Include new programs (🆕 theorized cutoffs)", value=True, key="recommender_include_new",
        help="New programs have no real historical cutoff — their prediction is a theorized estimate "
             "from comparable programs, not this program's own track record. Uncheck to only recommend "
             "from programs with a real cutoff history.",
    )

recommender_source = table_df.drop(
    columns=["estimated_rank", "rank_needed", "rank_cushion", "prediction_score", "prediction_label",
             "prediction_is_speculative", "estimated_cutoff", "cutoff_estimate_basis"],
    errors="ignore",
)
recommender_source = core.add_rank_prediction_columns(
    recommender_source, known_rank=known_rank, signal_mode=signal_mode
)

program_col1, program_col2 = st.columns(2)

with program_col1:
    program_options = sorted(recommender_source["program_name"].dropna().unique().tolist())
    considered_programs = st.multiselect(
        "Programs you're considering (hard filter — leave empty to see everything)",
        options=program_options, default=[], key="considered_programs",
        help="If you pick any, ONLY these programs are shown at all. Leave empty for no restriction.",
    )

with program_col2:
    # Keep the preferred-programs widget's stored selection valid if the
    # considered list shrinks -- Streamlit errors if a stored multiselect
    # value isn't a subset of its current options, so trim it *before*
    # instantiating the widget below.
    if "preferred_programs" in st.session_state:
        st.session_state["preferred_programs"] = [
            p for p in st.session_state["preferred_programs"] if p in considered_programs
        ]
    preferred_programs = st.multiselect(
        "Your top picks among those (up to 10, ranking boost only)",
        options=considered_programs, default=[], max_selections=10, key="preferred_programs",
        help="Only programs picked in 'considering' on the left are selectable here. Unlike that "
             "filter, this only nudges ranking — it doesn't hide anything.",
    )

pref_col1, pref_col2 = st.columns(2)

with pref_col1:
    university_options = sorted(table_df["university"].dropna().unique().tolist())
    preferred_universities = st.multiselect(
        "Preferred universities (optional)",
        options=university_options, default=[], key="preferred_universities",
    )

with pref_col2:
    governorate_options = list(core.GOVERNORATES.keys())
    preferred_governorates = st.multiselect(
        "Locations / governorates (optional, hard filter)",
        options=governorate_options, default=[],
        format_func=lambda g: f"{g} — {core.GOVERNORATES[g]}", key="preferred_governorates",
    )
    governorate_mode_label = st.radio(
        "Location filter", options=["Only these", "Exclude these"], horizontal=True, key="governorate_mode",
        help="Only these: show ONLY programs in the selected governorates (everywhere else is dropped). "
             "Exclude these: show programs everywhere EXCEPT the selected governorates.",
    )
    governorate_mode = "include" if governorate_mode_label == "Only these" else "exclude"

recommended_df = core.recommend_programs(
    recommender_source,
    considered_programs=considered_programs,
    preferred_programs=preferred_programs,
    preferred_universities=preferred_universities,
    preferred_governorates=preferred_governorates,
    governorate_mode=governorate_mode,
    include_speculative=include_new_programs,
)

if recommended_df.empty:
    st.info("No programs with a real prediction to recommend from yet.")
else:
    st.caption(
        "Ranked within each band by a composite score blending admission chance and your "
        "preferences (not shown as columns — see the Prediction/Preference Score columns in the "
        "table above if you want the raw numbers). Capacity and Margin below are shown for context."
    )
    band_icons = {"Reach": "🔴", "Match": "🟡", "Safety": "🟢"}
    rec_cols = {
        "program_code": "Code", "program_name": "Program Name", "institution": "Institution",
        "university": "University", "capacity_2026": "Capacity",
        "orientation_score": f"{core.LAST_SCORE_YEAR} Cutoff", "effective_score": "Your Score",
        "safety_margin": "Margin",
    }
    for band, n in core.RECOMMENDATION_BAND_COUNTS.items():
        band_rows = recommended_df[recommended_df["recommendation_band"] == band]
        st.markdown(f"**{band_icons[band]} {band} — {len(band_rows)}/{n} picks**")
        if band_rows.empty:
            st.caption("No eligible program found for this band.")
            continue
        band_view = band_rows[list(rec_cols.keys())].rename(columns=rec_cols)
        band_view["Your Score"] = band_view["Your Score"].map(lambda v: f"{v:.2f}" if pd.notna(v) else "—")
        band_view[f"{core.LAST_SCORE_YEAR} Cutoff"] = band_view[f"{core.LAST_SCORE_YEAR} Cutoff"].map(
            lambda v: f"{v:.2f}" if pd.notna(v) else "🆕"
        )
        band_view["Capacity"] = band_view["Capacity"].fillna(0).astype(int).astype(str).replace("0", "?")
        band_view["Margin"] = band_view["Margin"].map(lambda v: "—" if pd.isna(v) else f"{v:+.2f}")
        styled_band_view = band_view.style.map(style_margin_cells, subset=["Margin"])
        st.dataframe(styled_band_view, use_container_width=True, hide_index=True)
