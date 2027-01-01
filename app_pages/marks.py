import streamlit as st

import tawjih_core as core

st.title("Enter your marks")

bac_code = st.selectbox(
    "Bac track",
    options=list(core.BAC_CONFIGS.keys()),
    format_func=lambda c: core.BAC_CONFIGS[c]["label_en"],
    key="bac_code",
)
bac_config = core.BAC_CONFIGS[bac_code]
subject_meta = st.session_state["subject_meta"]

st.caption("Formula for this track:")
st.code(core.formula_string(bac_config["terms"]), language=None)

sat_control_session = st.toggle(
    "I sat for the control / makeup session",
    key="sat_control_session",
)

cols = st.columns(2)
for i, (code, _) in enumerate(bac_config["terms"]):
    meta = subject_meta.get(code, {"native": code, "label": code})
    with cols[i % 2]:
        with st.container(border=True):
            st.markdown(f"**{meta['label']}**  \n{meta['native']}")
            if sat_control_session:
                st.number_input(
                    "Main", min_value=0.0, max_value=20.0, step=0.25, key=f"{bac_code}_{code}_main",
                )
                st.number_input(
                    "Control", min_value=0.0, max_value=20.0, step=0.25, key=f"{bac_code}_{code}_ctrl",
                )
            else:
                st.number_input(
                    "Mark", min_value=0.0, max_value=20.0, step=0.25, key=f"{bac_code}_{code}_main",
                )

st.subheader("Optional subject")
st.caption(
    "Some programs' bonus formulas require an optional 3rd foreign language mark. "
    "Programs that need one you didn't take are excluded from Browse rather than "
    "given a fake bonus."
)
for code in sorted(core.STUDENT_OPTIONAL_SUBJECTS):
    meta = subject_meta.get(code, {"native": code, "label": code})
    with st.container(border=True):
        st.markdown(f"**{meta['label']}**  \n{meta['native']}")
        if sat_control_session:
            st.number_input("Main", min_value=0.0, max_value=20.0, step=0.25, key=f"{code}_main")
            st.number_input("Control", min_value=0.0, max_value=20.0, step=0.25, key=f"{code}_ctrl")
        else:
            st.number_input("Mark", min_value=0.0, max_value=20.0, step=0.25, key=f"{code}_main")

st.subheader("Home governorate")
st.caption(
    "Drives the +7% geographic bonus (التنفيل الجغرافي): programs whose institution is in "
    "your home governorate get +7% on your score. If a program isn't offered in your own "
    "governorate, the bonus still applies at the nearest governorate that does offer it — "
    "those cases are marked 'approx.' in Browse since 'nearest' is estimated from a "
    "governorate border map, not real travel distance."
)
governorate_options = list(core.GOVERNORATES.keys())
st.selectbox(
    "Governorate of the lycée where you sat the bac",
    options=governorate_options,
    format_func=lambda g: f"{g} — {core.GOVERNORATES[g]}",
    key="student_governorate",
)
if not st.session_state["institution_gov_available"]:
    st.warning(
        "No institution→governorate mapping found (data/institution_governorate.csv). "
        "The geographic bonus won't be applied to any program until that file exists — see "
        "pipeline/derive_institution_governorate.py.",
        icon=":material/warning:",
    )

st.subheader("Official rank (optional)")
st.caption(
    "If you already have your official Ministry rank (رتبة المجموعة — the FG/group rank, not "
    "the average rank), entering it anchors the rank-based prediction to a real value instead "
    "of a purely estimated one."
)
use_known_rank = st.toggle("I have my official FG/group rank", key="use_known_rank")
if use_known_rank:
    st.number_input("Official FG/group rank", min_value=1, step=1, value=None, key="known_rank_input")

with st.container(border=True):
    st.metric(label="Your global formula score (FG)", value=f"{st.session_state['FG']:.2f} / 20", border=False)
    st.caption(f"Track: {bac_config['label_en']}")

if st.button("Next: browse programs →", type="primary", icon=":material/search:"):
    st.switch_page("app_pages/browse.py")
