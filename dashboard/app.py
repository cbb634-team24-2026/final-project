"""English-only Streamlit dashboard; all analysis data comes from HTTP APIs."""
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
TEAL, CORAL, SLATE, BLUE_GRAY = "#0D9488", "#E11D48", "#334155", "#94A3B8"
INK, CANVAS, GRID = "#0F172A", "#F8FAFC", "#E2E8F0"
CURVE_COLORS = [TEAL, CORAL, SLATE, BLUE_GRAY, "#0F766E", "#BE123C",
                "#64748B", "#2DD4BF", "#FB7185", "#475569"]
HOVER = ("<b>%{customdata[0]}</b><br>OR: %{x:.4f}<br>95% CI: [%{customdata[1]:.4f}, "
         "%{customdata[2]:.4f}]<br>p-value: %{customdata[3]:.4g}"
         "<br>FMI: %{customdata[4]:.4f}<extra></extra>")
CSS = """
<style>
.stApp, [data-testid="stAppViewContainer"] { background: #F8FAFC; color: #0F172A; }
html, body, [data-testid="stAppViewContainer"] {
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}
[data-testid="stMainBlockContainer"] { padding-top: 1.5rem; padding-bottom: 2rem; }
a.header-anchor, [data-testid="stHeaderActionElements"],
[data-testid="stMainMenu"], #MainMenu, [data-testid="stAppDeployButton"], footer { display: none !important; }
[data-testid="stHeader"] { background: transparent; height: 1.5rem; }
[data-testid="stSidebar"] { background: #F1F5F9; border-right: 1px solid #E2E8F0; }
[data-testid="stSidebarContent"] { padding-top: 1.5rem; }
h1, h2, h3, h4 { color: #0F172A !important; letter-spacing: -0.025em; }
h1 { font-size: 2rem !important; font-weight: 750 !important; padding-top: 0 !important; }
h3 { font-size: 1.05rem !important; font-weight: 650 !important; }
[class*="st-key-card_"], [data-testid="stForm"] {
    border-color: #E2E8F0 !important; border-radius: 10px !important;
    background: #FFFFFF; box-shadow: 0 1px 3px rgba(15,23,42,0.025);
}
[data-testid="stMetricValue"] { color: #0F172A; font-size: 1.9rem; font-weight: 700; }
[data-testid="stMetricLabel"] { color: #334155; font-size: 0.8rem; }
[data-testid="stTabs"] [role="tablist"] { gap: 1.4rem; border-bottom: 1px solid #E2E8F0; }
[data-testid="stTabs"] [role="tab"] { padding: 0.6rem 0; font-weight: 600; color: #334155; }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] { color: #0D9488; }
[data-testid="stButton"] button, [data-testid="stFormSubmitButton"] button { border-radius: 8px; }
.status-badge { display: inline-flex; align-items: center; gap: .45rem; border-radius: 999px;
    padding: .4rem .8rem; font-size: .8rem; font-weight: 650; line-height: 1.3; }
.status-badge.ready { color: #0F766E; background: #CCFBF1; }
.status-badge.live { color: #334155; background: #E2E8F0; }
.status-badge.offline { color: #BE123C; background: #FFE4E6; }
.status-dot { width: .4rem; height: .4rem; border-radius: 50%; background: currentColor; }
.st-key-risk_results [data-testid="stMetricValue"] { font-size: 2.1rem; color: #0D9488; }
@media (max-width: 900px) {
    h1 { font-size: 1.6rem !important; }
    [data-testid="stMetricValue"], .st-key-risk_results [data-testid="stMetricValue"] { font-size: 1.6rem; }
    [data-testid="stTabs"] [role="tablist"] { gap: .8rem; }
}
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
    for column, (label, value) in zip(st.columns(len(items), gap="small"), items):
        with column, st.container(border=True, key=f"card_metric_{label}"):
            st.metric(label, value)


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
                return ["background-color: #FFE4E6; color: #9F1239" if row["Significance Flip"] else ""] * len(row)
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


def main():
    st.set_page_config(page_title="NHANES | Lifestyle & Health", page_icon="📊", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    st.title("NHANES | Lifestyle & Health")
    with st.sidebar, st.container(border=True, key="card_connection"):
        st.subheader("API Connection")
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
    tabs = st.tabs(TABS)
    with tabs[0]:
        st.subheader("Missingness & Multiple Imputation")
        missingness_tab(base)
        sensitivity_tab(base)
    with tabs[1]:
        regression_tab(base)
    with tabs[2]:
        st.subheader("Individual Lifestyle Risk Profiler")
        profile_tab(base)
        with st.container(border=True, key="card_clustering"):
            st.subheader("Lifestyle Phenotype Clustering (K-Means — Pending)")
            badge("Planned (Next Pipeline Stage)", "live")


if __name__ == "__main__":
    main()
