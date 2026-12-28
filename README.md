# Tawjih: Tunisian University Orientation Tool

Tawjih helps Tunisian baccalaureate students see which university programs they can realistically get into, based on their marks.

The official data is published as PDFs that are hard to search, and each program uses its own admission formula. This project turns that data into a clean, tested dataset and puts a simple web app on top of it.

![Marks page](docs/marks.png)

## What it does

- **Computes your score** for any of the 7 bac tracks, including the control session and each program's own bonus formula
- **Lists the programs open to your track**, with 2025 cutoffs, 2026 seats and your margin
- **Estimates your chances** (Reach, Match or Safety) from your score margin and an estimated national rank
- **Recommends 10 programs** (3 reach, 4 match, 3 safety) that fit your preferences and location
- **Applies the +7% geographic bonus** based on your home governorate

## The data

| | |
|---|---|
| Programs | 722 |
| Institutions | 211 |
| Program and bac track combinations | 3,269 |

Pipeline:

1. **Extract** tables from the official 2026 guide (127-page PDF), including fixing Arabic text that comes out reversed
2. **Compare** the result with the master database, row by row
3. **Correct** the differences, with every change logged in `pipeline/corrections_log.csv` and uncertain ones flagged for review
4. **Test** the final dataset and the scoring logic

## Run it

```bash
git clone -b clean_data https://github.com/JedBelhaj/Tawjih.git
cd Tawjih
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Run the tests (145):

```bash
pytest
```

## Project structure

| Path | Role |
|---|---|
| `streamlit_app.py`, `app_pages/` | Web app: Marks, Browse, Recommend, Saved |
| `tawjih_core.py` | Scoring, eligibility, rank estimate and recommender, with no UI code |
| `pipeline/` | PDF extraction, comparison and corrections |
| `data/` | Final datasets |
| `tests/` | Pytest suite |

## Limits

- The recommender is rule-based, not a machine learning model. You can trace every suggestion back to a score.
- National ranks are not published, so the rank is an estimate built from cutoffs and seat numbers.
- New programs have no past cutoff. Theirs is estimated from similar programs and marked as such.
- PDF export of saved programs needs a Windows font (Tahoma or Arial).
- This is not an official tool. Always check the ministry's guide before submitting your choices.

## Stack

Python, pandas, pdfplumber, Streamlit, pytest

## Author

Jed Belhaj Mohamed · [LinkedIn](https://linkedin.com/in/jed-belhaj)
