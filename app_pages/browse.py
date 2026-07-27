import streamlit as st

import tawjih_core as core
import ui_cards

st.title("Browse eligible programs")

table_df = st.session_state["table_df"]
bac_code = st.session_state["bac_code"]

if table_df.empty:
    st.info(f"No eligible programs found for bac track **{bac_code}**.", icon=":material/info:")
    st.stop()

st.caption(
    f"{len(table_df)} programs eligible for {core.BAC_CONFIGS[bac_code]['label_en']}. "
    "'Your score' already includes the +7% geographic bonus wherever it applies to you. "
    "🆕 = no bac type has a real cutoff history for this program yet — its cutoff is "
    "theorized from comparable programs, not real history."
)

search_query = st.text_input(
    "Search", placeholder="Search programs, institutions, universities…",
    label_visibility="collapsed", key="browse_search",
)

with st.container(horizontal=True):
    band_filter = st.segmented_control(
        "Admission chance", options=["Reach", "Match", "Safety"], selection_mode="multi",
        key="browse_band_filter",
    )
    university_filter = st.multiselect(
        "University", options=sorted(table_df["university"].dropna().unique().tolist()),
        key="browse_university_filter",
    )
    field_filter = st.multiselect(
        "Field of study", options=sorted(table_df["field_of_study"].dropna().unique().tolist()),
        key="browse_field_filter",
    )
    include_new = st.toggle("Include new (🆕) programs", value=True, key="browse_include_new")

sort_choice = st.segmented_control(
    "Sort by", options=["Best chance", "Highest cutoff", "Highest capacity"],
    default="Best chance", key="browse_sort",
)

filtered = table_df.copy()

if search_query.strip():
    q = search_query.strip().lower()
    haystack = (
        filtered["program_name"].astype(str) + " " + filtered["institution"].astype(str) + " "
        + filtered["university"].astype(str) + " " + filtered["specialization"].astype(str) + " "
        + filtered["field_of_study"].astype(str)
    ).str.lower()
    filtered = filtered[haystack.str.contains(q, na=False, regex=False)]

if band_filter:
    filtered = filtered[filtered["prediction_label"].isin(band_filter)]
if university_filter:
    filtered = filtered[filtered["university"].isin(university_filter)]
if field_filter:
    filtered = filtered[filtered["field_of_study"].isin(field_filter)]
if not include_new:
    filtered = filtered[~filtered["is_new"]]

if sort_choice == "Highest cutoff":
    filtered = filtered.sort_values(by="orientation_score", ascending=False, na_position="last")
elif sort_choice == "Highest capacity":
    filtered = filtered.sort_values(by="capacity_2026", ascending=False, na_position="last")
else:
    filtered = filtered.sort_values(by="prediction_score", ascending=False, na_position="last")
filtered = filtered.reset_index(drop=True)

st.caption(f"{len(filtered)} of {len(table_df)} programs match your filters.")

if filtered.empty:
    st.info("No programs match your search/filters — try clearing some.", icon=":material/info:")
    st.stop()

PAGE_SIZE = 10
num_pages = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
with st.container(horizontal_alignment="center"):
    page = st.pagination(num_pages, key="browse_page")
start = (page - 1) * PAGE_SIZE
end = start + PAGE_SIZE

card_cols = st.columns(2)
for i, (_, row) in enumerate(filtered.iloc[start:end].iterrows()):
    with card_cols[i % 2]:
        ui_cards.render_program_card(row, key_prefix="browse")
