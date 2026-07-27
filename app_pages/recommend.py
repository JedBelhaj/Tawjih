import streamlit as st

import tawjih_core as core
import ui_cards

st.title("Get recommendations")

table_df = st.session_state["table_df"]
bac_code = st.session_state["bac_code"]

if table_df.empty:
    st.info(f"No eligible programs found for bac track **{bac_code}**.", icon=":material/info:")
    st.stop()

st.caption(
    "A rule-based shortlist across your predicted admission-chance bands: 3 Reach + 4 Match + "
    "3 Safety, matching the 10 official preference slots a Bac student gets. 'Considering' and "
    "'Locations' below are hard filters — they narrow down which programs are shown at all. "
    "Everything else only reorders candidates within a band; it never turns a Reach program "
    "into a Safety one, and never hides anything."
)

st.subheader("1. Programs you're interested in")
program_col1, program_col2 = st.columns(2)
with program_col1:
    program_options = sorted(table_df["program_name"].dropna().unique().tolist())
    considered_programs = st.multiselect(
        "Programs you're considering (hard filter — leave empty to see everything)",
        options=program_options, key="considered_programs",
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
        options=considered_programs, max_selections=10, key="preferred_programs",
        help="Only programs picked in 'considering' are selectable here. Unlike that filter, "
             "this only nudges ranking — it doesn't hide anything.",
    )

with st.form("recommend_form", border=False):
    st.subheader("2. Universities & locations")
    pref_col1, pref_col2 = st.columns(2)
    with pref_col1:
        university_options = sorted(table_df["university"].dropna().unique().tolist())
        preferred_universities = st.multiselect(
            "Preferred universities (optional, ranking boost only)",
            options=university_options, key="preferred_universities",
        )
    with pref_col2:
        governorate_options = list(core.GOVERNORATES.keys())
        preferred_governorates = st.multiselect(
            "Locations / governorates (optional, hard filter)",
            options=governorate_options,
            format_func=lambda g: f"{g} — {core.GOVERNORATES[g]}", key="preferred_governorates",
        )
        governorate_mode_label = st.segmented_control(
            "Location filter", options=["Only these", "Exclude these"],
            default="Only these", key="governorate_mode",
            help="Only these: show ONLY programs in the selected governorates. "
                 "Exclude these: show programs everywhere EXCEPT the selected governorates.",
        )

    st.subheader("3. Prediction model settings")
    st.caption(
        "The rank-cushion signal can misfire for small-capacity programs — it maps this "
        "program's own (possibly bonus-boosted) cutoff onto a curve pooled from every "
        "program's cutoff regardless of formula, and dividing by a small capacity can amplify "
        "that mismatch enough to override a clearly positive score margin. If a verdict looks "
        "wrong compared to your raw score vs. cutoff, try 'Score only'."
    )
    model_col1, model_col2 = st.columns(2)
    with model_col1:
        signal_mode_label = st.segmented_control(
            "Prediction based on", options=["Rank + Score (blended)", "Score only", "Rank only"],
            default="Rank + Score (blended)", key="recommender_signal_mode",
        )
    with model_col2:
        include_new_programs = st.toggle(
            "Include new (🆕 theorized cutoffs) programs", value=True, key="recommender_include_new",
            help="New programs have no real historical cutoff — their prediction is a theorized "
                 "estimate from comparable programs. Turn off to only recommend from programs "
                 "with a real cutoff history.",
        )

    submitted = st.form_submit_button(
        "Get my recommendations", type="primary", icon=":material/target:",
    )

if submitted:
    governorate_mode = "include" if governorate_mode_label == "Only these" else "exclude"
    signal_mode = {"Rank + Score (blended)": "both", "Score only": "score", "Rank only": "rank"}[signal_mode_label]

    recommender_source = table_df.drop(
        columns=["estimated_rank", "rank_needed", "rank_cushion", "prediction_score", "prediction_label",
                 "prediction_is_speculative", "estimated_cutoff", "cutoff_estimate_basis"],
        errors="ignore",
    )
    recommender_source = core.add_rank_prediction_columns(
        recommender_source, known_rank=st.session_state["known_rank"], signal_mode=signal_mode,
    )
    st.session_state["recommended_df"] = core.recommend_programs(
        recommender_source,
        considered_programs=considered_programs,
        preferred_programs=preferred_programs,
        preferred_universities=preferred_universities,
        preferred_governorates=preferred_governorates,
        governorate_mode=governorate_mode,
        include_speculative=include_new_programs,
    )

recommended_df = st.session_state.get("recommended_df")

if recommended_df is None:
    st.info("Fill out the questions above and click 'Get my recommendations'.", icon=":material/info:")
elif recommended_df.empty:
    st.info("No programs with a real prediction to recommend from yet.", icon=":material/info:")
else:
    band_titles = {"Reach": "🔴 Reach", "Match": "🟡 Match", "Safety": "🟢 Safety"}
    for band, n in core.RECOMMENDATION_BAND_COUNTS.items():
        band_rows = recommended_df[recommended_df["recommendation_band"] == band]
        st.subheader(f"{band_titles[band]} — {len(band_rows)}/{n} picks")
        if band_rows.empty:
            st.caption("No eligible program found for this band.")
            continue
        card_cols = st.columns(2)
        for i, (_, row) in enumerate(band_rows.iterrows()):
            with card_cols[i % 2]:
                ui_cards.render_program_card(row, key_prefix="recommend")
