# Lifestyle and Health Clustering

## 1. Objective

This component of the NHANES 2021–2023 project uses unsupervised clustering to explore how lifestyle, demographic and health characteristics define different participant profiles. Rather than imposing a single definition of similarity, we allow users to choose the features, number of clusters and weighting strategy.

The clustering analysis complements the regression analysis: regression examines associations with a specified outcome, whereas clustering identifies combinations of characteristics among participants.

## 2. Data and workflow

The executed analysis is in [cluster_analysis.ipynb](cluster_analysis.ipynb), with reusable functions in [clustering.py](clustering.py). Run from the project root or `cluster-analysis/`. The notebook runs offline. The [API](../api/README.md) also uses these functions to serve interactive profiles to the [dashboard](../dashboard/README.md#clustering-views).

1. Locate `nhanes_clean.csv` under `data-cleaning/` or the local legacy `final-project-data_processing/` directory; audit residual special response codes using the existing codebook rules and categorical domains.
2. Import `build_analytic_features()` from `../missing-mechanism/04_regression_and_sensitivity.py` using `importlib`. This reuses the existing feature construction without running the regression pipeline.
3. Use the adult examination sample (age 20 or older, `RIDSTATR = 2`) and construct additional clustering-specific features.
4. Define three feature sets and select complete cases separately for each.
5. Diagnose skewness; apply `log1p` to eligible nonnegative continuous variables before scaling, while retaining every raw column for profiles.
6. Evaluate k=2–8, run all nine feature-set/weighting combinations, and generate Table 1, external-variable tests, PCA plots and profile heatmaps.

The notebook does not require the multiple-imputation datasets or regression results. It uses the cleaned dataset before multiple imputation. The imported module and its Python dependencies must still be available.

## 3. Feature construction and selection

### Lifestyle (10 features)

| Feature | Column | Definition |
|---|---|---|
| Average sleep duration | `sleep_avg_hrs` | Reused weekday/weekend weighted average |
| Sleep duration difference | `sleep_duration_diff` | Absolute difference between weekday and weekend sleep duration; a proxy for inconsistency |
| Weekly exercise | `mvpa_min_wk` | Combined moderate and vigorous leisure-time exercise minutes |
| Sedentary time | `sedentary_hrs_day` | Daily sitting hours |
| Energy intake | `energy_kcal` | Daily calories from a valid dietary recall with positive energy intake |
| Protein proportion | `protein_kcal_pct` | Protein grams × 4 / total kcal × 100 |
| Sugar proportion | `sugar_kcal_pct` | Percentage of energy from total sugar |
| Fiber density | `fiber_per_1000kcal` | Grams of fiber per 1,000 kcal |
| Saturated fat proportion | `satfat_kcal_pct` | Saturated fat grams × 9 / total kcal × 100 |
| Working hours | `work_hours_wk` | Actual hours worked last week |

Energy-adjusted nutrient features distinguish dietary composition from overall energy intake. These measurements are not a validated dietary quality score; total sugar includes naturally occurring sugars, and a single-day recall does not necessarily reflect usual intake.

The notebook sets `mvpa_min_wk` to missing when `pa_repaired` indicates that the shared feature-construction function repaired exercise information. This is intended to avoid using imputed activity values in complete-case clustering. Genuine zero exercise is retained.

Working hours are set to zero for participants reporting that they did not work last week (`OCD150` = 2, 3 or 4). Unknown employment status or unknown hours among working participants remain missing. This is a structural-zero recoding, not statistical imputation.

### Demographics (8 features)

| Column | Meaning | Treatment |
|---|---|---|
| `RIDAGEYR` | Age | Numerical |
| `RIAGENDR` | Gender | One-hot |
| `RIDRETH3` | Race/ethnicity | One-hot |
| `DMDEDUC2` | Education | Ordinal |
| `DMDMARTZ` | Marital status | One-hot |
| `DMDHHSIZ` | Household size | Numerical |
| `INDFMPIR` | Income-to-poverty ratio | Numerical |
| `DMDBORN4` | Birthplace | One-hot |

Survey weights, survey design variables, participant IDs, pregnancy status and administrative variables are not clustering inputs. Demographics are optional because including them changes the question from behavioral similarity to broader population similarity.

### Health and psychological characteristics (5 features)

| Column | Meaning |
|---|---|
| `BMI` | Body mass index |
| `phq9_score` | PHQ-9 depressive symptom score |
| `general_health` | Ordinal self-reported health |
| `anxiety_frequency` | Recoded frequency, 0 (never) to 4 (daily) |
| `anxiety_intensity` | Recoded intensity, 1 (a little) to 3 (a lot) |

Anxiety intensity is set to zero when the participant reports never experiencing anxiety. This is a clustering-specific representation of a structurally skipped question, not an official anxiety score. Unknown responses otherwise remain missing. Ordinal features are treated numerically, which assumes approximately equal spacing between adjacent levels.

## 4. Complete-case analysis

We use `dropna(subset=cols)` separately for each feature set, rather than dropping participants with missing values anywhere in the dataset. Variables not used to construct clusters remain available for subsequent characterization.

Complete-case clustering is chosen for transparency, simplicity and reproducibility. It avoids introducing imputation-model assumptions into the definition of participant similarity. Multiple imputation is appropriate for regression, but combining clustering results across imputed datasets requires additional decisions about label alignment, consensus partitions and uncertainty. The existing imputation procedure was developed for regression and has not been validated for clustering.

Complete-case analysis can introduce selection bias. We report the number and proportion of participants retained for each mode and do not claim that the resulting clusters represent all US adults. Different modes can also have different samples, which complicates direct comparisons.

## 5. Clustering method and preprocessing

K-means is used because it is computationally efficient, easy to interpret through cluster centers, and naturally supports a user-selected number of clusters. It minimizes within-cluster squared Euclidean distances in the prepared feature space.

- **Numerical features:** use `StandardScaler` after any selected log transformation to remove differences in measurement units.
- **Skewness rule:** sample skewness >1 among observed adult values and all values nonnegative triggers `np.log1p`. Ordinal codes are excluded from this rule. Decisions are shared across modes; scalers are fitted separately on each mode's complete cases. Original data are never overwritten.
- **Special-code audit:** variable-specific special codes and invalid categorical values become `np.nan` before feature construction. For example, education/general-health codes 7/9 are missing; race code 7 and household size 7 remain valid.
- **Nominal features:** use full one-hot encoding rather than treating category codes as numerical distances. Divide the encoded block by √2, so two different categories contribute a squared distance of one before feature weighting.
- **Feature weights:** multiply each prepared variable by the square root of its allocated weight, because K-means uses squared distances.
- **Reproducibility:** use `random_state=42` and `n_init=20` in the current notebook.

The nominal encoding convention does not guarantee the same empirical influence as a standardized numerical feature. Correlations, skewness, outliers and the number of features per domain can also influence the clusters.

## 6. User-configurable options

The dashboard exposes these parameters through `GET /api/v1/clustering/profiles`.

### Feature set (`mode`)

| Option | Features before encoding | Interpretation |
|---|---:|---|
| `lifestyle` | 10 | Discover behavioral profiles; demographics and health can characterize the clusters afterward |
| `lifestyle_demo` | 18 | Discover combined lifestyle and demographic profiles |
| `all` | 23 | Discover joint lifestyle, demographic and health profiles |

Health comparisons in the first two modes are descriptive comparisons of variables not used to form clusters. In `all`, health variables directly define similarity, so health differences cannot be interpreted as independent evidence of lifestyle–health associations.

### Number of clusters (`k`)

The notebook evaluates **k=2–8** on the same lifestyle complete cases with `equal_feature` weighting and reports inertia (SSE), full-sample Silhouette and Calinski–Harabasz (CH). The declared selection rule maximizes Silhouette, breaking ties in favor of smaller k. The current run selects **k=3**, but k=2 is nearly tied and has higher CH; see the quantitative results below. The elbow plot does not establish a sharply defined optimum. No dashboard k selector has been implemented in this change.

### Weighting strategy (`weighting`)

| Option | Weight per original feature in group g | Relative group allocation in `all` mode (lifestyle / demographics / health) |
|---|---|---|
| `equal_feature` (current default) | 1 | 43.5% / 34.8% / 21.7% |
| `equal_group` | 1 / p_g | 33.3% / 33.3% / 33.3% |
| `lifestyle_focused` | 2 / p_g for lifestyle; 1 / p_g otherwise | 50% / 25% / 25% |

Here p_g is the number of original features in the included group. Only groups included in the selected mode are weighted. The percentages describe relative allocated weights, not measured contributions to clustering.

Equal-feature weighting is the current default because it treats each original feature with the same nominal weight without explicitly prioritizing health. Equal-group weighting balances total allocated weight across included groups. Lifestyle-focused weighting prioritizes behavioral similarities.

With lifestyle-only clustering, these options differ only by a common scaling factor, so they do not change the theoretical K-means partition. These are feature weights, not NHANES sampling weights.

## 7. Outputs and visualization

The current `run_clustering(cluster_data, mode, k=3, weighting="equal_feature", log_columns=...)` function returns:

- Participant data with cluster labels.
- Fitted K-means model.
- Metrics: mode, k, weighting, sample size, retention percentage, encoded feature count, inertia, full-sample Silhouette, CH, minimum cluster size and iteration count.
- The exact encoded, standardized and weighted feature matrix used to fit K-means.

The notebook currently produces three types of visualizations:

| Visualization | Purpose |
|---|---|
| PCA scatterplot | Project participants and cluster centers into two dimensions for display; clustering itself uses the full prepared feature space |
| Lifestyle profile heatmap | Compare standardized lifestyle averages across clusters |
| Health profile heatmap | Compare standardized health averages across clusters |

Heatmaps use standardized original features rather than weighted clustering inputs, with a common color scale from −1.2 to +1.2. Values are relative to the corresponding analytical sample, not clinical cutoffs; extreme values can saturate the color scale. Health summaries use available observations within each cluster when health is not a clustering input.

Inertia measures within-cluster squared distances, while silhouette evaluates cohesion and separation in the full prepared space. Inertia should not be compared directly across different feature spaces or weight scales. PCA plots display only part of the variance and are not a substitute for full-space evaluation.


## 8. Table 1 and external-variable inference

The primary partition uses **lifestyle only / equal_feature**. The full table is available as the `table1` DataFrame in the notebook and [outputs/cluster_table1.csv](outputs/cluster_table1.csv). It contains sample counts and percentages, all ten lifestyle variables, eight demographic variables and five health variables.

- Continuous variables are reported on their **original pre-log scales** as Mean ± SD (ddof=1) and Median (Q1–Q3), expressing the IQR by its endpoints. Exact numerical summaries are in `cluster_continuous_summary.csv`.
- Nominal and ordinal variables have a separate n (%) row for every observed level. Category percentages use each variable's nonmissing denominator within the cluster. Missing counts use the whole cluster denominator; observed n is shown explicitly. Sample percentages use all lifestyle complete cases.
- External continuous variables with absolute raw-scale skewness >1 receive Kruskal–Wallis tests; other continuous variables receive one-way ANOVA. This is a prespecified distributional heuristic, not a formal normality assessment. Nominal and ordinal external variables receive Pearson chi-square tests without continuity correction.
- Only `demo_cols` and `health_cols` receive p-values. Testing clustering inputs against their own labels would be circular. Each omnibus p-value appears once on the variable's observed-n row, with its test name, BH q-value and any test note. BH correction covers all 13 external tests. Expected chi-square cell counts and sparse-cell flags are in `external_variable_tests.csv`.
- Insufficient observations, no variation, or zero within-group ANOVA variance produce an explicit non-estimable status rather than a warning. Available-case external outcomes do not cause additional exclusions from the primary cluster sample.

These are **unweighted, complete-case, exploratory** analyses. They do not account for NHANES sampling design, confounding or uncertainty in the estimated partition. Health differences are not independent validation of a causal lifestyle effect. The current comparison does not measure cross-imputation ARI or MI stability; the exported ARI table compares weighting schemes on the same complete-case lifestyle sample.

## 9. Executed results (2026-12-13)

The source contains **6,064 adult examination participants**. The residual-code audit found **0 replacements** in the already-cleaned source. The existing **21 PA-repaired records** are reset to missing activity, as in the supplied notebook. No source CSV was changed.

The largest skewness corrections are activity **5.7254 → −0.8204** and energy **1.4206 → −0.8764**. Other log-transformed continuous inputs are sleep-duration difference, protein-energy percentage, sugar-energy percentage, fiber density, household size, BMI and PHQ-9 score. The last three apply only when those features are included in a comparison mode; they do not enter the main lifestyle fit. Full diagnostics are in [skewness_diagnostics.csv](outputs/skewness_diagnostics.csv).

### k evaluation

| k | Inertia (SSE) | Silhouette | CH index |
|---:|---:|---:|---:|
| 2 | 41,821.22 | 0.114087 | 540.86 |
| 3 | 38,678.64 | 0.114149 | 481.82 |
| 4 | 36,334.95 | 0.104916 | 442.12 |
| 5 | 34,506.84 | 0.089474 | 410.82 |
| 6 | 33,056.13 | 0.089630 | 383.92 |
| 7 | 31,926.05 | 0.088109 | 358.68 |
| 8 | 30,971.95 | 0.089315 | 337.35 |

**k=3** wins the declared Silhouette rule, but its advantage over k=2 is only **0.000062** (0.114149 versus 0.114087). CH favors k=2 (540.86 versus 481.82), and the low Silhouettes indicate substantial overlap. Three clusters offer an interpretable exploratory summary, not a uniquely established set of subtypes. k=2 remains a plausible alternative.

![Elbow and Silhouette evaluation](outputs/k_evaluation.png)

### Nine weighting comparisons

| Feature set | Weighting | N | Retained | SSE | Silhouette | CH |
|---|---|---:|---:|---:|---:|---:|
| lifestyle | equal_feature | 4,667 | 76.96% | 38,678.64 | 0.114149 | 481.82 |
| lifestyle | equal_group | 4,667 | 76.96% | 3,867.86 | 0.114149 | 481.82 |
| lifestyle | lifestyle_focused | 4,667 | 76.96% | 7,735.73 | 0.114149 | 481.82 |
| lifestyle_demo | equal_feature | 4,133 | 68.16% | 52,104.38 | 0.087587 | 388.24 |
| lifestyle_demo | equal_group | 4,133 | 68.16% | 5,581.42 | 0.089462 | 415.44 |
| lifestyle_demo | lifestyle_focused | 4,133 | 68.16% | 9,217.00 | 0.092938 | 363.02 |
| all | equal_feature | 3,743 | 61.72% | 63,936.44 | 0.075271 | 315.91 |
| all | equal_group | 3,743 | 61.72% | 8,064.66 | 0.085877 | 404.72 |
| all | lifestyle_focused | 3,743 | 61.72% | 11,601.33 | 0.076231 | 314.60 |

All three lifestyle-only weightings produce the same partition (**ARI=1.0**). Their SSE changes reflect uniform distance scaling. Demographic and health modes use different feature spaces and complete-case samples, so their metrics should not be read as a controlled best-model competition.

### Primary cluster profiles

All quantities below use original scales. Descriptive names summarize the observed patterns; cluster numbers are nominal.

| Cluster | n (%) | Core profile | External health characteristics |
|---|---:|---|---|
| 1 | 977 (20.93%) | Very low activity: mean 6.97 min/week, median 0; sedentary time 7.25 h/day; sugar energy 22.44%; fiber 7.03 g/1,000 kcal | Mean BMI 32.38, mean PHQ-9 5.50; PHQ-9 ≥10 in 176/848 (20.75%); poor general health in 377/977 (38.59%) |
| 2 | 2,040 (43.71%) | Higher activity: mean 390.21 min/week, median 224.43; sedentary time 5.22 h/day; work 3.80 h/week; fiber 9.58 g/1,000 kcal | Mean age 60.31, BMI 29.01; PHQ-9 ≥10 in 167/1,860 (8.98%); poor general health in 329/2,040 (16.13%) |
| 3 | 1,650 (35.35%) | Longer working hours (42.31 h/week), larger weekday/weekend sleep difference (1.34 h), higher energy (2,158.53 kcal/day), lower sugar energy (16.91%); median activity 180 min/week | Mean age 45.72, BMI 29.80; PHQ-9 ≥10 in 148/1,530 (9.67%); poor general health in 166/1,650 (10.06%) |

PHQ-9 percentages exclude missing outcomes; those missing participants remain in the clustering sample. The observed health differences accompany substantial age and SES differences. For example, omnibus p-values are **3.49e−183** for age (ANOVA), **1.39e−23** for PHQ-9 (Kruskal–Wallis), and **1.15e−94** for general health (chi-square). All 13 external tests have BH q<0.05, with no sparse-cell flags in this run; this does not make the comparisons adjusted or causal.

![Primary lifestyle profiles](outputs/profiles_lifestyle_lifestyle.png)

## 10. Run and verification

From the project root:

```sh
source .venv/bin/activate
python -m pip install -r cluster-analysis/requirements.txt
python cluster-analysis/execute_notebook.py
pytest cluster-analysis/test_clustering.py -q -W error
```

The execution runner uses the invoking Python interpreter for its kernel, local IPC transport, and writable temporary configuration directories. The notebook treats warnings as errors; it does not silence the PCA warning. Its centroid projection uses `pd.DataFrame(model.cluster_centers_, columns=X.columns)` before `pca.transform`. Symmetric heatmap limits retain a zero midpoint without triggering deprecated Seaborn colormap mutation.

The final run executed **all 10 code cells**, with **0 errors and 0 stderr outputs**, and saved the executed notebook. **9 regression tests passed** with warnings treated as errors. Tests check special-code handling, protected legitimate codes, questionnaire skips, PA and diet rules, raw-value preservation, one-hot distances, all weighting formulas, external-test selection, missing denominators, exported summaries, and named PCA centroids. The source SHA256 is checked before and after execution. Package versions and settings are recorded in `outputs/run_manifest.json`; execution status is in `outputs/execution_validation.json`.

Outputs are aggregate CSVs and PNGs under [outputs/](outputs/). Participant-level assignments are available only in memory as `primary_data` and `cluster_results`; they are not exported.

Method references: [scikit-learn clustering evaluation](https://scikit-learn.org/stable/modules/clustering) and [full-sample Silhouette scoring](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.silhouette_score.html).

## API and dashboard integration

The FastAPI route `/api/v1/clustering/profiles` exposes cached complete-case fits,
aggregate profiles and sampled PCA coordinates to the HTTP-only dashboard.
`external_difference_tests(..., variables=...)` and
`profile_table(..., input_columns=...)` support feature-set-specific external
roles while retaining the notebook's lifestyle-only defaults. The risk profiler
uses the primary fit's transformation and nearest center; missing lifestyle
inputs use analysis-sample medians. See [API documentation](../api/README.md).

## 11. Design evolution and AI assistance

The supplied notebook's skip recoding, feature construction, feature sets, one-hot division by √2, feature-weight formulas, random seed 42 and 20 K-Means initializations were retained. This revision adds robust source-path resolution, residual-code auditing, pre-scaling log transformations, quantified k selection, all nine weighting comparisons, raw-scale profiles and external-variable tests. PCA centers now retain feature names. The notebook delegates reusable logic to `clustering.py` and remains the executed analysis narrative.

Codex implemented and ran these changes from the user's specifications, checked numerical summaries and reviewed the generated plots. The user should independently review the transformation rule, near-tied k choice, interpretation and inferential limitations and be able to defend them. Independent student verification has not been recorded.
