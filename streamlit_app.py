import json

import pandas as pd
import streamlit as st

import tawjih_core as core

try:
    from streamlit_local_storage import LocalStorage
except ImportError:
    LocalStorage = None

st.set_page_config(
    page_title="Tawjih — Bac Orientation Helper",
    page_icon=":material/school:",
    layout="wide",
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
    st.error(
        "Missing master database file — could not find `tawjih_2026_master_database.csv` "
        "or `master_db.csv`.",
        icon=":material/error:",
    )
    st.stop()

# =====================================================================
# Browser localStorage persistence -- marks/saved programs/settings survive
# a page reload without re-entering them, via streamlit-local-storage (a JS
# bridge component backed by the browser's actual localStorage, so it's
# scoped per-browser, not per-server -- clearing site data or switching
# browsers loses it, same as any localStorage-based site).
#
# The tricky part: on the very first script execution for a brand-new
# browser tab, the component can only report an empty default -- the real
# browser-side fetch hasn't resolved yet -- and Streamlit only auto-reruns
# once it has. So hydration is gated on a flag (_ls_hydrated), never on
# whether this run's raw value happens to be empty, and nothing is EVER
# written back to storage before that flag is set -- otherwise this first
# run's blank defaults would clobber real stored data moments before the
# real fetch even resolves. `_already_initialized` (whether the
# component's own session_state key already existed) distinguishes "this
# really is the first execution, keep waiting" from "we're past that now
# and there's still genuinely nothing stored" (a first-ever visit).
# =====================================================================
_LS_STORAGE_ITEM_KEY = "tawjih_state"
_LS_SIMPLE_KEYS = (
    "bac_code", "sat_control_session", "student_governorate",
    "use_known_rank", "known_rank_input",
)


def _ls_mark_keys():
    keys = []
    for track, config in core.BAC_CONFIGS.items():
        for code, _ in config["terms"]:
            keys.append(f"{track}_{code}_main")
            keys.append(f"{track}_{code}_ctrl")
    for code in sorted(core.STUDENT_OPTIONAL_SUBJECTS):
        keys.append(f"{code}_main")
        keys.append(f"{code}_ctrl")
    return keys


def _collect_state_for_storage():
    data = {k: st.session_state[k] for k in _LS_SIMPLE_KEYS if k in st.session_state}
    data.update({k: st.session_state[k] for k in _ls_mark_keys() if k in st.session_state})
    data["saved_programs"] = [list(pair) for pair in st.session_state.get("saved_programs", [])]
    return data


def _apply_stored_state(data):
    for k in (*_LS_SIMPLE_KEYS, *_ls_mark_keys()):
        if k in data:
            st.session_state[k] = data[k]
    if "saved_programs" in data:
        st.session_state["saved_programs"] = [tuple(pair) for pair in data["saved_programs"]]


local_storage = None
if LocalStorage is not None:
    _already_initialized = "tawjih_ls_state" in st.session_state
    local_storage = LocalStorage(key="tawjih_ls_state")

    if not st.session_state.get("_ls_hydrated", False):
        raw = local_storage.getItem(_LS_STORAGE_ITEM_KEY)
        if raw:
            try:
                _apply_stored_state(json.loads(raw))
            except (TypeError, ValueError):
                pass
            st.session_state["_ls_hydrated"] = True
        elif _already_initialized:
            st.session_state["_ls_hydrated"] = True

# =====================================================================
# Shared session state, seeded once (falling back to hardcoded defaults for
# anything localStorage hydration above didn't already supply -- a brand
# new browser, or a key added since the student last saved state). Marks/
# settings widgets only render on the Marks page, but their values persist
# in st.session_state across navigation -- see multipage-apps.md's "Global
# state" pattern -- so this entry file (which runs before every page) can
# always compute a full, current results table regardless of which page is
# showing.
# =====================================================================
# Streamlit drops a widget's key from session_state when a run doesn't render
# that widget, so opening any page other than Marks would reset the track and
# marks to their defaults. Assigning each key to itself keeps the value.
for _k in (*_LS_SIMPLE_KEYS, *_ls_mark_keys()):
    if _k in st.session_state:
        st.session_state[_k] = st.session_state[_k]

st.session_state.setdefault("bac_code", core.BAC_CODE)
bac_code = st.session_state["bac_code"]
bac_config = core.BAC_CONFIGS[bac_code]
track_defaults = core.DEFAULT_MARKS_BY_TRACK[bac_code]

st.session_state.setdefault("sat_control_session", True)
st.session_state.setdefault("student_governorate", core.STUDENT_GOVERNORATE)
st.session_state.setdefault("use_known_rank", True)
st.session_state.setdefault("known_rank_input", core.STUDENT_KNOWN_RANK)
st.session_state.setdefault("saved_programs", [])

# Marks are track-scoped (f"{bac_code}_{code}_main"/"_ctrl") so switching
# tracks on the Marks page doesn't clobber marks entered for another track.
for code, _ in bac_config["terms"]:
    st.session_state.setdefault(f"{bac_code}_{code}_main", track_defaults["main"].get(code, 10.0))
    st.session_state.setdefault(
        f"{bac_code}_{code}_ctrl", track_defaults["control"].get(code, track_defaults["main"].get(code, 10.0))
    )

# Optional 3rd-language subject marks are NOT track-scoped -- "did you sit
# ESP" is a fact about the student, independent of which track's FG is
# being explored.
for code in sorted(core.STUDENT_OPTIONAL_SUBJECTS):
    st.session_state.setdefault(f"{code}_main", core.DEFAULT_MAIN_MARKS.get(code, 10.0))
    st.session_state.setdefault(f"{code}_ctrl", core.DEFAULT_CONTROL_MARKS.get(code, 10.0))

sat_control_session = st.session_state["sat_control_session"]


def _final_mark(main_key, control_key):
    main_val = st.session_state[main_key]
    if not sat_control_session:
        return core.calculate_final_mark(main_val)
    return core.calculate_final_mark(main_val, st.session_state[control_key])


calculated_marks = {
    code: _final_mark(f"{bac_code}_{code}_main", f"{bac_code}_{code}_ctrl") for code, _ in bac_config["terms"]
}
for code in sorted(core.STUDENT_OPTIONAL_SUBJECTS):
    calculated_marks[code] = _final_mark(f"{code}_main", f"{code}_ctrl")

FG = core.compute_fg(calculated_marks, bac_config["terms"])
eval_variables = core.build_eval_variables(calculated_marks, FG)
known_rank = st.session_state["known_rank_input"] if st.session_state["use_known_rank"] else None

results_df = core.prep_data(
    app_db_raw, formulas_raw, bac_code, bac_config["label_ar"],
    institution_gov_df=institution_gov_raw, student_governorate=st.session_state["student_governorate"],
)

table_df = pd.DataFrame()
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
    table_df = results_df.dropna(subset=["T_score"]).copy()

st.session_state["FG"] = FG
st.session_state["known_rank"] = known_rank
st.session_state["table_df"] = table_df
st.session_state["subject_meta"] = core.build_subject_meta(legend_raw)
st.session_state["institution_gov_available"] = institution_gov_raw is not None

page = st.navigation(
    [
        st.Page("app_pages/marks.py", title="Marks", icon=":material/edit_note:"),
        st.Page("app_pages/browse.py", title="Browse", icon=":material/search:"),
        st.Page("app_pages/recommend.py", title="Recommend", icon=":material/target:"),
        st.Page("app_pages/saved.py", title="Saved", icon=":material/star:"),
    ],
    position="top",
)
page.run()

if local_storage is not None and st.session_state.get("_ls_hydrated", False):
    local_storage.setItem(
        _LS_STORAGE_ITEM_KEY, json.dumps(_collect_state_for_storage()), key="tawjih_ls_set",
    )
elif LocalStorage is None:
    st.sidebar.warning(
        "Marks/saved-programs won't persist across reloads — the `streamlit-local-storage` "
        "package (added to requirements.txt) isn't installed. Run `pip install -r "
        "requirements.txt` and reload.",
        icon=":material/warning:",
    )
