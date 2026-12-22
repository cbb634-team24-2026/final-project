# NHANES Lifestyle and Health: An End-to-End Informatics Pipeline

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Dataset Selection and Acquisition](#2-dataset-selection-and-acquisition)
3. [Data Standardization, Storage and Preprocessing](#3-data-standardization-storage-and-preprocessing)
4. [Major Analyses](#4-major-analyses)
5. [API and Dashboard Design](#5-api-and-dashboard-design)
6. [Scalability Plan](#6-scalability-plan)
7. [Limitations and Failure Modes](#7-limitations-and-failure-modes)
8. [Conclusion](#8-conclusion)
9. [Author Contributions and AI Assistance](#9-author-contributions-and-ai-assistance)

## 1. Project Overview

### 1.1 Research question and motivation

**Research question:** How are lifestyle behaviors, including sleep, physical activity, sedentary time, diet and work patterns, associated with physical and mental health among adults?

Lifestyle behaviors are often studied individually, but they coexist and may interact in everyday life. We are interested in understanding both how individual lifestyle factors are associated with different health outcomes and whether combinations of these factors reveal meaningful participant profiles.

We examine this question from three complementary perspectives:

- **Missingness diagnosis and sensitivity analysis:** Understand how missing data may affect our findings and evaluate different missing-data assumptions.
- **Multivariable logistic regression:** Examine associations between lifestyle factors and health outcomes while accounting for demographic and socioeconomic characteristics.
- **Lifestyle and health clustering:** Explore whether participants exhibit distinguishable lifestyle patterns and how health characteristics vary across these patterns.


### 1.2 Pipeline architecture

The project implements an end-to-end informatics pipeline that connects public health data acquisition, data processing, statistical analysis and interactive visualization. The pipeline separates data processing, statistical analysis, API services and visualization. This allows each component to be developed, validated and reproduced independently. Shared feature-construction functions also help maintain consistent variable definitions across analyses.

### 1.3 Component documentation

Detailed implementation and reproduction instructions are provided in the corresponding component READMEs:

- [Data Acquisition and Cleaning](data-cleaning/README.md)
- [Missingness, Imputation and Regression](missing-mechanism/README.md)
- [Lifestyle and Health Clustering](cluster-analysis/README.md)
- [API](api/README.md)
- [Dashboard](dashboard/README.md)

## 2. Dataset Selection and Acquisition

### 2.1 Dataset description and selection rationale

We selected the National Health and Nutrition Examination Survey (NHANES) August 2021–August 2023 public-use release, provided by the National Center for Health Statistics (NCHS) at the CDC.

NHANES is particularly suitable for our research question because it combines demographic information, lifestyle questionnaires, dietary recalls and physical examinations within the same survey. This allows us to investigate multiple dimensions of health and lifestyle at the participant level.

We chose a single recent survey cycle rather than combining multiple cycles. This provides a sufficiently large sample while avoiding additional complications arising from changes in questionnaire definitions, measurement procedures and survey designs across cycles. The tradeoff is that we cannot investigate temporal trends or changes in individual health over time.

### 2.2 Module and variable selection

We selected nine NHANES modules based on their relevance to our research question.

| Module | Information selected | Number of columns |
|---|---|---:|
| `DEMO_L` | Demographics and survey design | 16 |
| `SLQ_L` | Sleep timing and duration | 6 |
| `PAQ_L` | Physical activity and sedentary behavior | 7 |
| `DR1TOT_L` | Dietary intake and recall information | 9 |
| `BMX_L` | Body mass index | 1 |
| `DPQ_L` | Depressive symptom questionnaire | 9 |
| `HUQ_L` | Self-rated general health | 1 |
| `FNQ_L` | Anxiety frequency and intensity | 2 |
| `OCQ_L` | Employment and working patterns | 4 |
| **Total** | | **55** |

Our variable selection balances comprehensiveness with interpretability. Rather than including every available lifestyle or health measurement, we focus on a set of variables representing the major dimensions of interest:

- **Lifestyle:** Sleep duration and consistency, physical activity, sedentary time, working hours and dietary intake.
- **Demographics:** Age, gender, race/ethnicity, education and socioeconomic characteristics.
- **Health:** BMI, depressive symptoms, anxiety and self-rated general health.

BMI provides a simple and widely available indicator of physical health, although it does not capture all aspects of physical health. Depressive symptoms and anxiety provide complementary perspectives on mental health, while self-rated general health offers a broader subjective assessment.

For dietary intake, we selected total energy, protein, sugar, fiber and saturated fat rather than constructing a comprehensive dietary quality index. This allows us to examine different dimensions of dietary intake without introducing additional assumptions about how these components should be combined.

Survey weights, eligibility indicators and questionnaire-routing variables are also retained for missingness diagnosis and sensitivity analyses, even when they are not directly used as analytical features.

### 2.3 Data acquisition

The original data are obtained from the [official NHANES data files](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/) as SAS transport files (`.xpt`). We use Python's `requests` library to programmatically download the nine required files. Existing local files are reused to avoid unnecessary downloads. Direct file downloading was chosen over scraping or an external API because NHANES already provides structured, machine-readable datasets. This approach is simple, reproducible and does not depend on a third-party data provider.

### 2.4 Permissions, ethics and provider quality

NHANES is a well-established national health survey supported by a government statistical agency. Its accompanying codebooks provide variable definitions, measurement units, valid response codes, target populations, questionnaire-routing rules and response frequencies. These resources are particularly important for distinguishing missing responses from questions that participants were not eligible to answer.

NHANES generally organizes its data into survey cycles, although individual modules may be released or revised at different times. By using a specified survey cycle and retaining the original downloaded files locally, we reduce the risk of unexpected changes to the analytical inputs. Future releases or revisions would require reviewing variable definitions and preprocessing rules.

The project uses de-identified public-use data in accordance with the [NCHS Data User Agreement](https://www.cdc.gov/nchs/policy/data-user-agreement.html), which permits statistical analysis and reporting under confidentiality restrictions. No restricted-access data or identifiable protected health information are used, and we do not attempt to identify individual participants.

Participant-level datasets are retained locally and excluded from version control. The public repository contains processing code, documentation, analytical summaries and visualizations.

## 3. Data Standardization, Storage and Preprocessing

### 3.1 Data integration and storage format

The nine NHANES modules are linked using `SEQN`, the unique participant identifier. We use the demographic module as the master table and perform left joins with the remaining modules.

Left joins preserve the full participant roster, including individuals who did not complete certain examinations or questionnaires. An inner join would unnecessarily exclude participants before we could investigate the reasons for missing data.

The resulting integrated dataset contains **11,933 participants and 55 columns**. Participant identifier uniqueness and one-to-one relationships are validated during integration.

We use CSV as the primary storage format because the current dataset is relatively small, and CSV is portable, human-readable and easily supported by Python and other statistical software. Although formats such as Parquet provide better type preservation, compression and read performance, these advantages are not essential at the current scale.

Variable definitions, measurement units and source information are maintained separately in [`variable_metadata.csv`](data-cleaning/variable_metadata.csv). This avoids repeating metadata for every participant while preserving variable traceability.

### 3.2 Cleaning decisions and tradeoffs

The cleaning process focuses on correcting data-format issues and establishing a consistent representation of unavailable information while preserving original observations.

| Cleaning decision | Rationale and tradeoff |
|---|---|
| Correct XPT-specific numerical and character representations | Ensures values can be interpreted consistently in Python without changing their intended meanings. |
| Convert refused, unknown and other noninformative responses to `NaN` | Provides a consistent representation of missing values, although the distinction between different nonresponse types is lost in the cleaned dataset. |
| Apply variable-specific cleaning rules | Prevents valid measurements or categories from being incorrectly removed based on shared numerical codes. |
| Preserve valid boundary values | Retains official NHANES coding conventions, including top-coded age, household size and income-to-poverty ratio. |
| Defer missing-value treatment | Preserves the full cohort and allows different analyses to adopt appropriate missing-data strategies. |

The special-code normalization process replaces 1,096 cells across 29 variables without removing participants or columns.

We retain both the original integrated dataset (`nhanes_tidy.csv`) and the cleaned dataset (`nhanes_clean.csv`). This separation is important because original response codes may contain questionnaire-routing information needed for missingness diagnosis.

We deliberately avoid applying a global complete-case filter or imputation during cleaning. At this stage, it is more important to preserve information than to produce a dataset with no missing values.

### 3.3 Analytical cohort and feature construction

Given that the integrated dataset includes participants of different ages, our primary regression and clustering analyses choose to focus on adults aged 20 or older who completed the examination component. This provides a common starting cohort of 6,064 participants and improves consistency across adult-specific questionnaires and health measurements.

Missingness diagnosis is performed before this restriction to examine missing-data patterns across the original survey sample. Subsequent analytical sample sizes depend on the variables and missing-data strategies required by each analysis.

Several derived features are constructed to improve interpretability and comparability:

| Feature | Design rationale |
|---|---|
| Average sleep duration | Combines weekday and weekend sleep durations into a weekly average. |
| Sleep duration difference | Captures differences between weekday and weekend sleep duration as a proxy for sleep inconsistency. |
| Weekly physical activity | Converts reported activity frequency and duration into a common weekly measurement. |
| Daily sedentary hours | Provides an interpretable measurement of sedentary behavior. |
| Energy-adjusted nutrient intake | Distinguishes dietary composition from overall energy consumption. |
| Weekly working hours | Represents work intensity while distinguishing known nonworking participants from missing responses. |
| PHQ-9 score | Summarizes depressive symptoms using the nine questionnaire items. |

Feature-construction functions are shared across regression and clustering where appropriate to maintain consistent definitions.

Further preprocessing is analysis-specific. For example, regression uses clinically interpretable outcome thresholds and lifestyle categories, whereas clustering uses continuous measurements, categorical encoding, log transformations and feature scaling to construct meaningful distance-based comparisons.

These analysis-specific decisions are discussed in Section 4.




## 4. Major Analyses

### 4.1 Analysis 1: Missingness Diagnosis, Multiple Imputation and Sensitivity Analysis

#### Objective and rationale

Missing data are an important consideration in NHANES because different questionnaires and examinations have different eligibility requirements. Simply removing participants with missing values may substantially reduce the analytical sample and introduce selection bias.

Our first analysis investigates the extent and potential mechanisms of missingness, establishes an appropriate missing-data treatment strategy, and evaluates how sensitive our regression findings are to different assumptions.

#### Methodology and design choices

**Missingness diagnosis.** We use NHANES codebooks and questionnaire-routing information to distinguish three types of missingness:

- Structural missingness: participants are outside the observable eligibility criteria for a question or measurement.
- Residual missingness: values are missing among eligible participants.
- Unknown eligibility: available information is insufficient to determine eligibility.

This distinction is important because imputing a value for an ineligible participant may create a meaningless observation. We calculate residual missingness rates using eligible participants as the denominator rather than the entire survey population.

For variables with at least 2% residual missingness, we use logistic regression to examine whether missingness is associated with observed demographic characteristics, with adjustment for multiple testing.

**Multiple imputation.** We choose multiple imputation over complete-case deletion and single imputation for our primary regression analysis. Complete-case deletion reduces sample size and may introduce selection bias, while single imputation fails to adequately represent uncertainty about missing values.

We use eligibility-restricted chained equations with Bayesian ridge regression and posterior sampling, generating five imputed datasets with ten iterations per chain. This provides a balance between computational cost and the representation of imputation uncertainty.

Only eligible missing values are imputed. Original observations, structural missingness and unknown-eligibility cases are preserved. The method assumes missing at random (MAR), which is a reasonable working assumption but cannot be established directly from observed data.

**Sensitivity analysis.** To evaluate the dependence of our findings on analytical assumptions, we compare the primary depression regression model with:

- Complete-case analysis.
- Additional adjustment for BMI.
- Frequency weighting using NHANES examination weights.
- Exclusion of participants with known pregnancy.
- Missing-not-at-random (MNAR) sensitivity analysis.

For the MNAR analysis, we shift imputed PHQ-9 totals by values ranging from −4 to +4 among participants with originally incomplete questionnaire responses. This allows us to investigate how conclusions might change if their unobserved depressive symptoms systematically differ from the MAR predictions.

#### Results and interpretation

The missingness diagnosis identifies substantial residual missingness in several important variables, including approximately 17.10% for income-to-poverty ratio and 13.05–13.27% for individual PHQ-9 items.

Ten of the eleven missingness models show significant associations with observed demographic characteristics after multiple-testing correction. These results provide evidence against the MCAR assumption for the corresponding variables and support considering approaches beyond simple row deletion. However, they cannot distinguish MAR from MNAR.

Each of the five imputed datasets contains 10,259 newly imputed values across 23 variables. The primary depression regression retains 6,064 participants compared with 4,465 under strict complete-case analysis.

Selected sensitivity results are summarized below.

| Analytical setting | Sample size | Short sleep OR | Physical activity OR |
|---|---:|---:|---:|
| MAR multiple imputation | 6,064 | 1.978 | 0.650 |
| Complete-case analysis | 4,465 | 2.114 | 0.594 |
| BMI adjustment | 6,064 | 1.972 | 0.659 |
| Frequency weighting | 6,064 | 1.830 | 0.640 |
| Pregnancy exclusion | 6,023 | 1.957 | 0.647 |

The directions of the main lifestyle associations remain generally consistent across these settings, although their estimated magnitudes vary.

Under the MNAR sensitivity analysis, only the association between long sleep duration and depressive symptoms changes its nominal statistical significance across the tested shifts. This suggests that the long-sleep finding is more sensitive to missing-data assumptions than the other examined lifestyle associations.

#### Validation

We validate that all imputed datasets preserve original observations, participant identifiers and dataset dimensions. Imputed values satisfy their corresponding measurement bounds and response codes, and no structural or unknown-eligibility missing values are filled.

We also compare observed and imputed-value distributions, examine iteration-level diagnostics and verify reproducibility under fixed random seeds.

The results support multiple imputation as a practical strategy for our regression analysis. Nevertheless, the MAR assumption remains unverified, ten iterations do not guarantee convergence, and the Gaussian approximation used for categorical imputation may not fully capture their distributions.

The weighted sensitivity model is not a full complex-survey analysis because it does not incorporate survey strata and primary sampling units.

Detailed methods, validation records and sensitivity results are available in the [Missingness, Imputation and Regression documentation](missing-mechanism/README.md).

### 4.2 Analysis 2: Multivariable Logistic Regression

#### Objective and rationale

Our second analysis examines how individual lifestyle factors are associated with different physical and mental health outcomes while accounting for demographic and socioeconomic characteristics.

We choose multivariable regression because participants with different lifestyle behaviors may also differ substantially in age, income, education and other characteristics. Unadjusted comparisons alone may therefore provide misleading interpretations.

#### Methodology and design choices

We examine four binary health outcomes:

| Outcome | Definition |
|---|---|
| Depressive symptoms | PHQ-9 score ≥ 10 |
| Fair or poor general health | Self-rated general health of fair or poor |
| Frequent anxiety | Daily or weekly anxiety |
| Obesity | BMI ≥ 30 |

Logistic regression provides a consistent and interpretable framework for comparing associations across these outcomes through odds ratios.

Sleep duration and working hours are treated as categorical predictors rather than continuous linear predictors. This allows us to investigate potentially nonlinear relationships, such as whether both shorter and longer sleep durations are associated with adverse health outcomes.

Sedentary time is modeled continuously, while physical activity is categorized using a threshold of 150 reported moderate and vigorous leisure-time activity minutes per week. This is a simplified activity indicator rather than a complete implementation of official physical activity guidelines.

The primary models adjust for age, gender, race/ethnicity, education, marital status and income-to-poverty ratio.

We also construct separate dietary extensions that include sugar-energy percentage and fiber density. Keeping these extensions separate allows the primary models to retain more participants, since dietary information is not available for everyone. Energy-adjusted dietary variables are used to distinguish dietary composition from total energy intake.

Each model is fitted independently across the five imputed datasets. Regression estimates and their uncertainty are then combined using Rubin's rules, which account for both within-imputation and between-imputation variability.

#### Results and interpretation

The four primary models each retain 6,064 participants, while the dietary extensions retain 4,793 participants with reliable dietary recalls and positive energy intake.

Selected adjusted odds ratios and 95% confidence intervals are presented below.

| Lifestyle factor | Depressive symptoms | Fair/poor health | Frequent anxiety | Obesity |
|---|---|---|---|---|
| Short sleep (<7 hours) | 1.98 (1.63–2.40) | 1.60 (1.35–1.90) | 1.53 (1.33–1.75) | 1.22 (1.06–1.40) |
| Not working | 1.68 (1.30–2.17) | 1.69 (1.38–2.08) | 1.47 (1.26–1.71) | 0.89 (0.77–1.03) |
| Sedentary time (per hour) | 1.05 (1.03–1.08) | 1.07 (1.05–1.09) | 1.05 (1.04–1.07) | 1.08 (1.06–1.09) |
| Physical activity (≥150 min/week) | 0.65 (0.55–0.77) | 0.41 (0.36–0.48) | 0.81 (0.72–0.91) | 0.61 (0.55–0.68) |

The results reveal several consistent patterns:

- Shorter sleep duration is associated with higher odds of all four adverse health outcomes.
- Greater sedentary time is associated with higher odds of adverse outcomes, while greater physical activity shows the opposite pattern.
- Long sleep duration is associated with depressive symptoms and poorer self-rated health, suggesting that the sleep–health relationship may not be strictly linear.
- Participants who are not working have higher odds of depressive symptoms, frequent anxiety and poorer general health.

An interesting finding is that working more than 45 hours per week does not show a statistically significant association with any of the four primary outcomes. This may reflect differences in demographic characteristics, employment selection or reverse causality, rather than the absence of health consequences associated with long working hours.

In the dietary extensions, a higher proportion of energy from sugar is associated with higher odds of depressive symptoms, while greater fiber density is associated with lower odds of depressive symptoms and obesity. These findings should be interpreted cautiously because a single-day dietary recall may not accurately represent habitual dietary intake.

#### Validation

All 126 regression fits in the validated run converged successfully, including the primary models, dietary extensions and sensitivity models.

We verify that the regression design matrices have full rank, that coefficient definitions remain consistent across imputations, and that pooled estimates and uncertainty measures are finite. Regression and pooling computations are additionally checked against independent R implementations using the same design matrices.

The sensitivity analyses described in Section 4.1 provide further evidence regarding the stability of the estimated associations.

Despite adjustment for observed demographic characteristics, residual confounding, reverse causality and measurement error remain possible. The primary models are unweighted and should not be interpreted as nationally representative or causal estimates.

Detailed model specifications, reference categories and complete regression results are available in the [Missingness, Imputation and Regression documentation](missing-mechanism/README.md).

### 4.3 Analysis 3: Lifestyle and Health Clustering

#### Objective and rationale

While regression examines individual lifestyle factors in relation to specified health outcomes, clustering allows us to explore how multiple characteristics coexist within individuals.

Our objective is to identify meaningful participant profiles and investigate whether different combinations of lifestyle behaviors are accompanied by differences in demographic and health characteristics.

We choose K-means clustering because it is computationally efficient, produces interpretable cluster centers, and naturally supports interactive exploration with different numbers of clusters.

#### Methodology and design choices

**Feature selection.** A central consideration in clustering is that the selected features determine what it means for two participants to be similar. Rather than imposing a single definition of similarity, we provide three feature sets.

| Feature set | Number of features | Analytical purpose |
|---|---:|---|
| Lifestyle only | 10 | Identify behavioral patterns independently of demographics and health outcomes. |
| Lifestyle and demographics | 18 | Explore patterns incorporating behavioral and socioeconomic characteristics. |
| All features | 23 | Identify joint lifestyle, demographic and health profiles. |

Lifestyle-only clustering is our primary analysis because it directly addresses whether different behavioral patterns are accompanied by different health outcomes, without using those outcomes to construct the clusters.

**Missing-data treatment.** We use complete-case clustering as our primary approach to avoid introducing imputation-model assumptions into the definition of participant similarity. Unlike regression, combining clustering results across multiply imputed datasets requires additional decisions about cluster alignment and membership uncertainty.

Complete cases are determined separately for each selected feature set. Participants are not excluded because of missing variables that are not used to construct the clusters. We subsequently perform a multiple-imputation sensitivity analysis to evaluate this decision.

**Scaling and encoding.** Since K-means relies on Euclidean distances, variables measured on larger numerical scales could otherwise dominate the clustering. We therefore standardize numerical variables and apply log transformations to highly right-skewed, nonnegative continuous variables before scaling.

Nominal categorical variables are one-hot encoded rather than treated as numerical quantities. We also adjust the scale of the encoded categories so that a variable does not receive greater nominal weight simply because it contains more categories.

**Feature weighting.** Different feature groups contain different numbers of variables. Equal weighting of individual features may therefore allocate more total weight to groups containing more features.

We provide three weighting strategies to accommodate different analytical objectives:

| Weighting strategy | Lifestyle | Demographics | Health |
|---|---:|---:|---:|
| Equal feature | 43.5% | 34.8% | 21.7% |
| Equal group | 33.3% | 33.3% | 33.3% |
| Lifestyle focused | 50% | 25% | 25% |

These percentages represent relative allocated group weights when all features are selected, rather than their actual empirical influence on the resulting clusters.

We use equal-feature weighting as the default because it does not explicitly prioritize one domain over another. The alternative strategies allow users to investigate how different definitions of similarity affect the resulting participant profiles.

**Number of clusters.** We evaluate K-means solutions from k = 2 to k = 8 using inertia, silhouette scores and the Calinski–Harabasz index.

We select k = 3 for our primary analysis based on the highest silhouette score, while allowing users to explore alternative values of k.

#### Results and interpretation

The number of retained participants decreases as additional feature groups are included.

| Feature set | Sample size | Retention | Silhouette (k = 3, equal feature) |
|---|---:|---:|---:|
| Lifestyle only | 4,667 | 76.96% | 0.1141 |
| Lifestyle and demographics | 4,133 | 68.16% | 0.0876 |
| All features | 3,743 | 61.72% | 0.0753 |

The primary lifestyle-only clustering produces three interpretable participant profiles.

![Primary lifestyle profiles](cluster-analysis/outputs/profiles_lifestyle_lifestyle.png)

Working hours exhibit the most pronounced differences across the three cluster profiles. Physical activity, sedentary time, sugar-energy percentage and fiber density also show relatively clear differences, while average sleep duration provides less differentiation.

| Cluster | Participants | Lifestyle characteristics | Mean BMI | PHQ-9 ≥ 10 | Fair/poor health |
|---|---:|---|---:|---:|---:|
| 1 | 977 | Lower activity, greater sedentary time, higher sugar proportion | 32.38 | 20.75% | 38.59% |
| 2 | 2,040 | Higher activity, shorter working hours, greater fiber density | 29.01 | 8.98% | 16.13% |
| 3 | 1,650 | Longer working hours, greater sleep duration difference, lower sugar proportion | 29.80 | 9.67% | 10.06% |

Health percentages are calculated using available outcome observations within each cluster.

**Cluster 1: Less active lifestyle.** This group is characterized by very low physical activity, greater sedentary time, higher sugar consumption and lower fiber density. It exhibits the least favorable physical and mental health characteristics across several outcomes. This observation is consistent with the associations identified in our regression analysis.

**Cluster 2: Active lifestyle with limited working hours.** This group exhibits greater physical activity, lower sedentary time and higher fiber density. Its relatively high average age (60.31 years) and low average weekly working hours (3.80 hours) suggest that it may include a substantial proportion of retired or older nonworking adults. Despite its older age profile, this group has the lowest mean BMI and prevalence of elevated depressive symptoms among the three clusters.

**Cluster 3: Working-age, predominantly full-time lifestyle.** This group is distinguished by substantially longer working hours (42.31 hours per week on average), a younger age profile (45.72 years on average), and relatively favorable health characteristics. It has the lowest proportion of participants reporting fair or poor general health, while its physical and mental health indicators are generally favorable compared with Cluster 1.

One interesting observation is that Cluster 3 exhibits favorable health characteristics despite longer working hours and greater differences between weekday and weekend sleep duration. Based on its combined lifestyle and demographic characteristics, we hypothesize that this cluster may largely represent working-age adults in full-time employment. Younger age may provide a more favorable baseline for physical health, while employment and greater financial resources may support better access to healthcare and other health-promoting resources.

Another possible explanation is the healthy worker effect: individuals with better underlying health may be more likely to maintain full-time employment.

These interpretations demonstrate the value of examining lifestyle, demographic and health characteristics collectively rather than interpreting individual lifestyle factors in isolation. However, they remain exploratory hypotheses. The clustering analysis does not establish causal relationships, and no single cluster consistently exhibits the most favorable results across every health outcome.

#### Validation

**Cluster separation.** The primary silhouette score of approximately 0.114 indicates substantial overlap between clusters. Furthermore, k = 2 achieves an almost identical silhouette score and a higher Calinski–Harabasz index.

These results suggest that there is no clearly established optimal number of clusters. We therefore interpret the three clusters as useful exploratory summaries rather than distinct underlying population subtypes.

**External-variable comparisons.** For lifestyle-only clustering, we compare demographic and health variables that were not used to construct the clusters. Statistical tests are selected according to variable type and distribution, with multiple-testing correction.

All 13 external-variable comparisons show significant differences after correction. However, these comparisons remain exploratory and do not account for confounding or uncertainty in cluster assignments.

When health variables are included as clustering inputs, differences in these variables are treated as descriptive cluster characteristics rather than independent validation.

**Multiple-imputation sensitivity analysis.** To evaluate the robustness of complete-case clustering, we repeat the primary analysis independently across the five multiply imputed datasets using the same feature set, number of clusters and weighting strategy.

Cluster labels are aligned across datasets, and membership agreement is evaluated among participants shared with the original complete-case sample using the Adjusted Rand Index (ARI).

| Metric | Complete-case clustering | Multiple-imputation clustering |
|---|---:|---:|
| Sample size | 4,667 | 4,749–4,760 |
| Retention | 76.96% | 78.31–78.50% |
| Silhouette | 0.1141 | 0.1133–0.1138 |
| ARI relative to complete case | — | 0.9854–0.9885 |

![Complete-case and multiple-imputation profile comparison](cluster-analysis/outputs/mi_profile_comparison.png)

The high agreement in cluster membership, nearly unchanged silhouette scores and consistent lifestyle profiles suggest that the primary clustering results are relatively insensitive to the tested imputation procedure.

Given the modest increase in retained participants and the additional complexity of combining imputed-data partitions, these findings support retaining complete-case clustering as our primary approach.

However, stability under multiple imputation does not eliminate potential selection bias or imply strong cluster separation.

**Computational validation.** The final clustering notebook executes all 14 code cells without errors, and all nine automated tests pass with warnings treated as errors. These tests cover feature construction, questionnaire routing, scaling, weighting and result generation.

Detailed feature definitions, alternative configurations, validation results and supplementary analyses are available in the [Lifestyle and Health Clustering documentation](cluster-analysis/README.md).

## 5. API and Dashboard Design

### 5.1 API Design

[api/main.py](api/main.py) exposes a FastAPI application with CORS and versioned routes under `/api/v1`. [api/schemas.py](api/schemas.py) defines the Pydantic request/response contracts. The backend owns CSV access and dynamically loads `build_analytic_features`, `fit_model` and `pool_fits` from the numeric-prefixed analysis script using `importlib`.

| Method | Endpoint | Inputs and response |
|---|---|---|
| GET | `/api/v1/overview` | Cached adult cohort funnel, 23-feature dictionary, module- and variable-level missingness, six original-scale histograms and reference cutoffs |
| GET | `/api/v1/health` | `status`, `precomputed_ready`, `live_recompute_available`, `cohort_n` (6,064) |
| GET | `/api/v1/missingness` | Optional `module`, `include_imputation_diag`; returns `breakdown`, `mechanism_tests`, `imputation_diagnostics`; missing numeric values become JSON `null` |
| GET | `/api/v1/analysis1/regression` | `outcome` (phq9, general_health, anxiety, obesity), `phq9_threshold`, `include_diet`, `adjust_bmi`, `age_min`, `age_max`, `gender`; returns `mode` (precomputed for default full-cohort models, live for modified thresholds or subgroups), `model`, `parameters`, `results`, `omitted_terms` |
| GET | `/api/v1/sensitivity/3a` | Optional `setting`, integer `mnar_delta` from −4 to +4; returns `available_settings`, `comparisons`, selected `tipping_point` and full `offset_curve` |
| GET | `/api/v1/clustering/profiles` | `mode` (lifestyle/lifestyle_demo/all), `k` (2–8), `weighting` (`equal_feature`, `equal_group`, `lifestyle_focused`). Returns execution mode, metrics, raw-scale profile heatmap, PCA, external tests, k evaluation, nine weighting comparisons and Table 1 |
| POST | `/api/v1/profile/risk-calculator` | `sleep_hrs`, `sedentary_hrs`, `mvpa_min_wk`, `work_status`, `age`, `gender`, `indfmpir`; returns `predicted_probability`, `baseline_probability`, `relative_risk_ratio`, `risk_drivers`, `baseline_profile`, `assumed_covariates`, `interpretation`, `model` and optional `matched_cluster` (null if clustering is unavailable) |

For compatibility with existing clients, Dashboard **Analysis 2** uses the original `/api/v1/analysis1/regression` route and **Analysis 1** uses `/api/v1/sensitivity/3a`.

The risk calculator uses Model 1A's Rubin-pooled log coefficients. The optional legacy `bmi` field has no effect on predictions. The comparison baseline is 8 h sleep/day, 4 h sedentary time/day, 150 activity min/week, and full-time work, holding age, gender and income fixed. Unprovided race/ethnicity, education and marital-status covariates use the model reference categories. `relative_risk_ratio` is the ratio of two predicted probabilities; each `risk_drivers` entry reports a `behavior` and its `log_odds_increment` relative to that baseline.

Missing analysis artifacts return **503**; invalid inputs or unestimable subgroups return **422**, with details in the JSON `detail` field. Live regression requires the local `nhanes_clean.csv` and all five `missing-mechanism/imputed_data/nhanes_mi_*.csv` files (1–5). Each imputed file must have unique `SEQN` values matching the cleaned table in the same order. Precomputed endpoints use the aggregate result tables.

Clustering calculations are cached by file signatures and parameters under a fit lock with one numerical thread. The default `precomputed` response reuses provenance-checked evaluation tables while reproducing one cached fit for PCA and matching. The default falls back to `live` if the precomputed files are missing or fail provenance checks. Other configurations are `live`. The k evaluation always describes lifestyle/equal-feature k = 2..8; weighting comparisons use the selected k. PCA exposes at most 1,200 sampled points without participant IDs. Nonfinite values become JSON `null`; the health contract is unchanged.

From the project root:

```bash
source .venv/bin/activate
python -m pip install -r requirements-api.txt -r requirements-dashboard.txt
uvicorn api.main:app --reload
```

Interactive API documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). Backend verification: `pytest tests/test_api.py -q`.

### 5.2 Dashboard Design and Preview

[dashboard/app.py](dashboard/app.py) is an English-only Streamlit + Plotly frontend. It obtains all analysis data through **HTTP requests with `httpx`**; it never imports `api/`, reads local CSVs or fits models. The light interface uses white cards on `#F8FAFC`, teal protective estimates (`#0D9488`) and coral risk estimates (`#E11D48`).

The scroll-driven opening presents **NHANES | Lifestyle & Health** and **Team 24 · Liam Lian & Tailei Liu** over a [local background image](dashboard/assets/lakeside-run.jpg). Scroll down to reveal *How do daily habits relate to health?* and continue smoothly into Overview. Scroll back up to revisit the question and title.

The four sections share one continuous page. Use the sticky navigation to scroll to any heading without changing the current filters.

| Section | Views and interactions |
|---|---|
| **Overview & Variables** | **From NHANES Files to Analysis Cohorts** traces 01 · Acquisition → 02 · Standardization → 03 · Integration → 04 · Cleaning, then compares preprocessing for *Regression and sensitivity* and *Lifestyle clustering*.<br><br>The five-stage, scroll-driven **Cleaning Demo** (01 / 05 to 05 / 05) uses simplified, synthetic records. Variable-specific codebook rules preserve valid values such as age 77 and 99 minutes of sitting, recode only nonresponse codes to `NaN`, and keep every row without imputation.<br><br>**Cohort Attrition Funnel** sits beside **Missingness by Type**. Switch between *By NHANES Module* and *By Core Variable*. Both views hide *Observed* and stack *Structural Skip* and *True Missing* on a fixed 0%–25% axis. Percentages use all participant-feature cells in each row without renormalization. The ≥ 1% combined missingness filter affects only the display.<br><br>A full-width Sankey of variable roles and six baseline histograms follow. |
| **01 · MI & Sensitivity (Analysis 1)** | Compare five depression settings, including BMI adjustment. Vary the MNAR shift from δ = −4 to +4 to see which associations change significance in the summary and results table below the plot. |
| **02 · Multivariable Regression (Analysis 2)** | Filter by outcome, PHQ-9 cutoff, age, gender and diet. Review **Analytic N**, **Mean Events**, **Imputations**, the model specification and its *Precomputed* or *Live Rubin-Pooled* status. Switch between lifestyle and covariate forests, hover over estimates for ORs, 95% CIs, p-values and FMI, and compare all four outcomes. |
| **03 · Lifestyle Clustering (Analysis 3)** | Change the feature set, k or weights. The heading shows *Precomputed Clustering* or *Live Clustering*. The four metrics are **Clustering N / Retained**, **Silhouette**, **Calinski–Harabasz** and **Smallest Cluster**.<br><br>Default Cluster 1–3 cards show each cluster’s share, label and original-scale summaries. The heatmap shows standardized means. For other configurations, exploratory cards highlight the two features per cluster with the largest absolute mean z scores. Explore the PCA projection and external comparisons. |

The API also provides details hidden in the default dashboard, including the full variable dictionary, missingness and imputation diagnostics, full coefficient table, k = 2..8 evaluation, weight sensitivity comparisons and complete Table 1. The standalone Risk Calculator is available through the API only.

Charts have transparent backgrounds, hidden modebars and fixed axes except the PCA scatter. Tables and hover text use meaningful names with variable codes; p/q-values use scientific notation below 0.001, counts use comma separators, and OR/CI values use two decimals.

The API indicator at the right of the navigation bar reflects the latest `/health` check. Open it to view connection status and Cohort N, edit the API URL or select Refresh Data. Connection failures and API error details appear as concise messages. Brief notes below the charts explain the results without disclaimer callouts or JSON display blocks. Clustering results are fetched exclusively from `/clustering/profiles`.

In a second terminal, from the project root:

```bash
source .venv/bin/activate
streamlit run dashboard/app.py
```

Local preview: [http://127.0.0.1:8501](http://127.0.0.1:8501). The default backend is `http://127.0.0.1:8000/api/v1`; override it with `NHANES_API_BASE` or the API URL field in the navigation bar. See [dashboard/README.md](dashboard/README.md) for interaction and caching details.

[Dashboard snapshots](dashboard/previews/README.md) show the earlier overview and the [independent editorial preview](dashboard/README-editorial.md). The section descriptions above reflect the current main application.

videos/Screenshots from our Dashboard Interface:

A cool animation showing our data cleaning process. This animation is triggered when you scroll down the pages
https://github.com/user-attachments/assets/14af1540-929c-46cd-b569-6aa88c27bc1f

Some plots and Interactive designs in our dashboard:
<img width="1917" height="954" alt="Screenshot 2026-12-22 at 2 33 18 PM" src="https://github.com/user-attachments/assets/cccc15b1-93f2-4443-beca-89a28541f319" />
<img width="1917" height="954" alt="Screenshot 2026-12-22 at 2 33 25 PM" src="https://github.com/user-attachments/assets/b2420904-2a08-439d-8c9f-ac6cccfa7c17" />
<img width="1917" height="954" alt="Screenshot 2026-12-22 at 2 33 29 PM" src="https://github.com/user-attachments/assets/9d792d94-dab9-412c-9a1b-bcab0f8e98de" />
<img width="1917" height="954" alt="Screenshot 2026-12-22 at 2 33 11 PM" src="https://github.com/user-attachments/assets/c7084da4-51bd-4846-885b-8c41bcc84f28" />
<img width="1917" height="954" alt="Screenshot 2026-12-22 at 2 33 46 PM" src="https://github.com/user-attachments/assets/20697631-e747-4ebe-9271-dbfd17900365" />
<img width="1917" height="954" alt="Screenshot 2026-12-22 at 2 33 03 PM" src="https://github.com/user-attachments/assets/e3eabc91-90bb-4640-adcc-02071541bd17" />






### 5.3 Verification

With FastAPI running and the local data prepared, run the full suite from the project root. The December 13, 2026 run passed **126 tests** with warnings treated as errors. Checks cover the HTTP-only frontend, API responses, regression pooling, sensitivity interactions, clustering and exploratory card rendering.

```bash
python -m py_compile dashboard/app.py tests/test_dashboard.py
python -m pytest -q -W error tests cluster-analysis/test_clustering.py
```

## 6. Scalability Plan

### 6.1 Benchmark Design

We will compare the current **N = 11,933 participants** with **2N = 23,866** and **10N = 119,330**, keeping the 55-column cleaned-table schema fixed. Neither larger workload has been benchmarked. For performance testing only, we will replicate the nine source modules in an isolated workspace, assigning each copy a distinct range of `SEQN` values consistently across modules. If we benchmark survey-weighted variance estimation, we will keep strata (`SDMVSTRA`) and primary sampling units (`SDMVPSU`) consistent with the intended variance structure. Replication preserves the one-to-one joins, eligibility patterns and missingness. Replicated records provide no new statistical evidence.

The benchmark will use the expected roster size in place of the fixed 11,933-row checks in pipeline stages 02–04. We will retain checks on column order, unique IDs, row alignment across all five imputations and preservation of structural skips. Each scale will have its own generated tables, manifests and caches.

### 6.2 Storage Estimate

The current local tidy, clean and five imputed CSVs total 17.4 MiB. At the same average bytes per row, these seven files would occupy approximately 35 MiB at 2N and 174 MiB at 10N. These projections exclude source XPT files, temporary copies and analysis outputs.

### 6.3 Bottlenecks and Proposed Solutions

| Area | 2N evaluation | 10N bottleneck and response |
|---|---|---|
| Storage | Measure disk use and read/write time for the tidy, clean and five imputed CSVs, including peak space during staged exports. | At an estimated 174 MiB, the seven CSVs should fit comfortably on a single machine. Compare CSV parsing time with compressed Parquet read time for full tables and selected columns (column projection). Check that both formats preserve data types and missing values. |
| Processing | Record elapsed time and peak memory separately for joins, cleaning, five imputation chains of ten sweeps each, pooled regression and clustering. | Track CPU time and peak memory per sweep. If single-threaded fitting slows imputation, test running independent chains in parallel. If memory is tight, write each completed chain to disk.<br><br>Replication would increase lifestyle complete cases from 4,667 to 46,670. Exact silhouette scoring would require about 100 times the pairwise work. A dense `float64` distance matrix alone would occupy 16.2 GiB (17.4 GB) if materialized. Screen candidate k values using `sample_size` with a fixed random seed, then recompute exact scores for the leading candidates offline. |
| FastAPI | Compare cold and warm requests for `/overview`, saved regression estimates, live age-filtered regression and `/clustering/profiles`. For `/sensitivity/3a`, which reads precomputed results, focus on serialization time and response size. Record median and p95 latency, response bytes and errors. | Concurrent live fits can queue behind the shared fit lock. Compare one and five concurrent clients, measure queue time and precompute frequently requested configurations if contention dominates. Validate cached results against the input files and model settings. |
| Streamlit and Plotly | Measure time to the first usable Overview chart, completion of all four sections and redraw after a filter change. | Keep server-side histogram counts and the 1,200-point PCA cap. Track browser memory and scroll responsiveness. If full-page reruns dominate, test rerunning only the affected section while preserving navigation and filters. |

### 6.4 Performance Evaluation

On the same hardware and software versions, we will run each configuration once to warm up, then time 3–5 repetitions. We will reset caches before each cold run, report median changes relative to N and compare each optimization with the original pipeline at the same scale. We will optimize only where measurements show a clear bottleneck, such as superlinear growth in runtime, memory use or queueing delay, or visibly slower interactions. Any change must preserve cohort counts, missingness denominators and model estimates.

## 7. Limitations and Failure Modes

### 7.1 Data and measurement limitations

**Study design.** NHANES is a cross-sectional survey, which limits our ability to establish causal relationships between lifestyle behaviors and health outcomes. For example, employment status may influence health, but health conditions may also affect an individual's ability to work.

**Measurement and variable selection.** We selected a manageable set of variables to represent different dimensions of lifestyle and health. While this makes the analyses more interpretable, these variables do not capture every aspect of lifestyle or health. BMI alone is not a comprehensive measure of physical health, and self-reported lifestyle behaviors and symptoms may be subject to measurement error. In addition, a single-day dietary recall may not accurately represent an individual's usual dietary intake.

**Representativeness.** We selected one NHANES cycle to avoid the additional complexity of integrating data across cycles. Although survey weights and design variables are retained, our primary analyses do not account for the full NHANES sampling design. Our findings therefore describe the analytical sample rather than necessarily representing the broader US population.

### 7.2 Methodological assumptions and limitations

**Missingness representation.** During the initial cleaning stage, we convert different types of noninformative responses, such as refused and unknown answers, into missing values. We initially considered treating these responses differently, as they may reflect different missingness mechanisms. However, developing separate treatment strategies for different response types across all selected variables would introduce considerable complexity and require additional assumptions.

We therefore chose a consistent representation of missing values while retaining the original tidy dataset for subsequent investigation. Although our eligibility-based missingness diagnosis distinguishes structural missingness from residual missingness, the available information does not always allow us to determine why a particular response is missing.

**Multiple imputation.** Our multiple-imputation approach assumes MAR, which cannot be verified directly from the observed data. The imputation of categorical variables through Gaussian draws, rounding and clipping is also a simplification that may not fully capture their underlying distributions. Our MNAR sensitivity analysis examines selected departures from the MAR assumption, but cannot account for every possible missingness mechanism.

**Regression analysis.** We categorized several lifestyle variables and health outcomes to make the regression results easier to interpret. However, categorization reduces information contained in the original measurements and makes the results dependent on our selected thresholds. Additionally, deterministic repairs of physical activity information do not fully account for uncertainty in the repaired values. Although we adjust for several demographic and socioeconomic characteristics, other potential confounders may remain unaccounted for.

**Complete-case clustering.** We chose complete-case clustering as our primary approach because of its simplicity and interpretability, particularly given the additional methodological decisions required to combine clustering results across multiple imputed datasets. However, excluding participants with missing clustering features reduces the sample size and may introduce selection bias.

Our multiple-imputation sensitivity analysis provides additional support for this design choice, as the primary cluster memberships and profiles remain highly consistent after imputation. Nevertheless, this analysis only evaluates the primary lifestyle configuration under our existing imputation procedure and does not eliminate potential selection bias.

**Definition of similarity in clustering.** Clustering results depend on the selected features, preprocessing methods, weighting strategies and number of clusters. We provide several configurations to allow users to explore different definitions of participant similarity rather than imposing a single definition. However, there is no guarantee that one configuration is objectively better than another. The relatively low silhouette scores also suggest substantial overlap between clusters, so we interpret them as exploratory participant profiles rather than clearly separated population groups.

### 7.3 Technical failure modes

- **Changes in source data:** Changes in NHANES variable definitions, response codes or questionnaire structures may require corresponding updates to our cleaning and feature-construction rules.
- **Software compatibility:** The eligibility-restricted imputation procedure depends on a specific scikit-learn version. Changes in the software environment may affect reproducibility or require modifications to the implementation.
- **Consistency across pipeline stages:** Changes to upstream datasets require regeneration of the corresponding downstream results. File hashes and validation checks help identify inconsistent analytical inputs.
- **Interactive analysis:** Certain subgroup selections may result in insufficient observations or unestimable regression models. The API returns explicit error messages rather than unreliable estimates in these situations.
- **Scalability:** Larger datasets and more concurrent requests may increase computational costs and reduce dashboard responsiveness, as discussed in Section 6.

Throughout the project, we aim to balance analytical complexity, interpretability and computational efficiency. While our design choices introduce certain limitations, we use validation procedures, sensitivity analyses and alternative configurations where appropriate to better understand their impact on our findings.

## 8. Conclusion

This project integrates data acquisition, preprocessing, statistical analysis, API development and interactive visualization into an end-to-end informatics pipeline using NHANES data.

Our three analyses examine the relationship between lifestyle and health from complementary perspectives. Missingness diagnosis and sensitivity analysis help us understand how missing-data treatment may influence our findings. Regression analysis identifies associations between individual lifestyle factors and different health outcomes, while clustering reveals how lifestyle behaviors coexist and how different participant profiles are associated with demographic and health characteristics.

Across the analyses, physical activity, sedentary behavior and sleep emerge as important characteristics associated with physical and mental health. The clustering results further suggest that individual lifestyle factors should be interpreted within the broader context of demographic, socioeconomic and other behavioral characteristics.

Beyond the analytical findings, this project demonstrates the importance of balancing methodological complexity, interpretability, reproducibility and computational efficiency when designing an informatics pipeline. The interactive dashboard allows users to explore alternative analytical configurations and develop their own interpretations within the limitations of our data and methods.

## 9. Author Contributions and AI Assistance

### 9.1 Author contributions

- **Research question development, dataset selection and data acquisition:** Collaborative work.
- **Data cleaning and preprocessing:** Collaborative work.
- **Missingness diagnosis, multiple imputation and sensitivity analysis:** Collaborative work.
- **Multivariable regression:** Primarily led by Liam Lian.
- **Lifestyle and health clustering:** Primarily led by Tailei Liu.
- **API and dashboard development:** Primarily led by Liam Lian, with contributions from Tailei Liu.
- **Project documentation and final refinement:** Primarily led by Tailei Liu, with contributions from Liam Lian.

### 9.2 AI assistance

ChatGPT and Codex (Model: GPT-6 Astra was preliminary used and GPT-5.6 was used for literacy editing. GPT-6.3 Astra replaced the role of GPT-6 Astra after published) were used throughout the project to assist with methodological discussions, code implementation, debugging, computational validation, dashboard development and documentation. Gemini Helium was used to summarize ideas from humans and then produce prompts to Codex, and validate Dashboard UI designs.

The project team guided the research objectives, variable selection, methodological decisions, analytical configurations and interpretation of results. AI assistance supported the implementation and refinement of these decisions. Further details regarding the development process are provided in the corresponding component READMEs.
