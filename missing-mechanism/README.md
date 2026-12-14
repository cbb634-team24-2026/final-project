# NHANES missingness and multiple imputation

This folder contains the eligibility-based missingness audit and the subsequent offline multiple-imputation analysis. The original full-cohort CSV files remain in `../final-project-data_processing/`. No source CSV or eligibility rule was modified by imputation.

## Run the imputation

```bash
python -m pip install numpy pandas scipy statsmodels scikit-learn==1.10.0 threadpoolctl
python 03_multiple_imputation.py
```

The completed run used `/tmp/nhanes-missingness-venv/bin/python`. Dependencies must be installed before offline execution; the script itself makes no network requests. Input locations and output directory can be overridden using `--input`, `--routing-input`, `--breakdown`, and `--output-dir`.

The script imports the adjacent `02_missingness_diagnosis.py` and calls its `build_rules(clean, raw)` directly. The companion tidy file recovers original routing codes erased by cleaning. The cleaner is also rerun in memory to verify that the tidy file corresponds to the clean input. All eligibility masks are frozen from the original data; imputing a parent answer does not make a previously skipped/unknown child newly eligible.

## Files produced

| File | Content |
|---|---|
| `imputed_data/nhanes_mi_1.csv` through `nhanes_mi_5.csv` | Five full datasets, each 11,933 rows by 55 columns, in original row/column order |
| `imputation_diagnostics.csv` | 23 actually imputed variables; original-observed summaries and the mean of five imputed-cell summaries |
| `imputation_validation.csv` | Per-dataset assertions, seeds, input/output/script/rules hashes and software versions |
| `imputation_trace.csv` | Each variable's imputed-cell mean, sample SD, median, training count and raw out-of-bounds draw count in every sweep (1,150 rows) |

All tables are CSV without an index. `obs_*` summaries use originally observed values within the variable's frozen eligibility mask. `imp_*_avg` first summarizes only the originally missing eligible cells within each dataset, then averages the five statistics. SD uses `ddof=1`. These are distribution diagnostics, not Rubin-pooled estimates or standard errors. The trace's `raw_draw_outside_bounds_n` is counted **before** rounding and clipping; it is not a count of invalid final values.

## Implementation

Five independent seeds are used: **42, 43, 44, 45, 46**. Each chain performs **10 sweeps** using `IterativeImputer(estimator=BayesianRidge(), sample_posterior=True, max_iter=10, random_state=seed)`. The 27 user-specified core variables participate as targets/predictors; 23 have eligible missing cells. The remaining 28 columns are retained unchanged, including the explicitly excluded columns, the five nutrient totals (zero eligible missingness), and variables not listed as core targets.

The stock [IterativeImputer](https://scikit-learn.org/stable/modules/generated/sklearn.impute.IterativeImputer.html) has no per-variable eligibility mask. A small subclass adapts its per-feature regression step while retaining sklearn's chain scheduling, initialization, BayesianRidge fitting and posterior sampling. For each target, both observed training responses and missing prediction destinations are restricted to eligible people. Structural/unknown NA never become training responses or posterior-draw destinations.

The internal computational matrix uses fixed finite placeholders for out-of-mask predictor entries so sklearn sees only eligible true NA as missing. These placeholders are not participant imputations: the encoder ignores their values, substitutes a neutral numeric feature or an all-zero one-hot block, and adds predictor-availability indicators. They are never written to output. A validation test changed all structural placeholders to a large arbitrary constant and confirmed that the encoded features were identical.

`RIAGENDR`, `RIDRETH3`, `DMDBORN4`, `DMDMARTZ` and `OCD150` are one-hot encoded when used as predictors. The encoding is rebuilt from the current chain state at each step; numeric predictors are centered/scaled using available values among the target's observed training cases. Constant training features are dropped. When imputing `OCD150`, `OCQ180` is omitted as a predictor because its availability is determined by the original employment-status answer and would introduce routing leakage.

Categorical **responses** still follow the requested Gaussian BayesianRidge approximation, with half-up rounding and clipping. All specified bounds are applied only to originally missing eligible cells, after each draw and again before export. Observed values are never rounded, clipped or otherwise edited. The implementation does not substitute multinomial/ordinal logistic models, predictive mean matching, or a hidden deterministic imputer. It pins sklearn **1.10.0** because the per-feature adapter uses a private method. Only offline `fit_transform` is supported; applying these adapted models to new rows using `transform` is disabled.

## Approved original exceptions

The source contains two nonmissing values outside the frozen masks:

| SEQN | Variable | Original value |
|---:|---|---:|
| 142107 | PAD820 | 60 |
| 139392 | OCQ383 | 7 |

On 2026-12-10 the user explicitly chose to **retain both original observations**, while keeping every originally missing out-of-mask cell missing. Both variables are outside the core imputation set and remain entirely unchanged. Accordingly, the global assertion is zero new fills of original out-of-mask NA, with these two named pre-existing observations preserved. For all 27 core variables, the stronger assertion also holds: every out-of-mask position is NA after imputation. The script stops if the set or values of original exceptions change.

## Completed validation and findings

Each dataset contains **10,259 newly filled cells across 23 variables**. Their counts equal the corresponding `true_na_n` values in `missingness_breakdown.csv`. All eligible cells in the 27 core columns are complete; originally absent out-of-mask cells remain absent. All original observations and all unmodeled columns remain unchanged. The full 11,933-person cohort and SEQN order are retained. Every imputed value satisfies its specified bounds and categorical code set. The five datasets are pairwise distinct.

CSV files were staged and reloaded with round-trip float parsing before final export; exact comparisons include original survey weights and all observed values. Input clean/tidy CSVs, the eligibility script, and the original breakdown passed unchanged-hash checks. Additional assistant-run checks verified all 1,150 eligible training counts, one-hot features, independence from structural placeholder values, rounding boundaries, and summaries recomputed directly from saved CSVs. A separate seed-42 rerun reproduced the first dataset exactly. These are assistant-executed checks, not a claim of independent student verification.

Distribution checks require interpretation. For example, the observed versus mean imputed-cell mean is **0.480 versus 0.782 for DPQ010**, **0.199 versus 0.404 for DPQ080**, and **2.708 versus 2.463 for INDFMPIR**. Missing and observed subgroups need not have identical distributions under MAR. However, Gaussian draws plus rounding/clipping may also alter bounded/zero-heavy item distributions. Legal values and matching means alone do not establish valid imputation. The trace provides raw out-of-support draw counts to make this approximation visible; no claim that all distribution shifts are substantively justified is made.

Ten sweeps are the requested run length, **not a convergence guarantee**. MAR remains an assumption, and the inherited DPQ eligibility proxy still cannot resolve language/proxy exclusions. Stage 03 performs imputation only. Stage 04 uses Rubin pooling and examines selected MNAR departures. Physical-activity frequency units remain unmodified, so imputed raw frequencies with missing units cannot automatically be interpreted as a standardized weekly activity measure. Structural NA and missingness in deliberately unmodeled variables remain in all five full datasets.

## AI assistance

The user specified the method, variables, bounds, seeds, outputs and validations, and resolved the two observed-value/eligibility conflicts. OpenAI Codex wrote and ran the script, checked sklearn's API, implemented the eligibility adapter and one-hot predictors, inspected diagnostics, and performed the computational validations described above. The user has not yet independently verified or endorsed the statistical adequacy of the resulting imputations.

## Regression and sensitivity analysis (04)

`04_regression_and_sensitivity.py` reads the original clean file and five MI files using the same default directories as 03. It never changes those six inputs. It builds features identically in all datasets and selects age ≥20 and MEC examined: **6,064 participants**. Known pregnancy (41 participants) and reliable day-1 diet (4,798 participants) are flagged separately. Original observed values and all input hashes are checked before results are exported.

On 2026-12-10, the user approved intensity-specific median duration and most frequent unit, with strict exclusion of repaired records from complete-case analysis. This is now the default:

```bash
python 04_regression_and_sensitivity.py --pa-unit-policy mode
# Equivalent default:
python 04_regression_and_sensitivity.py
```

`--input`, `--mi-dir`, and `--output-dir` override the default paths. The script is offline and requires numpy, pandas, scipy, statsmodels and threadpoolctl. The production run used the project `.venv/bin/python` with the default `mode` policy. The alternative `weekly-median` option remains available only as an explicit override; it was not used for the delivered results.

### Features and additional repair assumptions

PHQ-9 requires all nine items. Missing outcomes remain missing; they are never silently converted to zero. Sleep boundaries are inclusive 7–9 hours. BMI boundaries use `[18.5,25)` and `[25,30)` rather than truncating decimal BMI. Working 35–45 hours is full-time; nonworking categories do not require work hours. The full-time fallback applies only when original employment status was missing and its imputed value is working, with work hours still missing; the current five datasets require **zero** such fallbacks.

For each activity intensity, positive-frequency respondents with valid unit and duration in the adult MEC dataset form the donor group. Missing duration is replaced only in the derived activity calculation by that group's median duration. Under `mode`, missing units receive the donor group's most frequent unit (ties resolved in sorted order). Under `weekly-median`, records with missing units instead receive the donor group's median total weekly minutes. Frequency zero means zero minutes regardless of skipped unit/duration; missing frequency remains missing. Both supported rules are deterministic supplemental repairs, not additional proper multiple imputations, and do not propagate uncertainty in repaired units/durations. Counts and donor summaries are printed for every dataset.

Following the requested formula, `mvpa_min_wk` adds moderate and vigorous minutes without doubling vigorous minutes. Thus `meets_pa_guidelines` is the requested **150 total minutes/week indicator**, not a full operationalization of official moderate-equivalent activity recommendations. Sugar is total reported sugar, not added sugar; its coefficient is per **10 percentage points** of energy. Fiber is per additional **5 g per 1,000 kcal**. Nonpositive energy is invalid for these ratios.

Strict complete-case analysis uses the original data and excludes missing model features/outcome plus any record that needed supplemental PA repair or the work-hours fallback. It does not delete people for structural missingness in unrelated columns. In particular, nonworkers need no work hours, and zero activity frequency needs no unit or duration. Its verified sample is **4,465**, with **564** PHQ-9 ≥10 outcomes.

### Models, references, and pooling

The four binary outcomes are PHQ-9 ≥10 (1A), general health 4/5 vs 1–3 (1B), daily/weekly anxiety (1D, FNQ510 1–2 vs 3–5) and obesity (1E, BMI ≥30 kg/m²). Missing BMI leaves obesity undefined. The diet extensions 1C, 1B_diet, 1D_diet and 1E_diet add sugar and fiber for reliable positive-energy recalls.

Primary logistic models include sleep, work, sedentary time, activity, age per decade, sex, race/ethnicity, education, marital status and income-to-poverty ratio. Sex, race/ethnicity, education and marital status are categorical, with references `RIAGENDR=1`, `RIDRETH3=3`, `DMDEDUC2=5`, `DMDMARTZ=1`. Lifestyle references are 7–9 h sleep, full-time work and <150 activity min/week.

For each non-obesity outcome with and without diet, a paired sensitivity model adds BMI categories (<18.5, 18.5 to <25 as reference, 25 to <30 and ≥30). The script requires identical participant IDs and event counts within each pair. Obesity models reject BMI adjustment. Each MI fit must have identical coefficient names, a full-rank design and converged finite estimates; failures stop execution.

Pooling averages **log odds coefficients**, not ORs. With five coefficient vectors and their complete covariance matrices, `W = mean(U_j)`, `B = sample_cov(beta_j)` and `T = W + 1.2 B`. Each coefficient uses `lambda = 1.2 B_kk / T_kk`, original Rubin large-complete-sample degrees of freedom `df = 4 / lambda^2`, and `FMI = lambda + (1-lambda)*2/(df+3)`. A zero between-imputation variance gives infinite df and FMI=0. This explicitly uses the original Rubin large-sample method, **not Barnard–Rubin finite-complete-sample adjustment**. Two-sided Student-t tests and 95% intervals use these df before exponentiation. The single complete-case fit uses asymptotic normal Wald inference and has undefined B/FMI. See [SAS MIANALYZE pooling formulas](https://support.sas.com/documentation/onlinedoc/stat/141/mianalyze.pdf).

The requested weighted comparison uses the **unchanged raw `WTMEC2YR` values as `freq_weights` with HC0**, without normalization. Frequency weights represent observation replication in [statsmodels GLM](https://www.statsmodels.org/stable/generated/statsmodels.genmod.generalized_linear_model.GLM.html); this is not a survey probability-weight estimator with NHANES strata/PSU variance. Its within-imputation standard errors can be much smaller than design-based standard errors. It is an exploratory comparison under the specified implementation, not nationally representative design-based inference. The pregnancy sensitivity excludes only known `RIDEXPRG=1`; unknown pregnancy status remains included.

### MNAR grid and output schema

The original adult MEC data identify **854 participants** with any missing PHQ-9 item. Only their imputed total scores receive integer delta −4 through +4, clipped to [0,27], before reclassification at 10. Original complete scores and all item values remain unchanged. Every delta must retain the same participants as the MAR model; delta zero must exactly reproduce its coefficients and covariance matrices. The delta model is an assumed pattern-mixture sensitivity scenario, not evidence that missingness is MNAR.

All seven lifestyle coefficients (two sleep contrasts, three work contrasts, sedentary time and physical activity) are tracked. `significance_flip` compares each two-sided nominal p<0.05 decision with delta zero. The nearest negative and positive tested tipping deltas and all flipping grid values are recorded, distinguishing gaining versus losing significance; OR direction changes are separate. No multiple-testing adjustment is applied to this exploratory grid. No flip in [−4,+4] establishes stability only over this tested grid, not robustness to every MNAR process or an exact continuous threshold.

The script exports four index-free CSVs after staging and round-trip verification.

| File | Contents |
|---|---|
| [analysis1_forest_results.csv](analysis1_forest_results.csv) | 232 rows across four primary and four diet models, including coefficients and reference groups, OR/CI/p/FMI, W/B/T/df, sample/event counts and provenance hashes |
| [sensitivity_bmi_adjusted.csv](sensitivity_bmi_adjusted.csv) | 198 rows including reference groups across six BMI-adjusted versions, paired by model and term |
| [sensitivity_3a_comparisons.csv](sensitivity_3a_comparisons.csv) | 113 coefficient rows for depression under MAR MI, additional BMI adjustment, strict complete cases, frequency-weight HC0 and pregnancy exclusion. `core_exposure` selects the seven shared lifestyle terms |
| [sensitivity_3a_mnar_tipping.csv](sensitivity_3a_mnar_tipping.csv) | 63 rows across nine deltas and seven terms, with pooled estimates, p-values, flip directions and nearest tipping deltas |

Reference rows have OR and interval placeholders equal to 1 and `is_reference=True`; their inferential statistics are NA and they are not fitted coefficients. `N` is the mean actual participant count across fits; `N_min`, `N_max`, and JSON `N_per_imputation` expose any variation. The weighted fit reports participant counts, never the sum of population weights as sample size. `events_per_imputation` reports unweighted participant event counts. `excluded_n_per_imputation` is relative to the input of that fit (after pregnancy exclusion where applicable). All result files contain the selected PA policy and input/script hashes.

Checks completed during development: feature boundaries and missing-value propagation; zero-activity skips; both unit-repair branches on synthetic records; employment fallback; a known Rubin W/B/T example and B=0 limit; strict complete-case estimates against independent R `glm`; and frequency-weight HC0 covariance independently assembled from its sandwich formula. These are assistant-run computational checks, not independent student review. The upstream Gaussian item-imputation approximation and limited five-chain/ten-sweep run remain limitations of downstream inference; Rubin pooling does not repair imputation-model misspecification.

### Completed regression run and checks (2026-12-13)

All **126 GLM fits** converged, including 40 primary and diet fits, 30 BMI-adjusted fits, one complete-case fit, five weighted fits, five pregnancy-exclusion fits and 45 MNAR fits. The five-setting comparison reuses the BMI-adjusted depression fit. All six source files passed unchanged SHA256 checks. Every originally observed cell remained unchanged. SEQN values and order agree exactly; integer-versus-float CSV representation is allowed without permitting any identifier-value differences. Saved MAR estimates, the corresponding forest rows and delta-zero estimates agree exactly. Originally complete PHQ-9 scores and all DPQ items remain unchanged under every delta.

Physical-activity donor medians were **45 minutes** and modal units were **W (per week)** for both intensities in every dataset. The following counts were printed at runtime and are retained here. Counts refer to participants within each intensity and repair type; columns can overlap.

| Dataset | Moderate duration filled | Moderate unit filled | Vigorous duration filled | Vigorous unit filled | Any PA repair, unique people |
|---|---:|---:|---:|---:|---:|
| Original | 13 | 0 | 9 | 0 | 21 |
| MI1 | 41 | 28 | 27 | 19 | 61 |
| MI2 | 36 | 23 | 28 | 20 | 57 |
| MI3 | 39 | 26 | 29 | 21 | 60 |
| MI4 | 35 | 22 | 21 | 13 | 49 |
| MI5 | 36 | 23 | 28 | 19 | 56 |

All 21 original records flagged for PA repair were excluded from strict complete cases. Nine would otherwise have qualified, reducing the sample from 4,474 to **4,465**. No employment fallback was used. Each main fit retains **6,064** participants. Known-pregnancy exclusion leaves **6,023**. Dietary fits retain **4,793** of 4,798 reliable recalls after excluding five with zero energy.

Independent R GLMs and Rubin pooling on the same design matrices reproduced the eight primary/diet models, six BMI-adjusted models, complete-case and pregnancy-exclusion estimates. Maximum absolute log-coefficient discrepancies were below **1.3e-11** and SE and p-value discrepancies below **2.4e-9**. R frequency-weight fits with independently assembled HC0 covariance reproduced the weighted results within **2.2e-13**. These checks cover model fitting and pooling. Feature construction was tested separately. The BMI-adjusted 1A, 1B and 1C ORs, CIs and p-values match the previous specifications exactly.

In Model 1A, short sleep had OR **1.978** (95% CI **1.629–2.402**) and activity ≥150 min/week **0.650** (**0.546–0.773**). With additional BMI adjustment these estimates were **1.972** and **0.659**. Model 1E averaged **2,508.2** obesity events across imputations. Its corresponding ORs were **1.220** (**1.064–1.400**) and **0.611** (**0.547–0.682**).

Only **sleep >9 h** changed its nominal significance decision over the PHQ-9 grid. Baseline p was **0.03931**. The nearest tipping deltas were **−1** (p=**0.07382**) and **+2** (p=**0.07675**). Flips occurred at **−4, −3, −2, −1, +2, +3**. At **+4** the association was significant again (p=**0.03664**). The other six contrasts retained their nominal decisions.

Raw-frequency-weight pooled FMI values are near one because frequency-weight within-imputation variances become extremely small relative to between-imputation variance. This is a consequence of the requested frequency-weight implementation; it must not be interpreted as nearly all participants' information being missing or as valid complex-survey uncertainty. The approved deterministic PA repair also contributes no additional variance component. Both limitations remain visible when interpreting the sensitivity comparisons.
