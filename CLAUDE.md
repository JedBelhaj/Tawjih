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
  track has its own FG formula (different subject coefficients) — see
  `BAC_CONFIGS` in [app.py](app.py).
- **FG (Formule Générale)**: the student's global weighted score out of 20,
  computed from their bac subject marks using the track's coefficients.
- **Main vs. control marks**: Tunisian bac has a main session and an optional
  control/makeup session (رسوب/دورة تدارك). If the student sat the control
  session, the final subject mark is `(2*main + control) / 3`.
- **Program formula (`formula_clean`)**: many programs add bonus terms on top
  of FG (e.g. `FG+(M+Info)/2`) using subject codes from
  [data/subject_legend.csv](data/subject_legend.csv). Parsed/evaluated
  dynamically in `parse_and_eval_formula()`.
- **Orientation score / cutoff (`orientation_score`, `score_2025`)**: the
  minimum score that got someone into that program last cycle (2025). A
  program with no prior cutoff is "new" (`status_code == ELIGIBLE_NO_CUTOFF`).
- **Geographic bonus (+7%)**: some programs (`has_geographic_bonus`) give a
  7% score bonus to students from certain governorates/regions. Not yet
  validated as fully correct — see todo item 4.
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
- `formulas.csv`: `program_code_3digit, formula, bac_code` — alternate/
  authoritative source for bonus formulas, merged over `formula_clean` in
  `prep_data()` when present.
- `subject_legend.csv`: `subject_code, subject_name` — maps formula tokens
  (F, M, PH, SP, Ang, A, SVT, Info, HG, Algo, EP, SB, TE, ALL, ESP, IT, Ge,
  STI, Ec) to human-readable French subject names.
- `fiche_details.csv`: extended per-program detail sheets, linked via
  `fiche_id`.
- `analyze_data.py`: read-only EDA/consistency-check script (fiche_id
  overlap, formula token coverage, bac_code<->bac_type mapping, score
  sentinel checks). Run it (`python analyze_data.py`) before trusting the
  data or after any data file changes — this is the main validation tool
  referenced in todo item 3.

## App (`app.py`)
Single-file Streamlit app (`streamlit run app.py`). Currently a full-featured
explorer (marks input → FG calculator → filterable program table → detailed
program "fiche" inspector with the 7% bonus and alternate-location lookup).
Per current priorities, this is being deliberately stripped down to a
minimal table-only testing UI for Bac Info before other tracks/features are
built out — don't be surprised if large parts of this file get removed
rather than extended.

Styling/theme: dark theme via [.streamlit/config.toml](.streamlit/config.toml)
plus inline CSS in `app.py`.

## Conventions
- No test suite yet. Validate changes by running the Streamlit app and by
  running `analyze_data.py` for data-integrity checks.
- Keep Arabic labels/native subject names intact where they come from the
  source data — don't translate data, only UI chrome/comments.
- `.venv` and `todo.md` are gitignored; data files under `data/` are
  currently tracked.
