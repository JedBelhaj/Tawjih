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
  track has its own FG formula (different subject coefficients). Only INFO
  is currently implemented — see `BAC_CONFIG` in
  [tawjih_core.py](tawjih_core.py) (generalizing to the rest is todo item 7).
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
  A per-student rank among all Bac Info candidates does **not currently
  exist as a column in the data** — this needs to be derived/estimated
  (e.g. from the distribution of scores in the dataset) as part of todo
  item 5. Don't assume a `rank` column exists; check the data first.
- **Reach / Match / Safety**: framing used both in the current search UI
  (`above_input`/`below_input` margins) and in the planned recommender
  (todo item 7) — students get 10 official preference slots, and the plan is
  3 reach / 4 match / 3 safety picks.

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
  source of truth for bonus formulas. The master DB's own `formula_clean`
  column is discarded entirely by `prep_data()` (decided 2026-07-26, after
  finding ~122 INFO programs where the two sources genuinely disagreed —
  not just case/alias differences, e.g. program 57318 was `FG+M` in
  formulas.csv vs `FG+(M+SP+Algo)/3` in formula_clean). A program with no
  formulas.csv entry for its 3-digit code + bac_code falls back to plain
  `FG` (no bonus), never to the master DB's formula_clean value.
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

## App (`app.py`) and `tawjih_core.py`
The data/formula logic (file loading, `prep_data()`, FG/formula-eval) lives
in [tawjih_core.py](tawjih_core.py) — plain Python, no Streamlit import, so
it can be unit-tested directly (see `tests/`). `app.py` is Streamlit-only:
it imports `tawjih_core` and just renders the marks form + results table.
Per current priorities this is a minimal table-only testing UI for Bac Info
only (not yet generalized to other tracks — that's todo item 7).

Styling/theme: dark theme via [.streamlit/config.toml](.streamlit/config.toml)
plus inline CSS in `app.py`.

## Tests (`tests/`)
Pytest suite over `tawjih_core.py`, run with `pytest` from the project root
(config in [pytest.ini](pytest.ini); `pytest` is in requirements.txt).
- `test_fg_calculation.py`: pure formula/marks-math checks, no data files
  needed.
- `test_data_integrity.py`: general master-database sanity checks
  (duplicates, bac_code↔bac_type consistency, non-negative scores/capacity,
  fiche_id linkage).
- `test_info_track.py`: INFO-specific checks, including pinning that
  `formula_clean` is sourced only from formulas.csv (see Data section above).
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
