# NHANES 2021–2023 Informatics Pipeline

## Table of Contents

1. [Project Overview & Pipeline Architecture](#1-project-overview--pipeline-architecture)
2. [Repository Structure & Quick Start](#2-repository-structure--quick-start)
3. [Dataset, Acquisition, Permissions & Provider Quality](#3-dataset-acquisition-permissions--provider-quality)
4. [Data Standardization & Storage Format](#4-data-standardization--storage-format)
5. [Cleaning & Preprocessing Decisions and Tradeoffs](#5-cleaning--preprocessing-decisions-and-tradeoffs)
6. [Analyses & Validation](#6-analyses--validation)
7. [API Design](#7-api-design)
8. [Dashboard Design & Preview](#8-dashboard-design--preview)
9. [Scalability Plan (2N / 10N)](#9-scalability-plan-2n--10n)
10. [Limitations & Failure Modes](#10-limitations--failure-modes)
11. [Author Contributions](#11-author-contributions)

## 1. Project Overview & Pipeline Architecture

This project builds an end-to-end informatics pipeline from the CDC National Health and Nutrition Examination Survey (NHANES) August 2021–August 2023 public-use release. The planned system covers data acquisition, participant-level integration, codebook-based cleaning, an explicit API, and an interactive dashboard.

- Research theme: [_________________] (Enter the agreed project topic.)
- Project objective: [_________________] (Enter the primary research or product objective.)

```text
[1. Acquisition]       [2. Cleaning]          [3. Explicit API]      [4. Dashboard]
CDC XPT + codebooks -> tidy participant data -> documented endpoints -> interactive views
COMPLETED               COMPLETED               PLANNED                 PLANNED
```

## 2. Repository Structure & Quick Start

### Files maintained by this pipeline

```text
final-project/
├── README.md                         # Project overview and design document
├── .gitignore                        # Local intermediates, environment and helper links
├── data-cleaning/
│   ├── .gitignore                    # Raw XPT and generated participant CSV exclusions
│   ├── README                        # Data-processing notes
│   ├── Data.ipynb                     # Original exploratory notebook
│   ├── build_nhanes_tidy.py           # XPT ingestion, validation and participant merge
│   ├── 01_clean_codes.py              # Codebook-based special-code normalization
│   ├── variable_metadata.csv         # Variable definitions and provenance
│   └── cleaning_code_log.csv         # Audited replacement counts
└── missing-mechanism/
    ├── README.md                     # Detailed methods, diagnostics and validation
    ├── 02_missingness_diagnosis.py    # Eligibility and missingness diagnostics
    ├── 03_multiple_imputation.py      # Five eligibility-restricted MI datasets
    ├── 04_regression_and_sensitivity.py # Pooled regression and sensitivity analyses
    ├── missingness_breakdown.csv
    ├── missingness_mechanism_tests.csv
    ├── imputation_diagnostics.csv
    ├── imputation_trace.csv
    ├── imputation_validation.csv
    ├── analysis1_forest_results.csv
    ├── sensitivity_3a_comparisons.csv
    ├── sensitivity_3a_mnar_tipping.csv
    └── imputed_data/                  # Generated locally; ignored; DO NOT COMMIT
        └── nhanes_mi_1.csv ... nhanes_mi_5.csv
```

The tree lists the core pipeline files and marks the local-only imputation directory. Raw XPT files, generated `nhanes_tidy.csv`/`nhanes_clean.csv`, and the five participant-level imputation CSVs are local artifacts. `imputed_data/` is excluded by the root `.gitignore`; omit it when uploading files through the GitHub website as well. Aggregate diagnostic and regression tables remain tracked for review and downstream API/dashboard use.

### Quick start

Use **Python 3.12** (the validated runtime). The imputation adapter requires **scikit-learn 1.10.0**. From the repository root, create and activate an environment (macOS/Linux):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install numpy pandas scipy statsmodels scikit-learn==1.10.0 threadpoolctl
```

Download the nine module XPT files from the [CDC/NCHS NHANES August 2021–August 2023 data files page](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/) into an external directory. Replace `/path/to/nhanes-xpt` below with that directory, then run acquisition and cleaning from the repository root:

```bash
python data-cleaning/build_nhanes_tidy.py \
  --data-dir /path/to/nhanes-xpt --output-dir data-cleaning
python data-cleaning/01_clean_codes.py \
  --input data-cleaning/nhanes_tidy.csv --output-dir data-cleaning
```

The existing analysis scripts retain their original helper-file lookup conventions. Before the first analysis run in a fresh clone, create these **local-only compatibility links**; all three are ignored by Git. They point to the actual `data-cleaning/` files without changing the analysis code:

```bash
ln -s data-cleaning final-project-data_processing
ln -s ../data-cleaning/01_clean_codes.py missing-mechanism/01_clean_codes.py
ln -s ../data-cleaning/variable_metadata.csv missing-mechanism/variable_metadata.csv
```

Then run the three analysis stages in order, still from the repository root:

```bash
python missing-mechanism/02_missingness_diagnosis.py \
  --input data-cleaning/nhanes_clean.csv \
  --routing-input data-cleaning/nhanes_tidy.csv \
  --output-dir missing-mechanism

python missing-mechanism/03_multiple_imputation.py \
  --input data-cleaning/nhanes_clean.csv \
  --routing-input data-cleaning/nhanes_tidy.csv \
  --breakdown missing-mechanism/missingness_breakdown.csv \
  --output-dir missing-mechanism

python missing-mechanism/04_regression_and_sensitivity.py \
  --input data-cleaning/nhanes_clean.csv \
  --mi-dir missing-mechanism/imputed_data \
  --output-dir missing-mechanism \
  --pa-unit-policy mode
```

Stage 02 writes the missingness tables; stage 03 regenerates the five local imputation CSVs and their diagnostics; stage 04 writes the forest-result and sensitivity CSVs. The scripts print their result summaries and validation checks. Detailed assumptions and audit records are documented in [missing-mechanism/README.md](missing-mechanism/README.md).

API and dashboard startup commands: [_________________] (Add after implementation.)

## 3. Dataset, Acquisition, Permissions & Provider Quality

The integrated table contains 11,933 participants and 55 columns. `SEQN` is the unique participant key and appears once in the final table. Column definitions are maintained in [`variable_metadata.csv`](https://github.com/cbb634-team24-2026/final-project/blob/data_processing/variable_metadata.csv).

| Module | Content | Final columns |
|---|---|---:|
| `DEMO_L` | Demographics, survey weights, and survey design variables | 16 |
| `SLQ_L` | Sleep timing and duration | 6 |
| `PAQ_L` | Leisure-time physical activity and sedentary time | 7 |
| `DR1TOT_L` | Day 1 dietary recall status and nutrient totals | 9 |
| `BMX_L` | Body mass index | 1 |
| `DPQ_L` | PHQ-9 depressive symptom items | 9 |
| `HUQ_L` | Self-rated general health | 1 |
| `FNQ_L` | Anxiety frequency and severity | 2 |
| `OCQ_L` | Employment status, work hours, and work schedule | 4 |
| **Total** |  | **55** |

Topic selection rationale: [_________________] (Explain why this dataset and topic were selected.)

The source is the [CDC/NCHS NHANES August 2021–August 2023 public release](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/). The project uses public-use, de-identified records and does not use protected health information. The data may be used for teaching and public demonstration with appropriate source attribution.

CDC provides each module as an official SAS transport file (`.xpt`) with a corresponding HTML codebook (`.htm`). The codebooks define variable names, labels, response codes, target populations, frequencies, missing categories, and release revision information. This project pins one two-year release; any upstream revision should be reviewed against the code-specific cleaning rules before regeneration.

Dataset-specific limitations: [_________________] (Discuss coverage, self-report, survey design, and fit to the planned research question.)

## 4. Data Standardization & Storage Format

CSV is the current primary storage format because it is portable, human-readable, easy to inspect, and requires no additional binary storage dependency. At the dataset size reported above, CSV read and write performance is not a constraint. If data volume reaches 2N or 10N, the storage layer can be reassessed and migrated to Parquet or SQLite if needed.

Units and descriptions are stored in `variable_metadata.csv` rather than repeated as `*_unit` columns in the participant table. This keeps the fact table normalized, avoids storing identical unit strings for every participant, and provides one auditable location for variable provenance and interpretation.

## 5. Cleaning & Preprocessing Decisions and Tradeoffs

### Participant-level integration

`DEMO_L` is the base table because it contains the full cycle roster. Each of the remaining eight modules is joined to it by `SEQN` with a left join. Every merge uses `validate="one_to_one"`, and every source table must pass `assert SEQN.is_unique` after `SEQN` is converted to `int64`. The script also verifies that the row count never changes during merging.

### XPT format repair

`build_nhanes_tidy.py` reads each file with `pd.read_sas(path, encoding="utf-8")`, which decodes SAS character fields as normal Python strings instead of byte values such as `b'...'`. For numeric columns only, nonmissing values with absolute magnitude below `1e-50` are treated as SAS zero representations and restored to `0.0`. Existing missing values are not modified by this repair.

### Special-code normalization

`01_clean_codes.py` applies variable-specific rules derived from the official module codebooks. Refused, `Don't know`, other explicitly noninformative responses, and empty or whitespace-only character values are converted to `NaN`. The rules are not applied globally because values such as `7`, `9`, `77`, and `99` can be valid measurements or categories in other variables.

The complete variable-level record is available in [`cleaning_code_log.csv`](https://github.com/cbb634-team24-2026/final-project/blob/data_processing/cleaning_code_log.csv). The current run replaced 1,096 cells across 29 variables.

| Module | Variables affected | Cells replaced |
|---|---:|---:|
| `DEMO_L` | 3 | 417 |
| `SLQ_L` | 4 | 284 |
| `PAQ_L` | 5 | 195 |
| `DR1TOT_L` | 1 | 61 |
| `BMX_L` | 0 | 0 |
| `DPQ_L` | 9 | 74 |
| `HUQ_L` | 1 | 7 |
| `FNQ_L` | 2 | 24 |
| `OCQ_L` | 4 | 34 |
| **Total** | **29** | **1,096** |

### Deliberately retained information

- No global `dropna()` is applied, and no missing value is imputed.
- Official valid boundary values are preserved, including `RIDAGEYR == 80`, `DMDHHSIZ == 7`, `INDFMPIR == 5`, and `OCQ180 == 80`; the cleaning script asserts that their counts are unchanged after replacement.
- No derived variables, scores, unit conversions, transformations, or standardization are created at this stage.

Information loss and bias assessment: [_________________] (Explain potential information loss, bias, and why the decisions are acceptable for the planned analyses.)

## 6. Analyses & Validation

### 6.1 Analysis 1 & Sensitivity Analysis (3A): Lifestyle, Depression, and Missing-Data Robustness

This cross-sectional association analysis follows **eligibility diagnosis → 5x MICE under MAR → Rubin-pooled logistic models → sensitivity & MNAR tipping-point checks**. Scripts and results are in [missing-mechanism/](missing-mechanism/), with implementation and technical audits in its [README](missing-mechanism/README.md).

#### 6.1.1 Missingness Diagnosis

[02_missingness_diagnosis.py](missing-mechanism/02_missingness_diagnosis.py) audits **11,933 participants × 55 columns** before adult filtering. Codebook-based eligibility masks distinguish structural NA, residual missingness and unknown eligibility using age, examination/recall status and skip patterns.

Variables with ≥2% residual missingness receive logistic missingness models with age, sex and race/ethnicity, nested likelihood-ratio tests and BH correction of overall p-values. All **11 models** converged. Residual missingness is **17.10%** for income-to-poverty ratio and **13.05–13.27%** for DPQ items.

Outputs: [missingness_breakdown.csv](missing-mechanism/missingness_breakdown.csv) and [missingness_mechanism_tests.csv](missing-mechanism/missingness_mechanism_tests.csv).

#### 6.1.2 Multiple Imputation under MAR

[03_multiple_imputation.py](missing-mechanism/03_multiple_imputation.py) uses eligibility-restricted chained equations with BayesianRidge posterior sampling, **five seeds (42–46)** and **10 sweeps**. Nominal predictors use one-hot coding; coded targets are rounded, and all imputed values respect valid ranges. Each dataset remains **11,933 × 55**, filling **10,259 cells across 23 variables** while preserving observed values, structural/unknown NA and two documented original exceptions.

DPQ010's observed versus imputed-cell mean is **0.480 versus 0.782**, flagged for distribution review. Diagnostics: [imputation_diagnostics.csv](missing-mechanism/imputation_diagnostics.csv), [imputation_trace.csv](missing-mechanism/imputation_trace.csv) and [imputation_validation.csv](missing-mechanism/imputation_validation.csv).

#### 6.1.3 Analytic Cohort & Derived Features

[04_regression_and_sensitivity.py](missing-mechanism/04_regression_and_sensitivity.py) applies identical features to the original and five MI datasets. The baseline is **age ≥20 and RIDSTATR=2 (N=6,064)**. Outcomes are **PHQ-9 ≥10** (all nine items required) and **poor general health (4/5 versus 1–3)**.

Exposures are 5:2 weekday/weekend-average sleep, work hours, sedentary hours/day, activity and BMI. Adjustment includes age per decade, sex, race/ethnicity, education, marital status and income-to-poverty ratio. Reference groups are **7–9 h sleep**, **35–45 h/week work** and **BMI 18.5 to <25**.

Activity is **≥150 total moderate + vigorous minutes/week**, without doubling vigorous minutes. For positive frequencies, missing duration/unit receives the intensity-specific median/mode (**45 minutes; W**); complete-case analysis excludes these repairs. Zero activity frequency gives zero weekly minutes, and missing PHQ-9 totals remain missing. Dietary effects are scaled per **10 percentage points of total-sugar energy** and **5 g fiber/1,000 kcal**.

#### 6.1.4 Analysis 1: Multivariable Logistic Regression

| Model | Outcome and specification | N per imputation |
|---|---|---:|
| 1A | PHQ-9 ≥10; all lifestyle and demographic/SES predictors | 6,064 |
| 1B | Poor general health; same predictors as 1A | 6,064 |
| 1C | PHQ-9 ≥10; 1A plus sugar and fiber among reliable dietary recalls | 4,793 |

Model 1C excludes five of **4,798** reliable recalls with zero energy. Logistic coefficients are Rubin-pooled across five datasets, yielding ORs, 95% CIs, two-sided p-values and FMI.

Selected model 1A results; the output retains all coefficients, including nonsignificant contrasts:

| Exposure / comparison | Adjusted OR (95% CI) |
|---|---|
| Sleep <7 h vs 7–9 h | 1.972 (1.625–2.394) |
| Sleep >9 h vs 7–9 h | 1.262 (1.013–1.572) |
| Not working vs full-time | 1.681 (1.300–2.174) |
| Sedentary time, per hour/day | 1.049 (1.025–1.074) |
| Activity ≥150 vs <150 total min/week | 0.659 (0.553–0.785) |

Model 1B: obesity versus normal BMI has OR **1.957 (1.614–2.374)**. Model 1C: sugar has OR **1.111 (1.016–1.214)** per 10 percentage points; fiber has OR **0.870 (0.765–0.990)** per 5 g/1,000 kcal.

[analysis1_forest_results.csv](missing-mechanism/analysis1_forest_results.csv) contains **98 rows**, including all coefficients and reference groups, for subsequent forest plots/API integration.

#### 6.1.5 Analysis 3A: Sensitivity & MNAR Tipping-Point Analyses

Model 1A is compared with:

1. **Complete case (N=4,432):** exclude missing required features/outcomes and all PA-repaired records. All 21 original PA-repair records are excluded; nine would otherwise have complete derived inputs.
2. **Weighting (N=6,064):** use WTMEC2YR as frequency weights with HC0 covariance, then Rubin-pool.
3. **Pregnancy exclusion (N=6,023):** exclude RIDEXPRG=1; retain unknown pregnancy status.
4. **MNAR delta adjustment:** shift only the imputed PHQ-9 totals of **854** adults with originally incomplete items by integer **δ=−4 through +4**, clip to [0,27], reclassify at 10 and refit/pool. Originally complete scores remain unchanged.

[sensitivity_3a_comparisons.csv](missing-mechanism/sensitivity_3a_comparisons.csv) contains **100 rows** across the four model settings; [sensitivity_3a_mnar_tipping.csv](missing-mechanism/sensitivity_3a_mnar_tipping.csv) contains **90 rows** tracking ten lifestyle coefficients across nine deltas.

Only **sleep >9 h** changes its nominal p<0.05 decision: baseline **p=0.03797**, nearest tipping deltas **−1 (p=0.07121)** and **+2 (p=0.07431)**. Flips occur at **−4, −3, −2, −1, +2 and +3**; significance returns at **+4 (p=0.03624)**, showing a nonmonotonic pattern. The other nine lifestyle coefficients retain their baseline significance status. Detailed repair counts and audit records remain in the [analysis README](missing-mechanism/README.md#completed-regression-run-and-checks-2026-12-10).

## 7. API Design

This section will specify explicit endpoint contracts, parameters, response schemas, error handling, and data-access boundaries after API development begins.

## 8. Dashboard Design & Preview

This section will document dashboard users, views, filters, interactions, and preview images after the interface is implemented.

## 9. Scalability Plan (2N / 10N)

This section will evaluate storage, processing, API, and rendering behavior at two and ten times the current data volume.

## 10. Limitations & Failure Modes

**Analysis 1 & Sensitivity Analysis (3A):** MAR is an untestable assumption; missingness diagnostics cannot establish it, and the MNAR delta grid covers only selected departures. DPQ imputed means were higher than observed means (e.g., DPQ010: 0.782 vs 0.480), potentially reflecting both conditional differences and distortion from Gaussian draws with rounding/clipping, which may affect PHQ-9 classification. Activity duration/unit gaps were filled deterministically using intensity-specific medians/modes, without propagating repair uncertainty; the 150-minute indicator also sums moderate and vigorous minutes without intensity weighting. Using raw WTMEC2YR as frequency weights with HC0 does not account for NHANES strata/PSUs and can understate within-imputation uncertainty, so weighted results are exploratory rather than design-based population inference. All findings are cross-sectional associations, not causal effects. Further diagnostics are documented in [missing-mechanism/README.md](missing-mechanism/README.md).

## 11. Author Contributions

[_________________] (List each team member and their specific contributions.)
