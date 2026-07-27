"""Shared program-card component used by app_pages/browse.py and
app_pages/recommend.py -- keeps the two screens visually consistent
without duplicating markup. Streamlit-only (like the app_pages/* files);
tawjih_core.py stays framework-free.
"""

import pandas as pd
import streamlit as st

import tawjih_core as core

_BAND_COLORS = {"Reach": "red", "Match": "orange", "Safety": "green"}


def _to_yes_no(val):
    if pd.isna(val):
        return "?"
    is_yes = val if isinstance(val, bool) else ("نعم" in str(val).lower() or "true" in str(val).lower())
    return "Yes" if is_yes else "No"


def _margin_markdown(margin):
    if pd.isna(margin):
        return "—"
    text = f"{margin:+.1f}"
    return f":green[{text}]" if margin >= 0 else f":red[{text}]"


def is_saved(program_code, bac_code):
    return (program_code, bac_code) in st.session_state.get("saved_programs", [])


def toggle_saved(program_code, bac_code):
    # A list, not a set -- order matters here (it's what the Saved page's
    # drag-and-drop reordering persists), and a set has no stable order.
    saved = st.session_state.setdefault("saved_programs", [])
    key = (program_code, bac_code)
    if key in saved:
        saved.remove(key)
    else:
        saved.append(key)


def highlight_cities_markdown(text):
    """Wraps every word tawjih_core.split_city_name_segments() flags as a
    Tunisian governorate/city name in Streamlit's `:yellow[...]` colored-
    markdown syntax, so city names stand out consistently everywhere
    institution/university text is shown."""
    return "".join(
        f":yellow[{seg}]" if is_city else seg
        for seg, is_city in core.split_city_name_segments(text)
    )


def render_program_card(row, key_prefix=""):
    """Renders one program as a bordered card. `row` is expected to come
    from a results_df that's already gone through prep_data() +
    add_rank_prediction_columns() + the effective_score/safety_margin
    computation in streamlit_app.py (same shape as the old app.py's
    combined results_df/table_df).

    `key_prefix` disambiguates the save-button widget key when the same
    program row could be rendered by more than one call site on the same
    page (e.g. browse.py vs. recommend.py vs. saved.py)."""
    program_code = row["program_code"]
    bac_code = row["bac_code"]
    with st.container(border=True):
        title = ("🆕 " if row.get("is_new") else "") + str(row["program_name"])
        title_col, save_col = st.columns([5, 1])
        with title_col:
            st.markdown(f"**{title}**")
        with save_col:
            saved = is_saved(program_code, bac_code)
            if st.button(
                "★ Saved" if saved else "☆ Save",
                key=f"save_{key_prefix}_{program_code}_{bac_code}",
                type="primary" if saved else "secondary",
            ):
                toggle_saved(program_code, bac_code)
                st.rerun()
        st.caption(
            f"{highlight_cities_markdown(row['institution'])} — "
            f"{highlight_cities_markdown(row['university'])} &nbsp;·&nbsp; Code: {row['program_code']}"
        )

        if row.get("is_new") and pd.notna(row.get("estimated_cutoff")):
            cutoff_display = f"🆕 ~{row['estimated_cutoff']:.1f} (est.)"
        elif row.get("has_own_score"):
            cutoff_display = f"{row['orientation_score']:.1f}"
        else:
            cutoff_display = "—"
        score_2025_display = (
            f"{row['score_2025']:.1f}" if pd.notna(row.get("score_2025")) else "—"
        )
        score_display = f"{row['effective_score']:.1f}" if pd.notna(row.get("effective_score")) else "—"
        capacity_display = "?" if pd.isna(row.get("capacity_2026")) else f"{int(row['capacity_2026'])}"

        st.markdown(
            f"**{core.LAST_SCORE_YEAR} cutoff:** {cutoff_display} &nbsp;·&nbsp; "
            f"**2025 score:** {score_2025_display} &nbsp;·&nbsp; "
            f"**Your score:** {score_display} &nbsp;·&nbsp; "
            f"**Margin:** {_margin_markdown(row.get('safety_margin'))} &nbsp;·&nbsp; "
            f"**Capacity:** {capacity_display}"
        )
        st.caption(f"Formula: `{row.get('formula_clean', 'FG')}`")

        with st.container(horizontal=True):
            label = row.get("prediction_label")
            if label and label != "No data":
                color = _BAND_COLORS.get(label, "gray")
                score_suffix = f" ({row['prediction_score']:.0f})" if pd.notna(row.get("prediction_score")) else ""
                spec_suffix = " · theorized" if row.get("prediction_is_speculative") else ""
                st.badge(f"{label}{score_suffix}{spec_suffix}", color=color)
            if row.get("geo_bonus_applies"):
                st.badge("Geo +7%" + (" (approx.)" if row.get("geo_bonus_is_approximate") else ""), color="blue")
            if _to_yes_no(row.get("requires_prereq_test")) == "Yes":
                st.badge("Prereq test", color="orange")
            if _to_yes_no(row.get("has_special_conditions")) == "Yes":
                st.badge("Special conditions", color="orange")
