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
main
└── README.md                # Project overview and design document

data_processing
├── .gitignore               # Excludes local raw and generated data
├── Data.ipynb               # Original exploratory notebook
├── build_nhanes_tidy.py     # XPT ingestion, selection, validation, and merge
├── 01_clean_codes.py        # Codebook-based special-code normalization
├── variable_metadata.csv    # Variable names, modules, units, and descriptions
└── cleaning_code_log.csv    # Audited replacement counts by variable
```

Raw XPT files and generated participant-level CSV files are local artifacts and are not committed to the repository. The local copies were used to produce the dimensions and audit statistics documented below.

### Quick start

Requirements: Python 3.10 or later with `numpy` and `pandas`.

```bash
python -m pip install numpy pandas
```

Download the nine module XPT files from the [CDC/NCHS NHANES August 2021–August 2023 data files page](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/) and store them outside the repository. From the repository directory, run:

```bash
git switch data_processing
python build_nhanes_tidy.py --data-dir /path/to/nhanes-xpt --output-dir .
python 01_clean_codes.py --input nhanes_tidy.csv --output-dir .
```

The first command creates `nhanes_tidy.csv` and `variable_metadata.csv`. The second creates `nhanes_clean.csv` and `cleaning_code_log.csv`. Generated participant-level CSV files remain local; the tracked metadata and audit files are snapshots from a validated pipeline run.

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

Completed analyses examine how sleep, employment, sedentary time, physical activity and BMI relate to elevated depressive symptoms and poor self-rated health, and how these associations change under alternative missing-data assumptions. The workflow is **eligibility diagnosis → five multiple imputations → adjusted logistic models → sensitivity analyses**. These are cross-sectional associations, not causal effects or incident risks. Scripts, diagnostic tables and full results are in [missing-mechanism/](missing-mechanism/); implementation details are in its [README](missing-mechanism/README.md).

### 6.1 Missingness diagnosis

[02_missingness_diagnosis.py](missing-mechanism/02_missingness_diagnosis.py) audits the full **11,933 × 55** clean dataset before any adult restriction. Variable-specific eligibility masks incorporate codebook age limits, examination/recall status and skip patterns. Missing cells are partitioned into structural NA, residual missingness within observable eligibility, and unknown eligibility when routing information is absent. The original clean and routing inputs remain unchanged.

For variables with at least 2% residual missingness, logistic models predict missingness from age, sex and race/ethnicity. Nested likelihood-ratio tests evaluate overall and covariate associations; overall p-values receive Benjamini–Hochberg correction. Convergence, separation and sparse cells are checked. All **11** fitted models converged. Income-to-poverty ratio has **17.10%** residual missingness, and the nine DPQ items have **13.05–13.27%** among their eligible participants. These diagnostics can challenge MCAR under the model assumptions; they cannot establish MAR or rule out MNAR.

The DPQ age/examination mask cannot identify unavailable literacy, proxy or interpreter exclusions. Therefore residual NA is not automatically confirmed item refusal. Two original observed values outside/with unknown eligibility are retained as explicitly documented exceptions, rather than overwritten.

Outputs: [missingness_breakdown.csv](missing-mechanism/missingness_breakdown.csv) and [missingness_mechanism_tests.csv](missing-mechanism/missingness_mechanism_tests.csv).

### 6.2 Multiple imputation under MAR

[03_multiple_imputation.py](missing-mechanism/03_multiple_imputation.py) reuses the original eligibility rules and freezes them before imputation. An eligibility-restricted adaptation of scikit-learn's IterativeImputer uses BayesianRidge posterior draws, **five seeds (42–46)** and **10 sweeps** per dataset. Nominal predictors are one-hot encoded; bounded and coded targets are rounded/clipped only where imputed.

Each completed dataset retains **11,933 rows × 55 columns**, filling **10,259 eligible missing cells across 23 variables**. Originally missing structural/unknown cells stay missing; all original observations, IDs, weights and excluded columns are preserved, including the two approved original exceptions. The five datasets are distinct, and a separate seed-42 rerun reproduced the first dataset exactly.

This is a Gaussian approximation for categorical/ordinal targets, not a categorical-response imputation model. Ten sweeps do not guarantee convergence. The observed versus imputed-cell mean for DPQ010 is **0.480 versus 0.782**; conditional differences and rounding/clipping can both contribute, so the shift is a diagnostic concern rather than evidence of a true population difference. See [imputation_diagnostics.csv](missing-mechanism/imputation_diagnostics.csv), [imputation_trace.csv](missing-mechanism/imputation_trace.csv) and [imputation_validation.csv](missing-mechanism/imputation_validation.csv).

### 6.3 Shared analytic features and populations

[04_regression_and_sensitivity.py](missing-mechanism/04_regression_and_sensitivity.py) applies the same feature function to the original and all five MI datasets. The baseline is **age ≥20 and RIDSTATR=2 (N=6,064)**. PHQ-9 totals require all nine items; PHQ-9 ≥10 defines elevated depressive symptoms. Poor general health is response 4/5 versus 1–3. Missing outcomes remain missing.

Predictors include weighted weekday/weekend sleep duration, employment/work-hour categories, sedentary hours/day, an activity indicator and BMI categories. Models adjust for age per decade, sex, race/ethnicity, education, marital status and income-to-poverty ratio. Categorical demographic variables use indicator coding. Lifestyle reference groups are **7–9 h sleep**, **35–45 h/week work** and **BMI 18.5 to <25**.

Moderate and vigorous activity are converted separately to weekly minutes (D×7, W×1, M÷4.33, Y÷52.14); zero frequency means zero minutes. For positive frequencies, missing duration receives the intensity-specific valid-duration median (**45 minutes**), and missing units receive the most common unit (**W**). Unique participants needing any PA repair in MI1–MI5 number **61, 57, 60, 49 and 56**; detailed counts are recorded in the [analysis README](missing-mechanism/README.md#completed-regression-run-and-checks-2026-12-10). These are deterministic feature repairs, with no additional imputation-uncertainty component. Complete-case analysis excludes every record depending on them. No work-hour fallback was needed.

The requested activity indicator uses **≥150 total moderate + vigorous minutes/week**, without doubling vigorous minutes; it is not a full moderate-equivalent guideline measure. Dietary variables are total-sugar energy percentage (per **10 percentage points**) and fiber density (per **5 g/1,000 kcal**). Total sugar is not added sugar.

### 6.4 Analysis 1: adjusted logistic regression and forest-plot data

| Model | Outcome and specification | N per imputation |
|---|---|---:|
| 1A | PHQ-9 ≥10; all lifestyle and demographic/SES predictors | 6,064 |
| 1B | Poor general health; same predictors as 1A | 6,064 |
| 1C | PHQ-9 ≥10; 1A plus sugar and fiber among reliable dietary recalls | 4,793 |

Model 1C excludes five of 4,798 reliable recalls because zero reported energy makes nutrient-density ratios undefined. Separate models are fitted in all five datasets, and **log ORs** are pooled using Rubin's rules: within-imputation variance W, between-imputation variance B and total variance T = W + (1 + 1/m)B. Standard errors, original Rubin large-complete-sample t degrees of freedom, 95% CIs, two-sided p-values and FMI are calculated before exponentiation. This is not Barnard–Rubin finite-sample adjustment.

Selected model 1A results (the CSV contains every coefficient, including nonsignificant contrasts):

| Exposure / comparison | Adjusted OR (95% CI) |
|---|---|
| Sleep <7 h vs 7–9 h | 1.972 (1.625–2.394) |
| Sleep >9 h vs 7–9 h | 1.262 (1.013–1.572) |
| Not working vs full-time | 1.681 (1.300–2.174) |
| Sedentary time, per hour/day | 1.049 (1.025–1.074) |
| Activity ≥150 vs <150 total min/week | 0.659 (0.553–0.785) |

In model 1B, obesity versus normal BMI has OR **1.957 (1.614–2.374)**. In model 1C, sugar energy percentage has OR **1.111 (1.016–1.214)** per 10 percentage points, and fiber density has OR **0.870 (0.765–0.990)** per 5 g/1,000 kcal.

[analysis1_forest_results.csv](missing-mechanism/analysis1_forest_results.csv) contains **98 rows** covering all three models, explicit reference rows, OR/CI/p/FMI, W/B/T/df, sample counts and provenance hashes. These are data for subsequent forest plots/API integration; visualizations and endpoints are not claimed as completed here.

### 6.5 Analysis 3A: sensitivity comparisons and MNAR tipping points

Four sensitivity analyses use model 1A as the reference:

1. **Complete case (N=4,432):** fit the original data after excluding missing required analytic features/outcome and every PA-repaired record. Unrelated structural NA does not cause exclusion. All 21 original PA-repair records are excluded; nine would otherwise have complete derived model inputs.
2. **Weighting (N=6,064 per MI dataset):** use unchanged WTMEC2YR as freq_weights with HC0 covariance, then Rubin-pool. This requested frequency-weight comparison is **not NHANES complex-survey inference**: strata/PSU variance is not modeled, within-imputation variance can be very small, and pooled FMI values near one reflect that implementation rather than a literal percentage of missing participants.
3. **Exclude known pregnancy (N=6,023 per MI dataset):** exclude RIDEXPRG=1 and refit/pool. Unknown pregnancy status is retained.
4. **MNAR delta adjustment:** identify **854** baseline adults with any original PHQ-9 item missing. Add each integer delta from **−4 to +4** only to their imputed total score, clip to [0,27], reclassify PHQ-9 ≥10 and refit/pool. Originally complete scores and all item values remain unchanged.

[sensitivity_3a_comparisons.csv](missing-mechanism/sensitivity_3a_comparisons.csv) has **100 rows** comparing MAR MI, complete case, weighting and pregnancy exclusion. [sensitivity_3a_mnar_tipping.csv](missing-mechanism/sensitivity_3a_mnar_tipping.csv) has **90 rows** tracking all ten nonreference lifestyle coefficients across nine deltas, including OR/CI/p-values and significance flips relative to delta zero.

Only **sleep >9 h** changes its nominal p<0.05 decision in this grid. Its baseline p-value is **0.03797**; the nearest negative and positive tipping deltas are **−1 (p=0.07121)** and **+2 (p=0.07431)**. Flips occur at −4, −3, −2, −1, +2 and +3, but significance returns at **+4 (p=0.03624)**: the pattern is nonmonotonic. The other nine lifestyle coefficients retain their baseline significance status. These are exploratory, unadjusted grid comparisons, not exact continuous thresholds, proof of MAR, or robustness to every MNAR mechanism.

### 6.6 Validation and interpretation limits

- All **71 regression fits** converged with finite estimates and full-rank designs. Feature boundary tests covered sleep/BMI/work categories, activity conversions, zero-frequency skips and missing-value propagation.
- All five MI files preserve full dimensions, unique IDs and row order. There are **zero new structural/unknown NA fills**, **zero eligible NA remaining in the core imputation variables**, and **zero changes to original observed values**. Source hashes and saved CSV round trips were checked.
- MNAR fits retain identical participants at every delta. Delta zero exactly reproduces the MAR coefficients/covariances, and exported MAR, forest and delta-zero estimates agree.
- Independent R GLMs and separately implemented Rubin formulas reproduced all three pooled main models: maximum log-coefficient discrepancy <1.7e-12; SE and p-value discrepancies <2.4e-9. R frequency-weight fits with explicitly assembled HC0 covariance reproduced the weighted pooled results within 2.8e-13. Earlier missingness LR tests were also cross-checked in R.

Computational agreement does not validate MAR, the Gaussian item-imputation model, deterministic PA repairs, linearity assumptions or causal interpretation. Results remain exploratory sample associations; design-based population inference and predictive validation are not claimed. OpenAI Codex generated and ran the scripts and computational checks under the user's specified methods and approved exception/repair rules. These are assistant-run checks, not a claim of independent student review.

## 7. API Design

This section will specify explicit endpoint contracts, parameters, response schemas, error handling, and data-access boundaries after API development begins.

## 8. Dashboard Design & Preview

This section will document dashboard users, views, filters, interactions, and preview images after the interface is implemented.

## 9. Scalability Plan (2N / 10N)

This section will evaluate storage, processing, API, and rendering behavior at two and ten times the current data volume.

## 10. Limitations & Failure Modes

This section will document data, pipeline, API, dashboard, and operational failure modes after the remaining system components are implemented.

## 11. Author Contributions

[_________________] (List each team member and their specific contributions.)
