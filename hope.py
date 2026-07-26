# %% [Cell 1: Setup & Load]
import pandas as pd
import numpy as np
import re
import json

# 1. Load Datasets
capacity_df = pd.read_csv("data/chosen/capacity.csv")
fiche_details_df = pd.read_csv("data/chosen/fiche_details.csv")
formulas_df = pd.read_csv("data/chosen/formulas.csv")
subject_legend_df = pd.read_csv("data/chosen/subject_legend.csv")
tawjih_scraped_df = pd.read_csv("data/chosen/tawjih_scraped.csv")

# 2. Strip whitespace from string columns across all dataframes
for df in [capacity_df, fiche_details_df, formulas_df, subject_legend_df, tawjih_scraped_df]:
    df.columns = df.columns.str.strip()
    string_cols = df.select_dtypes(include=['object']).columns
    df[string_cols] = df[string_cols].apply(lambda x: x.str.strip() if hasattr(x, 'str') else x)

print("=== DATASETS LOADED SUCCESSFULLY ===")


# %% [Cell 2: Standardize Bac Types]
bac_type_mapping = {
    'Informatique': 'علوم الإعلامية',
    'Lettres': 'آداب',
    'Mathematiques': 'رياضيات',
    'Sciences Experimentales': 'علوم تجريبية',
    'Economie et Gestion': 'اقتصاد وتصرف',
    'Sciences Techniques': 'علوم تقنية',
    'Sport': 'رياضة',
    'العلوم التقنية': 'علوم تقنية',
    'علوم تقنية': 'علوم تقنية',
    'علوم الإعلامية': 'علوم الإعلامية',
    'آداب': 'آداب',
    'رياضيات': 'رياضيات',
    'علوم تجريبية': 'علوم تجريبية',
    'اقتصاد وتصرف': 'اقتصاد وتصرف',
    'رياضة': 'رياضة'
}

bac_code_mapping = {
    'رياضيات': 'MATH',
    'علوم تجريبية': 'EXP',
    'علوم تقنية': 'TECH',
    'علوم الإعلامية': 'INFO',
    'اقتصاد وتصرف': 'ECO',
    'آداب': 'LET',
    'رياضة': 'SPORT'
}

for df in [capacity_df, formulas_df, tawjih_scraped_df]:
    if 'bac_type' in df.columns:
        df['bac_type'] = df['bac_type'].map(bac_type_mapping)

capacity_df['bac_code'] = capacity_df['bac_type'].map(bac_code_mapping)
tawjih_scraped_df['bac_code'] = tawjih_scraped_df['bac_type'].map(bac_code_mapping)
formulas_df['bac_code'] = formulas_df['bac_type'].map(bac_code_mapping)


# %% [Cell 3: Clean Fiche Details]
fiche_column_mapping = {
    'fiche_id': 'fiche_id',
    'نوع الشهادة الجامعية': 'degree_type',
    'مدة الدراسة': 'study_duration',
    'المجال': 'field_of_study',
    'التخصصات': 'specialization',
    'صيغة حساب مجموع النقاط': 'formula_fiche',
    'التنفيل الجغرافي 7%': 'has_geographic_bonus',
    'تتطلب اجتياز اختبارات مسبقة': 'requires_prereq_test',
    'لها شروط خاصة': 'has_special_conditions',
    'آفاق جامعية': 'academic_prospects',
    'آفاق مهنية': 'career_prospects'
}

fiche_details_df = fiche_details_df.rename(columns=fiche_column_mapping)

bool_cols = ['has_geographic_bonus', 'requires_prereq_test', 'has_special_conditions']
bool_mapping = {'نعم': True, 'لا': False}

for col in bool_cols:
    if col in fiche_details_df.columns:
        fiche_details_df[col] = fiche_details_df[col].map(bool_mapping).fillna(False).astype(bool)

fiche_details_df['duration_years'] = (
    fiche_details_df['study_duration']
    .str.extract(r'(\d+)')
    .fillna(3)
    .astype(int)
)


# %% [Cell 4: Corrected Merge & Multi-Condition Eligibility]
# 1. Format Program Codes
capacity_df['program_code'] = capacity_df['program_code'].astype(str).str.zfill(5)
tawjih_scraped_df['program_code'] = tawjih_scraped_df['program_code'].astype(str).str.zfill(5)

capacity_df['program_code_3digit'] = capacity_df['program_code'].str[:3]
formulas_df['program_code_3digit'] = formulas_df['program_code_3digit'].astype(str).str.zfill(3)

# Preserve original formula as fallback
if 'formula' in capacity_df.columns:
    capacity_df = capacity_df.rename(columns={'formula': 'formula_scraped'})

# 2. Merge Official Formulas strictly from formulas.csv
formulas_df_clean = formulas_df[['program_code_3digit', 'bac_type', 'formula']].rename(
    columns={'formula': 'formula_official'}
)

capacity_merged_df = pd.merge(
    capacity_df,
    formulas_df_clean,
    on=['program_code_3digit', 'bac_type'],
    how='left'
)

# 3. Fill missing numeric scores consistently
capacity_merged_df['score_2025'] = capacity_merged_df['score_2025'].fillna(0.0)
capacity_merged_df['orientation_score'] = capacity_merged_df['orientation_score'].fillna(0.0)

# 4. Multi-Condition Eligibility Evaluation
has_official_formula = capacity_merged_df['formula_official'].notnull()
has_cutoff_score = (capacity_merged_df['orientation_score'] > 0.0) | (capacity_merged_df['score_2025'] > 0.0)

# RULE: Eligible if formula exists OR if historical score exists (>0)
capacity_merged_df['is_eligible'] = has_official_formula | has_cutoff_score

def classify_program_status(row):
    if not row['is_eligible']:
        return 'NOT_ELIGIBLE'
    elif (row['orientation_score'] > 0.0) or (row['score_2025'] > 0.0):
        return 'ELIGIBLE_WITH_CUTOFF'
    else:
        return 'ELIGIBLE_NO_CUTOFF'  # New program or unfilled capacity

capacity_merged_df['status_code'] = capacity_merged_df.apply(classify_program_status, axis=1)

# 5. Merge Metadata
program_metadata = tawjih_scraped_df[
    ['program_code', 'program_name', 'fiche_id', 'institution', 'university']
].drop_duplicates(subset=['program_code'])

capacity_merged_df = pd.merge(
    capacity_merged_df,
    program_metadata,
    on='program_code',
    how='left'
)

fiche_cols_to_merge = [
    'fiche_id', 'degree_type', 'duration_years', 'field_of_study', 
    'specialization', 'formula_fiche', 'has_geographic_bonus', 
    'requires_prereq_test', 'has_special_conditions', 
    'academic_prospects', 'career_prospects'
]

capacity_merged_df = pd.merge(
    capacity_merged_df,
    fiche_details_df[fiche_cols_to_merge],
    on='fiche_id',
    how='left'
)


# %% [Cell 5: Clean & Resolve Formulas with Zero Contamination]
capacity_merged_df['program_name'] = capacity_merged_df['program_name'].fillna('برنامج جديد 2026')
capacity_merged_df['institution'] = capacity_merged_df['institution'].fillna('مؤسسة جديدة 2026')
capacity_merged_df['university'] = capacity_merged_df['university'].fillna('جامعة جديدة 2026')

# Resolve Formula Priority:
# - IF NOT ELIGIBLE -> Always None
# - IF ELIGIBLE -> Official formula > Scraped formula > Fiche formula
def resolve_formula(row):
    if not row['is_eligible']:
        return None
    
    if pd.notnull(row['formula_official']) and str(row['formula_official']).strip():
        return str(row['formula_official'])
    
    if 'formula_scraped' in row and pd.notnull(row['formula_scraped']) and str(row['formula_scraped']).strip():
        return str(row['formula_scraped'])
        
    if 'formula_fiche' in row and pd.notnull(row['formula_fiche']) and str(row['formula_fiche']).strip():
        return str(row['formula_fiche'])
        
    return None

capacity_merged_df['formula_raw'] = capacity_merged_df.apply(resolve_formula, axis=1)

capacity_merged_df['formula_clean'] = (
    capacity_merged_df['formula_raw']
    .fillna('')
    .str.replace(' ', '')
    .str.replace('AR', 'A')
)

def parse_formula_weights(formula_str):
    if not isinstance(formula_str, str) or not formula_str:
        return {}
    components = formula_str.split('+')
    parsed_weights = {}
    for comp in components:
        match = re.match(r'^([\d\.]+)?\*?([A-Za-z]+)$', comp)
        if match:
            coeff, subject = match.groups()
            parsed_weights[subject] = float(coeff) if coeff else 1.0
        else:
            parsed_weights[comp] = 1.0
    return parsed_weights

capacity_merged_df['formula_weights'] = capacity_merged_df['formula_clean'].apply(parse_formula_weights)
capacity_merged_df['formula_weights_json'] = capacity_merged_df['formula_weights'].apply(json.dumps)

print("=== RECONCILIATION SUMMARY ===")
print(capacity_merged_df['status_code'].value_counts())


# %% [Cell 6: Final Export]
final_columns = [
    'program_code',
    'bac_code', 
    'bac_type',
    'program_name',
    'institution',
    'university',
    'degree_type',
    'duration_years',
    'field_of_study',
    'specialization',
    'is_eligible',
    'status_code',
    'formula_clean',
    'formula_weights_json',
    'capacity_2026',
    'score_2025',
    'orientation_score', 
    'has_geographic_bonus',
    'requires_prereq_test',
    'has_special_conditions',
    'academic_prospects',
    'career_prospects',
    'fiche_id'
]

app_database_df = capacity_merged_df[final_columns].copy()

app_database_df = app_database_df.sort_values(
    by=['university', 'institution', 'program_code', 'bac_code']
).reset_index(drop=True)

csv_filename = "tawjih_2026_master_database.csv"
json_filename = "tawjih_2026_master_database.json"

app_database_df.to_csv(csv_filename, index=False, encoding='utf-8-sig')
app_database_df.to_json(json_filename, orient='records', force_ascii=False, indent=4)

print("\n=== SUCCESS: EXPORT COMPLETED ===")
print(f"Final App Database Shape: {app_database_df.shape}")