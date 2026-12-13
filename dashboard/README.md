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
| 01 · MI & Sensitivity (Analysis 1) | Module filter, diagnostic toggle, missingness KPIs and stacked chart, mechanism tests and MI diagnostics; four sensitivity forests, MNAR shift, flipped-term count, p-value trajectories and highlighted results |
| 02 · Multivariable Regression (Analysis 2) | Outcome, PHQ-9 cutoff, diet, age and gender controls; mode badge; analytic N, mean events and imputation count; log-scale forest and full coefficient table |
| 03 · Clustering & Risk Profiler (Analysis 3) | Individual Lifestyle Risk Profiler with eight inputs, three prediction metrics and a centered log-odds contribution chart; Lifestyle Phenotype Clustering (K-Means — Pending) card |

Tab order matches root README Sections **6.1, 6.2 and 6.3**. The current profiler
uses Model 1A; K-Means is **Planned (Next Pipeline Stage)**, with no clustering
endpoint, assignments or scores displayed. The next stage will use standardized
lifestyle features, Silhouette scores and cross-imputation ARI stability checks.

The sidebar contains the API connection badge, cohort N, editable API URL, and
Refresh Data. The interface has no caption elements, JSON displays, or model
interpretation callouts. Only the full coefficient table remains collapsible.
Operational errors and empty-data messages remain visible when needed.

Custom CSS in `app.py` tightens top spacing to 1.5rem, hides heading anchors and
Streamlit menu/deploy controls, and gives bordered containers a 10px radius.
The project-level `.streamlit/config.toml` sets the default light theme for
native controls and dataframe canvases. Plotly figures explicitly use white
backgrounds and the same palette, independently of the browser's color scheme.
The long missingness chart has its own scroll area; counts cover all variables
in the selected module, including those without missing values.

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

For outcomes other than PHQ-9, the cutoff is disabled and requests send 10.
Forest plots show only `core_exposure` rows and retain the backend's confidence
intervals, p-values, and FMI. Subgroup-specific omitted terms remain visible.
The sensitivity setting filters comparisons; the backend's full MNAR curve
is retained. Selected-delta rows are highlighted using `significance_flip`.

Risk profiles are posted only when Calculate Risk is clicked. Responses stay
in the current Streamlit session and are not globally cached or written to
disk. Subsequent unrelated interactions preserve the latest successful result.
A failed resubmission clears previous results; changing the API URL hides an
assessment from the old backend. The displayed probability, baseline and ratio
come directly from the response. Driver values are plotted without rescaling;
the horizontal axis is symmetric around zero.

## Verification

Keep the API running, then execute:

```sh
python -m py_compile dashboard/app.py tests/test_dashboard.py
pytest tests/test_dashboard.py -q
```

Verified on 2026-12-13 with Streamlit 1.68.0 and Plotly 6.9.0: **13 tests
passed**. Tests verify the three analysis tabs, placement of their plots and
controls, the planned clustering status, and alignment with README Sections 6–8.

The tests cover live requests to all five endpoints, English tab/control/KPI
labels, exact missingness counts, log-scale forest plots, the requested palette,
threshold and anxiety/subgroup requests, MNAR delta +2, risk submission and
rendered metrics, refresh/caching behavior, API URL changes, invalid addresses,
failed resubmissions, and connection/503/422/non-JSON errors. Static checks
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
