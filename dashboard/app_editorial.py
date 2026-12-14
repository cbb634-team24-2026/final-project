"""Independent editorial preview inspired by the learning-library HTML/CSS templates.

Run: streamlit run dashboard/app_editorial.py --server.port 8502
All analysis data comes from the existing HTTP API. Original app.py is unchanged.
"""
from html import escape
import math
import os

import httpx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

API_BASE = os.getenv("NHANES_API_BASE", "http://127.0.0.1:8000/api/v1").rstrip("/")
MODULES = ["All Modules", "DEMO_L", "SLQ_L", "PAQ_L", "DR1TOT_L", "BMX_L",
           "DPQ_L", "HUQ_L", "FNQ_L", "OCQ_L"]
OUTCOMES = {"phq9": "Depression PHQ-9", "general_health": "Poor General Health",
            "anxiety": "Anxiety"}
GENDERS = {"all": "All", "1": "Male", "2": "Female"}
SETTINGS = {"MAR_MI": "MAR (MI)", "Complete_Case": "Complete Case",
            "WTMEC2YR_freq_HC0": "Weighted (HC0)", "Exclude_pregnant": "Exclude Pregnant"}
TABS = ["01 · MI & Sensitivity (Analysis 1)",
        "02 · Multivariable Regression (Analysis 2)",
        "03 · Clustering & Risk Profiler (Analysis 3)"]
LABELS = {
    "sleep_cat[<7h]": "Sleep | <7 h", "sleep_cat[>9h]": "Sleep | >9 h",
    "work_hours_cat[Not working]": "Work | Not working",
    "work_hours_cat[Part-time (<35h)]": "Work | Part-time",
    "work_hours_cat[Overwork (>45h)]": "Work | Overwork",
    "bmi_cat[Underweight (<18.5)]": "BMI | Underweight",
    "bmi_cat[Overweight (25-29.9)]": "BMI | Overweight",
    "bmi_cat[Obese (>=30)]": "BMI | Obese",
    "sedentary_hrs_day": "Sedentary | Per hour",
    "meets_pa_guidelines": "Activity | >=150 min/week",
    "sleep_cat": "Sleep", "work_hours_cat": "Work Status", "bmi_cat": "BMI",
}
DRIVER_LABELS = {"sleep_cat": "Sleep", "sedentary_hrs_day": "Sedentary Time",
                 "meets_pa_guidelines": "Physical Activity", "work_hours_cat": "Work Status", "bmi_cat": "BMI"}
TEAL, CORAL, SLATE, BLUE_GRAY = "#1D5A4B", "#E66C43", "#12372F", "#A1B5AA"
NAVY = SLATE
INK, CANVAS, GRID = "#1C2925", "#F3F6F4", "#DCE5E1"
CURVE_COLORS = [TEAL, CORAL, SLATE, BLUE_GRAY, "#4B806B", "#C84F2B",
                "#7B998A", "#93C5AC", "#EBA17F", "#395F50"]
HOVER = ("<b>%{customdata[0]}</b><br>OR: %{x:.4f}<br>95% CI: [%{customdata[1]:.4f}, "
         "%{customdata[2]:.4f}]<br>p-value: %{customdata[3]:.4g}"
         "<br>FMI: %{customdata[4]:.4f}<extra></extra>")
CSS = """
<style>
:root { --ink:#1c2925; --muted:#66756f; --line:#dce5e1; --canvas:#f3f6f4;
        --brand:#12372f; --brand-2:#1d5a4b; --accent:#e66c43; --green-soft:#e7f3ef; }
.stApp, [data-testid="stAppViewContainer"] {
    color:var(--ink); background:radial-gradient(circle at 10% -5%,rgba(29,90,75,.13),transparent 28rem),var(--canvas);
}
html, body, [data-testid="stAppViewContainer"] {
    font-family:Inter,ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;
    text-rendering:optimizeLegibility;
}
[data-testid="stMainBlockContainer"] { max-width:1280px; padding:1rem 2.5rem 3rem; }
[data-testid="stHeader"] { background:transparent; height:2rem; }
a.header-anchor, [data-testid="stHeaderActionElements"], [data-testid="stMainMenu"],
#MainMenu, [data-testid="stAppDeployButton"], footer { display:none !important; }
[data-testid="stSidebar"] { background:#eef3f0; border-right:1px solid var(--line); }
[data-testid="stSidebarContent"] { padding-top:2.8rem; }
h1,h2,h3,h4 { color:var(--brand); letter-spacing:-.025em; }
h3 { font-size:1.12rem !important; font-weight:650 !important; }
.editorial-header { min-height:72px; display:flex; align-items:center; justify-content:space-between;
    gap:24px; padding:0 4px 14px; border-bottom:1px solid var(--line); }
.editorial-brand { display:flex; align-items:center; gap:13px; color:var(--brand); font-weight:800; letter-spacing:-.02em; }
.editorial-mark { display:grid; place-items:center; width:42px; height:42px; border-radius:12px;
    color:white; background:linear-gradient(135deg,var(--brand),var(--brand-2));
    font:18px Georgia,"Times New Roman",serif; box-shadow:0 8px 20px rgba(18,55,47,.18); }
.editorial-edition { color:var(--muted); font-size:12px; font-weight:650; letter-spacing:.1em; text-transform:uppercase; }
.editorial-hero { position:relative; overflow:hidden; margin:4px 0 0; padding:36px 42px 34px;
    color:white; background:linear-gradient(125deg,#0e2e27,var(--brand-2)); border-bottom:4px solid var(--accent); border-radius:20px 20px 0 0; }
.editorial-hero:after { content:""; position:absolute; width:230px; height:230px; border:1px solid rgba(255,255,255,.13);
    border-radius:50%; right:-65px; top:-110px; box-shadow:0 0 0 35px rgba(255,255,255,.035),0 0 0 70px rgba(255,255,255,.025); pointer-events:none; }
.editorial-kicker { font-size:11px; font-weight:750; letter-spacing:.17em; text-transform:uppercase; color:#d5e8df; margin-bottom:12px; }
.editorial-hero h1 { margin:0 !important; padding:0 !important; color:#fff !important; font-family:Georgia,"Times New Roman",serif;
    font-size:clamp(38px,5vw,62px) !important; font-weight:400 !important; line-height:1.05; letter-spacing:-.045em; }
.editorial-hero-bottom { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:16px;
    margin-top:26px; padding-top:17px; border-top:1px solid rgba(255,255,255,.2); color:#d8e8e0; font-size:13px; }
.editorial-hero-bottom strong { color:white; font-weight:650; }
.editorial-online { display:inline-flex; align-items:center; gap:8px; }
.editorial-online:before { content:""; height:6px; width:6px; border-radius:50%; background:#9ed3b9; }
[data-testid="stTabs"] [role="tablist"] { gap:0; background:white; border:1px solid var(--line);
    border-radius:0 0 16px 16px; padding:4px 12px; box-shadow:0 8px 24px rgba(18,55,47,.05); }
[data-testid="stTabs"] [role="tab"] { flex:1; min-height:60px; white-space:normal; justify-content:center;
    color:#53645d; font-weight:650; padding:12px; border-radius:10px; }
[data-testid="stTabs"] [role="tab"] p { font-size:13px; font-weight:650; }
[data-testid="stTabs"] [role="tab"]:hover { color:var(--brand); background:#f3f7f5; }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] { color:var(--brand); background:var(--green-soft); }
[data-baseweb="tab-highlight"] { background:var(--accent); height:3px; }
[data-baseweb="tab-border"] { display:none; }
[data-testid="stTabs"] [role="tabpanel"] { padding-top:1.6rem; }
.editorial-section { display:grid; grid-template-columns:50px 1fr; gap:16px; align-items:start; margin:5px 0 16px; }
.editorial-section-number { color:var(--accent); font:42px/1 Georgia,"Times New Roman",serif; }
.editorial-section-kicker { color:#c84f2b; font-size:10px; font-weight:800; letter-spacing:.15em; text-transform:uppercase; margin-bottom:5px; }
.editorial-section h2 { color:var(--brand); margin:0; padding:0; font:400 clamp(29px,3.5vw,39px)/1.1 Georgia,"Times New Roman",serif; letter-spacing:-.035em; }
[class*="st-key-card_"], [data-testid="stForm"] { border-color:var(--line) !important; border-radius:20px !important;
    background:#fff; box-shadow:0 14px 42px rgba(18,55,47,.055); }
[class*="st-key-card_"] { padding:1.3rem !important; }
[class*="st-key-card_metric_"] { border-top:3px solid var(--brand-2) !important; padding:1.1rem 1.3rem !important; }
[data-testid="stMetricValue"] { color:var(--brand); font:400 2.25rem/1.25 Georgia,"Times New Roman",serif; letter-spacing:-.045em; }
[data-testid="stMetricLabel"] { color:#53645d; font-size:.8rem; font-weight:600; }
[data-testid="stWidgetLabel"] p { color:#365448; font-weight:600; font-size:.82rem; }
[data-baseweb="select"] > div, [data-baseweb="input"] { border-radius:9px; }
[data-testid="stButton"] button, [data-testid="stFormSubmitButton"] button {
    border-radius:10px; border-color:var(--line); color:var(--brand); font-weight:650; }
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
    background:var(--brand-2) !important; border-color:var(--brand-2) !important; color:white !important; }
[data-testid="stButton"] button:hover, [data-testid="stFormSubmitButton"] button:hover { border-color:var(--accent); color:#c84f2b; }
[data-testid="stExpander"] { border:1px solid var(--line); border-radius:14px; background:white; }
[data-testid="stExpander"] summary { color:var(--brand); font-weight:650; }
.status-badge { display:inline-flex; align-items:center; gap:.45rem; border-radius:999px;
    padding:.38rem .8rem; font-size:.76rem; font-weight:650; }
.status-badge.ready { color:var(--brand-2); background:var(--green-soft); }
.status-badge.live { color:#53645d; background:#edf2ef; }
.status-badge.offline { color:#a34025; background:#fcece5; }
.status-dot { width:.4rem; height:.4rem; border-radius:50%; background:currentColor; }
.st-key-risk_results [data-testid="stMetricValue"] { color:var(--brand-2); font-size:2.2rem; }
.editorial-footer { display:flex; justify-content:space-between; align-items:center; gap:20px; flex-wrap:wrap;
    margin-top:36px; padding:24px 28px; border-radius:16px; background:#0d2822; color:#c8dad3; font-size:12px; }
.editorial-footer strong { color:white; font:400 20px Georgia,"Times New Roman",serif; }
:focus-visible { outline:3px solid #f6a485; outline-offset:3px; }
@media(max-width:760px) {
    [data-testid="stMainBlockContainer"] { padding:1rem 1rem 2rem; }
    .editorial-edition { display:none; }
    .editorial-hero { padding:26px 24px; }
    [data-testid="stTabs"] [role="tab"] { padding:8px 5px; }
    [data-testid="stTabs"] [role="tab"] p { font-size:11px; }
    [class*="st-key-card_"] { padding:1rem !important; }
    .editorial-section { grid-template-columns:35px 1fr; gap:12px; }
    .editorial-section-number { font-size:32px; }
}
@media(prefers-reduced-motion:reduce) { *,*::before,*::after { transition-duration:.01ms !important; } }
</style>
"""


class APIError(Exception):
    """An actionable error message for the interface."""


def detail_message(detail):
    if isinstance(detail, list):
        messages = []
        for item in detail:
            if isinstance(item, dict):
                location = ".".join(str(part) for part in item.get("loc", []))
                messages.append(f"{location}: {item.get('msg', 'Invalid parameter')}")
            else:
                messages.append(str(item))
        return "; ".join(messages)
    return str(detail)


def request_api(base, method, route, *, params=None, body=None):
    try:
        response = httpx.request(method, f"{base}{route}", params=params, json=body,
                                 timeout=httpx.Timeout(90.0, connect=3.0))
    except httpx.TimeoutException as exc:
        raise APIError("The API request timed out. Please try again.") from exc
    except httpx.InvalidURL as exc:
        raise APIError("Invalid API URL. Enter an HTTP or HTTPS address ending in /api/v1.") from exc
    except httpx.RequestError as exc:
        raise APIError("Unable to connect to the API. Check the service address and start FastAPI.") from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise APIError(f"The API returned a non-JSON response (HTTP {response.status_code}). Check the API URL.") from exc
    if not response.is_success:
        detail = payload.get("detail", response.reason_phrase) if isinstance(payload, dict) else payload
        label = {503: "Analysis data unavailable", 422: "Invalid parameters or subgroup"}.get(
            response.status_code, "API request failed")
        raise APIError(f"{label} (HTTP {response.status_code}): {detail_message(detail)}")
    if not isinstance(payload, dict):
        raise APIError("Unexpected API response: a JSON object is required.")
    return payload


@st.cache_data(ttl=120, max_entries=64, show_spinner=False)
def cached_get(base, route, params):
    return request_api(base, "GET", route, params=params)


def load_data(base, route, **params):
    try:
        with st.spinner("Loading analysis..."):
            return cached_get(base, route, params)
    except APIError as exc:
        st.error(str(exc))
        return None


def frame(rows, columns=None):
    data = pd.DataFrame(rows or [])
    return data.reindex(columns=columns) if columns is not None else data


def core_frame(rows):
    data = frame(rows)
    if data.empty or "core_exposure" not in data:
        return pd.DataFrame()
    data = data.loc[data.core_exposure.eq(True)].copy()
    data["label"] = data.term.map(lambda term: LABELS.get(term, term))
    return data


def badge(text, variant="ready"):
    st.markdown(f'<span class="status-badge {variant}"><span class="status-dot"></span>'
                f'{escape(text)}</span>', unsafe_allow_html=True)


def metric_cards(items):
    for column, item in zip(st.columns(len(items), gap="small"), items):
        label, value = item[:2]
        with column, st.container(border=True, key=f"card_metric_{label}"):
            st.metric(label, value)
            if len(item) > 2:
                st.markdown(f'<span style="font-size:12px;color:#1d5a4b">{escape(item[2])}</span>',
                            unsafe_allow_html=True)


def style_chart(fig, height=500):
    fig.update_layout(template="plotly_white", height=height, paper_bgcolor="white", plot_bgcolor="white",
                      font=dict(family="Inter, Arial, sans-serif", color=SLATE, size=12),
                      margin=dict(l=15, r=20, t=40, b=55), legend_title_text="",
                      hoverlabel=dict(bgcolor="white", bordercolor=GRID, font_color=INK, font_size=12))
    fig.update_xaxes(gridcolor=GRID, zeroline=False, automargin=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True)
    return fig


def show_chart(fig, key):
    st.plotly_chart(fig, width="stretch", theme=None, key=key,
                    config={"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]})


def add_forest_trace(fig, data, *, name, color, row=None, col=None, showlegend=True):
    trace = go.Scatter(
        x=data.OR, y=data.label, mode="markers", name=name, showlegend=showlegend,
        marker=dict(color=color, size=9, line=dict(color="white", width=1)),
        error_x=dict(type="data", symmetric=False, array=data.CI_high - data.OR,
                     arrayminus=data.OR - data.CI_low, color=color, thickness=1.6, width=3),
        customdata=data[["label", "CI_low", "CI_high", "p_value", "FMI"]].to_numpy(), hovertemplate=HOVER)
    fig.add_trace(trace, **({"row": row, "col": col} if row is not None else {}))


def directional_traces(fig, data, *, row=None, col=None, showlegend=True):
    for label, mask, color in [("Protective (OR < 1)", data.OR.lt(1), TEAL),
                               ("Risk (OR > 1)", data.OR.gt(1), CORAL),
                               ("Neutral (OR = 1)", data.OR.eq(1), SLATE)]:
        if mask.any():
            add_forest_trace(fig, data.loc[mask], name=label, color=color,
                             row=row, col=col, showlegend=showlegend)


def odds_ratio_ticks(data):
    lower = math.floor(math.log2(min(float(data.CI_low.min()), 1)))
    upper = math.ceil(math.log2(max(float(data.CI_high.max()), 1)))
    return [2.0 ** power for power in range(lower, upper + 1)]


def forest_plot(data):
    fig = go.Figure()
    directional_traces(fig, data)
    fig.add_vline(x=1, line_dash="dash", line_color=BLUE_GRAY)
    # Plotly annotations use log10 coordinates on logarithmic axes.
    fig.add_annotation(x=0, y=1, xref="x", yref="paper", text="OR = 1.0",
                       showarrow=False, xanchor="left", yanchor="bottom", font_color=SLATE)
    fig.update_xaxes(type="log", title="Adjusted Odds Ratio (95% CI)",
                     tickmode="array", tickvals=odds_ratio_ticks(data), tickformat=".3g")
    fig.update_yaxes(categoryorder="array", categoryarray=data.label.tolist(), autorange="reversed", title=None)
    fig.update_layout(legend=dict(orientation="h", y=-0.18, x=0))
    return style_chart(fig, max(460, len(data) * 34 + 100))


def missingness_tab(base):
    with st.container(border=True, key="card_missing_controls"):
        left, right = st.columns([2, 1], vertical_alignment="center")
        module = left.selectbox("Questionnaire Module", MODULES, key="module")
        include_diag = right.toggle("Show Imputation Diagnostics", value=True, key="include_diag")
    params = {"include_imputation_diag": include_diag}
    if module != "All Modules":
        params["module"] = module
    payload = load_data(base, "/missingness", **params)
    if payload is None:
        return
    data = frame(payload["breakdown"])
    metric_cards([("Total Variables", f"{len(data):,}"),
                  ("Total Structural NAs", f"{data.structural_na_n.sum():,.0f}" if not data.empty else "0"),
                  ("Total True NAs", f"{data.true_na_n.sum():,.0f}" if not data.empty else "0")])
    left, right = st.columns([1.15, 1], gap="medium")
    with left, st.container(border=True, key="card_missing_chart"):
        st.subheader("Missingness by Variable")
        if data.empty:
            st.info("No missingness records for this module.")
        else:
            data = data.assign(total=data.structural_na_n + data.true_na_n).sort_values("total", ascending=False)
            fig = go.Figure()
            for column, label, color in [("structural_na_n", "Structural NA", BLUE_GRAY),
                                          ("true_na_n", "True NA", CORAL)]:
                fig.add_bar(y=data.variable, x=data[column], name=label, orientation="h", marker_color=color,
                            hovertemplate="<b>%{y}</b><br>" + label + ": %{x:,}<extra></extra>")
            fig.update_layout(barmode="stack", legend=dict(orientation="h", y=1.07))
            fig.update_yaxes(autorange="reversed", title=None)
            fig.update_xaxes(title="Missing Values")
            fig = style_chart(fig, max(400, len(data) * 22 + 90))
            with st.container(height=540, border=False):
                show_chart(fig, "missing_chart")
    with right:
        with st.container(border=True, key="card_mechanism"):
            st.subheader("Mechanism Tests")
            tests = frame(payload["mechanism_tests"], ["variable", "overall_lr_p", "overall_bh_q"])
            if tests.empty:
                st.info("No mechanism tests for this module.")
            else:
                st.dataframe(tests.rename(columns={"variable": "Variable", "overall_lr_p": "LR p-value",
                             "overall_bh_q": "BH q-value"}).style.format(
                                 {"LR p-value": "{:.3g}", "BH q-value": "{:.3g}"}, na_rep="-"),
                             hide_index=True, width="stretch")
        if include_diag:
            with st.container(border=True, key="card_diagnostics"):
                st.subheader("Imputation Diagnostics")
                diagnostics = payload["imputation_diagnostics"]
                if not diagnostics:
                    st.info("No imputation diagnostics for this module.")
                else:
                    columns = {"variable": "Variable", "imputed_n": "Imputed N", "obs_mean": "Observed Mean",
                               "imp_mean_avg": "Imputed Mean", "obs_sd": "Observed SD", "imp_sd_avg": "Imputed SD",
                               "obs_median": "Observed Median", "imp_median_avg": "Imputed Median"}
                    table = frame(diagnostics, list(columns)).rename(columns=columns)
                    st.dataframe(table.style.format({name: "{:.2f}" for name in list(columns.values())[2:]}, na_rep="-"),
                                 hide_index=True, width="stretch")


def regression_tab(base):
    with st.container(border=True, key="card_reg_controls"):
        c1, c2, c3 = st.columns([1.4, 1, 1], vertical_alignment="center")
        outcome = c1.selectbox("Health Outcome", list(OUTCOMES), format_func=OUTCOMES.get, key="outcome")
        threshold = c2.slider("PHQ-9 Cutoff", 5, 15, 10, disabled=outcome != "phq9", key="threshold")
        diet = c3.checkbox("Include Diet Covariates", key="diet")
        c1, c2 = st.columns([2, 1])
        age_min, age_max = c1.slider("Age Range", 20, 80, (20, 80), key="ages")
        gender = c2.selectbox("Gender", list(GENDERS), format_func=GENDERS.get, key="reg_gender")
    payload = load_data(base, "/analysis1/regression", outcome=outcome,
                        phq9_threshold=threshold if outcome == "phq9" else 10,
                        include_diet=diet, age_min=age_min, age_max=age_max, gender=gender)
    if payload is None:
        return
    rows = payload["results"]
    if not rows:
        st.info("No coefficients are available for this model.")
        return
    first, events = rows[0], rows[0]["events_per_imputation"]
    mode_col, metrics_col = st.columns([1, 2.5], vertical_alignment="center")
    with mode_col:
        badge(f"Precomputed (Model {payload['model']})" if payload["mode"] == "precomputed" else "Live Rubin-Pooled",
              "ready" if payload["mode"] == "precomputed" else "live")
    with metrics_col:
        metric_cards([("Analytic N", f"{first['N']:,.0f}"),
                      ("Mean Events", f"{sum(events) / len(events):,.1f}" if events else "-"),
                      (f"Imputations (m={first['m']})", str(first["m"]))])
    if payload["omitted_terms"]:
        st.warning("Omitted Terms: " + "; ".join(payload["omitted_terms"]))
    with st.container(border=True, key="card_reg_forest"):
        st.subheader("Lifestyle Associations")
        core = core_frame(rows)
        if core.empty:
            st.info("No core exposure estimates are available.")
        else:
            show_chart(forest_plot(core), "reg_forest")
    with st.expander("Full Coefficient Table"):
        st.dataframe(frame(rows), hide_index=True, width="stretch")


def sensitivity_plot(data, settings):
    fig = make_subplots(rows=1, cols=len(settings), shared_yaxes=True,
                        subplot_titles=[SETTINGS.get(s, s) for s in settings], horizontal_spacing=0.055)
    terms = data.drop_duplicates("term").label.tolist()
    lower, upper = data.CI_low.min(), data.CI_high.max()
    log_range = [math.log10(min(lower, 1)) - 0.08, math.log10(max(upper, 1)) + 0.08]
    for col, setting in enumerate(settings, 1):
        directional_traces(fig, data.loc[data.setting.eq(setting)], row=1, col=col, showlegend=False)
        fig.add_vline(x=1, line_dash="dash", line_color=BLUE_GRAY, row=1, col=col)
        fig.update_xaxes(type="log", range=log_range, title="OR", tickmode="array",
                         tickvals=odds_ratio_ticks(data), tickformat=".3g", row=1, col=col)
        fig.update_yaxes(categoryorder="array", categoryarray=terms, autorange="reversed", row=1, col=col)
    fig.update_annotations(font=dict(size=12, color=INK))
    return style_chart(fig, 460)


def sensitivity_tab(base):
    comparison_card = st.container(border=True, key="card_comparisons")
    with comparison_card:
        st.subheader("Sensitivity Comparison")
        selected = st.selectbox("Analysis Setting", ["all", *SETTINGS],
                               format_func=lambda x: "All Settings" if x == "all" else SETTINGS[x], key="setting")
    mnar_card = st.container(border=True, key="card_mnar")
    with mnar_card:
        st.subheader("MNAR Tipping Points")
        left, right = st.columns([3, 1], vertical_alignment="center")
        delta = left.slider("MNAR Shift (δ)", -4, 4, 0, key="mnar_delta")
        with right, st.container(border=True, key="card_flips"):
            flip_metric = st.empty()
    params = {"mnar_delta": delta}
    if selected != "all":
        params["setting"] = selected
    payload = load_data(base, "/sensitivity/3a", **params)
    if payload is None:
        flip_metric.metric("Flipped Terms", "-")
        return
    with comparison_card:
        data = core_frame(payload["comparisons"])
        if data.empty:
            st.info("No estimates for this setting.")
        else:
            settings = [s for s in payload["available_settings"] if s in data.setting.unique()]
            show_chart(sensitivity_plot(data, settings), "sensitivity_forest")
    with mnar_card:
        current = frame(payload["tipping_point"])
        flips = int(current.significance_flip.eq(True).sum()) if not current.empty else 0
        flip_metric.metric("Flipped Terms", str(flips))
        curve = frame(payload["offset_curve"])
        if not curve.empty:
            terms = curve.term.unique().tolist()
            shown = st.multiselect("Exposure Terms", terms, default=terms,
                                   format_func=lambda term: LABELS.get(term, term), key="curve_terms")
            if shown:
                curves = curve.loc[curve.term.isin(shown)].sort_values(["term", "delta"]).copy()
                curves["Exposure"] = curves.term.map(lambda term: LABELS.get(term, term))
                fig = px.line(curves, x="delta", y="p_value", color="Exposure", markers=True,
                              color_discrete_sequence=CURVE_COLORS,
                              custom_data=["Exposure", "OR", "significance_flip"])
                fig.update_traces(hovertemplate="<b>%{customdata[0]}</b><br>Shift: %{x:+d}<br>p-value: %{y:.4g}"
                                  "<br>OR: %{customdata[1]:.4f}<br>Significance Flip: %{customdata[2]}<extra></extra>")
                fig.add_hline(y=0.05, line_dash="dash", line_color=CORAL,
                              annotation_text="α = 0.05", annotation_font_color=CORAL)
                fig.add_vline(x=payload["mnar_delta"], line_dash="dot", line_color=BLUE_GRAY,
                              annotation_text=f"δ = {payload['mnar_delta']:+d}", annotation_font_color=SLATE)
                fig.update_xaxes(dtick=1, title="MNAR Shift (δ)")
                fig.update_yaxes(title="p-value", range=[-0.02, 1.02])
                fig.update_layout(legend=dict(orientation="h", y=-0.24, font_size=11))
                show_chart(style_chart(fig, 520), "mnar_curve")
            else:
                st.info("Select an exposure term to display its trajectory.")
        if not current.empty:
            columns = {"term": "Exposure", "delta": "Shift", "OR": "OR", "CI_low": "CI Lower",
                       "CI_high": "CI Upper", "p_value": "p-value", "baseline_p_value": "Baseline p-value",
                       "significance_flip": "Significance Flip"}
            table = current.reindex(columns=list(columns)).rename(columns=columns)
            table["Exposure"] = table.Exposure.map(lambda term: LABELS.get(term, term))
            def highlight_flip(row):
                return ["background-color: #FCECE5; color: #A34025" if row["Significance Flip"] else ""] * len(row)
            st.dataframe(table.style.apply(highlight_flip, axis=1).format(
                {"OR": "{:.3f}", "CI Lower": "{:.3f}", "CI Upper": "{:.3f}",
                 "p-value": "{:.3g}", "Baseline p-value": "{:.3g}"}, na_rep="-"),
                hide_index=True, width="stretch")


def profile_tab(base):
    left, right = st.columns([1, 1.45], gap="medium")
    with left, st.container(border=True, key="card_profile"):
        st.subheader("Lifestyle Profile")
        with st.form("risk_profile", border=False):
            c1, c2 = st.columns(2)
            sleep = c1.number_input("Sleep (h/day)", 0.0, 24.0, 8.0, 0.5, key="sleep")
            sedentary = c2.number_input("Sedentary (h/day)", 0.0, 24.0, 4.0, 0.5, key="sedentary")
            activity = c1.number_input("Activity (min/week)", 0.0, 10080.0, 150.0, 30.0, key="activity")
            work = c2.selectbox("Work Status", ["Full-time", "Part-time", "Overwork", "Not working"], key="work")
            bmi = c1.number_input("BMI", 1.0, 100.0, 22.0, 0.5, key="bmi")
            age = c2.number_input("Age", 20, 80, 45, 1, key="profile_age")
            gender = c1.selectbox("Gender", [1, 2], format_func=lambda value: GENDERS[str(value)], key="profile_gender")
            income = c2.number_input("Income-to-Poverty Ratio", 0.0, 5.0, 2.0, 0.1, key="income")
            submitted = st.form_submit_button("Calculate Risk", type="primary", width="stretch")
        profile = dict(sleep_hrs=sleep, sedentary_hrs=sedentary, mvpa_min_wk=activity,
                       work_status=work, bmi=bmi, age=age, gender=gender, indfmpir=income)
    with right, st.container(key="risk_results"):
        if submitted:
            st.session_state.pop("risk_assessment", None)
            try:
                with st.spinner("Calculating risk..."):
                    result = request_api(base, "POST", "/profile/risk-calculator", body=profile)
                st.session_state["risk_assessment"] = dict(base=base, result=result)
            except APIError as exc:
                st.error(str(exc))
        assessment = st.session_state.get("risk_assessment")
        result = assessment["result"] if assessment and assessment["base"] == base else None
        metric_cards([("Predicted Risk", f"{result['predicted_probability']:.1%}" if result else "-"),
                      ("Healthy Baseline", f"{result['baseline_probability']:.1%}" if result else "-"),
                      ("Relative Risk", f"{result['relative_risk_ratio']:.2f}x" if result else "-")])
        if result and result.get("matched_cluster"):
            match = result["matched_cluster"]
            with st.container(border=True, key="card_matched_cluster"):
                st.subheader(f"Closest Lifestyle Match · Cluster {match['cluster_id']}")
                st.markdown(f"**{match['label']}** · {match['cluster_share_pct']:.1f}% of the analysis sample")
                st.write(match["description"])
        with st.container(border=True, key="card_drivers"):
            st.subheader("Log-Odds Contribution vs. Healthy Baseline")
            if result is None:
                return
            drivers = frame(result["risk_drivers"])
            if not drivers.empty:
                drivers["label"] = drivers.behavior.map(lambda term: DRIVER_LABELS.get(term, term))
                fig = go.Figure(go.Bar(x=drivers.log_odds_increment, y=drivers.label, orientation="h",
                    marker_color=[CORAL if value > 0 else TEAL if value < 0 else BLUE_GRAY
                                  for value in drivers.log_odds_increment],
                    hovertemplate="<b>%{y}</b><br>Log-Odds Contribution: %{x:+.4f}<extra></extra>"))
                extent = max(float(drivers.log_odds_increment.abs().max()) * 1.2, 0.1)
                fig.add_vline(x=0, line_color=SLATE, line_width=1)
                fig.update_xaxes(title="Log-Odds Contribution", range=[-extent, extent])
                fig.update_yaxes(autorange="reversed", title=None)
                show_chart(style_chart(fig, 360), "risk_drivers")


def clustering_tab(base):
    st.subheader("Lifestyle Phenotype Clustering")
    modes = {"lifestyle": "Lifestyle · 10 variables",
             "lifestyle_demo": "Lifestyle + demo · 18 variables",
             "all": "All features · 23 variables"}
    weights = {"equal_feature": "Equal feature weights", "equal_group": "Equal module weights",
               "lifestyle_focused": "Lifestyle-focused weights"}
    with st.container(border=True, key="card_cluster_controls"):
        c1, c2, c3 = st.columns(3)
        mode = c1.selectbox("Feature Set", list(modes), format_func=modes.get, key="cluster_mode")
        k = c2.slider("Number of Clusters (k)", 2, 8, 3, key="cluster_k")
        weighting = c3.selectbox("Feature Weighting", list(weights), format_func=weights.get, key="cluster_weighting")
    payload = load_data(base, "/clustering/profiles", mode=mode, k=k, weighting=weighting)
    if payload is None:
        return
    badge("Precomputed Clustering" if payload["execution_mode"] == "precomputed" else "Live Clustering", "live")
    metric = payload["metrics"]
    def number(value, digits=3):
        return f"{value:,.{digits}f}" if value is not None else "-"
    metric_cards([("Clustering N", f"{metric['n_samples']:,}", f"{number(metric['retention_pct'], 1)}% retained"),
                  ("Silhouette", number(metric["silhouette"])),
                  ("Calinski–Harabasz", number(metric["calinski_harabasz"], 1)),
                  ("Smallest Cluster", f"{metric['min_cluster_n'] / metric['n_samples']:.1%}")])
    if (mode, k, weighting) == ("lifestyle", 3, "equal_feature"):
        for column, cluster in zip(st.columns(3), payload.get("clusters", [])):
            with column, st.container(border=True, key=f"card_cluster_{cluster['cluster_id']}"):
                st.subheader(f"Cluster {cluster['cluster_id']} · {cluster['cluster_share_pct']:.1f}%")
                st.markdown(f"**{cluster['label']}**")
                st.write(cluster["description"])
    if mode == "all":
        st.warning("Health variables contribute directly to clustering distances. Their between-cluster "
                   "differences are descriptive and cannot serve as independent validation evidence.")
    elif mode == "lifestyle_demo":
        st.warning("Demographic variables are clustering inputs; only excluded health variables receive external tests.")
    heat = frame(payload["heatmap"])
    with st.container(border=True, key="card_cluster_heatmap"):
        st.subheader("Feature Profiles · Raw-Scale Standardized Means")
        if not heat.empty:
            features = heat.feature.drop_duplicates().tolist()
            groups = sorted(heat.cluster.unique())
            lookup = {(r["feature"], r["cluster"]): r for r in payload["heatmap"]}
            z = [[lookup[(f, c)]["standardized_mean"] for c in groups] for f in features]
            custom = [[[lookup[(f, c)]["mean_sd"], lookup[(f, c)]["median_iqr"]]
                       for c in groups] for f in features]
            fig = go.Figure(go.Heatmap(z=z, x=[f"Cluster {c}" for c in groups], y=features,
                zmid=0, colorscale=[[0, TEAL], [.5, "#FFFFFF"], [1, CORAL]],
                customdata=custom, colorbar_title="Mean z",
                hovertemplate="<b>%{x} · %{y}</b><br>Mean z: %{z:.3f}<br>Mean ± SD: %{customdata[0]}"
                              "<br>Median (Q1–Q3): %{customdata[1]}<extra></extra>"))
            fig.update_yaxes(autorange="reversed")
            show_chart(style_chart(fig, max(430, len(features) * 25)), "cluster_heatmap")
    with st.container(border=True, key="card_cluster_pca"):
        st.subheader("PCA Projection")
        points, centers = frame(payload["pca"]["points"]), frame(payload["pca"]["centers"])
        if not points.empty:
            fig = go.Figure()
            for i, c in enumerate(sorted(points.cluster.unique())):
                group, center = points.loc[points.cluster.eq(c)], centers.loc[centers.cluster.eq(c)]
                color = CURVE_COLORS[i % len(CURVE_COLORS)]
                name = f"Cluster {c}"
                fig.add_trace(go.Scattergl(x=group.pc1, y=group.pc2, mode="markers", name=name,
                    legendgroup=name, marker=dict(color=color, size=5, opacity=.4),
                    hovertemplate=name + "<br>PC1: %{x:.3f}<br>PC2: %{y:.3f}<extra></extra>"))
                fig.add_trace(go.Scatter(x=center.pc1, y=center.pc2, mode="markers", name=name + " center",
                    legendgroup=name, showlegend=False, marker=dict(color=color, size=17, symbol="x", line_width=2),
                    hovertemplate=name + " center<br>PC1: %{x:.3f}<br>PC2: %{y:.3f}<extra></extra>"))
            variance = payload["pca"]["variance_ratio"]
            fig.update_xaxes(title=f"PC1 ({variance[0]:.1%} variance)")
            fig.update_yaxes(title=f"PC2 ({variance[1]:.1%} variance)")
            fig.update_layout(legend_groupclick="togglegroup")
            show_chart(style_chart(fig), "cluster_pca")
            st.markdown("Two-dimensional projection of the high-dimensional clustering space; "
                        "up to 1,200 sampled points. X marks each cluster center.")
    with st.container(border=True, key="card_cluster_external"):
        st.subheader("Health & Demographic Differences")
        external = frame(payload["external_summary"])
        if not external.empty:
            names = {"BMI": "BMI", "phq9_score": "PHQ-9 Score", "general_health": "Poor General Health (%)",
                     "RIDAGEYR": "Age (years)", "INDFMPIR": "Income-to-Poverty Ratio"}
            external["Measure"] = external.variable.map(names)
            external["Value"] = external["mean"].where(external.variable.ne("general_health"), external.poor_health_pct)
            external["Cluster"] = external.cluster.map(lambda c: f"Cluster {c}")
            fig = px.bar(external, x="Cluster", y="Value", color="Cluster", facet_col="Measure", facet_col_wrap=3,
                color_discrete_sequence=CURVE_COLORS, custom_data=["Measure", "observed_n", "test", "p_value", "bh_q_value"])
            fig.update_traces(hovertemplate="<b>%{customdata[0]} · %{x}</b><br>Value: %{y:.2f}"
                "<br>Observed N: %{customdata[1]}<br>Test: %{customdata[2]}<br>p-value: %{customdata[3]}"
                "<br>BH q-value: %{customdata[4]}<extra></extra>")
            fig.update_yaxes(matches=None, title=None, showticklabels=True)
            fig.update_xaxes(title=None)
            fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
            show_chart(style_chart(fig, 620), "cluster_external")
            tests = external.drop_duplicates("variable")[["Measure", "used_for_clustering", "test", "p_value", "bh_q_value"]]
            st.dataframe(tests.rename(columns={"used_for_clustering": "Clustering Input", "test": "External Test",
                "p_value": "p-value", "bh_q_value": "BH q-value"}), hide_index=True, width="stretch")
    with st.expander("k = 2..8 Evaluation & Weight Sensitivity"):
        evaluation = frame(payload["k_evaluation"])
        fig = make_subplots(rows=1, cols=2, subplot_titles=["Inertia (SSE)", "Silhouette · Lifestyle / Equal Feature"])
        for col, measure, color in [(1, "inertia", NAVY), (2, "silhouette", TEAL)]:
            fig.add_trace(go.Scatter(x=evaluation.k, y=evaluation[measure], mode="lines+markers",
                name=measure.title(), line_color=color,
                hovertemplate="k: %{x}<br>Score: %{y:.5g}<extra></extra>"), row=1, col=col)
            fig.update_xaxes(title="Number of Clusters (k)", dtick=1, row=1, col=col)
            fig.add_vline(x=k, line_dash="dot", line_color=CORAL, row=1, col=col)
        fig.update_layout(showlegend=False)
        show_chart(style_chart(fig, 360), "cluster_k_evaluation")
        st.dataframe(frame(payload["weighting_comparison"]), hide_index=True, width="stretch")
    with st.expander("Complete Table 1 · Original Scale"):
        scope = st.radio("Variables", ["All Variables", "Clustering Inputs", "External Test Variables"],
                         horizontal=True, key="cluster_table_scope")
        table = frame(payload["table1"])
        if scope != "All Variables":
            table = table.loc[table.role.eq("clustering input" if scope == "Clustering Inputs" else "external")]
        st.dataframe(table, hide_index=True, width="stretch")


def section_heading(number, kicker, title):
    st.markdown(f'<div class="editorial-section"><span class="editorial-section-number">{number}</span>'
                f'<div><div class="editorial-section-kicker">{escape(kicker)}</div>'
                f'<h2>{escape(title)}</h2></div></div>', unsafe_allow_html=True)


def main():
    st.set_page_config(page_title="NHANES | The Lifestyle Atlas", page_icon="🌿", layout="wide",
                       initial_sidebar_state="collapsed")
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown('<div class="editorial-header"><div class="editorial-brand">'
                '<span class="editorial-mark">634</span><span>NHANES · Research Atlas</span></div>'
                '<span class="editorial-edition">CBB 634 / Final Project</span></div>', unsafe_allow_html=True)
    with st.sidebar, st.container(border=True, key="card_connection"):
        st.subheader("Study Connection")
        connection = st.empty()
        cohort = st.empty()
        base = st.text_input("API URL", value=API_BASE, key="api_url").strip().rstrip("/")
        if st.button("Refresh Data", key="refresh", width="stretch"):
            cached_get.clear()
        try:
            url = httpx.URL(base)
            if url.scheme not in ("http", "https") or not url.host or not url.path.endswith("/api/v1"):
                raise APIError("Enter an HTTP or HTTPS API URL ending in /api/v1.")
            health = request_api(base, "GET", "/health")
        except (APIError, httpx.InvalidURL) as exc:
            with connection:
                badge("Disconnected", "offline")
            cohort.metric("Cohort N", "-")
            st.error(str(exc))
            st.stop()
        with connection:
            badge("Connected")
        cohort.metric("Cohort N", f"{health['cohort_n']:,}")
    st.markdown(f'<div class="editorial-hero"><div class="editorial-kicker">Population health / An interactive study</div>'
                '<h1>The Lifestyle Atlas</h1><div class="editorial-hero-bottom">'
                '<span>Missingness. Lifestyle. Health.</span>'
                f'<span><strong>{health["cohort_n"]:,}</strong> participants · <strong>03</strong> analyses</span>'
                '<span class="editorial-online">Connected to study data</span></div></div>', unsafe_allow_html=True)
    tabs = st.tabs(TABS)
    with tabs[0]:
        section_heading("01", "Data quality & robustness", "Understanding the evidence")
        missingness_tab(base)
        sensitivity_tab(base)
    with tabs[1]:
        section_heading("02", "Multivariable regression", "Lifestyle & health associations")
        regression_tab(base)
    with tabs[2]:
        section_heading("03", "Clustering & risk profiling", "Patterns in everyday life")
        clustering_tab(base)
        st.divider()
        section_heading("↳", "Individual lifestyle risk profiler", "Where does your profile fit?")
        profile_tab(base)
    st.markdown('<div class="editorial-footer"><strong>NHANES · The Lifestyle Atlas</strong>'
                '<span>CBB 634 · Final Project</span></div>', unsafe_allow_html=True)


if __name__ == "__main__":
    main()
