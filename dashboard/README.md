# NHANES | Lifestyle & Health

An English-only Streamlit and Plotly dashboard with a light academic layout:
slate headings, a `#F8FAFC` canvas, white cards, teal protective estimates, coral
risk estimates, and blue-gray neutral comparisons.

## Run

From the project root, with FastAPI running on port 8000:

```sh
source .venv/bin/activate
python -m pip install -r requirements-dashboard.txt
streamlit run dashboard/app.py
```

Open http://127.0.0.1:8501. If needed, start the backend in a separate terminal:

```sh
source .venv/bin/activate
uvicorn api.main:app --reload
```

The default API is `http://127.0.0.1:8000/api/v1`. Set `NHANES_API_BASE` before
launching or edit **API URL** in the sidebar. **Refresh Data** clears successful
GET responses and checks the connection again.

## Interface

| Tab | Controls and outputs |
| --- | --- |
| Overview & Variables | Adult cohort KPIs, eligibility branches, module/variable completeness, Sankey, Treemap, six baseline histograms and a domain-filtered variable dictionary |
| 01 · MI & Sensitivity (Analysis 1) | Five-setting depression forest plot including BMI adjustment, MNAR shifts from −4 to +4, p-value trajectories and significance flips. Expand **Missingness Mechanism & Imputation Diagnostics** below the charts for both tables. |
| 02 · Multivariable Regression (Analysis 2) | Outcome, PHQ-9 cutoff, diet, age and gender controls; mode badge; analytic N, mean events and imputation count; model specification, lifestyle and covariate forests, four-outcome comparison, BMI sensitivity and full coefficient table |
| 03 · Lifestyle Clustering (Analysis 3) | Feature set, cluster count and weighting controls, clustering metrics, cluster descriptions, feature heatmap, PCA projection, external comparisons, k curves and Table 1 |

After Overview, the three analysis tabs follow Sections **6.1, 6.2 and 6.3** of the root README.
Overview shows normalized missingness by module or core variable. Analysis 1
opens with the sensitivity comparison and MNAR curves. The two diagnostic
tables cover all modules and share one collapsed panel at the bottom.
Analysis 3 retrieves clustering results from `/clustering/profiles`.

The sidebar contains the API connection badge, cohort N, editable API URL, and
Refresh Data. The interface has no caption elements, JSON displays, or model
interpretation callouts. The variable dictionary, full coefficients, k/weight diagnostics and Table 1 are collapsible.
Operational errors and empty-data messages remain visible when needed.

Custom CSS in `app.py` tightens top spacing to 1.5rem, hides heading anchors and
Streamlit menu/deploy controls, and gives bordered containers a 10px radius.
The project-level `.streamlit/config.toml` sets the default light theme for
native controls and dataframe canvases. Plotly figures use transparent backgrounds to inherit the white cards, with white/slate hover labels. Toolbars and wheel zoom are disabled; axes are fixed except in the PCA scatter.

## HTTP-only architecture

The frontend obtains every analysis result through `httpx` requests to
`/api/v1`. It does not import backend modules, read local datasets, or fit
models. Request and response keys remain aligned with the API schemas.

Health is the first HTTP request on each run and is never cached. Successful
GET responses are cached for 120 seconds, with up to 64 API URL/parameter
combinations; errors are not cached. Connection timeout is 3 seconds and the
response timeout is 90 seconds. Connection failures, timeouts, non-JSON results,
and HTTP 503/422 details appear as concise English errors. FastAPI validation
lists are converted into readable field-specific messages.

The PHQ-9 cutoff stays visible and disabled for other outcomes. Three equal-width cards report analytic N, mean events and imputations. The model card shows the precomputed or live fit badge beside its title and reports the active outcome definition, subgroup, reference
categories and covariates. The main forest switches between lifestyle terms
and adjusted covariates. The comparison uses the same age, gender and diet
filters for all four outcomes (depression, fair/poor general health, frequent anxiety and obesity). Only depression uses the selected PHQ-9 cutoff.
The other three requests send the default cutoff of 10. Each exposure counts
toward the summary only if all four p-values are below 0.05 and the odds
ratios are on the same side of 1. The diet model uses total sugars as a
percentage of energy and fiber per 1,000 kcal. The table reports FMI as a
percentage and highlights rows with p < 0.05.

The primary forest shows seven lifestyle contrasts. BMI ≥30 kg/m² defines
obesity. For the other three outcomes, open **Full Coefficient Table** and
select **Compare with BMI-adjusted sensitivity model** for side-by-side ORs,
95% CIs and p-values under identical filters. The comparison adds BMI
categories with 18.5 to <25 kg/m² as the reference.

The sensitivity setting filters comparisons; the backend's full MNAR curve
is retained. Drag the red pin or its dashed line to preview a shift. On release,
the pin snaps to the nearest integer from −4 to +4 and the table updates.
Clicking a curve point also selects a shift. The Exposure Terms checkboxes
filter the curves. The table always shows all seven lifestyle terms at the selected shift,
with changes in significance highlighted.

The dashboard uses GET requests only. The [risk calculator](../api/README.md) remains available through the API.

## Clustering views

The baseline uses ten lifestyle features, k = 3 and equal feature weights.
It keeps the three curated profiles (20.9%, 43.7% and 35.4%). Changing any
setting produces one **Exploratory Cluster** card per group, with at most four
cards per row. For example, five clusters use rows of three and two.

Each card ranks heatmap features by absolute mean z score within that cluster
and shows the two largest signed deviations. Continuous features use means
with units, activity uses the median, ordinal variables show the median and
scale, and category indicators show within-cluster percentages. These summaries
describe the group relative to the current sample. They do not measure the
contribution of each feature to weighted K-Means distance. Cards reuse the
existing profile response without another API request.

The heatmap displays cluster means standardized on the raw scale, including
one indicator per nominal level; hover values retain original-scale mean/SD
and median/quartiles. K-Means itself uses the backend's log-transformed,
standardized and weighted distance space. PCA shows up to 1,200 stratified
points with linked cluster/center legends and no participant identifiers.

External charts show age, income, BMI, PHQ-9 and the proportion reporting
fair/poor health (4/5), with observed denominators and BH q-values. Input
variables have no external p-values. The `all` feature set displays a warning
that health differences cannot be independent validation; `lifestyle_demo`
also identifies demographics as inputs. Table 1 can be filtered by variable role.

The k curves always use lifestyle/equal-feature fits, while the nine weighting
comparisons use the selected k. Default cards and cluster shares come from the
API.

## Verification

Keep the API running, then execute:

```sh
python -m py_compile dashboard/app.py tests/test_dashboard.py
pytest tests/test_dashboard.py -q
```

Run the full suite with `pytest -q -W error tests cluster-analysis/test_clustering.py`.

The dashboard tests check all six GET endpoints, tab order, controls, KPI labels,
the five sensitivity settings, MNAR delta +2 and both diagnostic tables.
They also cover the four-outcome comparison, BMI adjustment controls, regression subgroups, baseline and exploratory cards, feature ranking, row wrapping, request reuse, raw-scale hover data,
external-test roles, refresh and caching, API URL changes and error messages.
Backend tests cover the risk calculator separately. Static checks
reject Chinese characters in the application, test file, and this README,
backend imports, local data readers, `st.caption`, and `st.json`. Rendered
Streamlit elements and Plotly labels/hover text are also checked for Chinese
characters.

Uses [Streamlit containers](https://docs.streamlit.io/develop/api-reference/layout/st.container),
[project theming](https://docs.streamlit.io/develop/api-reference/configuration/config.toml),
and [AppTest](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest).

AI assistance: Codex implemented the visual redesign and three-analysis
reorganization, updated the documentation and tests, and retained the original
verified missingness and MI text from the shared repository README. Verification was performed by the
assistant; independent student review has not been recorded.


## Overview definitions and presentation standards

The overview API derives all five cohort counts from the current local source.
Every diet extension requires reliable positive-energy recalls; lifestyle/all-feature
clustering uses complete cases. These are analysis branches from the adult
baseline, not consecutive exclusions. Total participants exceed 100% of that
baseline by design.

Completeness uses the 23 analytic features among 6,064 adult examinees before
statistical imputation. Module denominators sum participant-feature cells.
Work/activity/anxiety structural zeros count as observed. Dietary features
unavailable because of known unreliable/not-done recall status count as
structural skips. Invalid energy, unknown routing and missing derivation inputs
remain residual True Missing. This differs intentionally from Analysis 1's
full-population 55-source-column missingness audit.

All histogram values remain on the original scale. The overview reports the
actual skewness audit's log1p decision; PHQ-9/BMI enter only all-feature clustering.
Work cutoffs are model categories. Clinical/study reference lines reproduce the
existing feature definitions; distributions do not rerun imputation.

Design follows the supplied [dashboard-ui-standards skill](SKILL.md): readable axes,
meaningful-name/code tables and hover, shared p/q formatting, significant-row
tints, transparent Plotly backgrounds, hidden modebars, fixed non-PCA axes,
and bordered cards with finding-based subtitles. Explicit overview completeness
axes retain names plus codes as requested. See the [archived screenshots](previews/README.md) and [independent editorial preview](README-editorial.md).
