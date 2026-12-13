# NHANES analysis API

Run from the project directory containing `api/` and `missing-mechanism/`:

```sh
python3 -m venv .venv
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
| GET `/missingness` | `module=null`, `include_imputation_diag=true` | `breakdown`, `mechanism_tests`, `imputation_diagnostics` |
| GET `/analysis1/regression` | `outcome=phq9`, `phq9_threshold=10`, `include_diet=false`, `age_min=20`, `age_max=80`, `gender=all` | `mode`, `model`, `parameters`, `results`, `omitted_terms` |
| GET `/sensitivity/3a` | `setting=null`, `mnar_delta=0` | `available_settings`, `comparisons`, selected `tipping_point`, full `offset_curve` |
| POST `/profile/risk-calculator` | All eight fields in the example below | `predicted_probability`, `baseline_probability`, `relative_risk_ratio`, `risk_drivers`, `baseline_profile`, `assumed_covariates`, `interpretation` |

```sh
curl http://127.0.0.1:8000/api/v1/health
# {"status":"ok","precomputed_ready":true,"live_recompute_available":true,"cohort_n":6064}
curl 'http://127.0.0.1:8000/api/v1/missingness?module=DPQ&include_imputation_diag=false'
curl 'http://127.0.0.1:8000/api/v1/analysis1/regression?phq9_threshold=12&gender=2'
curl 'http://127.0.0.1:8000/api/v1/sensitivity/3a?setting=MAR_MI&mnar_delta=2'
curl -X POST http://127.0.0.1:8000/api/v1/profile/risk-calculator \
  -H 'Content-Type: application/json' \
  -d '{"sleep_hrs":6,"sedentary_hrs":8,"mvpa_min_wk":30,"work_status":"Not working","bmi":31,"age":45,"gender":2,"indfmpir":2}'
```

## Data and models

All data paths resolve relative to this project, independently of the server's
working directory. Source files are read only. Health checks require nonempty
files: six result CSVs for precomputed readiness, and all five MI CSVs plus the
original `final-project-data_processing/nhanes_clean.csv` for live readiness.
These flags check file presence, not statistical validity. `cohort_n=6064`
describes the baseline cohort; actual fitted counts are returned in each result.

Default PHQ-9 uses saved Model 1A, general health uses 1B, and PHQ-9 with diet
uses 1C. Model 1C is **not** a general-health model: general health with diet is
recomputed, even with otherwise default parameters. Changed thresholds,
age/gender filters, and anxiety also trigger live fitting on all five datasets.
The anxiety outcome is `FNQ510 in [1, 2]`; codes 3–5 are negative and missing or
invalid codes remain missing. PHQ-9 positive means score >= the chosen threshold.
General health positive means category 4 or 5. Age bounds are inclusive.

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

Sensitivity settings are `MAR_MI`, `Complete_Case`, `WTMEC2YR_freq_HC0`, and
`Exclude_pregnant`. `setting` filters the comparisons only; MNAR results always
describe the original MI PHQ-9 model. The full integer delta curve -4…4 is always
returned. Grid significance changes can be nonmonotonic and do not establish a
continuous tipping point. Frequency-weight HC0 results are not complex-survey
inference, as documented by the source pipeline.

## Profile calculation

The calculator uses the saved Model 1A pooled **log coefficients**, including
its intercept: `p = expit(beta @ x)`. It does not average five fitted
probabilities. Input gender uses NHANES codes 1/2, and income uses the released
INDFMPIR range 0–5. Physical activity follows the existing pipeline's unweighted
moderate + vigorous minute sum and >=150 indicator.

The comparison preset is sleep 8 h/day, sedentary time 4 h/day, activity
150 min/week, full-time employment, and BMI 22. This is an explicit illustrative
baseline, not a clinical recommendation. It holds age, gender, and income
constant. Because the requested input omits race/ethnicity, education, and
marital status, both predictions use Model 1A's reference categories:
`RIDRETH3=3`, `DMDEDUC2=5`, `DMDMARTZ=1`. The response exposes these assumptions.

`relative_risk_ratio = p / p_baseline`, **not** exp(log-odds difference).
Each `risk_drivers` item is a behavior/BMI group's contribution to
`logit(p) - logit(p_baseline)`; the contributions sum to that difference.
These are model-based cross-sectional depression probabilities, not validated
clinical predictions or causal effects of changing a behavior.

## Errors and verification

Invalid ranges, unknown modules/settings, reversed age bounds, and unsupported
or unidentified model requests return 422. Missing data return 503 with a
`detail` explaining which files are needed. FastAPI's input validation errors
use its standard list-valued `detail`; application errors use string `detail`.

`tests/test_api.py` exercises all five endpoints with the actual project CSVs,
including real five-imputation fits, agreement with saved Rubin estimates,
independent event counts, both gender subgroups, caching, missing data, MNAR
curves, risk arithmetic/category boundaries, validation, CORS, and OpenAPI.
A before/after SHA256 check verifies that source CSVs remain unchanged.

Verified on 2026-12-13 with Python 3.12.6: **51 tests passed**. This includes
recomputing the baseline five-imputation model and checking its estimates
against the existing CSVs (relative tolerance 1e-7, absolute tolerance 1e-9).
The isolated `.venv` uses FastAPI 0.168.0, Pydantic 2.14.4, pandas 2.3.3,
statsmodels 0.15.0, and pytest 9.2.0. Starlette 1.10.0 emits an upstream
deprecation warning for TestClient's HTTPX transport; the tests pass with it.

AI assistance: Codex implemented the API, request/response models, tests, and
this operational documentation from the user's architecture. Automated checks
are assistant-run; no independent student review or understanding is claimed.
The student should verify the baseline/reference assumptions and be able to
explain the feature definitions, subgroup handling, and pooling before defense.
