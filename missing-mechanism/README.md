# Missingness, Imputation and Regression

## 1. Overview and workflow

This component contains two analyses:

- **Analysis 1: Missingness Diagnosis, Multiple Imputation and Sensitivity Analysis** — investigates missing-data mechanisms and evaluates the sensitivity of analytical findings to missing-data treatment.
- **Analysis 2: Multivariable Logistic Regression** — examines associations between lifestyle characteristics and health outcomes while adjusting for demographic and socioeconomic characteristics.

| Script | Purpose |
|---|---|
| `02_missingness_diagnosis.py` | Questionnaire eligibility assessment and missingness mechanism diagnosis |
| `03_multiple_imputation.py` | Eligibility-restricted multiple imputation |
| `04_regression_and_sensitivity.py` | Feature construction, multivariable regression, Rubin pooling and sensitivity analysis |

The workflow uses the tidy and cleaned participant-level datasets produced by the [data-cleaning pipeline](../data-cleaning/README.md).

## 2. Analysis 1: Missingness Diagnosis, Multiple Imputation and Sensitivity Analysis

### 2.1 Missingness diagnosis

`02_missingness_diagnosis.py` examines all 11,933 participants and 55 variables before adult cohort selection.

Variable-specific eligibility rules are constructed using NHANES codebooks, age restrictions, examination status, questionnaire routing and public-release restrictions. The original tidy dataset is used to recover routing information removed during special-code normalization.

Missing values are classified into three categories:

| Category | Definition |
|---|---|
| Structural missingness | Missing values outside the observable eligibility rules |
| Residual missingness | Missing values among eligible participants |
| Unknown eligibility | Missing values for which eligibility cannot be determined |

Residual missingness counts are recorded as true_na_n, while true_na_pct measures residual missingness as a percentage of the eligible population. It does not necessarily represent pure item nonresponse because some eligibility restrictions cannot be recovered from the available variables.

Variables with at least 2% residual missingness are examined using unweighted logistic regression, with missingness as the binary outcome and age, gender and race/ethnicity as predictors. Nested likelihood-ratio tests assess overall and covariate-specific associations, with Benjamini–Hochberg correction applied to the overall p-values.

Eleven models converged successfully, of which ten showed significant overall associations after multiple-testing correction. Income-to-poverty ratio has approximately 17.10% residual missingness, while PHQ-9 items have approximately 13.05–13.27%.

These associations provide evidence against MCAR under the model assumptions but cannot distinguish MAR from MNAR.

| Output | Content |
|---|---|
| `missingness_breakdown.csv` | Eligibility rules, missingness counts, proportions and codebook references |
| `missingness_mechanism_tests.csv` | Logistic model diagnostics, likelihood-ratio tests and adjusted p-values |

### 2.2 Multiple imputation

`03_multiple_imputation.py` generates five imputed datasets using eligibility-restricted chained equations under a MAR assumption.

#### Implementation

| Parameter | Setting |
|---|---|
| Imputation method | IterativeImputer |
| Estimator | BayesianRidge |
| Posterior sampling | Enabled |
| Number of imputed datasets | 5 |
| Iterations per chain | 10 |
| Random seeds | 42–46 |
| Core variables | 27 |
| Variables with eligible missing values | 23 |

The implementation extends scikit-learn's `IterativeImputer` to support variable-specific eligibility masks. Only eligible observed responses are used to fit each target model, and only originally missing eligible values are imputed.

Eligibility masks are fixed before imputation rather than updated using imputed questionnaire responses. Structural missingness, unknown eligibility and observed values remain unchanged.

Additional preprocessing and constraints include:

- **Predictor encoding:** Nominal predictors are one-hot encoded, while numerical predictors are centered and scaled using available training observations.
- **Predictor availability:** Availability indicators distinguish unavailable predictors from observed values. Internal placeholders are not exported as participant observations.
- **Routing leakage:** Work hours are excluded as a predictor when imputing employment status.
- **Value constraints:** Categorical and ordinal targets use Gaussian posterior draws followed by rounding and clipping to valid response codes. Numerical targets are constrained to their specified ranges.

The implementation requires **scikit-learn 1.10.0** and uses Python 3.12 because the eligibility-restricted adapter extends a private imputation method.

#### Observed eligibility exceptions

Two original observations fall outside the specified eligibility masks:

| SEQN | Variable | Original value |
|---:|---|---:|
| 142107 | `PAD820` | 60 |
| 139392 | `OCQ383` | 7 |

Both observations are retained to preserve the original data without modifying the eligibility rules. Neither variable belongs to the core imputation set. The implementation verifies these exceptions and prevents new imputations outside the eligibility masks.

#### Outputs and validation

| Output | Content |
|---|---|
| `imputed_data/nhanes_mi_1.csv` through `nhanes_mi_5.csv` | Five imputed participant-level datasets |
| `imputation_diagnostics.csv` | Observed and imputed-value distribution summaries |
| `imputation_trace.csv` | Iteration-level diagnostics, including posterior draws outside valid bounds before clipping |
| `imputation_validation.csv` | Validation results, seeds, software versions and file hashes |

Each imputed dataset contains 11,933 participants and 55 columns, with **10,259 newly imputed cells across 23 variables**.

The validation checks confirm that:

- Original participant and column order are preserved.
- Originally observed values and all 28 unmodeled columns remain unchanged.
- No originally missing structural or unknown-eligibility cells are imputed.
- No eligible missing cells remain in the 27 core variables.
- Imputed values satisfy their corresponding bounds and response codes.
- The five imputed datasets are pairwise distinct.
- Exported CSV files pass round-trip validation.
- Original source files remain unchanged.

Additional computational checks verify predictor encoding, eligibility-restricted training counts, rounding boundaries and reproducibility under a fixed seed.

Observed and imputed-value distributions are compared to assess potential distributional differences. These differences may reflect characteristics of participants with missing responses or limitations of the Gaussian imputation approximation.

The imputation procedure assumes MAR, and ten iterations do not guarantee convergence. Structural missingness and missingness in unmodeled variables remain in the resulting datasets.



### 2.3 Sensitivity analysis

`04_regression_and_sensitivity.py` evaluates the sensitivity of regression estimates to missing-data treatment, model specification and cohort selection.

#### Depression model comparisons

The primary depression model under multiple imputation is compared across five analytical settings:

| Setting | Implementation | Sample size |
|---|---|---:|
| MAR multiple imputation | Primary regression pooled across five imputed datasets | 6,064 |
| Complete-case analysis | Original data, excluding missing model variables and deterministic activity repairs | 4,465 |
| BMI adjustment | Additional adjustment for categorical BMI | 6,064 |
| Frequency weighting | Raw `WTMEC2YR` frequency weights with HC0 covariance | 6,064 |
| Pregnancy exclusion | Excludes participants with known pregnancy status indicating pregnancy | 6,023 |

The BMI-adjusted sensitivity analysis is also performed for general health and frequent anxiety, with and without dietary covariates. BMI categories use normal BMI (18.5 to less than 25) as the reference. BMI adjustment is not applied to the obesity models because BMI defines the outcome.

The weighted comparison uses frequency weights rather than a full complex-survey estimator. NHANES strata and primary sampling units are not incorporated, so its uncertainty estimates should not be interpreted as design-based population inference.

#### MNAR tipping-point analysis

The MNAR sensitivity analysis evaluates departures from the MAR assumption by shifting imputed PHQ-9 total scores.

The procedure consists of:

1. Identify the 854 adult examination participants with originally incomplete PHQ-9 responses.
2. Apply an integer shift, `delta`, from −4 through +4 to their imputed PHQ-9 totals.
3. Constrain the shifted scores to the valid range of 0–27.
4. Reconstruct the binary depression outcome using PHQ-9 ≥10.
5. Refit and pool the regression models across the five imputed datasets.
6. Identify changes in nominal statistical significance relative to the MAR baseline (`delta = 0`).

Originally complete PHQ-9 scores and individual questionnaire responses remain unchanged. The implementation verifies that all shifts retain the same regression participants and that the zero-shift model reproduces the original MAR estimates.

Among the seven lifestyle regression contrasts, only sleep duration greater than nine hours changes its significance classification over the tested grid. The nearest negative and positive tipping values are −1 and +2, respectively.

These tipping values represent changes in significance under the tested integer shifts, rather than exact continuous thresholds or evidence of a specific MNAR mechanism.

#### Outputs

| Output | Content |
|---|---|
| `sensitivity_3a_comparisons.csv` | Regression estimates across the five depression model settings |
| `sensitivity_bmi_adjusted.csv` | BMI-adjusted estimates for six model specifications |
| `sensitivity_3a_mnar_tipping.csv` | Pooled estimates and significance changes across nine MNAR shifts and seven lifestyle contrasts |

## 3. Analysis 2: Multivariable Logistic Regression

### 3.1 Analytical cohort and feature construction

The analytical cohort includes participants aged 20 or older who completed the NHANES examination (`RIDSTATR = 2`), resulting in 6,064 participants.

`build_analytic_features()` applies consistent feature definitions to the original cleaned dataset and all five imputed datasets. Original variables are retained, and derived features are added without modifying the source data.

#### Lifestyle features

| Feature | Definition |
|---|---|
| Sleep duration | Weighted average of weekday and weekend sleep duration: `(5 × weekday + 2 × weekend) / 7` |
| Sleep category | Less than 7 hours, 7–9 hours (reference), greater than 9 hours |
| Work status | Not working, part-time (<35 hours), full-time (35–45 hours, reference), overwork (>45 hours) |
| Sedentary time | Daily sedentary minutes converted to hours |
| Physical activity | Combined moderate and vigorous leisure-time activity minutes per week, categorized at 150 minutes |
| Sugar-energy percentage | Percentage of total energy from sugar, modeled per 10 percentage points |
| Fiber density | Grams of fiber per 1,000 kcal, modeled per additional 5 grams |

Dietary features are constructed only for reliable dietary recalls with positive total energy intake.

Physical activity frequency is converted to a weekly scale using the corresponding reported time unit. Missing duration and frequency units among participants reporting positive activity frequency are repaired using intensity-specific median duration and modal frequency unit.

These supplemental repairs are deterministic rather than additional multiple imputations. Repaired observations are flagged and excluded from strict complete-case regression. Zero activity frequency is retained as a structural zero.

The physical activity indicator uses total reported moderate and vigorous minutes without doubling vigorous activity minutes. It is therefore a simplified activity measure rather than a complete implementation of official physical activity guidelines.

### 3.2 Regression models

Four binary health outcomes are examined:

| Outcome | Definition | Primary model | Dietary extension |
|---|---|---|---|
| Depressive symptoms | PHQ-9 ≥10 | `1A` | `1C` |
| Fair or poor general health | General health response of 4 or 5 | `1B` | `1B_diet` |
| Frequent anxiety | Daily or weekly anxiety | `1D` | `1D_diet` |
| Obesity | BMI ≥30 | `1E` | `1E_diet` |

PHQ-9 totals require all nine questionnaire items. Missing outcome values remain missing rather than being classified as negative outcomes.

The primary models include sleep category, work status, sedentary time and physical activity, with adjustment for age, gender, race/ethnicity, education, marital status and income-to-poverty ratio.

Categorical predictors use indicator encoding with explicit reference categories:

| Covariate | Reference category |
|---|---|
| Gender | Male (`RIAGENDR = 1`) |
| Race/ethnicity | Non-Hispanic White (`RIDRETH3 = 3`) |
| Education | College graduate or above (`DMDEDUC2 = 5`) |
| Marital status | Married or living with partner (`DMDMARTZ = 1`) |

Age is modeled per ten years, and income-to-poverty ratio is treated numerically.

The dietary extensions additionally include sugar-energy percentage and fiber density. These models retain 4,793 participants with reliable dietary recalls and positive energy intake.

### 3.3 Estimation and pooling

Each model is fitted separately across the five imputed datasets using logistic regression implemented through `statsmodels.GLM` with a binomial family.

Regression coefficients and their covariance matrices are combined using Rubin's rules:

- The pooled coefficient is the mean of the five log-odds coefficients.
- Within-imputation variance (`W`) is the mean of the estimated covariance matrices.
- Between-imputation variance (`B`) measures variation across the five coefficient estimates.
- Total variance is calculated as `T = W + (1 + 1/m)B`, where `m = 5`.

Confidence intervals and p-values are calculated using the original Rubin large-complete-sample degrees-of-freedom approximation. Odds ratios and confidence intervals are obtained by exponentiating the pooled log-odds estimates and their interval endpoints.

The fraction of missing information (FMI) is also reported to characterize uncertainty associated with missing data.

### 3.4 Outputs and validation

The primary regression results are exported to [analysis1_forest_results.csv](analysis1_forest_results.csv), which contains 232 rows across eight model specifications, including reference categories.

Reported quantities include:

- Pooled odds ratios and 95% confidence intervals.
- Regression coefficients and standard errors.
- P-values and fraction of missing information.
- Within-imputation and between-imputation variance.
- Sample sizes and outcome event counts for each imputed dataset.
- Reference categories and source-file hashes.

The primary models retain 6,064 participants, and the dietary extensions retain 4,793 participants.

Across the four primary outcomes, shorter sleep duration and longer sedentary time are associated with higher odds of adverse health outcomes, while higher physical activity is associated with lower odds.

All 126 logistic regression fits in the existing validated run converged successfully, including the primary models, dietary extensions and sensitivity models.

The implementation performs validation checks to ensure:

- Original observations and participant IDs remain unchanged across input datasets.
- Regression design matrices have full rank and contain finite values.
- All regression fits converge with finite coefficients and covariance estimates.
- Coefficient names remain consistent across imputations.
- BMI-adjusted comparisons retain the same participants and event counts.
- The zero-shift MNAR model reproduces the primary MAR model.
- Exported regression estimates pass round-trip validation.
- Source datasets remain unchanged.

Additional computational validation compared regression and pooling results against independent R implementations using the same design matrices.

The regression estimates describe observational associations. They do not establish causal relationships or nationally representative population effects.

## 4. Run and reproduction

The workflow requires the tidy and cleaned datasets generated by the [data-cleaning pipeline](../data-cleaning/README.md).

The validated runtime is Python 3.12. Install the required dependencies in the project environment:

```sh
python -m pip install numpy pandas scipy statsmodels scikit-learn==1.10.0 threadpoolctl
```

From the project root, create the following compatibility links if they do not already exist:

```sh
ln -s data-cleaning final-project-data_processing
ln -s ../data-cleaning/01_clean_codes.py missing-mechanism/01_clean_codes.py
ln -s ../data-cleaning/variable_metadata.csv missing-mechanism/variable_metadata.csv
```

These local links allow the existing analysis scripts to locate the required data-processing files without changing the repository structure. They are excluded from version control.

### Missingness diagnosis

```sh
python missing-mechanism/02_missingness_diagnosis.py \
  --input data-cleaning/nhanes_clean.csv \
  --routing-input data-cleaning/nhanes_tidy.csv \
  --output-dir missing-mechanism
```

### Multiple imputation

```sh
python missing-mechanism/03_multiple_imputation.py \
  --input data-cleaning/nhanes_clean.csv \
  --routing-input data-cleaning/nhanes_tidy.csv \
  --breakdown missing-mechanism/missingness_breakdown.csv \
  --output-dir missing-mechanism
```

The missingness diagnosis must correspond to the exact cleaned dataset used for imputation. Input hashes are checked to prevent the use of inconsistent intermediate results.

### Regression and sensitivity analysis

```sh
python missing-mechanism/04_regression_and_sensitivity.py \
  --input data-cleaning/nhanes_clean.csv \
  --mi-dir missing-mechanism/imputed_data \
  --output-dir missing-mechanism \
  --pa-unit-policy mode
```

The scripts execute offline once the input datasets are available. Participant-level imputed datasets are generated locally and excluded from version control. Aggregate diagnostics, regression results and sensitivity comparisons are retained in the repository.

The regression functions and exported results are used by the [API](../api/README.md) to support interactive analysis in the dashboard. The shared feature-construction function is also reused by the [clustering analysis](../cluster-analysis/README.md).

## 5. Design evolution and AI assistance

The workflow separates missingness diagnosis, imputation and regression into distinct stages to support reproducibility and analytical flexibility.

Eligibility-based missingness classification avoids treating questionnaire skips and unavailable responses as equivalent. Multiple imputation is used to retain eligible participants while accounting for uncertainty associated with missing values. Complete-case comparisons and MNAR sensitivity analysis evaluate the dependence of regression findings on missing-data treatment and model assumptions.

Feature construction is shared across the original and imputed datasets to ensure consistent analytical definitions. Reusable regression and pooling functions also support interactive model extensions through the API.

Codex assisted with code implementation, eligibility-rule implementation, statistical computations, debugging, documentation and computational validation. The project team guided the analytical objectives, variable selection, imputation strategy, model specifications, sensitivity settings and interpretation of results.

