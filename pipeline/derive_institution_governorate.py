"""Derive an institution -> governorate mapping for the geographic bonus
(التنفيل الجغرافي, +7% — see the GEOGRAPHIC BONUS section of tawjih_core.py
and CLAUDE.md), by pattern-matching the `institution` column of
data/tawjih_2026_master_database.csv against known governorate/city names.

Neither the master DB nor raw/guide_2026_tp.pdf has a structured location
field — institution names just embed the city as free text (e.g. "المعهد
العالي للدراسات التكنولوجية بصفاقس"), with the "بـ" preposition fused
directly onto the city name (no space), which is why this matches by plain
substring search rather than word-boundary regex.

Two confidence tiers, in match order (longest keyword first, so e.g. "بن
عروس" doesn't get shadowed by some shorter false-positive):
  1. GOVERNORATE keyword (one of the 24 canonical governorate names from
     tawjih_core.GOVERNORATES) -> high confidence, needs_review=False.
  2. SECONDARY_CITY keyword (a known delegation/city within a governorate,
     for institutions named after a city that isn't itself a governorate
     capital, e.g. "قصر هلال" -> المنستير) -> medium confidence. This list
     was compiled from general knowledge of Tunisian administrative
     geography, not cross-checked delegation-by-delegation against an
     official source, so every match here is flagged needs_review=True
     regardless of hit — spot-check before trusting it.
  Institutions matching neither are also needs_review=True with governorate
  left blank.

This script does not touch data/ — it's a derivation pass. Output review
workflow mirrors the PDF-correction pipeline (apply_pdf_corrections.py):
inspect pipeline/institution_governorate_extracted.csv, hand-correct any
needs_review=True rows, then copy/rename the reviewed file to
data/institution_governorate.csv yourself once it looks right.

Usage:
    python pipeline/derive_institution_governorate.py

Output: pipeline/institution_governorate_extracted.csv, plus a summary
printed to stdout (counts by confidence tier, and any governorate with
suspiciously few institutions mapped to it, which usually means a keyword
typo rather than a real gap).
"""

import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
import tawjih_core as core  # noqa: E402

MASTER_DB_PATH = PROJECT_ROOT / "data" / "tawjih_2026_master_database.csv"
OUTPUT_PATH = Path(__file__).resolve().parent / "institution_governorate_extracted.csv"

# Known delegation/city -> governorate, for institutions named after a city
# that isn't itself a governorate capital. Best-effort from general
# knowledge of Tunisia's administrative map — NOT verified against an
# official delegation list, hence every match is flagged needs_review.
SECONDARY_CITY_TO_GOVERNORATE = {
    # Greater Tunis campuses
    "المنار": "تونس", "قرطاج": "تونس", "الكرم": "تونس", "باردو": "تونس",
    "المرسى": "تونس", "سيدي بوسعيد": "تونس", "منزه": "تونس",
    "رادس": "بن عروس", "حمام الأنف": "بن عروس", "المروج": "بن عروس",
    "مقرين": "بن عروس", "الزهراء": "بن عروس",
    "سكرة": "أريانة", "رواد": "أريانة",
    "دوار هيشر": "منوبة", "وادي الليل": "منوبة", "برج العامري": "منوبة", "طبربة": "منوبة",
    # Nabeul
    "قربة": "نابل", "قليبية": "نابل", "الحمامات": "نابل", "منزل تميم": "نابل",
    "قرمبالية": "نابل", "منزل بوزلفة": "نابل", "دار شعبان": "نابل", "الهوارية": "نابل",
    # Bizerte
    "منزل بورقيبة": "بنزرت", "ماطر": "بنزرت", "رأس الجبل": "بنزرت", "سجنان": "بنزرت",
    # Béja
    "مجاز الباب": "باجة", "تستور": "باجة", "نفزة": "باجة", "تبرسق": "باجة",
    # Jendouba
    "بوسالم": "جندوبة", "طبرقة": "جندوبة", "عين دراهم": "جندوبة", "فرنانة": "جندوبة",
    # Kef
    "الدهماني": "الكاف", "تاجروين": "الكاف",
    # Siliana
    "بوعرادة": "سليانة", "مكثر": "سليانة", "الروحية": "سليانة",
    # Kairouan
    "حفوز": "القيروان", "بوحجلة": "القيروان", "نصر الله": "القيروان", "الوسلاتية": "القيروان",
    # Kasserine
    "سبيطلة": "القصرين", "فريانة": "القصرين", "تالة": "القصرين", "فوسانة": "القصرين",
    # Sidi Bouzid
    "المكناسي": "سيدي بوزيد", "جلمة": "سيدي بوزيد", "بئر الحفي": "سيدي بوزيد",
    # Sousse
    "مساكن": "سوسة", "القلعة الكبرى": "سوسة", "القلعة الصغرى": "سوسة",
    "الحمام سوسة": "سوسة", "حمام سوسة": "سوسة", "أكودة": "سوسة", "النفيضة": "سوسة",
    "سيدي بوعلي": "سوسة",
    # Monastir
    "جمال": "المنستير", "قصر هلال": "المنستير", "موكنين": "المنستير", "البقالطة": "المنستير",
    "الساحلين": "المنستير", "طبلبة": "المنستير", "زرمدين": "المنستير",
    # Mahdia
    "الجم": "المهدية", "قصور الساف": "المهدية", "ملولش": "المهدية", "بومرداس": "المهدية",
    "الشابة": "المهدية", "سيدي علوان": "المهدية",
    # Sfax
    "ساقية الزيت": "صفاقس", "ساقية الدائر": "صفاقس", "جبنيانة": "صفاقس", "عقارب": "صفاقس",
    "بئر علي بن خليفة": "صفاقس", "الحنشة": "صفاقس", "المحرس": "صفاقس", "منزل شاكر": "صفاقس",
    "العامرة": "صفاقس", "كركنة": "صفاقس",
    # Gabès
    "مارث": "قابس", "المطوية": "قابس", "غنوش": "قابس", "منزل الحبيب": "قابس", "شنني": "قابس",
    # Medenine
    "بن قردان": "مدنين", "جربة": "مدنين", "حومة السوق": "مدنين", "ميدون": "مدنين",
    "أجيم": "مدنين", "جرجيس": "مدنين",
    # Tataouine
    "غمراسن": "تطاوين", "بئر الأحمر": "تطاوين", "ذهيبة": "تطاوين", "رمادة": "تطاوين",
    # Gafsa
    "المتلوي": "قفصة", "أم العرائس": "قفصة", "الرديف": "قفصة",
    # Tozeur
    "دقاش": "توزر", "نفطة": "توزر", "تمغزة": "توزر",
    # Kebili
    "دوز": "قبلي", "سوق الأحد": "قبلي",
}


def match_governorate(institution):
    """Longest-keyword-first substring match. Returns (governorate,
    match_method) where match_method is 'governorate_capital',
    'known_city', or 'unmatched'.

    Tries each keyword against the text as-is, then again with all spaces
    stripped from both sides — multi-word city names (e.g. "قصر هلال") can
    appear run together with no space in the source data (e.g.
    "بقصرهلال"), and a plain substring check misses that."""
    text = str(institution)
    text_nospace = text.replace(" ", "")

    for gov in sorted(core.GOVERNORATES, key=len, reverse=True):
        if gov in text or gov.replace(" ", "") in text_nospace:
            return gov, "governorate_capital"

    for city in sorted(SECONDARY_CITY_TO_GOVERNORATE, key=len, reverse=True):
        if city in text or city.replace(" ", "") in text_nospace:
            return SECONDARY_CITY_TO_GOVERNORATE[city], "known_city"

    return None, "unmatched"


def main():
    master_df = pd.read_csv(MASTER_DB_PATH, encoding="utf-8-sig")
    institutions = (
        master_df[["institution", "university"]]
        .drop_duplicates(subset=["institution"])
        .dropna(subset=["institution"])
    )

    rows = []
    for _, row in institutions.iterrows():
        gov, method = match_governorate(row["institution"])
        rows.append({
            "institution": row["institution"],
            "university": row["university"],
            "governorate": gov,
            "match_method": method,
            "needs_review": method != "governorate_capital",
        })

    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUTPUT_PATH, index=False, encoding="utf-8-sig")

    print(f"Institutions processed: {len(out_df)}")
    print(out_df["match_method"].value_counts().to_string())
    print(f"needs_review=True: {out_df['needs_review'].sum()} / {len(out_df)}")

    print("\nInstitutions per governorate (sanity check — anything at 0 or")
    print("suspiciously low probably means a keyword typo above):")
    counts = out_df.dropna(subset=["governorate"])["governorate"].value_counts()
    for gov in core.GOVERNORATES:
        print(f"  {gov} ({core.GOVERNORATES[gov]}): {counts.get(gov, 0)}")

    unmatched = out_df[out_df["match_method"] == "unmatched"]
    if not unmatched.empty:
        print(f"\nUnmatched institutions ({len(unmatched)}) — review these by hand:")
        for inst in unmatched["institution"].head(30):
            print(f"  {inst}")

    print(f"\nWrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
