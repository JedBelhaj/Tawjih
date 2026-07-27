import pandas as pd
import streamlit as st

import tawjih_core as core
import ui_cards

st.title("Saved programs")

table_df = st.session_state["table_df"]
bac_code = st.session_state["bac_code"]
saved_keys = st.session_state.get("saved_programs", [])

if not saved_keys:
    st.info(
        "No saved programs yet — hit the ☆ Save button on a program card in Browse or "
        "Recommend to add it here.",
        icon=":material/info:",
    )
    st.stop()

if table_df.empty:
    st.info(f"No eligible programs found for bac track **{bac_code}**.", icon=":material/info:")
    st.stop()

row_map = {(row["program_code"], row["bac_code"]): row for _, row in table_df.iterrows()}
current_keys = [k for k in saved_keys if k in row_map]
other_track_keys = [k for k in saved_keys if k not in row_map]

caption = f"{len(current_keys)} saved program(s) for {core.BAC_CONFIGS[bac_code]['label_en']}."
if other_track_keys:
    caption += f" {len(other_track_keys)} more saved under a different bac track — switch tracks on the Marks page to see them."
st.caption(caption)

if not current_keys:
    st.info(
        "Your saved programs are all under a different bac track. Switch tracks on the "
        "Marks page to see them here.",
        icon=":material/info:",
    )
    st.stop()

st.subheader("Your preference order")
st.caption(
    "Drag to reorder — this is the order used for the PDF export below. Each item is colored "
    "by its admission-chance band, same as the 🟢🟠🔴 badges on the cards further down: "
    "🟢 Safety, 🟠 Match, 🔴 Reach, gray = no prediction yet."
)

try:
    from streamlit_sortables import sort_items
except ImportError:
    sort_items = None

# Soft background/text pairs per admission-chance band, matched to the
# same red/orange/green semantics as _BAND_COLORS in ui_cards.py's badges.
# streamlit-sortables' custom_style only exposes plain CSS selectors (no
# per-item prop/class hook -- see its SortableItem.tsx, items are rendered
# as plain, unstyled <li> text) -- so each item is colored via a generated
# ":nth-child(i)" rule matched to that item's CURRENT position, recomputed
# fresh every rerun from `current_keys`' live order. Hardcoded hex (rather
# than Streamlit's --st-red-color/etc. theme variables) because this
# component renders in its own iframe from a third-party JS bundle that
# may predate Streamlit's newer theme-variable forwarding into components
# -- not something to gamble on without being able to check in a browser.
_MARGIN_BAND_STYLE = {
    "Safety": ("#d1e7dd", "#0f5132"),
    "Match": ("#fff3cd", "#664d03"),
    "Reach": ("#f8d7da", "#842029"),
}
_NO_DATA_STYLE = ("#e2e3e5", "#41464b")

if sort_items is None:
    st.warning(
        "Drag-and-drop reordering needs the `streamlit-sortables` package "
        "(added to requirements.txt) — run `pip install -r requirements.txt` and reload.",
        icon=":material/warning:",
    )
else:
    # Label text must stay stable across reruns regardless of position --
    # it's both the sortable widget's item identity AND what a stale
    # cached return value (from right before this rerun) gets looked up
    # by. An earlier version embedded a "1. "/"2. " rank prefix in the
    # label, which shifts every time the order changes -- so the widget's
    # previous return value (built from the previous rerun's prefixes)
    # stopped matching this rerun's freshly-rebuilt lookup dict and raised
    # KeyError. program_code alone already makes each label unique.
    label_to_key = {}
    labels = []
    style_rules = []
    for i, key in enumerate(current_keys, start=1):
        row = row_map[key]
        label = f"{row['program_name']} — {row['institution']} ({row['program_code']})"
        label_to_key[label] = key
        labels.append(label)
        bg, fg = _MARGIN_BAND_STYLE.get(row.get("prediction_label"), _NO_DATA_STYLE)
        style_rules.append(f".sortable-item:nth-child({i}) {{ background-color: {bg} !important; color: {fg} !important; }}")

    new_labels = sort_items(
        labels, direction="vertical", key="saved_program_order", custom_style="\n".join(style_rules),
    )
    reordered_current_keys = [label_to_key[label] for label in new_labels if label in label_to_key]

    if len(reordered_current_keys) != len(current_keys):
        # The widget returned something that doesn't match this rerun's
        # item set (e.g. transient frontend/backend desync) -- fall back
        # to the last known-good order instead of crashing.
        reordered_current_keys = current_keys

    # No manual st.rerun() here: the drag interaction that produced a new
    # `new_labels` value already triggers Streamlit's own automatic rerun,
    # same as any other widget. Forcing a second, immediate rerun on top
    # of that raced the frontend round trip and was the other half of the
    # staleness bug above.
    if reordered_current_keys != current_keys:
        st.session_state["saved_programs"] = other_track_keys + reordered_current_keys

    current_keys = reordered_current_keys

ordered_rows = [row_map[k] for k in current_keys]

st.divider()

pdf_col, _ = st.columns([1, 3])
with pdf_col:
    try:
        pdf_bytes = core.export_saved_programs_pdf(pd.DataFrame(ordered_rows))
        st.download_button(
            "Export to PDF", data=pdf_bytes, file_name="tawjih_saved_programs.pdf",
            mime="application/pdf", icon=":material/picture_as_pdf:",
        )
    except ImportError:
        st.warning(
            "PDF export needs the `fpdf2` and `uharfbuzz` packages (added to requirements.txt) — "
            "run `pip install -r requirements.txt` and reload.",
            icon=":material/warning:",
        )
    except Exception as exc:  # fpdf2's own FPDFException (missing uharfbuzz/font), etc.
        st.warning(f"Couldn't generate the PDF: {exc}", icon=":material/warning:")

card_cols = st.columns(2)
for i, row in enumerate(ordered_rows):
    with card_cols[i % 2]:
        ui_cards.render_program_card(row, key_prefix="saved")
