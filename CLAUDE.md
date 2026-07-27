# Tawjih — Tunisian Bac Orientation Helper

## What this is
A website/tool that helps Tunisian baccalaureate students figure out which
university programs ("tawjih") they can realistically get into, based on
their bac marks. Tunisia's university orientation system works like this:
students compute a formula score (FG, plus per-program bonus formulas) from
their bac marks, then get ranked and assigned to programs by a national
algorithm (MES/orientation) based on that score, declared preferences, and
seat capacity per program. This project reproduces that logic so a student
can explore "what programs am I actually eligible for" before the official
results come out.

The user (owner of this repo) is themselves a Bac Info (علوم الإعلامية)
student — the app currently initializes with their real marks pre-filled so
they can validate the tool against their own case first, then generalize it.

Priorities and current task breakdown live in [todo.md](todo.md) — always
check it before starting work; it's ordered by priority.

## Domain concepts
- **Bac track (`bac_code`)**: INFO, MATH, EXP, ECO, LET, TECH, SPORT. Each
  track has its own FG formula (different subject coefficients), registered
  in `BAC_CONFIGS` in [tawjih_core.py](tawjih_core.py) (`BAC_CONFIG` is kept
  as an alias for `BAC_CONFIGS["INFO"]` — existing code/tests reference it
  directly). INFO's formula was cross-validated against
  `raw/guide_2026_tp.pdf` (see the pipeline section below); the other 6
  tracks' formulas were supplied 2026-07-27 by the user as a photo of the
  official MES orientation-guide table, not run through this repo's own
  PDF-validation pipeline. Trusted after cross-checking: every track's
  coefficients sum to 10 (same invariant as INFO), the image's own INFO row
  matches the already-validated `BAC_CONFIG` exactly, and the image's
  control-session averaging box matches `calculate_final_mark()` exactly.
  `DEFAULT_MARKS_BY_TRACK` holds default marks per track for the marks-entry
  UI — INFO uses the real student's marks (`DEFAULT_MAIN_MARKS`/
  `DEFAULT_CONTROL_MARKS`); the other 6 tracks have no real student behind
  them, so every subject defaults to a neutral 10.0/20 placeholder, editable
  on the Marks screen. `build_eval_variables()`'s subject-code backfill
  (`FULL_SUBJECT_DEFAULTS`, a superset of `OTHER_SUBJECT_DEFAULTS` that also
  covers M/SP/STI/Algo) exists because those four used to be implicitly
  guaranteed present when INFO was the only supported track; generalizing to
  all 7 broke that assumption (a LET/MATH/EXP/ECO/TECH/SPORT student's
  `calculated_marks` has no STI/Algo, and some tracks lack M or SP too) —
  caught by `tests/test_bac_configs.py`.
- **FG (Formule Générale)**: the student's weighted score computed from bac
  subject marks using `BAC_CONFIG["terms"]`, whose coefficients sum to 10 —
  `FG = sum(coef * mark)`, **not** divided by that 10. This is intentional,
  not a bug: real Tunisian orientation cutoffs run well above 20 (e.g. a
  cutoff of 129.5 shows up in the sample data), so FG/T_score are meant to
  be on that same ~0-200 scale, not a /20 scale. (The app's own UI label
  "FG / 20" is arguably the misleading part, not the calculation.)
- **Main vs. control marks**: Tunisian bac has a main session and an optional
  control/makeup session (رسوب/دورة تدارك). If the student sat the control
  session, the final subject mark is `(2*main + control) / 3`.
- **Program formula (`formula_clean`)**: many programs add bonus terms on top
  of FG (e.g. `FG+(M+Info)/2`) using subject codes from
  [data/subject_legend.csv](data/subject_legend.csv), sourced from
  `formulas.csv` (see Data section below). Parsed/evaluated dynamically in
  `parse_and_eval_formula()`.
- **Eligibility (`is_eligible` / `status_code` — don't trust these)**: the
  master DB's own per-row `is_eligible`/`status_code` columns are
  unreliable and are **not** what `prep_data()` uses to decide whether a
  (program, bac_code) row is eligible — decided 2026-07-27, after finding
  program `34588` (كلية العلوم بالمنستير, 3-digit `588`) marked
  `is_eligible=False`/`NOT_ELIGIBLE` for INFO despite `formulas.csv`
  having a real `("588", "FG", "INFO")` entry. Checking further: every
  3-digit code the master DB marks eligible for INFO is already covered
  by `formulas.csv`, which also covers 6 more it wrongly excludes (`159`,
  `161`, `391`, `394`, `396`, `576`). Since a specialization's bac-type
  eligibility is structurally a property of its 3-digit code (shared
  across every institution offering it) rather than something
  institution-specific, and `formulas.csv` was already trusted as the
  sole source of truth for formula *content*, `prep_data()` now sources
  eligibility from it too: a row is eligible iff `formulas.csv` has an
  entry for its `(program_code_3digit, bac_code)` pair
  (`_formulas_eligibility_mask()`). Falls back to the old
  `is_eligible`-based logic (`_master_is_eligible_mask()`) only if
  `formulas_df` is unusable (None/empty) — there's nothing else to derive
  eligibility from in that case.
  - **Follow-on bug found immediately after, same day**: `_row_has_score()`
    (used to compute `has_own_score`/`is_new`) checked
    `status_code != "ELIGIBLE_NO_CUTOFF"` — a negative check that quietly
    relied on only two status values ever reaching it
    (`ELIGIBLE_WITH_CUTOFF`/`ELIGIBLE_NO_CUTOFF`), true only while
    eligibility came from the master DB's own flag (`NOT_ELIGIBLE` rows
    were filtered out before this ran). Once eligibility started coming
    from `formulas.csv`, a `NOT_ELIGIBLE`-status row can pass through
    (program 34588 again: `status_code=NOT_ELIGIBLE`,
    `orientation_score=0` for every bac_code) and the negative check
    wrongly read `NOT_ELIGIBLE` as "has a score", so it showed
    `has_own_score=True`/`is_new=False` despite having no real cutoff at
    all. Fixed to a positive check (`== "ELIGIBLE_WITH_CUTOFF"`), the only
    status value that actually means a real cutoff exists.
- **Optional 3rd-language subjects (`ALL`/`ESP`/`IT`)**: German/Spanish/
  Italian. Unlike the other bonus-formula subjects (Arabic, Philosophy,
  etc.), which get a neutral filler mark via `OTHER_SUBJECT_DEFAULTS` since
  they don't apply to this student's track but everyone still gets *some*
  grade in them, these are subjects a student may or may not have chosen to
  sit at all — no neutral default makes sense. Decided 2026-07-26: this
  student took Spanish (ESP) — real mark still a placeholder, see TODO in
  `DEFAULT_MAIN_MARKS`/`DEFAULT_CONTROL_MARKS` — so programs needing ESP are
  scored normally, while programs needing ALL or IT are **excluded** from
  the eligible-programs table entirely (`STUDENT_OPTIONAL_SUBJECTS` /
  `is_eligible_for_optional_subjects()` / `prep_data()`), not given a fake
  bonus. If this app is ever generalized past this one student (todo item
  7), `STUDENT_OPTIONAL_SUBJECTS` needs to become a real user input.
- **Orientation score / cutoff (`orientation_score`, `score_2025`)**: the
  minimum score that got someone into that program last cycle (2025). A
  program is "new" (`is_new`, 🆕 badge) only if **no bac type at all** has a
  cutoff for it (checked across the full multi-track master DB in
  `prep_data()`, not just the currently-selected bac_code) — decided
  2026-07-26. An established program can still lack a cutoff for one
  specific bac type (e.g. just opened up to INFO students this year); that
  row gets `has_own_score=False` but `is_new=False`, and the UI shows "—"
  for score/margin rather than the 🆕 badge, since the program itself isn't
  new.
- **New-program cutoff theorizing (`estimated_cutoff`,
  `cutoff_estimate_basis`)**: `status_code` only has three values
  (`ELIGIBLE_WITH_CUTOFF` / `ELIGIBLE_NO_CUTOFF` / `NOT_ELIGIBLE` —
  confirmed by checking the actual data), so there's no way to tell a
  genuinely brand-new program apart from one that's simply never filled
  its seats; both just show up as `is_new`. Implemented 2026-07-26,
  `estimate_new_program_cutoffs()` in `tawjih_core.py`: for each `is_new`
  row, blend the mean cutoff of (a) other programs at the same
  institution and (b) the same `program_name` at other institutions,
  averaging whichever of those two comparator groups are non-empty, with
  a track-wide median cutoff as a last-resort fallback if neither
  comparator exists. This is always a theorized number, never real
  history — flagged via `cutoff_estimate_basis`
  (`"institution"`/`"specialization"`/`"institution+specialization"`/
  `"track_median_fallback"`) and surfaced in `ui_cards.py` as "🆕 ~X (est.)"
  and a "theorized" Prediction badge, distinct from real predictions.
  `add_rank_prediction_columns()` calls this internally and runs the
  theorized cutoff through the exact same rank/capacity math as a real
  cutoff (`prediction_is_speculative` marks which rows used it) rather
  than inventing a separate model for new programs.
- **Geographic bonus (+7%, التنفيل الجغرافي)**: real MES rule (confirmed via
  tawjih.tn / orientationtunisie.tn, not in any project data file) — a
  student gets +7% on their score for a program if that program's
  institution is in their **home governorate** (the governorate of the
  lycée where they sat the bac); if the specialization isn't offered there
  at all, the bonus still applies at the **nearest** governorate that does
  offer it. Exempt programs (medicine, engineering-prep, applied
  ed-science, single-institution-nationwide programs) are already flagged
  via the source data's `has_geographic_bonus` column — that part needed no
  extra work. Implemented 2026-07-26 in `tawjih_core.py`:
  - `GOVERNORATES` (24 governorates) / `GOVERNORATE_ADJACENCY` (border
    graph) / `STUDENT_GOVERNORATE` (this student's home governorate — a
    placeholder like the ESP marks; TODO: fill in the real one).
  - `nearest_offering_governorate()`: BFS over `GOVERNORATE_ADJACENCY` for
    the closest governorate offering a given specialization. This is a
    **known approximation** — the real rule is based on actual distance to
    the institution, not governorate-border hop count, and this project has
    no distance data to do better. Rows where eligibility came from this
    fallback (rather than a direct home-governorate match) are flagged
    `geo_bonus_is_approximate=True` and surfaced as "✅ (approx.)" in the UI
    rather than a plain "✅".
  - `add_geographic_bonus_columns()` (called from `prep_data()`): groups
    programs by `program_name` to figure out which governorates offer a
    given specialization. **Assumption, not verified**: `program_name` is
    used as the "same specialization across institutions" key since the
    source data has no more precise grouping column.
  - Institution locations aren't in any source data (checked both the
    master DB and `raw/guide_2026_tp.pdf` — neither has a governorate
    field, only free-text institution names like "...بصفاقس"). Derived via
    `pipeline/derive_institution_governorate.py`, which pattern-matches
    institution names against governorate names (high confidence) and a
    hand-compiled list of secondary city/delegation names (medium
    confidence, flagged `needs_review=True` — not cross-checked against an
    official delegation list). **Not yet run/adopted**: the app looks for
    `data/institution_governorate.csv` (via
    `load_institution_governorates()`) and fails open (bonus applies to
    nothing, never crashes, never guesses) if it's missing — run the
    pipeline script, review `needs_review` rows, then copy the reviewed
    output to `data/institution_governorate.csv` yourself, same adoption
    pattern as the PDF-correction pipeline (see below).
  - The UI's "Your Score" column is the bonus-*inclusive* effective score
    (`T_score * 1.07` where the bonus applies) — that's what actually gets
    compared against the cutoff, not the raw formula score.
- **Rank**: the national system doesn't admit purely by "score >= cutoff" —
  it ranks all students within a bac track by score and fills programs by
  rank order until seats run out, respecting each student's preference list.
  A per-student rank among all Bac Info candidates does **not exist as a
  column in any source file**, and neither does the true size of the
  applicant pool — the national algorithm doesn't publish either. Implemented
  2026-07-26 in `tawjih_core.py` as an estimate, not ground truth:
  - **Model**: treat the whole INFO-eligible program menu as one waterfall
    — sort programs by `orientation_score` descending and accumulate
    `capacity_2026` (proxy for last year's capacity; there's no
    `capacity_2025` column). The cumulative capacity at a given cutoff
    level estimates how many students nationally scored at or above it.
    `build_rank_curve()` builds this mesh; `estimate_rank()` /
    `rank_needed()` (the same function, two names for readability at call
    sites) linearly interpolate over it rather than using a step function
    — a step function keyed on the sparse ~190 actual cutoff values would
    let a score sitting strictly *below* some program's cutoff still land
    in that cutoff's own band and read as a coin-flip, contradicting a
    plain score-vs-cutoff comparison for that exact program. Interpolation
    is monotonic by construction, so it can't disagree in sign with the
    plain comparison (see `test_prediction_sign_matches_plain_score_comparison`).
  - **Known approximation**: pools cutoffs computed under different
    per-program bonus formulas as if on one consistent scale — same
    caveat as the geographic bonus's `program_name` grouping. There's no
    single "your national rank" number; rank is estimated per program,
    using that program's own formula score against the curve built from
    its own INFO-eligible peers.
  - **`add_rank_prediction_columns()`** (called from `streamlit_app.py`
    after `effective_score` is computed, since it needs the
    geo-bonus-inclusive score) adds `estimated_rank`, `rank_needed`,
    `rank_cushion`, and a
    `prediction_score` (0-100, 50 = coin-flip at exactly the cutoff,
    ±50 per one full program-capacity's worth of rank cushion —
    normalizing by the program's own capacity keeps small, ultra-
    competitive programs appropriately more binary than large ones) plus
    a `prediction_label` (`PREDICTION_BANDS`: Safety/Match/Reach,
    thresholds are a judgment call). Rows without their own cutoff
    (`has_own_score` False) get "No data" — there's nothing to compare
    against.
  - **Tuned for grace (2026-07-27)**: `compute_prediction_score()` blends
    the rank-cushion signal above with a second, independent score-margin
    signal (plain score-vs-cutoff), each through a sigmoid
    (`RANK_CUSHION_STEEPNESS`/`SCORE_MARGIN_STEEPNESS`) instead of a hard
    linear clip. Two problems this fixed: (1) with `known_rank` fixed
    across every program, the rank signal alone is blind to a specific
    program's own bonus formula, so a program with a favorable formula
    and a genuinely positive score margin could still read "Reach" from
    rank alone — the score-margin signal corrects that; (2) the old hard
    clip meant any program with a slightly-negative cushion (especially
    low-capacity ones, where a tiny cushion divided by a small capacity
    swings huge) collapsed straight to a 0, and hard-clipped the other
    direction too, crowding results at the extremes with almost nothing
    in "Match" — sigmoids approach but never hit 0/100, spreading results
    more forgivingly. `PREDICTION_BANDS` thresholds loosened slightly
    alongside this (70/30 instead of 75/35).
  - **Validated against real ground truth (2026-07-26)**: this student's
    actual official Ministry rank is 7407 out of 9906 Bac Info candidates
    nationally, by FG (رتبة المجموعة — confirmed to be the same ranking as
    "rank by FG", not a separate metric). Two checks against this:
    summed `capacity_2026` across all 433 INFO-eligible program rows is
    9320 (9153 restricted to rows with a real cutoff) — within ~6-8% of
    the real 9906, validating the capacity-sum-as-population-proxy
    approach. Plugging this student's real FG (92.79, from
    `DEFAULT_MAIN_MARKS`/`DEFAULT_CONTROL_MARKS`) into the raw
    (unanchored) curve gives an estimated rank of ~7571 — within ~2% of
    the real 7407, and pinned as a regression test
    (`test_rank_curve_estimate_stays_close_to_real_official_rank`).
  - **Known rank, used directly**: since the curve has that ~2%
    absolute-position error, `add_rank_prediction_columns()` accepts
    `known_rank` — when a student has a real official rank (this one
    does: `STUDENT_KNOWN_RANK = 7407`, a real confirmed value, not a
    placeholder like `STUDENT_GOVERNORATE`), it's used directly as
    `estimated_rank` for *every* program, with no per-program adjustment.
    An earlier version tried to guess how much each program's own bonus
    formula would shift the student's rank (via the curve's local
    movement) and apply that on top of the known rank — dropped
    2026-07-26 as an unnecessary second layer of approximation on top of
    an already-approximate curve, and confusing to reason about. The
    model is now exactly the algorithm it's meant to implement: sort
    every INFO-eligible program by cutoff, walk down accumulating seats
    (`rank_needed`), and check whether the student's rank is small enough
    to still have a seat by the time the walk reaches a given program.
    Wired into `app_pages/marks.py` as an optional "Official Rank" toggle,
    on by default for this student.
- **Reach / Match / Safety**: framing used both in the Browse screen's
  admission-chance filter and in the rule-based recommender
  (`app_pages/recommend.py`, todo item 7) — students get 10 official
  preference slots, and the recommender picks 3 reach / 4 match / 3 safety.

## Data (all in `data/`)
- `tawjih_2026_master_database.csv` (+ matching `.json`): the core dataset —
  one row per (program, bac_code) eligibility pairing. Key columns:
  `program_code`, `bac_code`, `bac_type` (Arabic label), `program_name`,
  `institution`, `university`, `degree_type`, `duration_years`,
  `field_of_study`, `specialization`, `is_eligible`, `status_code`,
  `formula_clean`, `formula_weights_json`, `capacity_2026`, `score_2025`,
  `orientation_score`, `has_geographic_bonus`, `requires_prereq_test`,
  `has_special_conditions`, `academic_prospects`, `career_prospects`,
  `fiche_id`.
- `formulas.csv`: `program_code_3digit, formula, bac_code` — the **sole**
  source of truth for bonus formulas *and*, as of 2026-07-27, eligibility
  too (see the Domain concepts Eligibility bullet above). The master DB's
  own `formula_clean` column is discarded entirely by `prep_data()`
  (decided 2026-07-26, after finding ~122 INFO programs where the two
  sources genuinely disagreed — not just case/alias differences, e.g.
  program 57318 was `FG+M` in formulas.csv vs `FG+(M+SP+Algo)/3` in
  formula_clean). A program with a formulas.csv entry for its 3-digit
  code + bac_code but no bonus term (`formula` is literally `"FG"`) is
  still eligible, plain FG, no bonus — the fallback-to-`"FG"` case is
  cosmetic, unrelated to eligibility.
- `subject_legend.csv`: `subject_code, subject_name` — maps formula tokens
  (F, M, PH, SP, Ang, A, SVT, Info, HG, Algo, EP, SB, TE, ALL, ESP, IT, Ge,
  STI, Ec) to human-readable French subject names.
- `fiche_details.csv`: extended per-program detail sheets, linked via
  `fiche_id`.
- `institution_governorate.csv` (not yet adopted): `institution, university,
  governorate, match_method, needs_review` — derived by
  `pipeline/derive_institution_governorate.py`, drives the geographic bonus
  (see Domain concepts above). Doesn't exist in `data/` yet; until it's
  generated and adopted, the geographic bonus applies to nothing.
- `analyze_data.py`: read-only EDA/consistency-check script (fiche_id
  overlap, formula token coverage, bac_code<->bac_type mapping, score
  sentinel checks). Run it (`python analyze_data.py`) before trusting the
  data or after any data file changes — this is the main validation tool
  referenced in todo item 3.

## `raw/` and `pipeline/` — PDF-based validation of the master DB
`raw/guide_2026_tp.pdf` (official capacity/orientation guide, 127 pages) is
the ground truth used to validate `tawjih_2026_master_database.csv`
specifically (fiche_details.csv, formulas.csv, and subject_legend.csv were
already considered trustworthy going in — see todo item 3). It turned out to
be a clean, consistently-structured 8-column table repeated per page, not
the messy document it first appeared to be — see `pipeline/extract_pdf_tables.py`'s
docstring for the full column mapping.

**Pipeline scripts** (run in this order; each writes its output, nothing
mutates `data/*.csv` in place):
1. `pipeline/inspect_pdf.py` — one-off probe, dumps raw text/tables from a
   few sample pages. Only useful for exploring a *new* PDF from scratch.
2. `pipeline/extract_pdf_tables.py` -> `pipeline/pdf_extracted.csv`. Handles
   several non-obvious extraction quirks found by trial and error — see its
   docstring: `reverse_arabic()` (this PDF's Arabic extracts in visual
   left-to-right order, not logical reading order — reversed **per line**,
   not as one blob, since whole-blob reversal flips line order and can
   split a parenthesis pair that wraps across two lines), gender-split
   program codes (`split_program_code`), and a `(+)` footnote marker that
   bleeds from the degree-track cell into the bac_type cell
   (`clean_bac_type`).
3. `pipeline/diff_pdf_vs_master.py` -> `pipeline/diff_output/*.csv` +
   console summary. Joins on `(program_code, bac_code)`; `compute_diff()` is
   the reusable entry point (imported by step 4). Maps the PDF's Arabic
   `bac_type` to `bac_code` using labels read from master DB at runtime
   (not hardcoded). Also resolves the `formula_clean` vs `formulas.csv`
   conflict using the PDF as tiebreaker.
4. `pipeline/apply_pdf_corrections.py` -> writes `.corrected.csv` copies plus
   `pipeline/corrections_log.csv` (every change made, old -> new, with a
   `needs_review` flag) without touching the originals — adopting them is a
   manual step. **Done 2026-07-26**: the corrected files were reviewed and
   renamed over `data/tawjih_2026_master_database.csv` and `data/formulas.csv`
   (git tracks both as clean commits beforehand, so the pre-correction
   versions remain recoverable via git history if ever needed). `formula_clean`
   in the master DB itself was left as-is (untouched) since `prep_data()`
   discards it entirely regardless — only `formulas.csv`'s `formula` column
   is what the app actually reads.

**Validation results (as of 2026-07-26, full run across all bac tracks)**:
- Capacity (`capacity_2026`): 0 mismatches — extraction/join methodology
  fully validated by this alone.
- Score: 75 rows where both sides have a score but disagree by >0.05; 117
  rows where master wrongly marks a program "new" (`orientation_score`
  stuck at the `0` sentinel) despite `score_2025` and the PDF agreeing on a
  real cutoff — i.e. the real defect is specifically `orientation_score`
  desyncing from `score_2025`, not missing score data in general (`score_2025`
  needed 0 corrections across all 192 rows once `orientation_score` was
  fixed to match it/the PDF). 1 negligible row the other way.
- **139 rows (~20 program codes) have the literal placeholder string
  `"برنامج جديد 2026"` / `"مؤسسة جديدة 2026"` / `"جامعة جديدة 2026"`** as
  `program_name`/`institution`/`university` — but these are real,
  identifiable programs in the PDF (e.g. program `10360`, `10453`). Their
  `capacity_2026`/`score_2025` were already correct; only the text fields
  were placeholders. `apply_pdf_corrections.py` reconstructs them from the
  PDF's `institution_university_pdf` (university = last parenthetical) and
  `degree_track_pdf` (program name = the `الإجازة/الباكالوريوس/...` phrase)
  — flagged `needs_review=True` since this text reconstruction is
  best-effort, not exact.
- 20 programs exist in the PDF with real data but have **no row at all** in
  master DB — appended by `apply_pdf_corrections.py`, also flagged for
  review.
- Formula: of 970 `formula_clean`-vs-`formulas.csv` conflicts (all tracks),
  `formulas.csv` was correct 933 times (96%, validates trusting it as sole
  source — see Data section above), `formula_clean` was actually right 20
  times, and 17 disagreed with both. All 37 fixed via 14 shared
  `formulas.csv` keys (it's keyed by 3-digit suffix, shared across many full
  program codes — patching one key fixes every program using it, which is
  why the correction log shows 14 entries, not 37).
- 5 rows in master with no PDF match (program `10377`, a different
  credential type — "Baccalauréus" vs the "Licence" degrees the PDF covers;
  plausibly legitimately out of scope, left untouched) and 20 in the PDF
  with no master match (see above).

## `pipeline/derive_institution_governorate.py` — geographic bonus location data
Separate, standalone pipeline (not related to the PDF-validation one above)
that derives `institution -> governorate` for the geographic bonus (see
Domain concepts). Pattern-matches `institution` strings from the master DB
against the 24 governorate names, then a hand-compiled secondary list of
delegation/city names for institutions not named after their governorate
capital (e.g. "قصر هلال" -> المنستير). Output:
`pipeline/institution_governorate_extracted.csv` + a console summary
(match-method counts, per-governorate institution counts as a sanity check,
unmatched institutions printed for manual lookup). Every match that isn't a
direct governorate-name hit is flagged `needs_review=True` — the secondary
city list wasn't cross-checked against an official delegation registry.
Same adoption pattern as the PDF pipeline: review, hand-correct as needed,
then copy to `data/institution_governorate.csv` yourself; nothing is
adopted automatically. **Status: written, not yet run** — the geographic
bonus is code-complete but inert until this file exists in `data/`.

## App (`streamlit_app.py` + `app_pages/`) and `tawjih_core.py`
The data/formula logic (file loading, `prep_data()`, FG/formula-eval,
rank prediction, recommender) lives in [tawjih_core.py](tawjih_core.py) —
plain Python, no Streamlit import, so it can be unit-tested directly (see
`tests/`). Everything Streamlit-only lives elsewhere, structured as a
proper multi-page app (todo item 7, done 2026-07-27 — replaced the earlier
single-page `app.py` table-only testing UI):
- `streamlit_app.py`: entry point. Loads data (cached), seeds
  `st.session_state` defaults (marks, bac track, governorate, known rank —
  track-scoped marks keys so switching tracks doesn't clobber another
  track's entered marks), runs the shared FG → `prep_data()` →
  `add_rank_prediction_columns()` → `safety_margin` pipeline once per
  rerun (reused by every page via `st.session_state["table_df"]`), then
  `st.navigation(...)` across the 3 screens below. This file runs before
  every page load, so it's the single source of truth for "given the
  current session state, what does the results table look like right now".
- `app_pages/marks.py` — Screen 1: bac-track selector + per-track marks
  input, optional 3rd-language subject, home governorate, official rank.
- `app_pages/browse.py` — Screen 2: search + filters (admission-chance
  band, university, field of study, new-programs toggle) + sort, over a
  paginated grid of program cards.
- `app_pages/recommend.py` — Screen 3: the rule-based recommender
  (`core.recommend_programs()`, unchanged) as a step-by-step
  questionnaire — program/university/location preferences, then
  prediction-model settings (`signal_mode`, include-speculative), gated
  behind a submit button (results persist in `st.session_state` across
  unrelated reruns, same pattern as the shared pipeline above).
- `ui_cards.py` — shared `render_program_card()` used by both `browse.py`
  and `recommend.py`, so the two screens look consistent.

Styling/theme: dark theme via [.streamlit/config.toml](.streamlit/config.toml).
No injected CSS — native Streamlit components only (bordered containers,
`st.metric`, `st.badge`, `st.segmented_control`, `st.pagination`), per the
Streamlit-maintained UX skill bundled in this project's own venv
(`.venv/Lib/site-packages/streamlit/.agents/skills/developing-with-streamlit/`),
used as the design reference for this rewrite.

## Tests (`tests/`)
Pytest suite over `tawjih_core.py`, run with `pytest` from the project root
(config in [pytest.ini](pytest.ini); `pytest` is in requirements.txt).
- `test_fg_calculation.py`: pure formula/marks-math checks, no data files
  needed.
- `test_data_integrity.py`: general master-database sanity checks
  (duplicates, bac_code↔bac_type consistency, non-negative scores/capacity,
  fiche_id linkage).
- `test_info_track.py`: INFO-specific checks, including pinning that
  `formula_clean` is sourced only from formulas.csv (see Data section
  above); `_formulas_eligibility_mask()`'s override-vs-fallback behavior
  on synthetic data; and a regression pin that program 34588 (see the
  Eligibility domain-concept bullet) is included in `info_df` despite the
  master DB's own `is_eligible` flag, with `has_own_score=False` and
  `is_new=True` (the `_row_has_score()` follow-on bug, same bullet).
- `test_formula_parsing.py`: parametrized over every distinct `formula_clean`
  used by an INFO-eligible program — asserts each one evaluates cleanly via
  `parse_and_eval_formula_strict()` rather than silently falling back to
  plain FG (which is what the app's lenient `parse_and_eval_formula()` does
  on any eval failure).
- `test_geographic_bonus.py`: governorate-adjacency graph sanity (symmetry,
  no isolated governorates), `nearest_offering_governorate()` BFS logic on
  synthetic data, and `add_geographic_bonus_columns()` end-to-end on
  synthetic institutions (home match, nearest-governorate fallback, exempt
  programs never getting the bonus, fails-open behavior with no
  institution_governorate.csv).
- `test_rank_prediction.py`: `build_rank_curve()`/`estimate_rank()` shape,
  monotonicity, and interpolation checks on synthetic tiers; the key
  correctness property that `prediction_score` never disagrees in sign
  with a plain score-vs-cutoff comparison for the same program; the
  known-rank direct-use math; `compute_prediction_score()`'s blending
  (boundary at 50, never hits hard 0/100, a good score margin can offset
  a bad rank cushion, monotonic in both inputs); and a regression pin
  checking the raw curve estimate stays within 20% of this student's real
  official rank.
- `test_new_program_estimation.py`: `estimate_new_program_cutoffs()`'s
  comparator blending (institution-only, specialization-only, both, and
  the track-median fallback with zero comparators), and that
  `add_rank_prediction_columns()` runs theorized cutoffs through the same
  math while flagging them `prediction_is_speculative`.

This is the primary tool for todo item 3 (validate the data) going forward
— treat `analyze_data.py` as a secondary/exploratory pass.

## Conventions
- Validate changes by running `pytest` (data/formula logic) and by running
  the Streamlit app. `analyze_data.py` remains available for open-ended
  exploratory EDA beyond what the test suite asserts.
- Keep Arabic labels/native subject names intact where they come from the
  source data — don't translate data, only UI chrome/comments.
- `.venv` and `todo.md` are gitignored; data files under `data/` are
  currently tracked.
