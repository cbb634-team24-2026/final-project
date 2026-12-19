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

This project builds an end-to-end informatics pipeline from the CDC National Health and Nutrition Examination Survey (NHANES) August 2021–August 2023 public-use release. The system covers data acquisition, participant-level integration, codebook-based cleaning, an explicit API, and an interactive dashboard.

**Research question** — How do sleep, work, sedentary time, physical activity and diet relate to depressive symptoms, self-rated health, anxiety and obesity among adult NHANES examinees?

The dashboard lets readers check how missing data affect the findings, compare adjusted associations across outcomes and explore lifestyle patterns. [Run the pipeline](#2-repository-structure--quick-start) or browse the [analysis results](#6-analyses--validation), [API guide](api/README.md) and [dashboard guide](dashboard/README.md).

```text
[1. Acquisition]       [2. Cleaning]          [3. Explicit API]      [4. Dashboard]
CDC XPT + codebooks -> tidy participant data -> documented endpoints -> interactive views
COMPLETED               COMPLETED               IMPLEMENTED             IMPLEMENTED
```

## 2. Repository Structure & Quick Start

### Files maintained by this pipeline

```text
final-project/
├── README.md                         # Project overview and design document
├── .gitignore                        # Local intermediates, environment and helper links
├── api/                              # FastAPI application and Pydantic schemas
├── dashboard/                        # HTTP-only Streamlit frontend and usage guide
├── cluster-analysis/
│   ├── clustering.py                 # Complete-case feature construction and K-Means
│   ├── cluster_analysis.ipynb         # Executed clustering analysis
│   ├── execute_notebook.py            # Reproduce the notebook and validate execution
│   ├── outputs/                       # Aggregate tables, figures and validation records
│   ├── test_clustering.py
│   ├── requirements.txt
│   └── README.md
├── tests/                            # API and dashboard verification
├── pytest.ini
├── requirements-api.txt
├── requirements-dashboard.txt
├── .streamlit/config.toml            # Default light theme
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
    ├── sensitivity_bmi_adjusted.csv
    ├── sensitivity_3a_comparisons.csv
    ├── sensitivity_3a_mnar_tipping.csv
    └── imputed_data/                  # Generated locally; ignored; DO NOT COMMIT
        └── nhanes_mi_1.csv ... nhanes_mi_5.csv
```

The tree lists the core pipeline files and marks the local-only imputation directory. Raw XPT files, generated `nhanes_tidy.csv`/`nhanes_clean.csv`, and the five participant-level imputation CSVs are local artifacts. `imputed_data/` is excluded by the root `.gitignore`; omit it when uploading files through the GitHub website as well. Aggregate diagnostic and regression tables remain tracked for review and downstream API/dashboard use.

The shared repository names the cleaning directory `data-cleaning/`; this local workspace retains `final-project-data_processing/`. For local acquisition/cleaning reruns, substitute that path in the commands below and keep existing helper links. The compatibility-link commands apply only to a fresh clone without those links.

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

**Clustering** uses the cleaned data directly. To regenerate the [notebook](cluster-analysis/cluster_analysis.ipynb) and [aggregate outputs](cluster-analysis/outputs/) after cleaning, run the following from the project root. This step is optional for the dashboard.

```bash
python -m pip install -r cluster-analysis/requirements.txt
python cluster-analysis/execute_notebook.py
```

**Interactive dashboard** — The overview and clustering views require the local cleaned CSV. All four default regressions and their dietary extensions use saved estimates. Live subgroup and PHQ-9 cutoff changes require the five local imputation files. For the FastAPI and Streamlit services, follow the startup commands in [Section 7](#7-api-design) and [Section 8](#8-dashboard-design--preview).

## 3. Dataset, Acquisition, Permissions & Provider Quality

The integrated table contains 11,933 participants and 55 columns. `SEQN` is the unique participant key and appears once in the final table. Column definitions are maintained in [`variable_metadata.csv`](data-cleaning/variable_metadata.csv).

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

NHANES links self-reported behaviors and symptoms to examination measures through a shared participant ID. This makes it possible to compare multiple outcomes in the same study and examine how questionnaire routing affects each analysis.

The source is the [CDC/NCHS NHANES August 2021–August 2023 public release](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/). The project uses public-use, de-identified records and does not use protected health information. The data may be used for teaching and public demonstration with appropriate source attribution.

CDC provides each module as an official SAS transport file (`.xpt`) with a corresponding HTML codebook (`.htm`). The codebooks define variable names, labels, response codes, target populations, frequencies, missing categories, and release revision information. This project pins one two-year release; any upstream revision should be reviewed against the code-specific cleaning rules before regeneration.

Sleep, activity and symptoms are self-reported. A single dietary recall captures one day of intake. The estimates describe the analyzed sample, with survey design and selection limits discussed in [Section 10](#10-limitations--failure-modes).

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

The complete variable-level record is available in [`cleaning_code_log.csv`](data-cleaning/cleaning_code_log.csv). The current run replaced 1,096 cells across 29 variables.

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

Converting refusals and unknown answers to missing values removes the distinction between those response types in the cleaned CSV. Stage 02 uses the tidy data to reconstruct eligibility before imputation. Complete-case selection can still change the composition of the clustering sample.

## 6. Analyses & Validation

The three analyses follow the same order in this document and the dashboard: **missingness, MI and sensitivity → multivariable regression → lifestyle clustering**. Scripts, aggregate results and technical audits are in [missing-mechanism/](missing-mechanism/). Existing filenames such as `analysis1_forest_results.csv` and `sensitivity_3a_comparisons.csv` are retained as stable pipeline artifacts.

## 6.1 Analysis 1: Missingness Diagnosis, Multiple Imputation & Sensitivity Analysis

### 6.1.1 Missingness Diagnosis

[02_missingness_diagnosis.py](missing-mechanism/02_missingness_diagnosis.py) audits **11,933 participants × 55 columns** before adult filtering. Codebook-based eligibility masks distinguish structural NA, residual missingness and unknown eligibility using age, examination/recall status and skip patterns.

Variables with ≥2% residual missingness receive logistic missingness models with age, sex and race/ethnicity, nested likelihood-ratio tests and BH correction of overall p-values. All **11 models** converged. Residual missingness is **17.10%** for income-to-poverty ratio and **13.05–13.27%** for DPQ items.

Outputs: [missingness_breakdown.csv](missing-mechanism/missingness_breakdown.csv) and [missingness_mechanism_tests.csv](missing-mechanism/missingness_mechanism_tests.csv).

### 6.1.2 Multiple Imputation under MAR

[03_multiple_imputation.py](missing-mechanism/03_multiple_imputation.py) uses eligibility-restricted chained equations with BayesianRidge posterior sampling, **five seeds (42–46)** and **10 sweeps**. Nominal predictors use one-hot coding; coded targets are rounded, and all imputed values respect valid ranges. Each dataset remains **11,933 × 55**, filling **10,259 cells across 23 variables** while preserving observed values, structural/unknown NA and two documented original exceptions.

DPQ010's observed versus imputed-cell mean is **0.480 versus 0.782**, flagged for distribution review. Diagnostics: [imputation_diagnostics.csv](missing-mechanism/imputation_diagnostics.csv), [imputation_trace.csv](missing-mechanism/imputation_trace.csv) and [imputation_validation.csv](missing-mechanism/imputation_validation.csv).

### 6.1.3 Sensitivity & MNAR Tipping-Point Analysis

[Depression comparisons](missing-mechanism/sensitivity_3a_comparisons.csv) cover five settings (113 rows). Model 1A under MAR (N = 6,064) is compared with strict complete cases (4,465, excluding activity repairs), raw WTMEC2YR frequency weights with HC0 (6,064), exclusion of known pregnancy (6,023) and additional BMI adjustment (6,064).

[Additional BMI adjustment](missing-mechanism/sensitivity_bmi_adjusted.csv) uses four BMI categories with 18.5 to <25 kg/m² as the reference. The six fits cover depression, self-rated health and anxiety with and without diet. For depression, the short-sleep OR shifts from 1.978 to 1.972 and the activity OR from 0.650 to 0.659. BMI defines obesity and is excluded from its predictors.

[MNAR tipping analysis](missing-mechanism/sensitivity_3a_mnar_tipping.csv) shifts only the imputed PHQ-9 totals of 854 adults with incomplete items by δ = −4 through +4, clips to [0, 27] and refits Model 1A (seven contrasts × nine shifts). Only **sleep >9 h** crosses p = 0.05. From p = 0.03931 at δ = 0, the nearest flips occur at −1 (0.07382) and +2 (0.07675). Flips occur at −4, −3, −2, −1, +2 and +3. At +4, p returns to 0.03664.

## 6.2 Analysis 2: Multivariable Logistic Regression

### 6.2.1 Analytic Cohort & Lifestyle Feature Engineering

[04_regression_and_sensitivity.py](missing-mechanism/04_regression_and_sensitivity.py) applies identical feature definitions to the original and five MI datasets. The adult examination cohort requires `RIDAGEYR >= 20` and `RIDSTATR == 2`, giving **N = 6,064**. The four models share the following predictors. BMI is used to define obesity and for separate sensitivity fits.

| Feature | Definition / reference |
|---|---|
| Sleep | `(5 × weekday hours + 2 × weekend hours) / 7`; <7 h, **7–9 h (reference)**, >9 h |
| Work status | Not working; employed <35 h/week (part-time), **35–45 h/week (reference)**, >45 h/week (overwork) |
| Sedentary time | `PAD680 / 60`, in hours/day; OR per additional hour |
| Physical activity | Total moderate + vigorous minutes/week; ≥150 versus <150 (reference), without doubling vigorous minutes |
| Demographic / SES adjustment | Age per decade, sex, race/ethnicity, education, marital status and income-to-poverty ratio |

For positive activity frequencies, missing duration/unit receives the intensity-specific median/mode (**45 minutes; W**); complete-case analysis excludes these repairs. Zero activity frequency gives zero weekly minutes, and missing PHQ-9 totals remain missing. Employment imputed as working with unavailable work hours uses the documented full-time fallback. Dietary effects are scaled per **10 percentage points of total-sugar energy** and **5 g fiber/1,000 kcal**.

### 6.2.2 Four Health Outcomes and Rubin-Pooled Results

| Model | Outcome definition | N | Mean events across five imputations |
|---|---|---:|---:|
| 1A | Depressive symptoms (PHQ-9 ≥10, all nine items required) | 6,064 | 819.4 |
| 1B | Fair or poor general health (4–5 vs 1–3) | 6,064 | 1,182.8 |
| 1D | Frequent anxiety (daily or weekly vs less often) | 6,064 | 2,476.6 |
| 1E | Obesity (BMI ≥30 kg/m²) | 6,064 | 2,508.2 |

**Adjusted odds ratios (95% CI).** Logistic coefficients and their covariance matrices are pooled across five imputations using Rubin's rules.

| Exposure | Depression | Fair / poor health | Frequent anxiety | Obesity |
|---|---:|---:|---:|---:|
| Sleep <7 h | 1.978 (1.629–2.402) | 1.596 (1.345–1.895) | 1.529 (1.331–1.755) | 1.220 (1.064–1.400) |
| Sleep >9 h | 1.260 (1.011–1.569) | 1.344 (1.111–1.627) | 1.067 (0.910–1.252) | 0.932 (0.796–1.091) |
| Not working | 1.680 (1.300–2.172) | 1.694 (1.380–2.078) | 1.468 (1.261–1.709) | 0.891 (0.768–1.034) |
| Part-time | 1.086 (0.798–1.478) | 1.018 (0.776–1.336) | 1.266 (1.050–1.527) | 0.805 (0.668–0.972) |
| Overwork | 1.084 (0.786–1.496) | 0.915 (0.682–1.229) | 1.075 (0.891–1.298) | 1.020 (0.847–1.229) |
| Sedentary time (+1 h/day) | 1.051 (1.027–1.075) | 1.067 (1.046–1.088) | 1.053 (1.036–1.070) | 1.075 (1.058–1.093) |
| Activity ≥150 min/week | 0.650 (0.546–0.773) | 0.414 (0.356–0.481) | 0.810 (0.724–0.906) | 0.611 (0.547–0.682) |

Short sleep and longer sedentary time were associated with higher odds of all four outcomes. Activity ≥150 min/week was associated with lower odds of each (nominal p < 0.05 throughout).

Diet extensions **1C** (depression), **1B_diet**, **1D_diet** and **1E_diet** include 4,793 adults after excluding five reliable recalls with zero energy. For 1C, the OR was 1.111 (1.018–1.214) for sugar and 0.866 (0.762–0.984) for fiber. [Full results](missing-mechanism/analysis1_forest_results.csv) include all eight specifications and their reference groups (232 rows).

### 6.2.3 Interactive Threshold & Subgroup Extensions (via API)

`GET /api/v1/analysis1/regression` extends the baseline models through the same feature builder, logistic fit and Rubin pooling functions:

- **PHQ-9 cutoff:** integer thresholds **5–15**, with 10 as the default; each MI dataset's total is reclassified before fitting.
- **Anxiety frequency:** `FNQ510 in [1, 2]` defines daily/weekly anxiety; codes 3–5 form the negative group.
- **Subgroups:** inclusive age bounds within **20–80** and gender `all`, `1` (male) or `2` (female). A single-gender model omits the constant gender term and reports it in `omitted_terms`.
- **Diet covariates:** optional sugar-energy percentage and fiber density, restricted to reliable recalls with positive energy.

All default full-cohort fits, including diet and eligible `adjust_bmi=true` sensitivity fits, use `precomputed` results. `outcome=obesity` rejects BMI adjustment (HTTP 422). Modified PHQ-9 cutoffs or age/gender filters trigger `live_rubin_pooled` fits on the existing MI datasets. The API caches results by parameters and file signatures. Missing live inputs return HTTP 503 and unestimable subgroups return HTTP 422.

The response includes the selected model, parameters, coefficient-level ORs, 95% CIs, p-values and FMI, per-imputation sample/event counts, and omitted terms. The API path and Model 1A/1B/1C identifiers remain unchanged for compatibility; this documentation groups regression under **Analysis 2**.

## 6.3 Analysis 3: K-Means Lifestyle Clustering & Risk Profiling

**Status: Implemented — complete-case, unweighted exploratory clustering**

[cluster-analysis/clustering.py](cluster-analysis/clustering.py) retains questionnaire skip logic, derives ten lifestyle features, applies `log1p` to nonnegative right-skewed variables before standardization, and fits K-Means with `random_state=42, n_init=20`. Nominal one-hot distances retain the `1 / sqrt(2)` scaling. Three feature sets (10 lifestyle, 18 lifestyle/demographic, 23 total variables) and three distance-weight strategies are available. Encoded dimensions can exceed variable counts.

The primary lifestyle-only fit retains **4,667 / 6,064 (76.96%)** participants. Across k = 2..8, k = 3 has the highest full-sample **Silhouette = 0.114149**, narrowly above k = 2 (0.114087); its Calinski–Harabasz index is **481.82**. The three groups contain **977 (20.9%)**, **2,040 (43.7%)**, and **1,650 (35.4%)** participants. Their profiles emphasize low activity/sedentary/high-sugar behavior, active/regular-sleep older adults, and working/weekend-catch-up-sleep younger adults, respectively. See the [cluster analysis report](cluster-analysis/README.md), [original-scale Table 1](cluster-analysis/outputs/cluster_table1.csv), [k evaluation](cluster-analysis/outputs/k_evaluation.png) and [nine weighting comparisons](cluster-analysis/outputs/weighting_comparison.csv).

Only variables excluded from the selected feature set receive external ANOVA, Kruskal–Wallis or chi-square tests with BH correction. When health variables enter the `all` fit, their differences are descriptive, not independent validation. These fits use complete cases, not five MI datasets; cross-imputation ARI stability remains future work.

The dashboard presents clustering results. The separate Model 1A risk calculator remains available through the API. Nearest-cluster matching uses the primary model's fitted log/standardization transform, sleep, sedentary time, activity and mapped weekly work hours (0/20/40/50); six unprovided lifestyle features use complete-case medians. Cluster matching does not change the regression-based risk estimate.

## 7. API Design

[api/main.py](api/main.py) exposes a FastAPI application with CORS and versioned routes under `/api/v1`. [api/schemas.py](api/schemas.py) defines the Pydantic request/response contracts. The backend owns CSV access and dynamically loads `build_analytic_features`, `fit_model` and `pool_fits` from the numeric-prefixed analysis script using `importlib`.

| Method | Endpoint | Inputs and response |
|---|---|---|
| GET | `/api/v1/overview` | Cached adult cohort funnel, 23-feature dictionary, nine-module completeness, six original-scale histograms and reference cutoffs |
| GET | `/api/v1/health` | `status`, `precomputed_ready`, `live_recompute_available`, `cohort_n` (6,064) |
| GET | `/api/v1/missingness` | Optional `module`, `include_imputation_diag`; returns `breakdown`, `mechanism_tests`, `imputation_diagnostics`; missing numeric values become JSON `null` |
| GET | `/api/v1/analysis1/regression` | `outcome` (phq9, general_health, anxiety, obesity), `phq9_threshold`, `include_diet`, `adjust_bmi`, `age_min`, `age_max`, `gender`; returns `mode`, `model`, `parameters`, `results`, `omitted_terms` |
| GET | `/api/v1/sensitivity/3a` | Optional `setting`, integer `mnar_delta` from −4 to +4; returns `available_settings`, `comparisons`, selected `tipping_point` and full `offset_curve` |
| GET | `/api/v1/clustering/profiles` | `mode` (lifestyle/lifestyle_demo/all), `k` (2–8), `weighting`; returns execution mode, metrics, raw-scale profile heatmap, PCA, external tests, k evaluation, nine weighting comparisons and Table 1 |
| POST | `/api/v1/profile/risk-calculator` | `sleep_hrs`, `sedentary_hrs`, `mvpa_min_wk`, `work_status`, `age`, `gender`, `indfmpir`; returns `predicted_probability`, `baseline_probability`, `relative_risk_ratio`, `risk_drivers`, `baseline_profile`, `assumed_covariates`, `interpretation`, `model` and optional `matched_cluster` (null if clustering is unavailable) |

The risk calculator uses Model 1A's Rubin-pooled log coefficients. The optional legacy `bmi` field has no effect on predictions. The comparison baseline is 8 h sleep/day, 4 h sedentary time/day, 150 activity min/week, and full-time work, holding age, gender and income fixed. Unprovided race/ethnicity, education and marital-status covariates use the model reference categories. `relative_risk_ratio` is the ratio of two predicted probabilities; each `risk_drivers` entry reports a `behavior` and its `log_odds_increment` relative to that baseline.

Missing analysis artifacts return **503**; invalid inputs or unestimable subgroups return **422**, with details in the JSON `detail` field. Live regression requires all five `missing-mechanism/imputed_data/nhanes_mi_1.csv` through `nhanes_mi_5.csv` files. Precomputed endpoints use the aggregate result tables.

Clustering calculations are cached by file signatures and parameters under a fit lock with one numerical thread. The default `precomputed` response reuses provenance-checked evaluation tables while reproducing one cached fit for PCA and matching. Other configurations are `live`. The k evaluation always describes lifestyle/equal-feature k = 2..8; weighting comparisons use the selected k. PCA exposes at most 1,200 sampled points without participant IDs. Nonfinite values become JSON `null`; the health contract is unchanged.

From the project root:

```bash
source .venv/bin/activate
python -m pip install -r requirements-api.txt -r requirements-dashboard.txt
uvicorn api.main:app --reload
```

Interactive API documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). Backend verification: `pytest tests/test_api.py -q`.

## 8. Dashboard Design & Preview

[dashboard/app.py](dashboard/app.py) is an English-only Streamlit + Plotly frontend. It obtains all analysis data through **HTTP requests with `httpx`**; it never imports `api/`, reads local CSVs or fits models. The light interface uses white cards on `#F8FAFC`, teal protective estimates (`#0D9488`) and coral risk estimates (`#E11D48`).

The four sections share one continuous page. Use the sticky navigation to scroll to any heading without changing the current filters.

| Section | Views and interactions |
|---|---|
| **Overview & Variables** | Cohort eligibility branches, module/feature completeness, a full-width Sankey of variable roles and six baseline histograms |
| **01 · MI & Sensitivity (Analysis 1)** | Compare five depression settings including BMI adjustment. Select exposures and drag the MNAR pin to an integer shift from −4 to +4 to inspect changes in significance. |
| **02 · Multivariable Regression (Analysis 2)** | Filter by outcome, PHQ-9 cutoff, age, gender and diet. Review the model specification, switch between lifestyle and covariate forests, compare all four outcomes and inspect ORs, 95% CIs, p-values and FMI. |
| **03 · Lifestyle Clustering (Analysis 3)** | Explore the three baseline profiles or change the feature set, k or weights. Each exploratory card shows the two largest absolute mean z scores and original-scale summaries. Inspect the heatmap, PCA and external comparisons. |

Charts have transparent backgrounds, hidden modebars and fixed axes except the PCA scatter. Tables and hover text use meaningful names with variable codes; p/q-values use scientific notation below 0.001, counts use comma separators, and OR/CI values use two decimals.

The API indicator at the right of the navigation bar reflects the latest `/health` check. Open it to view connection status and Cohort N, edit the API URL or select Refresh Data. Connection failures and API error details appear as concise messages. The frontend has no caption elements, disclaimer callouts or JSON display blocks. Clustering results are fetched exclusively from `/clustering/profiles`.

In a second terminal, from the project root:

```bash
source .venv/bin/activate
streamlit run dashboard/app.py
```

Local preview: [http://127.0.0.1:8501](http://127.0.0.1:8501). The default backend is `http://127.0.0.1:8000/api/v1`; override it with `NHANES_API_BASE` or the API URL field in the navigation bar. See [dashboard/README.md](dashboard/README.md) for interaction and caching details.

[Dashboard snapshots](dashboard/previews/README.md) show the earlier overview and the [independent editorial preview](dashboard/README-editorial.md). The section descriptions above reflect the current main application.

### Verification

With FastAPI running and the local data prepared, run the full suite from the project root. The December 13, 2026 run passed **126 tests** with warnings treated as errors. Checks cover the HTTP-only frontend, API responses, regression pooling, sensitivity interactions, clustering and exploratory card rendering.

```bash
python -m py_compile dashboard/app.py tests/test_dashboard.py
python -m pytest -q -W error tests cluster-analysis/test_clustering.py
```

## 9. Scalability Plan (2N / 10N)

This section will evaluate storage, processing, API, and rendering behavior at two and ten times the current data volume.

## 10. Limitations & Failure Modes

**Analyses 1–2.** These cross-sectional associations cannot establish causality or mediation through BMI. The obesity threshold discards variation within groups and the primary cohort includes known pregnancies. MAR is untestable and the MNAR grid covers selected departures. Higher imputed DPQ means (DPQ010 0.782 vs 0.480 observed) may reflect participant differences or Gaussian draws with rounding and clipping. Deterministic activity repairs omit repair uncertainty, and total minutes weight both intensities equally. Raw frequency weights with HC0 omit NHANES strata and PSUs and may understate uncertainty. See the [technical audit](missing-mechanism/README.md).

**Analysis 3.** The [complete-case sample](cluster-analysis/outputs/complete_case_retention.csv) falls from 4,667 adults for lifestyle features to 4,133 with demographics and 3,743 with all features. Both sample composition and distance definitions can change the profiles. The low silhouette scores for k = 2 and k = 3 indicate substantial overlap. Cluster numbers are specific to each fit, and health variables used to form clusters cannot independently validate them.

## 11. Author Contributions

[_________________] (List each team member and their specific contributions.)
