"""Read-only adult-cohort overview and explicit analytic-variable provenance."""
import numpy as np
import pandas as pd

MODULE_LABELS = {
    "DEMO_L": "Demographics", "SLQ_L": "Sleep", "PAQ_L": "Physical activity",
    "DR1TOT_L": "Dietary intake", "BMX_L": "Body measurements", "DPQ_L": "Depression",
    "HUQ_L": "General health", "FNQ_L": "Anxiety", "OCQ_L": "Occupation",
}
# code, label, module, domain, role, unit/coding. These describe the existing pipeline.
VARIABLE_SPECS = [
    ("sleep_avg_hrs", "Average sleep duration", "SLQ_L", "Lifestyle", "Core Exposure", "Hours/day; (5 × weekday + 2 × weekend sleep) / 7."),
    ("sleep_duration_diff", "Weekday–weekend sleep difference", "SLQ_L", "Lifestyle", "Core Exposure", "Hours; absolute difference between SLD012 and SLD013."),
    ("mvpa_min_wk", "Moderate-to-vigorous activity", "PAQ_L", "Lifestyle", "Core Exposure", "Minutes/week; moderate + vigorous minutes, without doubling vigorous activity. Zero frequency yields zero; repaired PA values remain missing for complete-case clustering."),
    ("sedentary_hrs_day", "Sedentary time", "PAQ_L", "Lifestyle", "Core Exposure", "Hours/day; PAD680 / 60."),
    ("energy_kcal", "Daily energy intake", "DR1TOT_L", "Lifestyle", "Core Exposure", "kcal/day; reliable Day 1 recall (DR1DRSTZ = 1) and positive energy only."),
    ("protein_kcal_pct", "Protein energy share", "DR1TOT_L", "Lifestyle", "Core Exposure", "% energy; protein grams × 4 / kcal × 100; reliable positive-energy recalls."),
    ("sugar_kcal_pct", "Sugar energy share", "DR1TOT_L", "Lifestyle", "Core Exposure", "% energy; sugar grams × 4 / kcal × 100; reliable positive-energy recalls."),
    ("fiber_per_1000kcal", "Dietary fiber density", "DR1TOT_L", "Lifestyle", "Core Exposure", "g/1,000 kcal; fiber / (energy / 1,000); reliable positive-energy recalls."),
    ("satfat_kcal_pct", "Saturated fat energy share", "DR1TOT_L", "Lifestyle", "Core Exposure", "% energy; saturated fat grams × 9 / kcal × 100; reliable positive-energy recalls."),
    ("work_hours_wk", "Weekly work hours", "OCQ_L", "Lifestyle", "Core Exposure", "Hours/week; OCQ180 when OCD150 = 1; zero when OCD150 is 2, 3 or 4; unknown employment remains missing."),
    ("RIDAGEYR", "Age", "DEMO_L", "Demographics", "Covariate", "Years; age ≥20; public-use ages ≥80 are top-coded at 80."),
    ("RIAGENDR", "Gender", "DEMO_L", "Demographics", "Covariate", "1 = Male; 2 = Female."),
    ("RIDRETH3", "Race and ethnicity", "DEMO_L", "Demographics", "Covariate", "1 = Mexican American; 2 = Other Hispanic; 3 = Non-Hispanic White; 4 = Non-Hispanic Black; 6 = Non-Hispanic Asian; 7 = Other/multiracial."),
    ("DMDEDUC2", "Education level", "DEMO_L", "Demographics", "Covariate", "1 = Below grade 9; 2 = Grades 9–11; 3 = High school/GED; 4 = Some college/AA; 5 = College graduate or above. Codes 7/9 are missing."),
    ("DMDMARTZ", "Marital status", "DEMO_L", "Demographics", "Covariate", "1 = Married/living with partner; 2 = Widowed/divorced/separated; 3 = Never married. Codes 77/99 are missing."),
    ("DMDHHSIZ", "Household size", "DEMO_L", "Demographics", "Covariate", "People; 7 means seven or more, not a missing code."),
    ("INDFMPIR", "Income-to-poverty ratio", "DEMO_L", "Demographics", "Covariate", "Ratio; 0–5; values ≥5 are top-coded at 5."),
    ("DMDBORN4", "Country of birth", "DEMO_L", "Demographics", "Covariate", "1 = Born in the United States; 2 = Born elsewhere."),
    ("BMI", "Body mass index", "BMX_L", "Health & Psych", "Health Outcome", "kg/m². Obesity is BMI ≥30. BMI categories adjust only sensitivity models for other outcomes. External in lifestyle-only clustering."),
    ("phq9_score", "Depressive symptom score", "DPQ_L", "Health & Psych", "Health Outcome", "PHQ-9 points, 0–27; sum of all nine DPQ items, each 0–3; requires all items. Depression cutoff ≥10 by default."),
    ("general_health", "Self-rated general health", "HUQ_L", "Health & Psych", "Health Outcome", "1 = Excellent; 2 = Very good; 3 = Good; 4 = Fair; 5 = Poor. Regression outcome: 4/5 versus 1–3; codes 7/9 are missing."),
    ("anxiety_frequency", "Anxiety frequency", "FNQ_L", "Health & Psych", "Health Outcome", "FNQ510 recoded: never = 0, a few times/year = 1, monthly = 2, weekly = 3, daily = 4. API binary outcome: FNQ510 in [1,2]."),
    ("anxiety_intensity", "Anxiety intensity", "FNQ_L", "Health & Psych", "Health Outcome", "FNQ520 recoded: a little = 1, between a little/a lot = 2, a lot = 3; zero when FNQ510 = 5 (never)."),
]
SOURCE_LABELS = {
    "SEQN": "Participant identifier", "RIDSTATR": "Examination status", "RIDEXMON": "Examination season",
    "RIDEXPRG": "Pregnancy status", "WTINT2YR": "Interview weight", "WTMEC2YR": "Examination weight",
    "SDMVSTRA": "Survey stratum", "SDMVPSU": "Survey sampling unit", "SLQ300": "Weekday sleep time",
    "SLQ310": "Weekday wake time", "SLD012": "Weekday sleep duration", "SLQ320": "Weekend sleep time",
    "SLQ330": "Weekend wake time", "SLD013": "Weekend sleep duration", "PAD790Q": "Moderate activity frequency",
    "PAD790U": "Moderate activity frequency unit", "PAD800": "Moderate activity duration",
    "PAD810Q": "Vigorous activity frequency", "PAD810U": "Vigorous activity frequency unit",
    "PAD820": "Vigorous activity duration", "PAD680": "Sedentary minutes per day", "WTDRD1": "Dietary recall weight",
    "DR1DRSTZ": "Dietary recall status", "DR1DAY": "Dietary recall day", "DR1_300": "Food intake relative to usual",
    "DR1TKCAL": "Energy intake", "DR1TPROT": "Protein intake", "DR1TSUGR": "Sugar intake",
    "DR1TFIBE": "Dietary fiber intake", "DR1TSFAT": "Saturated fat intake",
    "DPQ010": "Little interest or pleasure", "DPQ020": "Low mood", "DPQ030": "Sleep problems",
    "DPQ040": "Fatigue", "DPQ050": "Appetite changes", "DPQ060": "Negative self-perception",
    "DPQ070": "Concentration difficulties", "DPQ080": "Slowing or restlessness", "DPQ090": "Thoughts of death or self-harm",
    "FNQ510": "Reported anxiety frequency", "FNQ520": "Reported anxiety intensity", "OCD150": "Employment status",
    "OCQ180": "Reported weekly work hours", "OCQ215": "Workdays per week", "OCQ383": "Reason for not working",
    "Intercept": "Model intercept", "sleep_cat": "Sleep category", "work_hours_cat": "Work-hours category",
    "bmi_cat": "Body mass index category", "meets_pa_guidelines": "Activity at least 150 minutes per week",
    "RIDAGEYR_per10": "Age per 10 years", "sugar_kcal_pct_per10": "Sugar energy share per 10 percentage points",
    "fiber_per_1000kcal_per5": "Dietary fiber density per 5 g/1,000 kcal",
    **{row[0]: row[1] for row in VARIABLE_SPECS},
}


def build_overview(raw, data, engine, records):
    """All completeness denominators use adult person-feature cells after skip recoding.

    Dietary status ineligible for reliable recall is structural unavailability.
    Unknown eligibility, invalid energy, and missing derivation inputs are residual
    missingness. Structural zeros (no work/activity/anxiety) are observed values.
    Module rows aggregate the same 23 features; they are not the 55-source-column audit.
    """
    n = len(data)
    if n == 0:
        raise ValueError("The adult examination cohort is empty")
    variables = [dict(zip(["code", "label", "module", "domain", "analytic_role", "unit_or_coding"], row))
                 for row in VARIABLE_SPECS]
    for row in variables:
        row["display_name"] = f"{row['label']} ({row['code']})"
    diet_n = int((data.valid_diet & data.DR1TKCAL.gt(0)).sum())
    life_n = int(data[engine.feature_sets["lifestyle"]].notna().all(axis=1).sum())
    all_n = int(data[engine.feature_sets["all"]].notna().all(axis=1).sum())
    stages = [
        ("total", "Total NHANES 2021–2023 Participants", len(raw), "All participants in the linked source table; includes children and non-examined participants.", "source"),
        ("adult", "Adult Examination Cohort (Age ≥ 20, RIDSTATR = 2)", n, "Age ≥20 and completed examination; denominator for all retention percentages.", "baseline"),
        ("diet", "Regression with Diet Covariates (Model 1C)", diet_n, "Adult baseline with reliable Day 1 recall and positive energy; other Model 1C variables use multiple imputation.", "adult"),
        ("lifestyle", "Lifestyle Complete-Case Clustering Sample", life_n, "Adult baseline complete on all ten lifestyle inputs, with PA repairs reverted to missing.", "adult"),
        ("all", "All-Features Complete-Case Sample (23 vars)", all_n, "Adult baseline complete on all 23 lifestyle, demographic and health features.", "adult"),
    ]
    funnel = [dict(stage=key, label=label, n=count, pct_of_baseline=100 * count / n,
                   exclusion_criteria=note, parent=parent) for key, label, count, note, parent in stages]
    complete = []
    for variable in variables:
        code = variable["code"]
        missing = data[code].isna()
        structural = (missing & data.DR1DRSTZ.notna() & ~data.valid_diet
                      if variable["module"] == "DR1TOT_L" else pd.Series(False, index=data.index))
        counts = dict(total_n=n, observed_n=int((~missing).sum()), structural_skip_n=int(structural.sum()),
                      true_missing_n=int((missing & ~structural).sum()))
        complete.append(dict(code=code, label=variable["label"], display_name=variable["display_name"],
                             module=variable["module"], **counts))
    by_variable = pd.DataFrame(complete)
    by_module = by_variable.groupby("module", sort=False)[["total_n", "observed_n", "structural_skip_n", "true_missing_n"]].sum().reset_index()
    by_module["code"] = by_module.module
    by_module["label"] = by_module.module.map(MODULE_LABELS)
    by_module["display_name"] = by_module.label + " (" + by_module.module + ")"
    by_module["n_features"] = by_module.module.map(by_variable.groupby("module").size())
    for table in (by_variable, by_module):
        for key in ("observed", "structural_skip", "true_missing"):
            table[key + "_pct"] = 100 * table[key + "_n"] / table.total_n
    thresholds = {"sleep_avg_hrs": [7, 9], "mvpa_min_wk": [150], "sedentary_hrs_day": [],
                  "work_hours_wk": [35, 45], "phq9_score": [10], "BMI": [25, 30]}
    audit = engine.skewness_audit(data).set_index("variable")
    distributions = []
    for code, cutoffs in thresholds.items():
        values = data[code].dropna().astype(float)
        counts, edges = np.histogram(values, bins=24) if len(values) else (np.zeros(24, dtype=int), np.linspace(0, 1, 25))
        summary = records(pd.DataFrame([dict(median=values.median(), q1=values.quantile(.25),
            q3=values.quantile(.75), skewness=values.skew() if len(values) >= 3 and values.nunique() > 1 else None)]))[0]
        distributions.append(dict(code=code, label=SOURCE_LABELS[code], display_name=f"{SOURCE_LABELS[code]} ({code})",
            n_observed=len(values), n_missing=n - len(values), bin_edges=edges.tolist(), counts=counts.tolist(),
            thresholds=cutoffs, clustering_transform=audit.loc[code, "transform"], **summary))
    return dict(cohort_n=n, total_n=len(raw), cohort_funnel=funnel, variables=variables,
        modules=[dict(code=c, label=label, display_name=f"{label} ({c})") for c, label in MODULE_LABELS.items()],
        variable_labels=SOURCE_LABELS, completeness_by_variable=records(by_variable),
        completeness_by_module=records(by_module), distributions=distributions,
        completeness_basis="Adult examination cohort; 23 derived analytic features, before statistical imputation. Module denominators are participant-feature cells. Routing-derived zeros count as observed; unavailable reliable dietary recalls are structural skips. True Missing means residual missingness, including unknown routing or failed derivation inputs.",
        funnel_note="Diet regression and complete-case clustering are analysis branches from the adult baseline, not consecutive exclusions. The source total exceeds 100% of the adult baseline.")
