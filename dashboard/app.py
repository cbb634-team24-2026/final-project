"""English-only Streamlit dashboard; all analysis data comes from HTTP APIs."""
from html import escape
from inspect import signature
import math
import os
import re

import httpx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

if __package__:
    from .cleaning_story import cleaning_story
    from .opening import dashboard_opening
else:
    from cleaning_story import cleaning_story
    from opening import dashboard_opening

API_BASE = os.getenv("NHANES_API_BASE", "http://127.0.0.1:8000/api/v1").rstrip("/")
OUTCOMES = {"phq9": "Depression PHQ-9", "general_health": "Poor General Health",
            "anxiety": "Anxiety", "obesity": "Obesity (BMI ≥ 30)"}
GENDERS = {"all": "All", "1": "Male", "2": "Female"}
SETTINGS = {"MAR_MI": "MAR (MI)", "BMI_adjusted": "BMI-adjusted", "Complete_Case": "Complete Case",
            "WTMEC2YR_freq_HC0": "Weighted (HC0)", "Exclude_pregnant": "Exclude Pregnant"}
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
    "sugar_kcal_pct_per10": "Total sugars | Per 10 percentage points of energy",
    "fiber_per_1000kcal_per5": "Dietary fiber | Per 5 g/1,000 kcal",
}
TEAL, CORAL, SLATE, BLUE_GRAY = "#0D9488", "#E11D48", "#334155", "#94A3B8"
NAVY = SLATE
INK, CANVAS, GRID = "#0F172A", "#F8FAFC", "#E2E8F0"
CURVE_COLORS = [TEAL, CORAL, SLATE, BLUE_GRAY, "#0F766E", "#BE123C",
                "#64748B", "#2DD4BF", "#FB7185", "#475569"]
HOVER = ("%{customdata[0]}<br>OR: %{x:.2f}<br>95% CI: [%{customdata[1]}, %{customdata[2]}]"
         "<br>p-value: %{customdata[3]}<br>FMI: %{customdata[4]}<extra></extra>")
VARIABLE_LABELS = {'SEQN': 'Participant identifier', 'RIDSTATR': 'Examination status', 'RIDEXMON': 'Examination season', 'RIDEXPRG': 'Pregnancy status', 'WTINT2YR': 'Interview weight', 'WTMEC2YR': 'Examination weight', 'SDMVSTRA': 'Survey stratum', 'SDMVPSU': 'Survey sampling unit', 'SLQ300': 'Weekday sleep time', 'SLQ310': 'Weekday wake time', 'SLD012': 'Weekday sleep duration', 'SLQ320': 'Weekend sleep time', 'SLQ330': 'Weekend wake time', 'SLD013': 'Weekend sleep duration', 'PAD790Q': 'Moderate activity frequency', 'PAD790U': 'Moderate activity frequency unit', 'PAD800': 'Moderate activity duration', 'PAD810Q': 'Vigorous activity frequency', 'PAD810U': 'Vigorous activity frequency unit', 'PAD820': 'Vigorous activity duration', 'PAD680': 'Sedentary minutes per day', 'WTDRD1': 'Dietary recall weight', 'DR1DRSTZ': 'Dietary recall status', 'DR1DAY': 'Dietary recall day', 'DR1_300': 'Food intake relative to usual', 'DR1TKCAL': 'Energy intake', 'DR1TPROT': 'Protein intake', 'DR1TSUGR': 'Sugar intake', 'DR1TFIBE': 'Dietary fiber intake', 'DR1TSFAT': 'Saturated fat intake', 'DPQ010': 'Little interest or pleasure', 'DPQ020': 'Low mood', 'DPQ030': 'Sleep problems', 'DPQ040': 'Fatigue', 'DPQ050': 'Appetite changes', 'DPQ060': 'Negative self-perception', 'DPQ070': 'Concentration difficulties', 'DPQ080': 'Slowing or restlessness', 'DPQ090': 'Thoughts of death or self-harm', 'FNQ510': 'Reported anxiety frequency', 'FNQ520': 'Reported anxiety intensity', 'OCD150': 'Employment status', 'OCQ180': 'Reported weekly work hours', 'OCQ215': 'Workdays per week', 'OCQ383': 'Reason for not working', 'Intercept': 'Model intercept', 'sleep_cat': 'Sleep category', 'work_hours_cat': 'Work-hours category', 'bmi_cat': 'Body mass index category', 'meets_pa_guidelines': 'Activity at least 150 minutes per week', 'RIDAGEYR_per10': 'Age per 10 years', 'sugar_kcal_pct_per10': 'Sugar energy share per 10 percentage points', 'fiber_per_1000kcal_per5': 'Dietary fiber density per 5 g/1,000 kcal', 'sleep_avg_hrs': 'Average sleep duration', 'sleep_duration_diff': 'Weekday–weekend sleep difference', 'mvpa_min_wk': 'Moderate-to-vigorous activity', 'sedentary_hrs_day': 'Sedentary time', 'energy_kcal': 'Daily energy intake', 'protein_kcal_pct': 'Protein energy share', 'sugar_kcal_pct': 'Sugar energy share', 'fiber_per_1000kcal': 'Dietary fiber density', 'satfat_kcal_pct': 'Saturated fat energy share', 'work_hours_wk': 'Weekly work hours', 'RIDAGEYR': 'Age', 'RIAGENDR': 'Gender', 'RIDRETH3': 'Race and ethnicity', 'DMDEDUC2': 'Education level', 'DMDMARTZ': 'Marital status', 'DMDHHSIZ': 'Household size', 'INDFMPIR': 'Income-to-poverty ratio', 'DMDBORN4': 'Country of birth', 'BMI': 'Body mass index', 'phq9_score': 'Depressive symptom score', 'general_health': 'Self-rated general health', 'anxiety_frequency': 'Anxiety frequency', 'anxiety_intensity': 'Anxiety intensity'}
MODULE_LABELS = {'DEMO_L': 'Demographics', 'SLQ_L': 'Sleep', 'PAQ_L': 'Physical activity', 'DR1TOT_L': 'Dietary intake', 'BMX_L': 'Body measurements', 'DPQ_L': 'Depression', 'HUQ_L': 'General health', 'FNQ_L': 'Anxiety', 'OCQ_L': 'Occupation'}
CATEGORY_LABELS = {
    "RIAGENDR": {"1": "Male", "2": "Female"},
    "RIDRETH3": {"1": "Mexican American", "2": "Other Hispanic", "3": "Non-Hispanic White",
                 "4": "Non-Hispanic Black", "6": "Non-Hispanic Asian", "7": "Other / multiracial"},
    "DMDEDUC2": {"1": "Below grade 9", "2": "Grades 9–11", "3": "High school / GED", "4": "Some college / AA", "5": "College graduate"},
    "DMDMARTZ": {"1": "Married / partner", "2": "Previously married", "3": "Never married"},
    "DMDBORN4": {"1": "United States", "2": "Elsewhere"},
}

CSS = """
<style>
.stApp, [data-testid="stAppViewContainer"] { background: #F8FAFC; color: #0F172A; }
html, body, [data-testid="stAppViewContainer"] {
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}
[data-testid="stMainBlockContainer"] { padding-top: 1.5rem; padding-bottom: 2rem; }
a.header-anchor, [data-testid="stHeaderActionElements"],
[data-testid="stMainMenu"], #MainMenu, [data-testid="stAppDeployButton"], footer { display: none !important; }
[data-testid="stHeader"] { background: #F8FAFC; height: 1.5rem; min-height: 1.5rem; }
h1, h2, h3, h4 { color: #0F172A !important; letter-spacing: -0.025em; }
h1 { font-size: 2rem !important; font-weight: 750 !important; padding-top: 0 !important; }
h3 { font-size: 1.05rem !important; font-weight: 650 !important; }
[class*="st-key-card_"] {
    border-color: #E2E8F0 !important; border-radius: 10px !important;
    background: #FFFFFF; box-shadow: 0 1px 3px rgba(15,23,42,0.025);
}
[data-testid="stMetricValue"] { color: #0F172A; font-size: 1.9rem; font-weight: 700; }
[data-testid="stMetricLabel"] { color: #334155; font-size: 0.8rem; }
/* Streamlit wraps keyed containers. Stick the outer wrapper so the whole page bounds it. */
div:has(> .st-key-section_nav) {
    position: sticky; top: 1.5rem; z-index: 15;
    background: #FFFFFF; border-bottom: 1px solid #E2E8F0;
    box-shadow: 0 6px 16px rgba(15,23,42,.05);
}
.st-key-section_nav { container: navigation / inline-size; flex-wrap: nowrap; }
.st-key-section_nav > div:has(> .st-key-nav_links) { min-width: 0; flex: 1 1 0; }
/* Match the API slot on the left so the four links center on the entire bar.
   Give that space back first when the links need the width. */
.st-key-section_nav > .st-key-api_status {
    flex: 0 0 var(--api-slot, 3.75rem); align-items: center; justify-content: center;
}
.st-key-nav_links { padding-inline-start: clamp(0px, 100cqi - 19rem, var(--api-slot, 3.75rem)); }
.st-key-section_nav nav {
    display: flex; justify-content: safe center; gap: .5rem; padding: .55rem;
    overflow-x: auto; white-space: nowrap;
}
.st-key-section_nav nav a {
    padding: .5rem 1rem; border-radius: 8px; color: #334155;
    font-size: .875rem; line-height: 1.5; font-weight: 650; text-decoration: none;
}
.st-key-section_nav nav a:hover, .st-key-section_nav nav a:focus-visible {
    color: #115E59; background: #CCFBF1;
}
.st-key-section_nav nav a:focus-visible { outline: 2px solid #0F766E; }
.st-key-section_nav nav a[aria-disabled] { color: #64748B; background: none; }
.st-key-api_status button::before {
    content: ""; flex: 0 0 .625rem; height: .625rem; margin-right: .2rem;
    border-radius: 50%; background: #16A34A; box-shadow: 0 0 0 3px #DCFCE7;
}
.st-key-section_nav:has(nav[data-offline]) .st-key-api_status button::before {
    background: #DC2626; box-shadow: 0 0 0 3px #FEE2E2;
}
/* Keep the connection control in view when the analysis sections are unavailable. */
.st-key-connection_error { min-height: calc(100svh - 6rem); }
[class*="st-key-section_"] h2[id] { scroll-margin-top: 6rem; font-size: 1.45rem; }
@media (prefers-reduced-motion: no-preference) {
    .stMain:has(.st-key-section_nav) { scroll-behavior: smooth; }
}
@container navigation (max-width: 34rem) {
    .st-key-section_nav > div { --api-slot: 3.25rem; }
    .st-key-section_nav nav { gap: .24rem; padding: .55rem .125rem; }
    .st-key-section_nav nav a { padding: .5rem clamp(0px, 4cqi - .92rem, .25rem); font-size: clamp(.72rem, 3.3cqi, .82rem); }
}
@container navigation (max-width: 22rem) {
    .st-key-section_nav > div { --api-slot: 2.25rem; }
    .st-key-nav_links { padding-inline-start: clamp(0px, 100cqi - 17.75rem, var(--api-slot)); }
    /* Keep the button name available to assistive technology beside the dot and chevron. */
    .st-key-api_status button p {
        position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%);
    }
}
@media (max-width: 22rem) {
    /* Use the phone's page gutters for the bar only. */
    div:has(> .st-key-section_nav) {
        margin-inline: -1rem; width: calc(100% + 2rem); max-width: none;
    }
}
[data-testid="stButton"] button { border-radius: 8px; }
.status-badge { display: inline-flex; align-items: center; gap: .45rem; border-radius: 999px;
    padding: .4rem .8rem; font-size: .8rem; font-weight: 650; line-height: 1.3; }
.status-badge.ready { color: #0F766E; background: #CCFBF1; }
.status-badge.live { color: #334155; background: #E2E8F0; }
.status-badge.offline { color: #BE123C; background: #FFE4E6; }
.status-dot { width: .4rem; height: .4rem; border-radius: 50%; background: currentColor; }
/* Let the title wrap before moving the status to its own right-aligned line. */
.st-key-cluster_heading > .stElementContainer { flex-basis: min-content; }
.st-key-cluster_heading > :last-child { margin-inline-start: auto; }
.st-key-card_reg_spec .katex-display { margin: .2rem 0 .55rem; }
.st-key-card_reg_spec p { text-wrap: pretty; }
[class*="st-key-card_exploratory_"] h3 {
    font-size: .92rem !important; padding-top: 0 !important; text-wrap: balance;
}
[class*="st-key-card_exploratory_"] p { text-wrap: balance; }
.st-key-reg_panel { container: regression / inline-size; }
.st-key-reg_metrics .stMetric > div { display: grid; justify-items: center; }
.st-key-card_reg_controls {
    container: controls / inline-size;
    padding-inline: clamp(1rem, 2.5cqi, 2rem);
    padding-block: 1.75rem 1rem;
    row-gap: clamp(.875rem, 1.5cqi, 1.25rem);
}
.st-key-threshold .stSlider > label { width: fit-content; gap: .375rem; }
/* Reserve the same label column for both tracks, including the cutoff help button. */
@container controls (min-width: 26rem) {
    .st-key-card_reg_controls .stHorizontalBlock {
        position: relative; inset-inline-start: clamp(.25rem, 1cqi, .5rem);
    }
    .st-key-card_reg_controls .st-key-diet { margin-inline: auto; }
    .st-key-card_reg_controls .stSlider > label { width: fit-content; justify-self: center; }
    .st-key-card_reg_controls .stSlider {
        position: relative; inset-inline-end: clamp(.375rem, 1.25cqi, .75rem);
        display: grid; grid-template-columns: clamp(7rem, 18cqi, 10rem) minmax(0, 1fr);
        align-items: center; column-gap: clamp(1.125rem, 2.5cqi, 1.625rem); min-height: 4.5rem;
    }
}
@container regression (max-width: 44rem) {
    .st-key-reg_panel .stColumn:has(.st-key-card_reg_controls, .st-key-reg_metrics) {
        min-width: 100%;
    }
}
@container controls (width < 26rem) {
    .st-key-card_reg_controls .stColumn { min-width: 100%; }
}
.mnar-pin {
    position: absolute; z-index: 5; width: 24px; transform: translateX(-50%);
    cursor: grab; touch-action: none; user-select: none; border-radius: 12px;
}
.mnar-pin::before, .mnar-pin::after { content: ""; position: absolute; left: 50%; transform: translateX(-50%); }
.mnar-pin::before { top: 17px; height: 19px; width: 2px; background: #334155; }
.mnar-pin::after {
    top: 3px; width: 19px; height: 19px; border: 1px solid #BE123C; border-radius: 50%;
    background: radial-gradient(circle at 32% 27%, #FFE4E6 1%, #FB7185 22%, #E11D48 60%, #9F1239);
    box-shadow: 0 2px 4px #0F172A33;
}
.mnar-pin:hover::after, .mnar-pin:focus-visible::after, .mnar-pin.dragging::after {
    box-shadow: 0 0 0 5px #FB718530, 0 2px 4px #0F172A33;
}
.mnar-pin.dragging { cursor: grabbing; }
.mnar-pin span {
    position: absolute; left: 27px; top: 3px; white-space: nowrap;
    color: #334155; font: 600 13px/20px Inter, sans-serif;
}
.mnar-pin[aria-valuenow="4"] span { left: auto; right: 27px; }
@media (max-width: 900px) {
    h1 { font-size: 1.6rem !important; }
    [data-testid="stMetricValue"] { font-size: 1.6rem; }
}
</style>
"""


# Native anchors handle the jump. While charts load, correct only changes
# to the reachable destination, never the intermediate smooth-scroll positions.
SECTION_NAV_JS = """
export default function({parentElement}) {
    const nav = parentElement.querySelector("nav");
    const main = parentElement.closest("main");
    const content = main?.querySelector(".stMainBlockContainer");
    if (!nav || !content) return;
    nav.disposeNavigation?.();
    let cancel = () => {};
    nav.onclick = event => {
        const link = event.target.closest("a");
        if (!link || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        cancel();
        const id = link.hash.slice(1);
        const destination = () => {
            const heading = document.getElementById(id);
            if (!heading) return null;
            const margin = parseFloat(getComputedStyle(heading).scrollMarginTop) || 0;
            const top = heading.getBoundingClientRect().top - main.getBoundingClientRect().top;
            return Math.round(Math.min(main.scrollTop + top - margin, main.scrollHeight - main.clientHeight));
        };
        let last = destination();
        // A premature hash would trigger a late jump even after manual scrolling.
        if (last === null) event.preventDefault();
        let timer;
        const observer = new ResizeObserver(() => {
            clearTimeout(timer);
            timer = setTimeout(() => {
                const next = destination();
                if (next === null || (last !== null && Math.abs(next - last) < 2)) return;
                if (last === null && location.hash !== link.hash) location.hash = link.hash;
                else document.getElementById(id).scrollIntoView({block: "start"});
                last = next;
            }, 180);
        });
        observer.observe(content);
        const inputs = new AbortController();
        const limit = setTimeout(() => cancel(), 10000);
        cancel = () => {
            clearTimeout(timer);
            clearTimeout(limit);
            observer.disconnect();
            inputs.abort();
        };
        window.addEventListener("hashchange", () => {
            if (location.hash !== link.hash) cancel();
        }, {signal: inputs.signal});
        for (const type of ["wheel", "touchstart", "pointerdown", "keydown"]) {
            window.addEventListener(type, cancel, {capture: true, passive: true, signal: inputs.signal});
        }
    };
    nav.disposeNavigation = () => {
        cancel();
        nav.onclick = null;
    };
    return nav.disposeNavigation;
}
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


def request_api(base, route, *, params=None):
    try:
        response = httpx.request("GET", f"{base}{route}", params=params,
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
    return request_api(base, route, params=params)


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


def format_p(value):
    if value is None or pd.isna(value) or not math.isfinite(float(value)):
        return "—"
    value = float(value)
    return f"{value:.1e}" if value < .001 else f"{value:.3f}" if value < .01 else f"{value:.2f}"


def format_count(value):
    return "—" if value is None or pd.isna(value) else f"{value:,.0f}"


def format_profile_cell(value):
    if not isinstance(value, str):
        return value
    return re.sub(r"(?<![\d.])(\d{4,})(?![\d.])", lambda match: f"{int(match.group(1)):,}", value)


def format_number(value):
    return "—" if value is None or pd.isna(value) else f"{value:,.2f}"


def format_percent(value):
    return "—" if value is None or pd.isna(value) else f"{value:.1f}%"


def variable_label(code):
    code = str(code)
    if code in LABELS:
        return LABELS[code]
    for separator in ("[", "="):
        if separator in code:
            base, level = code.split(separator, 1)
            level = level.rstrip("]").removesuffix(".0")
            name = VARIABLE_LABELS.get(base, base.replace("_", " ").capitalize())
            return f"{name} · {CATEGORY_LABELS.get(base, {}).get(level, level)}"
    return VARIABLE_LABELS.get(code, code.replace("_", " ").capitalize())


def display_name(code):
    return f"{variable_label(code)} ({code})" if code != "Participants" else "Participants"


def hover_name(code):
    return (f"<b>{escape(display_name(code))}</b><br>"
            f"<span style='color:#64748B'>Variable: {escape(str(code))}</span>")


def styled_table(table, *, variable_columns=(), p_columns=(), count_columns=(), number_columns=(),
                 effect_columns=None, percent_columns=()):
    """Retain numeric data for sorting/testing; format only the rendered cells."""
    table = table.copy()
    for column in variable_columns:
        if column in table:
            table[column] = table[column].map(display_name)
    formats = {c: format_p for c in p_columns if c in table}
    formats.update({c: format_count for c in count_columns if c in table})
    formats.update({c: format_number for c in number_columns if c in table})
    formats.update({c: format_percent for c in percent_columns if c in table})
    if effect_columns:
        estimate, lower, upper = effect_columns
        table["OR (95% CI)"] = table.apply(lambda r: f"{format_number(r[estimate])} "
            f"({format_number(r[lower])}–{format_number(r[upper])})", axis=1)
    def significant(row):
        # Prefer BH q-values; never override a nonsignificant q with an unadjusted p.
        q_columns = [c for c in p_columns if "q" in c.lower() and c in row]
        candidates = q_columns[:1] or [c for c in p_columns if c in row][:1]
        valid = [row[c] for c in candidates if pd.notna(row[c])]
        tint = "background-color: #E7F3EF; color: #12372F" if valid and min(valid) < .05 else ""
        return [tint] * len(row)
    for column in ("N_per_imputation", "events_per_imputation"):
        if column in table:
            formats[column] = lambda values: ", ".join(format_count(v) for v in values)
    return table.style.format(formats, na_rep="—").apply(significant, axis=1)


def coefficient_table(rows):
    data = frame(rows)
    table = pd.DataFrame({
        "Variable": data.term.map(display_name),
        "OR (95% CI)": [
            "Reference" if r.is_reference else
            f"{format_number(r.OR)} ({format_number(r.CI_low)}–{format_number(r.CI_high)})"
            for r in data.itertuples()
        ],
        "p-value": data.p_value,
        "FMI (%)": data.FMI * 100,
        "Log OR": data.log_OR, "SE": data.SE,
        "N": data.N, "Imputations": data.m,
    })
    return styled_table(table, p_columns=["p-value"], percent_columns=["FMI (%)"],
                        number_columns=["Log OR", "SE"], count_columns=["N", "Imputations"])


def takeaway(text):
    st.markdown(text)


def core_frame(rows):
    data = frame(rows)
    if data.empty or "core_exposure" not in data:
        return pd.DataFrame()
    data = data.loc[data.core_exposure.eq(True)].copy()
    data["label"] = data.term.map(variable_label)
    return data


def badge(text, variant="ready"):
    st.markdown(f'<span class="status-badge {variant}"><span class="status-dot"></span>'
                f'{escape(text)}</span>', unsafe_allow_html=True)


def metric_cards(items):
    for column, (label, value) in zip(st.columns(len(items), gap="small"), items):
        with column, st.container(border=True, key=f"card_metric_{label}"):
            st.metric(label, value)


def style_chart(fig, height=500):
    fig.update_layout(template="plotly_white", height=height, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Inter, Arial, sans-serif", color=SLATE, size=12),
                      margin=dict(l=15, r=20, t=40, b=55), legend_title_text="",
                      hoverlabel=dict(bgcolor="#FFFFFF", bordercolor="#E2E8F0", font=dict(color="#1E293B", size=12)))
    fig.update_xaxes(gridcolor=GRID, zeroline=False, automargin=True, fixedrange=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True, fixedrange=True)
    return fig


def accessible_name(element, text):
    # Older supported Streamlit releases do not accept alt on data displays.
    return {"alt": text} if "alt" in signature(element).parameters else {}


def render_table(table, alt):
    st.dataframe(table, hide_index=True, width="stretch", **accessible_name(st.dataframe, alt))


def render_chart(fig, key, alt, *, scatter=False):
    fig.update_xaxes(fixedrange=not scatter)
    fig.update_yaxes(fixedrange=not scatter)
    st.plotly_chart(fig, width="stretch", theme=None, key=key, **accessible_name(st.plotly_chart, alt),
                    config={"displayModeBar": False, "scrollZoom": False})


def add_forest_trace(fig, data, *, name, color, row=None, col=None, showlegend=True,
                     positions=None, symbol="circle"):
    trace = go.Scatter(
        x=data.OR.tolist(), y=data.label if positions is None else positions,
        mode="markers", name=name, showlegend=showlegend,
        marker=dict(color=color, symbol=symbol, size=9, line=dict(color="white", width=1)),
        error_x=dict(type="data", symmetric=False, array=(data.CI_high - data.OR).tolist(),
                     arrayminus=(data.OR - data.CI_low).tolist(), color=color, thickness=1.6, width=3),
        customdata=[[hover_name(r["term"]), format_number(r["CI_low"]), format_number(r["CI_high"]),
                     format_p(r["p_value"]), format_percent(100 * r["FMI"] if pd.notna(r["FMI"]) else None)]
                    for r in data.to_dict("records")],
        hovertemplate=HOVER.replace("<extra></extra>", "<extra>%{fullData.name}</extra>")
        if positions is not None else HOVER)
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


def forest_axis(fig, data):
    fig.add_vline(x=1, line_dash="dash", line_color=BLUE_GRAY)
    # Plotly annotations use log10 coordinates on logarithmic axes.
    fig.add_annotation(x=0, y=1, xref="x", yref="paper", text="OR = 1.0",
                       showarrow=False, xanchor="left", yanchor="bottom", font_color=SLATE)
    fig.update_xaxes(type="log", title="Adjusted Odds Ratio (95% CI)",
                     tickmode="array", tickvals=odds_ratio_ticks(data), tickformat=".2f")


def forest_plot(data):
    fig = go.Figure()
    directional_traces(fig, data)
    forest_axis(fig, data)
    fig.update_yaxes(categoryorder="array", categoryarray=data.label.tolist(), autorange="reversed", title=None)
    fig.update_layout(legend=dict(orientation="h", y=-0.18, x=0))
    return style_chart(fig, max(460, len(data) * 34 + 100))


def model_specification(params, payload, adjusted):
    m = payload["results"][0]["m"]
    outcome = {
        "phq9": f"PHQ-9 total score ≥ {params['phq9_threshold']}",
        "general_health": "Self-rated general health = Fair or Poor",
        "anxiety": "Anxiety frequency = Daily or Weekly",
        "obesity": "Obesity = BMI ≥ 30 kg/m²",
    }[params["outcome"]]
    groups = set(adjusted.term_group)
    covariate_rows = [
        [("RIDAGEYR_per10", "Age per 10 yrs"), ("RIAGENDR", "Gender"), ("RIDRETH3", "Race/Ethnicity")],
        [("DMDEDUC2", "Education"), ("DMDMARTZ", "Marital Status")],
        [("INDFMPIR", "Income-to-Poverty Ratio")],
    ]
    lines = [" · ".join(name for code, name in row if code in groups) for row in covariate_rows]
    if params["gender"] != "all":
        lines.append("*Gender excluded (stratified)*")
    if "sugar_kcal_pct_per10" in groups:
        lines.append("Total sugars (% kcal) per 10 percentage points")
    if "fiber_per_1000kcal_per5" in groups:
        lines.append("Dietary fiber density per 5 g/1,000 kcal")

    with st.container(border=True, key="card_reg_spec", gap="xsmall"):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.subheader("Model Specification & Analytical Framework", width="content")
            with st.container(width="content"):
                if payload["mode"] == "precomputed":
                    badge(f"Precomputed (Model {payload['model']})")
                else:
                    badge("Live Rubin-Pooled", "live")
        st.markdown("**Multivariable Logistic Regression** · **Rubin's Rules** combine log odds ratios "
                    f"and their uncertainty across imputations (**m = {m}**).")
        st.latex(r"\operatorname{logit}\,P(Y=1) = \beta_0 + \boldsymbol{\beta}_{\mathrm{lifestyle}}^{\mathsf{T}}"
                 r"X_{\mathrm{lifestyle}} + \boldsymbol{\gamma}^{\mathsf{T}}Z_{\mathrm{covariates}}")
        definition, references, controls = st.columns([1, 1, 1.25], gap="medium")
        cohort = f"Age {params['age_min']}–{params['age_max']} · Gender: {GENDERS[params['gender']]}"
        if params["include_diet"]:
            cohort += "  \nValid day-one dietary recall with positive energy intake."
        definition.markdown(f"**Outcome Definition (Y = 1)**  \n{outcome}  \n{cohort}")
        references.markdown("**Reference Categories**  \nSleep: 7–9 h  \nWork: Full-time 35–45 h  \n"
                            "Activity: <150 min/wk")
        controls.markdown("**Adjusted Covariates (Z)**  \n" + "  \n".join(filter(None, lines)))


def comparison_forest(models, threshold):
    # Join on the coefficient code. API row order can differ across models.
    labels = {"phq9": f"Depression (PHQ-9 ≥ {threshold})",
              "general_health": "Fair / Poor General Health",
              "anxiety": "Frequent Anxiety (Daily / Weekly)",
              "obesity": "Obesity (BMI ≥ 30)"}
    frames = {key: core_frame(models[key]["results"]) for key in labels}
    terms = frames["phq9"].get("term", pd.Series(dtype=str)).tolist()
    if len(set(terms)) != 7 or any(len(df) != 7 or set(df.term) != set(terms) for df in frames.values()):
        st.warning("The four models do not share all seven exposure estimates. Comparison unavailable.")
        return
    fig = go.Figure()
    higher, lower = set(terms), set(terms)
    styles = [(-.30, "#4F46B5", "circle"), (-.10, "#0F857B", "diamond"),
              (.10, "#C2410C", "square"), (.30, "#A21CAF", "triangle-up")]
    for (key, label), (offset, color, symbol) in zip(labels.items(), styles):
        data = frames[key].set_index("term", drop=False).loc[terms]
        significant = data.p_value.lt(.05)
        higher.intersection_update(data.index[significant & data.OR.gt(1)])
        lower.intersection_update(data.index[significant & data.OR.lt(1)])
        add_forest_trace(fig, data, name=label, color=color, symbol=symbol,
                         positions=[i + offset for i in range(len(terms))])
    takeaway(f"**{len(higher)}** exposure terms are associated with higher odds and **{len(lower)}** with lower odds "
             "across all four outcomes (p < 0.05 in each model).")
    forest_axis(fig, pd.concat(frames.values()))
    fig.update_yaxes(tickmode="array", tickvals=list(range(len(terms))),
                     ticktext=[variable_label(term) for term in terms], range=[len(terms) - .5, -.5],
                     title=None, showgrid=False)
    for i in range(0, len(terms), 2):
        fig.add_hrect(y0=i - .5, y1=i + .5, fillcolor="rgba(100,116,139,0.055)", line_width=0, layer="below")
    fig.update_layout(legend=dict(orientation="h", x=.5, xanchor="center", y=-.11, yanchor="top"))
    render_chart(style_chart(fig, 650), "reg_cross_outcome",
                 "Lifestyle odds ratios and confidence intervals across the four health outcomes")


def cross_outcome_card(base, selected, payload, queries, threshold):
    with st.container(border=True, key="card_reg_comparison"):
        st.subheader("Cross-Outcome Comparison (All 4 Health Outcomes)")
        models = {selected: payload}
        for key, params in queries.items():
            if key == selected:
                continue
            try:
                models[key] = cached_get(base, "/analysis1/regression", params)
            except APIError as exc:
                st.warning(f"Comparison unavailable for {OUTCOMES[key]}. {exc}")
                return
            if not models[key]["results"]:
                st.warning(f"No estimates available for {OUTCOMES[key]}. Comparison unavailable.")
                return
        comparison_forest(models, threshold)


def regression_section(base, *, show_details):
    with st.container(key="reg_panel"):
        controls, summary = st.columns([72, 28])
    with controls, st.container(border=True, key="card_reg_controls", height="stretch", vertical_alignment="center"):
        outcome_col, gender_col, diet_col = st.columns([1.8, 1.05, 1.15], gap="xsmall", vertical_alignment="bottom")
        outcome = outcome_col.selectbox("Health Outcome", list(OUTCOMES), format_func=OUTCOMES.get, key="outcome")
        gender = gender_col.selectbox("Gender", list(GENDERS), format_func=GENDERS.get, key="reg_gender")
        diet = diet_col.checkbox("Include Diet Covariates", key="diet", wrap=True)
        threshold = st.slider(
            "PHQ-9 Cutoff", 5, 15, 10, disabled=outcome != "phq9", key="threshold",
            help="The nine-item Patient Health Questionnaire (PHQ-9) screens for depressive symptoms "
                 "over the past two weeks. Scores range from 0 to 27. For the depression outcome, "
                 "a score at or above the cutoff counts as a positive screen.",
        )
        age_min, age_max = st.slider("Age Range", 20, 80, (20, 80), key="ages")
    queries = {
        key: dict(outcome=key, phq9_threshold=threshold if key == "phq9" else 10,
                  include_diet=diet, age_min=age_min, age_max=age_max, gender=gender)
        for key in OUTCOMES
    }
    payload = load_data(base, "/analysis1/regression", **queries[outcome])
    if payload is None:
        return
    rows = payload["results"]
    if not rows:
        st.info("No coefficients are available for this model.")
        return
    first, events = rows[0], rows[0]["events_per_imputation"]
    with summary, st.container(key="reg_metrics", gap="xsmall", height="stretch"):
        for label, value in [
            ("Analytic N", f"{first['N']:,.0f}"),
            ("Mean Events", f"{sum(events) / len(events):,.1f}" if events else "-"),
            (f"Imputations (m={first['m']})", str(first["m"])),
        ]:
            with st.container(border=True, key=f"card_metric_{label}", height="stretch", vertical_alignment="center"):
                st.metric(label, value)
    data = frame(rows)
    adjusted = data.loc[~data.core_exposure & ~data.is_reference & data.term.ne("Intercept")].copy()
    adjusted["label"] = adjusted.term.map(variable_label)
    model_specification(queries[outcome], payload, adjusted)
    if payload["omitted_terms"]:
        st.warning("Omitted Terms: " + "; ".join(payload["omitted_terms"]))
    with st.container(border=True, key="card_reg_forest"):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.subheader("Lifestyle Associations", width="content")
            mode = st.radio("Forest plot view", ["Core Lifestyle Exposures (7)", "Adjusted Covariates"],
                            horizontal=True, label_visibility="collapsed", key="reg_view")
        show_adjusted = mode == "Adjusted Covariates"
        estimates = adjusted if show_adjusted else core_frame(rows)
        if estimates.empty:
            st.info("No estimates are available for this view.")
        else:
            kind = "adjustment terms" if show_adjusted else "core terms"
            takeaway(f"**{int(estimates.p_value.lt(.05).sum())} of {len(estimates)} {kind}** "
                     "have p < 0.05 in the selected model.")
            if show_adjusted:
                references = data.loc[data.is_reference & data.term_group.isin(adjusted.term_group), "term"]
                st.markdown("**Reference groups** · " + " · ".join(
                    variable_label(term).split(" · ")[-1] for term in references))
            render_chart(forest_plot(estimates), "reg_forest",
                         "Odds ratios and confidence intervals for the selected regression terms")
    cross_outcome_card(base, outcome, payload, queries, threshold)
    if not show_details:
        return
    with st.expander("Full Coefficient Table"):
        render_table(coefficient_table(rows), "Model coefficients, odds ratios and imputation uncertainty")
        if outcome != "obesity" and st.checkbox("Compare with BMI-adjusted sensitivity model", key="reg_bmi_check"):
            sensitivity = load_data(base, "/analysis1/regression", **queries[outcome], adjust_bmi=True)
            if sensitivity and sensitivity["results"]:
                st.markdown("**BMI sensitivity** · Same filters, with BMI categories added (reference 18.5 to <25 kg/m²).")
                columns = {}
                for label, estimates in [("Primary", rows), ("BMI-adjusted", sensitivity["results"])]:
                    core = core_frame(estimates).set_index("term")
                    columns[f"{label} OR (95% CI)"] = core.apply(
                        lambda r: f"{r.OR:.2f} ({r.CI_low:.2f}–{r.CI_high:.2f})", axis=1)
                    columns[f"{label} p-value"] = core.p_value
                paired = pd.DataFrame(columns).rename_axis("Exposure").reset_index()
                render_table(styled_table(paired, variable_columns=["Exposure"],
                                          p_columns=["Primary p-value", "BMI-adjusted p-value"]),
                             "Primary and BMI-adjusted estimates for each lifestyle exposure")


def sensitivity_plot(data, settings):
    fig = make_subplots(rows=1, cols=len(settings), shared_yaxes=True,
                        subplot_titles=[SETTINGS.get(s, s) for s in settings], horizontal_spacing=0.035)
    terms = data.drop_duplicates("term").label.tolist()
    lower, upper = data.CI_low.min(), data.CI_high.max()
    log_range = [math.log10(min(lower, 1)) - 0.08, math.log10(max(upper, 1)) + 0.08]
    for col, setting in enumerate(settings, 1):
        directional_traces(fig, data.loc[data.setting.eq(setting)], row=1, col=col, showlegend=False)
        fig.add_vline(x=1, line_dash="dash", line_color=BLUE_GRAY, row=1, col=col)
        fig.update_xaxes(type="log", range=log_range, title="OR", tickmode="array",
                         tickvals=odds_ratio_ticks(data), tickformat=".2f", row=1, col=col)
        fig.update_yaxes(categoryorder="array", categoryarray=terms, autorange="reversed", row=1, col=col)
    fig.update_annotations(font=dict(size=12, color=INK))
    return style_chart(fig, 460)


# Plotly selection exposes points, but not pointer drags. This small, local
# enhancement moves the existing SVG line and sends only the released shift.
MNAR_PIN_JS = """
export default function({parentElement, data, setTriggerValue}) {
    const card = parentElement.closest(".st-key-card_mnar");
    if (!card) return;
    // Streamlit can update the component in place without unmounting it.
    // Release the previous overlay and its observers before binding again.
    card.disposeMnarPin?.();
    const pin = document.createElement("div");
    pin.className = "mnar-pin";
    pin.tabIndex = 0;
    pin.setAttribute("role", "slider");
    pin.setAttribute("aria-label", "MNAR delta pin");
    pin.setAttribute("aria-valuemin", "-4");
    pin.setAttribute("aria-valuemax", "4");
    const label = document.createElement("span");
    pin.append(label);
    let line, step, origin, pointer, grabX, start, frame;
    let value = data.delta;
    const clamp = x => Math.min(4, Math.max(-4, x));

    function move(x) {
        value = clamp(x);
        const offset = (value - data.delta) * step;
        line.style.transform = "translateX(" + offset + "px)";
        pin.style.left = (origin + offset) + "px";
        const snap = Math.round(value);
        const text = "δ = " + (snap > 0 ? "+" : "") + snap;
        if (label.textContent !== text) label.textContent = text;
        pin.setAttribute("aria-valuenow", snap);
    }
    function align() {
        if (!parentElement.isConnected) return dispose();
        const host = card.querySelector(".js-plotly-plot .svg-container");
        const plot = host?.querySelector(".nsewdrag");
        if (!plot || !plot.getBoundingClientRect().width) return;
        const vline = [...host.querySelectorAll(".shapelayer path")].find(path => {
            const b = path.getBBox();
            return b.width < 1 && b.height > 1;
        });
        if (!vline) return;
        line = vline;
        const box = plot.getBoundingClientRect(), bounds = host.getBoundingClientRect();
        // The fixed x-axis spans [-4.5, 4.5], leaving half a step at each end.
        step = box.width / 9;
        origin = box.left - bounds.left + (data.delta + 4.5) * step;
        pin.style.top = (box.top - bounds.top - 34) + "px";
        pin.style.height = (box.height + 34) + "px";
        if (pin.parentElement !== host) host.append(pin);
        move(value);
    }
    function schedule() {
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(align);
    }
    function commit(x) {
        move(Math.round(clamp(x)));
        if (value !== data.delta) setTriggerValue("shift", value);
    }
    pin.onpointerdown = e => {
        if (e.button !== 0 || pointer != null) return;
        e.preventDefault();
        pointer = e.pointerId;
        start = value;
        grabX = e.clientX;
        pin.setPointerCapture(pointer);
        pin.classList.add("dragging");
    };
    pin.onpointermove = e => {
        if (pointer === e.pointerId) move(start + (e.clientX - grabX) / step);
    };
    pin.onpointerup = e => {
        if (pointer !== e.pointerId) return;
        pointer = null;
        pin.classList.remove("dragging");
        commit(start + (e.clientX - grabX) / step);
    };
    pin.onlostpointercapture = pin.onpointercancel = e => {
        if (pointer !== e.pointerId) return;
        pointer = null;
        pin.classList.remove("dragging");
        move(start);
    };
    pin.onkeydown = e => {
        const next = {ArrowLeft: value - 1, ArrowRight: value + 1, Home: -4, End: 4};
        if (!Object.hasOwn(next, e.key)) return;
        e.preventDefault();
        commit(next[e.key]);
    };
    const resize = new ResizeObserver(schedule);
    resize.observe(card);
    const redraw = new MutationObserver(schedule);
    redraw.observe(card, {subtree: true, childList: true});
    function dispose() {
        if (card.disposeMnarPin !== dispose) return;
        delete card.disposeMnarPin;
        resize.disconnect();
        redraw.disconnect();
        cancelAnimationFrame(frame);
        pin.remove();
        if (line) line.style.transform = "";
    }
    card.disposeMnarPin = dispose;
    schedule();
    return dispose;
}
"""


def selected_mnar_delta():
    state = st.session_state
    # A release is a one-shot event, so a later point click can take over.
    x = state.get("mnar_pin", {}).get("shift")
    if x is None:
        points = state.get("mnar_curve", {}).get("selection", {}).get("points", [])
        if points:
            x = points[-1].get("x")
    if isinstance(x, (int, float)) and math.isfinite(x):
        state["mnar_delta"] = max(-4, min(4, round(x)))
    return state.setdefault("mnar_delta", 0)


def set_all_exposures(keys):
    for key in keys:
        st.session_state[key] = st.session_state["mnar_select_all"]


def sync_exposure_selection(keys):
    st.session_state["mnar_select_all"] = all(st.session_state[key] for key in keys)


def exposure_picker(terms):
    keys = {term: f"mnar_term_{term}" for term in terms}
    widget_keys = tuple(keys.values())
    for key in widget_keys:
        st.session_state.setdefault(key, True)
    st.session_state.setdefault("mnar_select_all", True)
    with st.popover("Exposure Terms"):
        st.checkbox("Select all", key="mnar_select_all",
                    on_change=set_all_exposures, args=(widget_keys,))
        return [term for term, key in keys.items()
                if st.checkbox(variable_label(term), key=key,
                               on_change=sync_exposure_selection, args=(widget_keys,))]


def sensitivity_section(base, *, show_details):
    delta = selected_mnar_delta()
    comparison_card = st.container(border=True, key="card_comparisons")
    with comparison_card:
        st.subheader("Sensitivity Comparison")
        selected = st.selectbox("Analysis Setting", ["all", *SETTINGS],
                               format_func=lambda x: "All Settings" if x == "all" else SETTINGS[x], key="setting")
    params = {"mnar_delta": delta}
    if selected != "all":
        params["setting"] = selected
    payload = load_data(base, "/sensitivity/3a", **params)
    if payload is None:
        return
    with comparison_card:
        data = core_frame(payload["comparisons"])
        if data.empty:
            st.info("No estimates for this setting.")
        else:
            settings = [s for s in payload["available_settings"] if s in data.setting.unique()]
            stable = int(data.groupby("term").OR.apply(lambda values: values.gt(1).all() or values.lt(1).all()).sum())
            st.markdown("**Depression (PHQ-9 ≥ 10)** · Only the BMI-adjusted check adds BMI categories.")
            if len(settings) > 1:
                takeaway(f"**{stable} core terms retain the same direction** across {len(settings)} selected analysis settings.")
            render_chart(sensitivity_plot(data, settings), "sensitivity_forest",
                         "Depression odds ratios across the selected sensitivity settings")
    with st.container(border=True, key="card_mnar"):
        st.subheader("MNAR Tipping Points")
        st.markdown("Drag the pin or dashed line and release to snap to the nearest integer (−4 to +4). Click a point to jump there.")
        current = frame(payload["tipping_point"])
        curve = frame(payload["offset_curve"])
        if not curve.empty:
            terms = curve.term.unique().tolist()
            shown = exposure_picker(terms)
            if shown:
                curves = curve.loc[curve.term.isin(shown)].sort_values(["term", "delta"]).copy()
                curves["Exposure"] = curves.term.map(variable_label)
                curves["hover_name"] = curves.term.map(hover_name)
                curves["p_display"] = curves.p_value.map(format_p)
                fig = px.line(curves, x="delta", y="p_value", color="Exposure", markers=True,
                              color_discrete_map=dict(zip(map(variable_label, sorted(terms)), CURVE_COLORS)),
                              custom_data=["hover_name", "OR", "significance_flip", "p_display"])
                fig.update_traces(marker_size=8, hovertemplate="%{customdata[0]}<br>Shift: %{x:+d}<br>p-value: %{customdata[3]}"
                                  "<br>OR: %{customdata[1]:.2f}<br>Significance Flip: %{customdata[2]}<extra></extra>")
                fig.add_hline(y=0.05, line_dash="dash", line_color=CORAL,
                              annotation_text="α = 0.05", annotation_font_color=CORAL)
                fig.add_vline(x=delta, line_dash="dash", line_color=SLATE, line_width=1.6)
                fig.update_xaxes(dtick=1, range=[-4.5, 4.5], title="MNAR Shift (δ)")
                fig.update_yaxes(title="p-value", range=[-0.02, 1.02])
                fig.update_layout(clickmode="event+select", legend=dict(orientation="h", y=-0.24, font_size=11))
                st.plotly_chart(style_chart(fig, 520), key="mnar_curve", width="stretch", theme=None,
                                **accessible_name(st.plotly_chart, "Exposure p-values across MNAR shifts from −4 to +4"),
                                on_select="rerun", selection_mode=("points",),
                                config={"displayModeBar": False, "scrollZoom": False})
                pin = st.components.v2.component("mnar_delta_pin", js=MNAR_PIN_JS, isolate_styles=False)
                pin(key="mnar_pin", data={"delta": delta}, on_shift_change=lambda: None)
            else:
                st.info("Select an exposure term to display its trajectory.")
        if not current.empty:
            flips = int(current.significance_flip.eq(True).sum())
            shift_label = f"{delta:+d}" if delta else "0"
            takeaway(f"At **δ = {shift_label}**, **{flips} of {len(current)}** exposure terms change significance relative to δ = 0.")
            columns = {"term": "Exposure", "delta": "Shift", "OR": "OR", "CI_low": "CI Lower",
                       "CI_high": "CI Upper", "p_value": "p-value", "baseline_p_value": "Baseline p-value",
                       "significance_flip": "Significance Flip"}
            table = current.reindex(columns=list(columns)).rename(columns=columns)
            table["Exposure"] = table.Exposure.map(display_name)
            def highlight_flip(row):
                return ["background-color: #FFE4E6; color: #9F1239" if row["Significance Flip"] else ""] * len(row)
            render_table(styled_table(table, p_columns=["p-value", "Baseline p-value"],
                number_columns=["OR", "CI Lower", "CI Upper"], effect_columns=("OR", "CI Lower", "CI Upper")).apply(highlight_flip, axis=1),
                         "Odds ratios, p-values and significance changes at the selected MNAR shift")

    if show_details:
        with st.expander("Missingness Mechanism & Imputation Diagnostics"):
            missingness_diagnostics(base)


def missingness_diagnostics(base):
    payload = load_data(base, "/missingness", include_imputation_diag=True)
    if payload is None:
        return

    with st.container(border=True, key="card_mechanism"):
        st.subheader("Mechanism Tests")
        columns = {"variable": "Variable", "overall_lr_p": "LR p-value", "overall_bh_q": "BH q-value"}
        tests = frame(payload["mechanism_tests"], list(columns)).rename(columns=columns)
        if tests.empty:
            st.info("No mechanism tests available.")
        else:
            render_table(styled_table(tests, variable_columns=["Variable"], p_columns=["LR p-value", "BH q-value"]),
                         "Likelihood ratio tests and corrected q-values for missingness")

    with st.container(border=True, key="card_diagnostics"):
        st.subheader("Imputation Diagnostics")
        columns = {"variable": "Variable", "imputed_n": "Imputed N", "obs_mean": "Observed Mean",
                   "imp_mean_avg": "Imputed Mean", "obs_sd": "Observed SD", "imp_sd_avg": "Imputed SD",
                   "obs_median": "Observed Median", "imp_median_avg": "Imputed Median"}
        diagnostics = frame(payload["imputation_diagnostics"], list(columns)).rename(columns=columns)
        if diagnostics.empty:
            st.info("No imputation diagnostics available.")
        else:
            render_table(styled_table(diagnostics, variable_columns=["Variable"], count_columns=["Imputed N"],
                                      number_columns=list(columns.values())[2:]),
                         "Observed and imputed variable summaries")


CLUSTER_UNITS = {
    "sleep_avg_hrs": "h/day", "sleep_duration_diff": "h", "mvpa_min_wk": "min/week",
    "sedentary_hrs_day": "h/day", "work_hours_wk": "h/week", "energy_kcal": "kcal/day",
    "fiber_per_1000kcal": "g/1,000 kcal", "RIDAGEYR": "years", "DMDHHSIZ": "people",
    "BMI": "kg/m²", "phq9_score": "points",
}
ORDINAL_SCALES = {"DMDEDUC2": "1–5", "general_health": "1–5",
                  "anxiety_frequency": "0–4", "anxiety_intensity": "0–3"}


def cluster_summary(feature):
    """Use raw heatmap statistics, including proportions for one-hot indicators."""
    code = feature.variable
    if "=" in feature.feature:
        return f"Share in cluster {format_percent(100 * feature.mean)}"
    if code in ORDINAL_SCALES:
        return f"Median {feature.median:g} on a {ORDINAL_SCALES[code]} scale"
    if code.endswith("_kcal_pct"):
        return f"Mean {format_percent(feature.mean)} of energy"
    if code == "mvpa_min_wk":
        return f"Median {format_number(feature.median)} {CLUSTER_UNITS[code]}"
    return f"Mean {format_number(feature.mean)} {CLUSTER_UNITS.get(code, '')}".strip()


def exploratory_cluster_cards(clusters, heat):
    # Rank within each cluster using the same raw-scale z scores as the heatmap.
    # These describe the inputs, not their contributions to the weighted distance.
    ranked = heat.sort_values("standardized_mean", key=abs, ascending=False, kind="stable")
    highlights = ranked.groupby("cluster").head(2)
    # Balance the two rows for k = 5..8, avoiding a single card on the last row.
    width = len(clusters) if len(clusters) <= 4 else math.ceil(len(clusters) / 2)
    for start in range(0, len(clusters), width):
        row = clusters[start:start + width]
        for column, cluster in zip(st.columns(len(row)), row):
            cid = cluster["cluster_id"]
            with column, st.container(border=True, key=f"card_exploratory_{cid}", height="stretch", gap="xsmall"):
                st.subheader(f"Exploratory Cluster {cid} · {format_percent(cluster['cluster_share_pct'])}")
                for feature in highlights.loc[highlights.cluster.eq(cid)].itertuples():
                    name = VARIABLE_LABELS.get(feature.feature) or variable_label(feature.feature)
                    st.markdown(f"**{name} ({feature.standardized_mean:+.2f} SD)**  \n{cluster_summary(feature)}")


def clustering_section(base, *, show_details):
    with st.container(horizontal=True, vertical_alignment="center", gap="xsmall", key="cluster_heading"):
        st.subheader("Lifestyle Phenotype Clustering")
        status = st.container(width="content")
    modes = {"lifestyle": "Lifestyle only · 10 variables",
             "lifestyle_demo": "Lifestyle + demographics · 18 variables",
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
    with status:
        badge("Precomputed Clustering" if payload["execution_mode"] == "precomputed" else "Live Clustering", "live")
    metric = payload["metrics"]
    def number(value, digits=3):
        return f"{value:,.{digits}f}" if value is not None else "-"
    metric_cards([("Clustering N / Retained", f"{metric['n_samples']:,} / {number(metric['retention_pct'], 1)}%"),
                  ("Silhouette", number(metric["silhouette"])),
                  ("Calinski–Harabasz", number(metric["calinski_harabasz"], 1)),
                  ("Smallest Cluster", f"{metric['min_cluster_n'] / metric['n_samples']:.1%}")])
    heat = frame(payload["heatmap"])
    if (mode, k, weighting) == ("lifestyle", 3, "equal_feature"):
        for column, cluster in zip(st.columns(3), payload.get("clusters", [])):
            with column, st.container(border=True, key=f"card_cluster_{cluster['cluster_id']}"):
                st.subheader(f"Cluster {cluster['cluster_id']} · {cluster['cluster_share_pct']:.1f}%")
                st.markdown(f"**{cluster['label']}**")
                st.write(cluster["description"])
    else:
        if mode == "all":
            st.warning("Health variables contribute directly to clustering distances. Their between-cluster "
                       "differences are descriptive and cannot serve as independent validation evidence.")
        elif mode == "lifestyle_demo":
            st.warning("Demographic variables are clustering inputs; only excluded health variables receive external tests.")
        if payload.get("clusters") and not heat.empty:
            exploratory_cluster_cards(payload["clusters"], heat)
    with st.container(border=True, key="card_cluster_heatmap"):
        st.subheader("Feature Profiles · Raw-Scale Standardized Means")
        if not heat.empty:
            features = heat.feature.drop_duplicates().tolist()
            groups = sorted(heat.cluster.unique())
            lookup = {(r["feature"], r["cluster"]): r for r in payload["heatmap"]}
            z = [[lookup[(f, c)]["standardized_mean"] for c in groups] for f in features]
            custom = [[[lookup[(f, c)]["mean_sd"], lookup[(f, c)]["median_iqr"], hover_name(f)]
                       for c in groups] for f in features]
            fig = go.Figure(go.Heatmap(z=z, x=[f"Cluster {c}" for c in groups], y=[variable_label(f) for f in features],
                zmid=0, colorscale=[[0, TEAL], [.5, "#FFFFFF"], [1, CORAL]],
                customdata=custom, colorbar_title="Mean z",
                hovertemplate="%{customdata[2]}<br>%{x}<br>Mean z: %{z:.2f}<br>Mean ± SD: %{customdata[0]}"
                              "<br>Median (Q1–Q3): %{customdata[1]}<extra></extra>"))
            fig.update_yaxes(autorange="reversed")
            peak = heat.loc[heat.standardized_mean.abs().idxmax()]
            direction = "above" if peak.standardized_mean > 0 else "below"
            takeaway(f"**Cluster {int(peak.cluster)} shows the largest standardized departure in {variable_label(peak.variable).lower()}** "
                     f"({abs(peak.standardized_mean):.2f} SD {direction} the sample mean).")
            render_chart(style_chart(fig, max(430, len(features) * 25)), "cluster_heatmap",
                         "Standardized feature means by cluster relative to the sample")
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
            takeaway(f"**The first two components explain {sum(variance):.1%} of variance** in the clustering space.")
            render_chart(style_chart(fig), "cluster_pca",
                         "Participants and cluster centers on the first two principal components", scatter=True)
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
            external["value_display"] = external.apply(lambda row: format_percent(row["Value"])
                if row["variable"] == "general_health" else format_number(row["Value"]), axis=1)
            external["hover_name"] = external.variable.map(hover_name)
            external["p_display"] = external.p_value.map(format_p)
            external["q_display"] = external.bh_q_value.map(format_p)
            external["Cluster"] = external.cluster.map(lambda c: f"Cluster {c}")
            fig = px.bar(external, x="Cluster", y="Value", color="Cluster", facet_col="Measure", facet_col_wrap=3,
                color_discrete_sequence=CURVE_COLORS, custom_data=["hover_name", "observed_n", "test", "p_display", "q_display", "value_display"])
            fig.update_traces(hovertemplate="%{customdata[0]}<br>%{x}<br>Value: %{customdata[5]}"
                "<br>Observed N: %{customdata[1]:,}<br>Test: %{customdata[2]}<br>p-value: %{customdata[3]}"
                "<br>BH q-value: %{customdata[4]}<extra></extra>")
            fig.update_yaxes(matches=None, title=None, showticklabels=True)
            fig.update_xaxes(title=None)
            fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
            external_tests = external.loc[~external.used_for_clustering].drop_duplicates("variable")
            takeaway(f"**{int(external_tests.bh_q_value.lt(.05).sum())} of {len(external_tests)} displayed external variables have BH q < 0.05**; "
                     "clustering inputs receive no independent tests.")
            render_chart(style_chart(fig, 620), "cluster_external",
                         "Health and demographic differences across the selected clusters")
            tests = external.drop_duplicates("variable")[["variable", "used_for_clustering", "test", "p_value", "bh_q_value"]]
            table = tests.rename(columns={"variable": "Variable", "used_for_clustering": "Clustering Input",
                "test": "External Test", "p_value": "p-value", "bh_q_value": "BH q-value"})
            render_table(styled_table(table, variable_columns=["Variable"], p_columns=["p-value", "BH q-value"]),
                         "External tests and corrected q-values by variable")
    if not show_details:
        return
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
        best = evaluation.loc[evaluation.silhouette.idxmax()]
        takeaway(f"**k = {int(best.k)} has the highest evaluated silhouette ({best.silhouette:.3f})** for lifestyle/equal-feature clustering.")
        render_chart(style_chart(fig, 360), "cluster_k_evaluation",
                     "Inertia and silhouette scores for two to eight clusters")
        render_table(styled_table(frame(payload["weighting_comparison"]),
            count_columns=["n_samples", "min_cluster_n", "n_encoded_features", "k", "iterations"],
            number_columns=["inertia", "silhouette", "calinski_harabasz"], percent_columns=["retention_pct"]),
                     "Cluster quality measures under alternative weighting schemes")
    with st.expander("Complete Table 1 · Original Scale"):
        scope = st.radio("Variables", ["All Variables", "Clustering Inputs", "External Test Variables"],
                         horizontal=True, key="cluster_table_scope")
        table = frame(payload["table1"])
        if scope != "All Variables":
            table = table.loc[table.role.eq("clustering input" if scope == "Clustering Inputs" else "external")]
        # Keep original-scale summary strings, adding separators to count/statistic cells.
        for column in [c for c in table if c == "Overall" or c.startswith("Cluster ")]:
            table[column] = table[column].map(format_profile_cell)
        render_table(styled_table(table, variable_columns=["variable"], p_columns=["p_value", "bh_q_value"]),
                     "Original-scale summaries by cluster for the selected variables")


def preparation_flow(payload, lifestyle_n):
    # The release, column count and recoding audit describe the checked-in project
    # documentation and cleaning_code_log.csv. Cohort counts come from /overview.
    with st.container(border=True, key="card_preparation"):
        st.subheader("From NHANES Files to Analysis Cohorts")
        st.markdown("**Source** · [CDC/NCHS NHANES public release](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/)"
                    " · August 2021–August 2023")
        # Keep each step and its rationale together when the card narrows.
        st.html(f"""
        <style>
        .nhanes-flow {{ container-type: inline-size; }}
        .nhanes-flow ol {{
            display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 1.6rem; margin: 0; padding: 0; list-style: none;
        }}
        .nhanes-flow li {{
            position: relative; margin: 0; padding: .9rem; border-radius: 8px;
            border: 1px solid #D9E5E9; background: #F8FAFC; color: #334155;
            font-size: .875rem; line-height: 1.5;
        }}
        .nhanes-flow strong {{ display: block; color: #115E59; margin-bottom: .4rem; }}
        .nhanes-flow li + li::before {{
            content: "→"; position: absolute; left: -1.65rem; top: 50%;
            width: 1.6rem; transform: translateY(-50%); text-align: center;
            font-size: 1.2rem; color: #0F766E;
        }}
        @container (max-width: 780px) {{
            .nhanes-flow ol {{ grid-template-columns: 1fr; }}
            .nhanes-flow li + li::before {{
                content: "↓"; top: -.85rem; left: calc(50% - .8rem);
            }}
        }}
        </style>
        <div class="nhanes-flow">
          <ol aria-label="Data preparation steps">
            <li><strong>01 · Acquisition</strong>
              Data.ipynb downloads any of the {len(payload["modules"])} SAS transport files (.xpt) missing locally.
              Reusing local copies keeps the release consistent but requires checking for CDC revisions.</li>
            <li><strong>02 · Standardization</strong>
              The build decodes UTF-8 text and restores SAS zeros stored as tiny numbers.
              Separate metadata links selected fields to their original names and units without repeating them in every row.</li>
            <li><strong>03 · Integration</strong>
              One-to-one left joins on participant ID (SEQN) keep everyone on the demographics roster.
              The tidy table has {format_count(payload["total_n"])} rows and 55 columns. Unmatched fields stay blank.</li>
            <li><strong>04 · Cleaning</strong>
              Codebook rules marked 1,096 cells across 29 fields as missing.
              For example, 77 becomes missing for marital status but remains valid for age.
              The clean table loses the distinction between refusals and unknown answers.</li>
          </ol>
        </div>
        """)
        st.markdown("**Preprocessing by analysis** · Cleaning preserves every row and leaves missing values unfilled. "
                    f"The adult analyses start with {format_count(payload['cohort_n'])} examined participants aged 20 or older.")
        regression, clustering = st.columns(2, gap="medium")
        regression.markdown(
            "**Regression and sensitivity**  \n"
            "The full-roster audit uses age, exam status and original routing codes to identify eligible gaps. "
            "Five imputations fill those gaps in selected fields before adult filtering, leaving structural skips intact. "
            "This retains more participants but relies on the missing-at-random assumption.")
        clustering.markdown(
            "**Lifestyle clustering**  \n"
            f"The default fit uses {format_count(lifestyle_n)} adults with complete data on all ten lifestyle features. "
            "Log transforms for skewed measures and standardization limit the influence of extreme values and units. "
            "Requiring complete records can change who is represented.")


def missingness_chart(payload):
    st.subheader("Missingness by Type")
    view = st.radio("Missingness View", ["By NHANES Module", "By Core Variable"],
                    horizontal=True, key="completeness_view")
    by_module = view == "By NHANES Module"
    rows = payload["completeness_by_module" if by_module else "completeness_by_variable"]
    # Filter before rounding. The two segment shares still use the full row denominator.
    data = frame([row for row in rows if row["structural_skip_pct"] + row["true_missing_pct"] >= 1])
    unit = "modules" if by_module else "variables"
    note = (f"**Showing {len(data)} of {len(rows)} {unit}.** "
            "(Rows with combined missingness below 1% are not shown.)")
    if data.empty:
        st.info(note)
        return
    missing_pct = data.structural_skip_pct + data.true_missing_pct
    highest = data.loc[missing_pct.eq(missing_pct.max()), "label"]
    subject = highest.iloc[0] if len(highest) == 1 else f"{len(highest)} {unit}"
    takeaway(f"**{subject}** {'has' if len(highest) == 1 else 'share'} the highest combined missingness "
             f"at **{missing_pct.max():.2f}%**.")
    axis_max = 25
    overflow = missing_pct[missing_pct > axis_max]
    if not overflow.empty:
        values = ", ".join(f"{data.at[i, 'label']} ({pct:.2f}%)" for i, pct in overflow.items())
        st.warning(f"Bars above {axis_max}% extend beyond the axis limit. Full totals for these rows are {values}.")
    labels = data.display_name if by_module else data.display_name.str.replace(" (", "<br>(", regex=False)
    fig = go.Figure()
    for key, label, color in [("structural_skip", "Structural Skip", BLUE_GRAY),
                              ("true_missing", "True Missing", CORAL)]:
        # Use each segment's original share in the tooltip, independent of its stack position.
        custom = [[f"<b>{r['display_name']}</b>" if by_module else hover_name(r["code"]),
                   format_count(r[key + "_n"]), format_count(r["total_n"]), r[key + "_pct"]]
                  for r in data.to_dict("records")]
        fig.add_bar(x=data[key + "_pct"].tolist(), y=labels, orientation="h", name=label,
            marker_color=color, customdata=custom,
            hovertemplate="%{customdata[0]}<br>" + label + ": %{customdata[3]:.2f}%"
                          "<br>Cells: %{customdata[1]} / %{customdata[2]}<extra></extra>")
    st.markdown(f'<div style="display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:{SLATE}">'
                f'<span><span style="color:{BLUE_GRAY}">■</span> Structural Skip</span>'
                f'<span><span style="color:{CORAL}">■</span> True Missing</span></div>', unsafe_allow_html=True)
    fig.update_layout(barmode="stack", showlegend=False)
    fig.update_yaxes(autorange="reversed", tickfont_size=10)
    fig.update_xaxes(title="Share of all participant-feature cells (%)", range=[0, axis_max], dtick=5, ticksuffix="%")
    render_chart(style_chart(fig, 540 if by_module else 620), "overview_completeness",
                 "Structural skips and true missingness for rows with at least 1% combined missingness")
    st.markdown(f"{note} Both segments use all participant-feature cells in each row as the denominator. "
                "Routing zeros count as recorded values. True Missing includes unresolved inputs.")


def overview_section(payload, *, show_details):
    if payload is None:
        return
    funnel = frame(payload["cohort_funnel"])
    life = next(row for row in payload["cohort_funnel"] if row["stage"] == "lifestyle")
    preparation_flow(payload, life["n"])
    cleaning_story()
    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True, key="card_overview_funnel", height="stretch"):
        st.subheader("Cohort Attrition Funnel")
        takeaway(f"**{life['pct_of_baseline']:.1f}% of the adult baseline** enters lifestyle clustering. Analysis branches have different eligibility rules.")
        labels = ["All NHANES participants", "Adult examination<br>baseline", "Diet-adjusted regression<br>Model 1C",
                  "Lifestyle complete cases", "All-feature complete cases"]
        custom = [[r["label"], r["exclusion_criteria"], f"{r['pct_of_baseline']:.1f}%"] for r in payload["cohort_funnel"]]
        fig = go.Figure(go.Bar(x=funnel.n, y=labels, orientation="h",
            marker_color=["#E5E7EB", "#374151", "#68B2AA", "#0F766E", "#CBD5E1"], customdata=custom,
            text=[f"{r['n']:,}<br>{r['pct_of_baseline']:.1f}%" for r in payload["cohort_funnel"]],
            textposition="outside", textfont_size=11, cliponaxis=False,
            hovertemplate="<b>%{customdata[0]}</b><br>N: %{x:,}<br>Adult baseline: %{customdata[2]}"
                          "<br>%{customdata[1]}<extra></extra>"))
        fig.update_yaxes(autorange="reversed")
        fig.update_xaxes(title="Participants", range=[0, max(funnel.n) * 1.65], tickformat=",")
        render_chart(style_chart(fig, 610), "overview_funnel",
                     "Participant counts for the adult cohort and each analysis branch")
        st.markdown(payload["funnel_note"])
    with right, st.container(border=True, key="card_overview_completeness", height="stretch"):
        missingness_chart(payload)
    variables = frame(payload["variables"])
    with st.container(border=True, key="card_overview_sankey"):
        st.subheader("Variable Architecture · Sankey")
        takeaway("**Nine source modules feed three analytic domains** and their model roles.")
        modules = [r["code"] for r in payload["modules"]]
        domains = variables.domain.drop_duplicates().tolist()
        roles = variables.analytic_role.drop_duplicates().tolist()
        nodes = modules + domains + roles
        labels = [MODULE_LABELS[m] for m in modules] + domains + roles
        sources, targets, values = [], [], []
        for a, b in [("module", "domain"), ("domain", "analytic_role")]:
            for (source, target), count in variables.groupby([a, b], sort=False).size().items():
                sources.append(nodes.index(source)); targets.append(nodes.index(target)); values.append(int(count))
        fig = go.Figure(go.Sankey(arrangement="snap",
            node=dict(label=labels, color=[BLUE_GRAY]*len(modules)+[TEAL]*len(domains)+[NAVY]*len(roles),
                      pad=20, thickness=14, customdata=nodes,
                      hovertemplate="%{label}<br>%{customdata}<extra></extra>"),
            link=dict(source=sources, target=targets, value=values, color="rgba(13,148,136,0.22)",
                      hovertemplate="%{source.label} → %{target.label}<br>Features: %{value:,}<extra></extra>")))
        render_chart(style_chart(fig, 510), "overview_sankey",
                     "How nine NHANES modules contribute to three domains and their analytic roles")
    with st.container(border=True, key="card_overview_distributions"):
        st.subheader("Baseline Distributions & Clinical Cutoffs")
        logged = [d["label"] for d in payload["distributions"] if d["clustering_transform"] == "log1p"]
        takeaway("**Right-skewed variables use log1p before clustering standardization:** " + ", ".join(logged) +
                 ". Health measures enter the all-features fit only. Histograms retain original units.")
        units = {"sleep_avg_hrs": "Hours/day", "mvpa_min_wk": "Minutes/week", "sedentary_hrs_day": "Hours/day",
                 "work_hours_wk": "Hours/week", "phq9_score": "PHQ-9 points", "BMI": "kg/m²"}
        titles = [f"{d['label']}<br><sup>N = {d['n_observed']:,} · Median {format_number(d['median'])} · "
                  f"Skew {format_number(d['skewness'])}</sup>" for d in payload["distributions"]]
        fig = make_subplots(rows=2, cols=3, subplot_titles=titles, vertical_spacing=.22, horizontal_spacing=.09)
        for i, dist in enumerate(payload["distributions"]):
            row, col = i // 3 + 1, i % 3 + 1
            edges = dist["bin_edges"]
            custom = [[hover_name(dist["code"]), format_number(a), format_number(b),
                       format_number(dist["q1"]), format_number(dist["q3"])] for a, b in zip(edges[:-1], edges[1:])]
            fig.add_trace(go.Bar(x=[(a+b)/2 for a,b in zip(edges[:-1],edges[1:])], y=dist["counts"],
                width=[b-a for a,b in zip(edges[:-1],edges[1:])], marker_color=TEAL, opacity=.8,
                customdata=custom, showlegend=False,
                hovertemplate="%{customdata[0]}<br>Bin: %{customdata[1]}–%{customdata[2]}<br>N: %{y:,}"
                              "<br>Q1–Q3: %{customdata[3]}–%{customdata[4]}<extra></extra>"), row=row, col=col)
            if dist["median"] is not None:
                fig.add_vline(x=dist["median"], line_color=NAVY, line_width=2, row=row, col=col)
            for cutoff in dist["thresholds"]:
                fig.add_vline(x=cutoff, line_color=CORAL, line_dash="dash", row=row, col=col)
            fig.update_xaxes(title=units[dist["code"]], row=row, col=col)
            fig.update_yaxes(title="Participants", tickformat=",", row=row, col=col)
        fig.update_annotations(font_size=12)
        render_chart(style_chart(fig, 740), "overview_distributions",
                     "Six baseline distributions with medians and clinical cutoffs")
        st.markdown("**Solid slate:** median · **Dashed coral:** study reference cutoffs — sleep 7/9 h, activity 150 min/week, "
                    "work 35/45 h, PHQ-9 10 points, BMI 25/30 kg/m². BMI ≥ 30 defines the obesity outcome.")
    if not show_details:
        return
    with st.expander("Complete Variable Dictionary & Coding Rules"):
        st.markdown(payload["completeness_basis"])
        domain = st.selectbox("Domain", ["All Domains", *variables.domain.drop_duplicates()], key="dictionary_domain")
        selected = variables if domain == "All Domains" else variables.loc[variables.domain.eq(domain)]
        table = selected[["display_name", "module", "domain", "analytic_role", "unit_or_coding"]].rename(columns={
            "display_name": "Variable", "module": "Module", "domain": "Domain", "analytic_role": "Analytic Role",
            "unit_or_coding": "Unit / Coding Rules"})
        table["Module"] = table.Module.map(lambda code: f"{MODULE_LABELS[code]} ({code})")
        render_table(table, "Variable definitions, source modules and coding rules")


def check_connection(base):
    url = httpx.URL(base)
    if url.scheme not in ("http", "https") or not url.host or not url.path.endswith("/api/v1"):
        raise APIError("Enter an HTTP or HTTPS API URL ending in /api/v1.")
    health = request_api(base, "/health")
    cohort_n = health.get("cohort_n")
    if health.get("status") != "ok" or type(cohort_n) is not int or cohort_n < 0:
        raise APIError("Unexpected API health response. Check the API URL.")
    return cohort_n


def section_navigation(sections, cohort_n):
    connected = cohort_n is not None
    with st.container(key="section_nav", horizontal=True, vertical_alignment="center", gap=None):
        with st.container(key="nav_links"):
            if connected:
                links = "".join(f'<a href="#{anchor}" target="_self">{label}</a>'
                                for anchor, label, *_ in sections)
                navigation = st.components.v2.component(
                    "dashboard_navigation", html=f'<nav aria-label="Dashboard sections">{links}</nav>',
                    js=SECTION_NAV_JS, isolate_styles=False)
                navigation(key="section_links")
            else:
                links = "".join(f'<a aria-disabled="true">{label}</a>' for _, label, *_ in sections[1:])
                st.html('<nav data-offline aria-label="Dashboard sections">'
                        f'<a href="#overview" target="_self">Overview</a>{links}</nav>')

        status = "Connected" if connected else "Disconnected"
        with st.popover("API", key="api_status", type="tertiary",
                        help=f"API {status.lower()} · Connection settings"):
            badge(status, "ready" if connected else "offline")
            st.metric("Cohort N", f"{cohort_n:,}" if connected else "-")
            st.text_input("API URL", value=API_BASE, key="api_url")
            st.button("Refresh Data", key="refresh", width="stretch", on_click=cached_get.clear)


def main(*, show_details=False):
    st.set_page_config(page_title="NHANES | Lifestyle & Health", page_icon="📊", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    dashboard_opening()
    # Streamlit commits the URL before rerunning, so the indicator and all
    # requests on this run refer to the same endpoint.
    base = st.session_state.get("api_url", API_BASE).strip().rstrip("/")
    try:
        cohort_n = check_connection(base)
    except (APIError, httpx.InvalidURL) as exc:
        cohort_n = None
        error = str(exc)
    sections = [
        ("overview", "Overview", "Overview & Variables", overview_section),
        ("analysis-1", "Analysis 1", "01 · MI & Sensitivity (Analysis 1)", sensitivity_section),
        ("analysis-2", "Analysis 2", "02 · Multivariable Regression (Analysis 2)", regression_section),
        ("analysis-3", "Analysis 3", "03 · Lifestyle Clustering (Analysis 3)", clustering_section),
    ]
    section_navigation(sections, cohort_n)
    if cohort_n is None:
        with st.container(key="connection_error"):
            st.header("Overview & Variables", anchor="overview")
            st.error(error)
        st.stop()
    overview_data = load_data(base, "/overview")
    if overview_data:
        VARIABLE_LABELS.update(overview_data["variable_labels"])
    for anchor, _, title, render in sections:
        with st.container(key=f"section_{anchor}"):
            st.header(title, anchor=anchor)
            render(overview_data if anchor == "overview" else base, show_details=show_details)


if __name__ == "__main__":
    main()
