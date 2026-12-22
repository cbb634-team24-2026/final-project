# NHANES analysis API

Follow the [data acquisition and cleaning](../data-cleaning/README.md) and [missingness, imputation and regression](../missing-mechanism/README.md) first. The full test suite needs the cleaned CSV and five imputed datasets. Run from the project root in the environment created during setup.

```sh
source .venv/bin/activate
python -m pip install -r requirements-api.txt
pytest tests/test_api.py
uvicorn api.main:app --reload
```

Interactive schemas and examples are at http://127.0.0.1:8000/docs; the complete
machine-readable contract is at `/openapi.json`. CORS permits all origins for
this local, unauthenticated, read-only analysis service, with credentials disabled.
Implementation follows the official [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/)
and [CORS](https://fastapi.tiangolo.com/tutorial/cors/) documentation.

| Method and route (prefix `/api/v1`) | Parameters / request | Response |
| --- | --- | --- |
| GET `/health` | None | `status`, `precomputed_ready`, `live_recompute_available`, `cohort_n` |
| GET `/overview` | None | Adult cohorts, 23 features, completeness and six distributions |
| GET `/clustering/profiles` | `mode=lifestyle`, `k=3`, `weighting=equal_feature` | Cluster shares, raw summaries, standardized means, PCA, external tests, model comparisons and Table 1 |
| GET `/missingness` | `module=null`, `include_imputation_diag=true` | `breakdown`, `mechanism_tests`, `imputation_diagnostics` |
| GET `/analysis1/regression` | `outcome=phq9`, `phq9_threshold=10`, `include_diet=false`, `adjust_bmi=false`, `age_min=20`, `age_max=80`, `gender=all` | `mode`, `model`, `parameters`, `results`, `omitted_terms` |
| GET `/sensitivity/3a` | `setting=null`, `mnar_delta=0` | `available_settings`, `comparisons`, selected `tipping_point`, full `offset_curve` |
| POST `/profile/risk-calculator` | Seven fields as shown below, with optional legacy `bmi` | `predicted_probability`, `baseline_probability`, `relative_risk_ratio`, `risk_drivers`, `baseline_profile`, `assumed_covariates`, `interpretation`, `model`, `matched_cluster` |

```sh
curl http://127.0.0.1:8000/api/v1/health
# {"status":"ok","precomputed_ready":true,"live_recompute_available":true,"cohort_n":6064}
curl 'http://127.0.0.1:8000/api/v1/missingness?module=DPQ&include_imputation_diag=false'
curl 'http://127.0.0.1:8000/api/v1/analysis1/regression?phq9_threshold=12&gender=2'
curl 'http://127.0.0.1:8000/api/v1/sensitivity/3a?setting=MAR_MI&mnar_delta=2'
curl -X POST http://127.0.0.1:8000/api/v1/profile/risk-calculator \
  -H 'Content-Type: application/json' \
  -d '{"sleep_hrs":6,"sedentary_hrs":8,"mvpa_min_wk":30,"work_status":"Not working","age":45,"gender":2,"indfmpir":2}'
```

## Data and models

All data paths resolve relative to this project, independently of the server's
working directory. Source files are read only. Health checks require nonempty
files: seven result CSVs for precomputed readiness, and all five MI CSVs plus the
original `final-project-data_processing/nhanes_clean.csv` for live readiness.
These flags check file presence, not statistical validity. `cohort_n=6064`
describes the baseline cohort; actual fitted counts are returned in each result.

All default full-cohort fits use saved Rubin-pooled estimates. The main design
has seven lifestyle contrasts and demographic/SES adjustment. Age bounds are
inclusive. Changing the subgroup or depression cutoff triggers live fitting
on the five existing MI files. Non-depression queries use the default cutoff.

| `outcome` | Event | Primary | `include_diet=true` |
|---|---|---|---|
| `phq9` | PHQ-9 ≥ selected threshold (default 10) | 1A | 1C |
| `general_health` | Self-rated health 4 or 5 | 1B | 1B_diet |
| `anxiety` | FNQ510 = 1 or 2 (daily or weekly) | 1D | 1D_diet |
| `obesity` | BMI ≥30 kg/m² | 1E | 1E_diet |

Missing outcome measurements remain missing. Diet requires reliable recalls and
positive energy. `adjust_bmi=true` adds categorical BMI (reference 18.5 to <25)
for sensitivity analyses of the first three outcomes, with the same model ID
and filters. Check `parameters.adjust_bmi` to distinguish specifications.
Combining obesity and BMI adjustment returns HTTP 422.

```sh
curl 'http://127.0.0.1:8000/api/v1/analysis1/regression?outcome=obesity'
curl 'http://127.0.0.1:8000/api/v1/analysis1/regression?outcome=anxiety&adjust_bmi=true'
```

The numeric-prefix script is loaded via `importlib`; feature construction,
fitting, and Rubin pooling reuse its functions. Features are constructed on
the baseline cohort before filtering, retaining the original PA repair donors.
Gender-specific fits omit the constant gender contrast and explicitly report
this in `omitted_terms`. Other unidentified designs, single-class outcomes, or
failed fits return 422 instead of silently dropping predictors or imputations.
All five fits must succeed. `results` includes intercept, covariates, reference
rows, Rubin statistics, and per-imputation sample/event counts.

The parameter cache uses `lru_cache(maxsize=128)` and includes the MI/original
paths, file sizes, and nanosecond modification times. Missing-file checks occur
before cache lookup. Updating data invalidates the cache unless both size and
mtime are deliberately preserved; restart the server in that case. Features
have a separate one-dataset-version cache. Caches are per process; fits serialize
within a process to protect the upstream BLAS thread-limit context.

Modules accept full release names such as `DPQ_L` or short names such as `DPQ`.
Module filtering applies to all three missingness tables. Disabled diagnostics
are not read and return `null`. CSV missing/nonfinite values become JSON `null`;
embedded JSON counts, coefficient p-values, and provenance arrays are decoded.
Additional original CSV fields are retained in the Pydantic response records.

Sensitivity settings are `MAR_MI`, `Complete_Case`, `WTMEC2YR_freq_HC0`,
`Exclude_pregnant` and `BMI_adjusted`. `setting` filters the comparisons only; MNAR results always
describe the seven lifestyle terms in the primary PHQ-9 model without BMI. The full integer delta curve -4…4 is always
returned. Grid significance changes can be nonmonotonic and do not establish a
continuous tipping point. Frequency-weight HC0 results are not complex-survey
inference, as documented by the source pipeline.

## Profile calculation

The calculator uses the saved Model 1A pooled **log coefficients**, including
its intercept: `p = expit(beta @ x)`. It does not average five fitted
probabilities. Input gender uses NHANES codes 1/2, and income uses the released
INDFMPIR range 0–5. Physical activity follows the existing pipeline's unweighted
moderate + vigorous minute sum and >=150 indicator.

The optional legacy `bmi` input is ignored. The comparison preset is sleep 8 h/day, sedentary time 4 h/day, activity
150 min/week and full-time employment. This is an explicit illustrative
baseline, not a clinical recommendation. It holds age, gender, and income
constant. Because the requested input omits race/ethnicity, education, and
marital status, both predictions use Model 1A's reference categories:
`RIDRETH3=3`, `DMDEDUC2=5`, `DMDMARTZ=1`. The response exposes these assumptions.

`relative_risk_ratio = p / p_baseline`, **not** exp(log-odds difference).
Each `risk_drivers` item is a behavior group's contribution to
`logit(p) - logit(p_baseline)`; the contributions sum to that difference.
These are model-based cross-sectional depression probabilities, not validated
clinical predictions or causal effects of changing a behavior.

## Errors and verification

Invalid ranges, unknown modules/settings, reversed age bounds, and unsupported
or unidentified model requests return 422. Missing data return 503 with a
`detail` explaining which files are needed. FastAPI's input validation errors
use its standard list-valued `detail`; application errors use string `detail`.

`tests/test_api.py` exercises all seven endpoints with the actual project CSVs,
including real five-imputation fits, agreement with saved Rubin estimates,
independent event counts, both gender subgroups, caching, missing data, MNAR
curves, risk arithmetic/category boundaries, validation, CORS, and OpenAPI.
A before/after SHA256 check verifies that source CSVs remain unchanged.

Verified on 2026-12-13 with Python 3.12.6: **126 tests passed with warnings
as errors** across API, dashboard and clustering tests:

```sh
pytest -q -W error tests cluster-analysis/test_clustering.py
```

This includes real MI regression, all clustering feature sets and weighting
strategies, external-test roles, cache reuse, strict JSON, nearest-center
matching and graceful fallback. Starlette's supported `httpx2` TestClient
transport is included in `requirements-api.txt`; the frontend continues to use
`httpx` exclusively.

AI assistance: Codex assisted with API implementation, request and response schemas, automated testing, debugging and documentation. The project team guided the API architecture, endpoint design, analytical functionality and integration with the dashboard. Automated verification was performed to check the implementation against the project requirements.


## Clustering profiles and lifestyle matching

`GET /api/v1/clustering/profiles` accepts `mode=lifestyle|lifestyle_demo|all`,
`k=2..8`, and `weighting=equal_feature|equal_group|lifestyle_focused`.
`ClusteringResponse` supplies metrics, original-scale profile cells with z means,
PCA variance, centers, up to 1,200 sampled points, external summaries, k evaluation,
nine weighting comparisons, and Table 1. The dashboard uses `clusters` and `heatmap` from this response for its baseline and exploratory cards. All missing/nonfinite numbers become null.

The backend dynamically loads `cluster-analysis/clustering.py` and caches data,
fits, evaluation grids and responses by file signatures and parameters. Computation
uses `FIT_LOCK` and one numerical thread. Validated default aggregate evaluations
are reused (`execution_mode=precomputed`), with one cached fit supplying PCA and
risk matching; other configurations use `live`. The k evaluation always uses the
lifestyle/equal-feature model; weighting comparisons use the requested k.

These are complete-case, unweighted exploratory fits, separate from the MI
regression pipeline. External tests exclude every selected clustering input;
BH adjustment covers the remaining external variables. In `all` mode, health
and demographics receive no external p-values.

`RiskResponse.matched_cluster` defaults to null and adds a nearest-centroid match
when clustering is available. Primary-model log transforms and fitted scalers
are retained. Sleep, activity, sedentary time and mapped work hours (0/20/40/50)
replace training medians; the other six lifestyle features retain their medians.
Matching does not alter the regression probability. Missing clustering assets
return 503 on the clustering route but do not disable the existing calculator
or change `/health` fields.


## Overview

`GET /api/v1/overview` returns `OverviewResponse`: cohort counts, 23 variables,
nine modules, module/feature completeness, and six baseline histograms with
quartiles, skewness and reference thresholds. File-signature-aware `lru_cache`
reuses the existing analytic-feature dataset without fitting K-Means. Numeric
summary records use the same nonfinite-to-null cleaning as other endpoints.
Completeness is evaluated on the adult, derived-feature matrix; module counts
are person-feature cells and recoded structural zeros are observed. Reliable
recall ineligibility is structural unavailability; unknown/invalid inputs
remain residual missingness. The original health response is unchanged.
