"""English dashboard contracts and integration tests against a running API."""
import ast
import json
import os
from pathlib import Path
import re

import httpx
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
BASE = os.getenv("NHANES_API_BASE", "http://127.0.0.1:8000/api/v1").rstrip("/")
ANCHORS = ["overview", "analysis-1", "analysis-2", "analysis-3"]
DIAGNOSTICS = "Missingness Mechanism & Imputation Diagnostics"
TITLES = ["Overview & Variables", "01 · MI & Sensitivity (Analysis 1)",
        "02 · Multivariable Regression (Analysis 2)",
        "03 · Lifestyle Clustering (Analysis 3)"]
CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]")


@pytest.fixture(autouse=True)
def fresh_cache():
    st.cache_data.clear()
    yield
    st.cache_data.clear()


@pytest.fixture(scope="module")
def payloads():
    results = {}
    for route in ["/health", "/overview", "/missingness", "/analysis1/regression", "/sensitivity/3a", "/clustering/profiles"]:
        response = httpx.get(BASE + route, timeout=90)
        assert response.status_code == 200, response.text
        results[route] = response.json()
    return results


def assert_healthy(at):
    assert not at.exception, [exc.message for exc in at.exception]
    assert not at.error, [error.value for error in at.error]
    assert not CJK.search(str(at)), "Rendered elements must contain no Chinese characters"
    for chart in at.get("plotly_chart"):
        assert not CJK.search(chart.proto.spec), "Chart labels and hover text must be English"


def metrics(at):
    return {metric.label: metric.value for metric in at.metric}


def test_http_only_architecture():
    tree = ast.parse(APP.read_text())
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            imports.update(names)
            assert not any(name.startswith(("api", "importlib", "clustering")) for name in names)
        if isinstance(node, ast.Call):
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            assert name not in {"read_csv", "read_parquet", "read_excel", "read_pickle", "open", "read_text", "read_bytes"}
    assert "httpx" in imports
    assert not imports.intersection({"requests", "urllib.request", "aiohttp"})


def test_english_and_clean_ui_source():
    for path in [APP, Path(__file__), APP.with_name("README.md")]:
        assert not CJK.search(path.read_text()), f"Chinese characters found in {path.name}"
    tree = ast.parse(APP.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr not in {"caption", "json"} or not (
                isinstance(node.func.value, ast.Name) and node.func.value.id == "st")
    assert "/profile/risk-calculator" not in APP.read_text()


def test_documented_analysis_order_and_integrated_clustering():
    readme = APP.parents[1].joinpath("README.md").read_text()
    headings = re.findall(r"^#{2,3} (6\.\d[^\n]+)", readme, re.M)
    assert headings == [
        "6.1 Analysis 1: Missingness Diagnosis, Multiple Imputation & Sensitivity Analysis",
        "6.1.1 Missingness Diagnosis",
        "6.1.2 Multiple Imputation under MAR",
        "6.1.3 Sensitivity & MNAR Tipping-Point Analysis",
        "6.2 Analysis 2: Multivariable Logistic Regression",
        "6.2.1 Analytic Cohort & Lifestyle Feature Engineering",
        "6.2.2 Four Health Outcomes and Rubin-Pooled Results",
        "6.2.3 Interactive Threshold & Subgroup Extensions (via API)",
        "6.3 Analysis 3: K-Means Lifestyle Clustering & Risk Profiling",
    ]
    dashboard_doc = APP.with_name("README.md").read_text()
    for label in TITLES:
        assert label in readme and label in dashboard_doc
    planned = readme.split("## 6.3 ", 1)[1].split("## 7.", 1)[0]
    assert "Status: Implemented" in planned
    assert "complete-case" in planned and "Silhouette" in planned
    assert "4,667" in planned and "cross-imputation" in planned
    api_doc = readme.split("## 7. API Design", 1)[1].split("## 8.", 1)[0]
    assert set(re.findall(r"\| (?:GET|POST) \| `([^`]+)`", api_doc)) == {
        "/api/v1/health", "/api/v1/overview", "/api/v1/missingness", "/api/v1/analysis1/regression",
        "/api/v1/sensitivity/3a", "/api/v1/profile/risk-calculator", "/api/v1/clustering/profiles"}
    assert "uvicorn api.main:app --reload" in readme
    assert "streamlit run dashboard/app.py" in readme


def details_app():
    """Exercise the retained detail panels separately from the default dashboard."""
    return AppTest.from_string("from dashboard.app import main\nmain(show_details=True)", default_timeout=90).run()


def assert_navigation(at):
    assert not at.tabs
    assert not at.sidebar.children
    assert [h.value for h in at.header] == TITLES
    assert [h.proto.anchor for h in at.header] == ANCHORS
    nav, = at.container(key="section_nav").get("bidi_component")
    assert at.container(key="section_nav").text_input(key="api_url").label == "API URL"
    assert at.container(key="section_nav").button(key="refresh").label == "Refresh Data"
    assert any("Connected" in item.value for item in at.container(key="section_nav").markdown)
    assert nav.proto.component_name == "dashboard_navigation"
    assert not nav.proto.isolate_styles
    assert re.findall(r'<a href="#([^"]+)" target="_self">([^<]+)</a>', nav.proto.html_content) == [
        ("overview", "Overview"), ("analysis-1", "Analysis 1"),
        ("analysis-2", "Analysis 2"), ("analysis-3", "Analysis 3")]


def select_mnar_point(at, x):
    # AppTest has no Plotly click helper. Send the widget state used by the browser.
    chart = at.container(key="section_analysis-1").get("plotly_chart")[1]
    states = at._tree.get_widget_states()
    states.widgets.add(id=chart.proto.id, string_value=json.dumps({
        "selection": {"points": [{"x": x}], "point_indices": [], "box": [], "lasso": []}
    }))
    at._run(widget_state=states)


def assert_mnar_shift(at, delta):
    assert at.session_state["mnar_delta"] == delta
    mi = at.container(key="section_analysis-1")
    layout = json.loads(mi.get("plotly_chart")[1].proto.spec)["layout"]
    line, = [shape for shape in layout["shapes"] if shape["x0"] == shape["x1"]]
    assert line["x0"] == delta and line["line"]["dash"] == "dash"
    pin, = mi.get("bidi_component")
    assert pin.proto.component_name == "mnar_delta_pin"
    assert json.loads(pin.proto.json)["delta"] == delta
    table = next(t.value for t in mi.dataframe if "Significance Flip" in t.value)
    assert len(table) == 7 and set(table.Shift) == {delta}


def test_continuous_page_and_analysis_controls(monkeypatch):
    calls = []
    request = httpx.request
    def tracked(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return request(method, url, **kwargs)
    monkeypatch.setattr(httpx, "request", tracked)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    assert calls[0][1] == BASE + "/health"
    assert_navigation(at)
    sections = [at.container(key=f"section_{anchor}") for anchor in ANCHORS]
    assert [len(section.get("plotly_chart")) for section in sections] == [4, 2, 2, 3]
    overview, mi, regression, clusters = sections
    assert not at.expander
    assert [len(section.dataframe) for section in sections] == [0, 1, 0, 1]
    assert not overview.selectbox and not clusters.radio
    assert [box.key for box in regression.checkbox] == ["diet"]
    assert [h.value for h in mi.subheader] == [
        "Sensitivity Comparison", "MNAR Tipping Points"]
    assert [w.key for w in mi.selectbox] == ["setting"]
    assert not mi.toggle
    assert not mi.metric and not mi.slider and not mi.multiselect
    assert at.session_state["mnar_delta"] == 0
    assert len(mi.checkbox) == 8 and all(box.value for box in mi.checkbox)
    assert mi.checkbox[0].label == "Select all"
    assert {"Sleep | <7 h", "Sleep | >9 h"} <= {box.label for box in mi.checkbox}
    assert mi.selectbox(key="setting").value == "all"
    controls = at.container(key="card_reg_controls")
    assert [w.key for w in controls if w.type in ("selectbox", "checkbox", "slider")] == [
        "outcome", "reg_gender", "diet", "threshold", "ages"]
    cutoff, ages = controls.slider
    assert (cutoff.value, ages.value) == (10, (20, 80))
    assert "Patient Health Questionnaire" in cutoff.proto.help
    assert "past two weeks" in cutoff.proto.help and "0 to 27" in cutoff.proto.help
    summary = at.container(key="reg_metrics")
    assert [card.metric[0].label for card in summary.children.values()] == [
        "Analytic N", "Mean Events", "Imputations (m=5)"]
    assert metrics(summary)["Mean Events"] == "819.4"
    assert regression.selectbox(key="outcome").options == ["Depression PHQ-9", "Poor General Health", "Anxiety", "Obesity (BMI ≥ 30)"]
    assert clusters.subheader[0].value == "Lifestyle Phenotype Clustering"
    assert not clusters.get("form") and not clusters.button and not clusters.number_input
    assert [w.key for w in clusters.selectbox] == ["cluster_mode", "cluster_weighting"]
    assert clusters.slider(key="cluster_k").value == 3
    assert not {"Predicted Risk", "Healthy Baseline", "Relative Risk"}.intersection(metrics(clusters))
    assert any("Precomputed Clustering" in item.value for item in clusters.markdown)
    assert not at.get("json")
    assert metrics(at)["Cohort N"] == "6,064"
    assert metrics(at)["Analytic N"] == "6,064"
    assert metrics(at)["Imputations (m=5)"] == "5"
    assert any("Precomputed (Model 1A)" in item.value for item in at.markdown)
    forest = json.loads(at.container(key="section_analysis-2").get("plotly_chart")[0].proto.spec)
    assert forest["layout"]["xaxis"]["type"] == "log"
    assert forest["layout"]["paper_bgcolor"] == "rgba(0,0,0,0)"
    assert any(shape.get("x0") == 1 for shape in forest["layout"]["shapes"])
    reference = next(item for item in forest["layout"]["annotations"] if item["text"] == "OR = 1.0")
    assert reference["x"] == 0 and reference["xref"] == "x"
    assert 1 in forest["layout"]["xaxis"]["tickvals"]
    assert all("error_x" in trace for trace in forest["data"])
    assert {trace["marker"]["color"] for trace in forest["data"]} <= {"#0D9488", "#E11D48", "#334155"}
    at.slider(key="threshold").set_value(12).run()
    assert_healthy(at)
    assert any("Live Rubin-Pooled" in item.value for item in at.markdown)
    at.selectbox(key="outcome").set_value("anxiety")
    at.slider(key="ages").set_value((30, 60))
    at.selectbox(key="reg_gender").set_value("2").run()
    assert_healthy(at)
    assert at.slider(key="threshold").disabled
    reg_calls = [call for call in calls if call[1].endswith("/analysis1/regression")]
    subgroup = [kwargs["params"] for _, _, kwargs in reg_calls if kwargs["params"]["gender"] == "2"]
    assert len(subgroup) == 4
    assert {q["outcome"]: q["phq9_threshold"] for q in subgroup} == {
        "phq9": 12, "general_health": 10, "anxiety": 10, "obesity": 10}
    assert all((q["age_min"], q["age_max"], q["include_diet"]) == (30, 60, False) for q in subgroup)
    text = regression_text(at)
    assert "Anxiety frequency = Daily or Weekly" in text and "Age 30–60" in text
    assert "Gender: Female" in text and "Gender excluded (stratified)" in text
    assert "Depression (PHQ-9 ≥ 12)" == regression_charts(at)[1]["data"][0]["name"]
    assert any("Omitted Terms:" in warning.value and "RIAGENDR" in warning.value for warning in at.warning)
    at.selectbox(key="setting").set_value("Complete_Case")
    select_mnar_point(at, 2)
    assert_healthy(at)
    current = next(table.value for table in at.dataframe if "Significance Flip" in table.value)
    assert set(current.Shift) == {2}
    assert current.loc[current.Exposure.eq("Sleep | >9 h (sleep_cat[>9h])"), "Significance Flip"].iloc[0]
    assert current["Significance Flip"].sum() == 1
    assert_mnar_shift(at, 2)
    assert {method for method, _, _ in calls} == {"GET"}
    assert {url.removeprefix(BASE) for _, url, _ in calls} == {
        "/health", "/overview", "/analysis1/regression", "/sensitivity/3a", "/clustering/profiles"}
    assert [kwargs["params"] for _, url, kwargs in calls if url.endswith("/sensitivity/3a")][-1] == {
        "setting": "Complete_Case", "mnar_delta": 2}


def regression_text(at):
    return "\n".join(item.value for item in at.container(key="section_analysis-2").markdown)


def regression_charts(at):
    return [json.loads(c.proto.spec) for c in at.container(key="section_analysis-2").get("plotly_chart")]


def test_regression_specification_views_and_coefficients(monkeypatch, payloads):
    queries = []
    request = httpx.request

    def track(method, url, **kwargs):
        if url.endswith("/analysis1/regression"):
            queries.append(kwargs["params"])
        return request(method, url, **kwargs)

    monkeypatch.setattr(httpx, "request", track)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    reg = at.container(key="section_analysis-2")
    assert [h.value for h in reg.subheader] == [
        "Model Specification & Analytical Framework", "Lifestyle Associations",
        "Cross-Outcome Comparison (All 4 Health Outcomes)"]
    assert "logit" in reg.latex[0].value and "covariates" in reg.latex[0].value
    text = regression_text(at)
    for label in ["Multivariable Logistic Regression", "Rubin's Rules", "m = 5", "PHQ-9 total score ≥ 10",
                  "Age 20–80", "Gender: All", "Sleep: 7–9 h", "Work: Full-time 35–45 h",
                  "Activity: <150 min/wk", "Gender · Race/Ethnicity"]:
        assert label in text
    assert "Total sugars" not in text
    assert reg.radio(key="reg_view").value == "Core Lifestyle Exposures (7)"
    assert len(queries) == 4
    assert len(regression_charts(at)[0]["layout"]["yaxis"]["categoryarray"]) == 7
    source = payloads["/analysis1/regression"]["results"]
    at.radio(key="reg_view").set_value("Adjusted Covariates").run()
    assert_healthy(at)
    assert len(queries) == 4  # Changing the view reuses the cached models.
    main, comparison = regression_charts(at)
    terms = {r["term"] for r in source if not r["is_reference"] and not r["core_exposure"] and r["term"] != "Intercept"}
    hover = [row[0] for trace in main["data"] for row in trace["customdata"]]
    assert len(hover) == len(terms) == 14
    assert all(any(f"Variable: {code}</span>" in h for h in hover) for code in terms)
    assert "Gender · Female" in main["layout"]["yaxis"]["categoryarray"]
    assert len(comparison["data"]) == 4
    at.selectbox(key="outcome").set_value("general_health")
    at.selectbox(key="reg_gender").set_value("1")
    at.checkbox(key="diet").check().run()
    assert_healthy(at)
    text = regression_text(at)
    assert "Self-rated general health = Fair or Poor" in text
    assert "Gender excluded (stratified)" in text and "Gender: Male" in text
    assert "Total sugars (% kcal)" in text and "Dietary fiber density" in text
    assert len(queries) == 8 and all(q["include_diet"] and q["gender"] == "1" for q in queries[-4:])
    labels = regression_charts(at)[0]["layout"]["yaxis"]["categoryarray"]
    assert len(labels) == 15 and not any("Gender" in label for label in labels)
    assert any("Total sugars" in label for label in labels)
    assert any("Dietary fiber" in label for label in labels)
    assert not any("RIAGENDR" in str(trace["customdata"]) for trace in regression_charts(at)[0]["data"])


def test_obesity_and_bmi_sensitivity_views():
    at = details_app()
    at.selectbox(key="outcome").set_value("general_health").run()
    assert_healthy(at)
    assert "BMI: Normal" not in regression_text(at)
    at.checkbox(key="reg_bmi_check").check().run()
    assert_healthy(at)
    table = at.container(key="section_analysis-2").dataframe[1].value
    assert len(table) == 7 and not table.Exposure.str.contains("bmi_cat").any()
    assert table["Primary OR (95% CI)"].ne(table["BMI-adjusted OR (95% CI)"]).any()
    at.selectbox(key="outcome").set_value("obesity").run()
    assert_healthy(at)
    assert "BMI ≥ 30 kg/m²" in regression_text(at)
    assert at.slider(key="threshold").disabled
    assert metrics(at)["Mean Events"] == "2,508.2"
    assert not any(box.key == "reg_bmi_check" for box in at.container(key="section_analysis-2").checkbox)
    assert not at.container(key="section_analysis-2").dataframe[0].value.Variable.str.contains("bmi_cat").any()
    at.checkbox(key="diet").check().run()
    assert_healthy(at)
    assert metrics(at)["Analytic N"] == "4,793"
    assert "Total sugars" in regression_text(at)
    at.selectbox(key="setting").set_value("BMI_adjusted").run()
    assert_healthy(at)
    forest = json.loads(at.container(key="section_analysis-1").get("plotly_chart")[0].proto.spec)
    assert len(forest["layout"]["yaxis"]["categoryarray"]) == 7
    assert [a["text"] for a in forest["layout"]["annotations"]] == ["BMI-adjusted"]


def test_cross_outcome_estimates_and_alignment():
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    chart = regression_charts(at)[1]
    assert chart["layout"]["xaxis"]["type"] == "log"
    assert any(shape["x0"] == shape["x1"] == 1 and shape["line"]["dash"] == "dash"
               for shape in chart["layout"]["shapes"] if shape["type"] == "line")
    assert len(chart["layout"]["yaxis"]["ticktext"]) == 7
    traces = chart["data"]
    assert [trace["name"] for trace in traces] == [
        "Depression (PHQ-9 ≥ 10)", "Fair / Poor General Health", "Frequent Anxiety (Daily / Weekly)", "Obesity (BMI ≥ 30)"]
    assert len({trace["marker"]["color"] for trace in traces}) == 4
    assert len({y for trace in traces for y in trace["y"]}) == 28
    for outcome, trace in zip(["phq9", "general_health", "anxiety", "obesity"], traces):
        response = httpx.get(BASE + "/analysis1/regression", params={"outcome": outcome}, timeout=90)
        response.raise_for_status()
        estimates = [r for r in response.json()["results"] if r["core_exposure"]]
        assert len(trace["x"]) == len(estimates) == 7
        assert [round(y) for y in trace["y"]] == list(range(7))
        assert trace["x"] == pytest.approx([r["OR"] for r in estimates])
        assert trace["error_x"]["array"] == pytest.approx([r["CI_high"] - r["OR"] for r in estimates])
        assert trace["error_x"]["arrayminus"] == pytest.approx([r["OR"] - r["CI_low"] for r in estimates])
    assert "**2** exposure terms are associated with higher odds and **1** with lower odds" in regression_text(at)


def test_unavailable_comparison_preserves_selected_model(monkeypatch, payloads):
    def respond(method, url, **kwargs):
        if (kwargs.get("params") or {}).get("outcome") == "anxiety":
            return httpx.Response(422, json={"detail": "Insufficient anxiety events"})
        return httpx.Response(200, json=payloads[url.removeprefix(BASE)])

    monkeypatch.setattr(httpx, "request", respond)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    assert any("Insufficient anxiety events" in warning.value for warning in at.container(key="section_analysis-2").warning)
    assert len(regression_charts(at)) == 1 and not at.container(key="section_analysis-2").dataframe
    assert "across all four outcomes" not in regression_text(at)


def test_disconnected_backend_is_friendly(monkeypatch):
    def disconnected(*args, **kwargs):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(httpx, "request", disconnected)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert not at.exception
    assert any("Unable to connect to the API" in error.value for error in at.error)
    assert any("Disconnected" in item.value for item in at.markdown)
    assert [h.proto.anchor for h in at.header] == ["overview"]
    assert any("data-offline" in item.value for item in at.container(key="section_nav").html)
    assert metrics(at)["Cohort N"] == "-"
    assert not at.get("plotly_chart")


@pytest.mark.parametrize("route,status,detail", [
    ("/health", 503, "Service temporarily unavailable"),
    ("/missingness", 503, "Missing missingness_breakdown.csv"),
    ("/overview", 503, "Overview data unavailable"),
    ("/analysis1/regression", 422, "Insufficient subgroup sample"),
    ("/sensitivity/3a", 503, "Missing MNAR data"),
    ("/clustering/profiles", 503, "Clustering data unavailable"),
    ("/sensitivity/3a", 422, [{"loc": ["query", "mnar_delta"], "msg": "Invalid shift"}]),
])
def test_endpoint_errors_render_detail(monkeypatch, payloads, route, status, detail):
    def respond(method, url, **kwargs):
        suffix = url.removeprefix(BASE)
        return httpx.Response(status if suffix == route else 200,
                              json={"detail": detail} if suffix == route else payloads[suffix])
    monkeypatch.setattr(httpx, "request", respond)
    at = details_app() if route == "/missingness" else AppTest.from_file(str(APP), default_timeout=90).run()
    assert not at.exception
    assert any(f"HTTP {status}" in error.value for error in at.error)
    expected = "query.mnar_delta: Invalid shift" if isinstance(detail, list) else detail
    assert any(expected in error.value for error in at.error)
    assert not CJK.search(str(at))


def test_non_json_backend_response(monkeypatch):
    monkeypatch.setattr(httpx, "request", lambda *a, **k: httpx.Response(502, text="Bad gateway"))
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert not at.exception
    assert any("non-JSON" in error.value for error in at.error)


def test_api_url_and_refresh(monkeypatch, payloads):
    calls = []
    alternative = "http://example.test:8000/api/v1"
    def respond(method, url, **kwargs):
        calls.append(url)
        suffix = url.removeprefix(alternative).removeprefix(BASE)
        return httpx.Response(200, json=payloads[suffix])
    monkeypatch.setattr(httpx, "request", respond)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    initial_count = len(calls)
    at.run()
    assert calls[initial_count:] == [BASE + "/health"]
    at.button(key="refresh").click().run()
    assert calls.count(BASE + "/overview") == 2
    before_change = len(calls)
    at.text_input(key="api_url").set_value(alternative).run()
    assert_healthy(at)
    assert calls[before_change] == alternative + "/health"
    assert all(url.startswith(alternative) for url in calls[before_change:])
    before_invalid = len(calls)
    at.text_input(key="api_url").set_value("not-a-url").run()
    assert not at.exception
    assert any("ending in /api/v1" in error.value for error in at.error)
    assert len(calls) == before_invalid
    assert any("Disconnected" in item.value for item in at.container(key="section_nav").markdown)
    at.text_input(key="api_url").set_value(BASE + "/").run()
    assert_healthy(at)
    assert_navigation(at)
    assert metrics(at)["Cohort N"] == f"{payloads['/health']['cohort_n']:,}"


@pytest.mark.parametrize("body", [{"status": "error", "cohort_n": 6064}, {"status": "ok"}])
def test_unhealthy_response_keeps_connection_settings(monkeypatch, body):
    monkeypatch.setattr(httpx, "request", lambda *a, **k: httpx.Response(200, json=body))
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert not at.exception
    nav = at.container(key="section_nav")
    assert any("Disconnected" in item.value for item in nav.markdown)
    assert nav.text_input(key="api_url").value == BASE
    assert nav.button(key="refresh").label == "Refresh Data"
    assert metrics(at)["Cohort N"] == "-"


def test_sensitivity_charts():
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    mi = at.container(key="section_analysis-1")
    forest, curve = [json.loads(chart.proto.spec) for chart in mi.get("plotly_chart")]
    assert {a["text"] for a in forest["layout"]["annotations"]} == {
        "MAR (MI)", "BMI-adjusted", "Complete Case", "Weighted (HC0)", "Exclude Pregnant"}
    assert all("error_x" in trace for trace in forest["data"])
    assert curve["layout"]["xaxis"]["title"]["text"] == "MNAR Shift (δ)"
    assert curve["layout"]["yaxis"]["title"]["text"] == "p-value"
    assert len(curve["data"]) == 7
    assert all("markers" in trace["mode"] for trace in curve["data"])
    assert curve["layout"]["clickmode"] == "event+select"
    chart = mi.get("plotly_chart")[1]
    assert list(chart.proto.selection_mode) == [chart.proto.POINTS]
    assert any("Click a point" in item.value for item in mi.markdown)
    assert_mnar_shift(at, 0)


def test_mnar_pin_release_then_point_click():
    # AppTest does not execute component JS. Reproduce the one-shot release
    # payload and check that it cannot override subsequent Plotly clicks.
    from streamlit.components.v2.bidi_component.main import _make_trigger_id

    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    for delta in (3, -2, 0):
        pin, = at.container(key="section_analysis-1").get("bidi_component")
        states = at._tree.get_widget_states()
        states.widgets.add(id=_make_trigger_id(pin.proto.id, "events"),
                           json_trigger_value=json.dumps([{"event": "shift", "value": delta}]))
        at._run(widget_state=states)
        assert_healthy(at)
        assert_mnar_shift(at, delta)
    select_mnar_point(at, 2)
    assert_healthy(at)
    assert_mnar_shift(at, 2)


def test_mnar_exposure_selection_and_shift_persistence():
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    select_mnar_point(at, -2.8)
    assert_healthy(at)
    assert_mnar_shift(at, -3)
    sleep = next(box for box in at.container(key="section_analysis-1").checkbox if box.label == "Sleep | >9 h")
    sleep.uncheck().run()
    assert_healthy(at)
    mi = at.container(key="section_analysis-1")
    assert not mi.checkbox[0].value and sum(box.value for box in mi.checkbox[1:]) == 6
    traces = json.loads(mi.get("plotly_chart")[1].proto.spec)["data"]
    assert len(traces) == 6 and sleep.label not in {trace["name"] for trace in traces}
    assert_mnar_shift(at, -3)
    at.checkbox(key=sleep.key).check().run()
    assert all(box.value for box in at.container(key="section_analysis-1").checkbox)
    at.checkbox(key="mnar_select_all").uncheck().run()
    assert_healthy(at)
    assert not any(box.value for box in at.container(key="section_analysis-1").checkbox)
    assert len(at.container(key="section_analysis-1").get("plotly_chart")) == 1
    assert any("Select an exposure term" in info.value for info in at.container(key="section_analysis-1").info)
    at.checkbox(key="mnar_select_all").check().run()
    assert_healthy(at)
    assert all(box.value for box in at.container(key="section_analysis-1").checkbox)
    assert_mnar_shift(at, -3)
    for x, delta in [(4, 4), (-4, -4), (0, 0)]:
        select_mnar_point(at, x)
        assert_healthy(at)
        assert_mnar_shift(at, delta)


def test_optional_detail_panels(payloads):
    at = details_app()
    assert_healthy(at)
    assert [expander.label for expander in at.expander] == [
        "Complete Variable Dictionary & Coding Rules", DIAGNOSTICS, "Full Coefficient Table",
        "k = 2..8 Evaluation & Weight Sensitivity", "Complete Table 1 · Original Scale"]
    reg = at.container(key="section_analysis-2")
    source = payloads["/analysis1/regression"]["results"]
    table = reg.expander[0].dataframe[0]
    assert table.value.columns[:4].tolist() == ["Variable", "OR (95% CI)", "p-value", "FMI (%)"]
    assert len(table.value) == len(source)
    row = table.value.loc[table.value.Variable.eq("Sleep | <7 h (sleep_cat[<7h])")].iloc[0]
    estimate = next(r for r in source if r["term"] == "sleep_cat[<7h]")
    assert row["FMI (%)"] == pytest.approx(100 * estimate["FMI"])
    assert row["OR (95% CI)"] == f"{estimate['OR']:.2f} ({estimate['CI_low']:.2f}–{estimate['CI_high']:.2f})"
    assert (table.value["OR (95% CI)"] == "Reference").sum() == 6
    styler = getattr(table.proto, "arrow_data", table.proto).styler
    assert "#e7f3ef" in styler.styles.lower()
    assert f"{estimate['p_value']:.1e}".encode() in styler.display_values
    assert f"{estimate['FMI'] * 100:.1f}%".encode() in styler.display_values

    mi = at.container(key="section_analysis-1")
    panel, = mi.expander
    assert panel.label == DIAGNOSTICS and not panel.proto.expanded
    assert [h.value for h in panel.subheader] == ["Mechanism Tests", "Imputation Diagnostics"]
    tests, diagnostics = [table.value for table in panel.dataframe]
    source = payloads["/missingness"]
    assert len(tests) == len(source["mechanism_tests"]) > 0
    assert len(diagnostics) == len(source["imputation_diagnostics"]) > 0
    assert {"LR p-value", "BH q-value"} <= set(tests.columns)
    assert {"Imputed N", "Observed Mean", "Imputed Mean"} <= set(diagnostics.columns)
    assert "Income-to-poverty ratio (INDFMPIR)" in tests.Variable.tolist()
    expected = {row["variable"]: row["imputed_n"] for row in source["imputation_diagnostics"]}
    assert dict(zip(diagnostics.Variable.str.extract(r"\(([^()]+)\)$", expand=False), diagnostics["Imputed N"])) == expected

    at.selectbox(key="dictionary_domain").set_value("Demographics").run()
    assert_healthy(at)
    dictionary = next(t.value for t in at.dataframe if "Unit / Coding Rules" in t.value)
    assert len(dictionary) == 8 and set(dictionary.Domain) == {"Demographics"}
    assert "Income-to-poverty ratio (INDFMPIR)" in dictionary.Variable.tolist()
    at.selectbox(key="cluster_mode").set_value("all").run()
    at.radio(key="cluster_table_scope").set_value("External Test Variables").run()
    assert_healthy(at)
    table = next(table.value for table in at.dataframe if "role" in table.value)
    assert table.empty
    at.radio(key="cluster_table_scope").set_value("Clustering Inputs").run()
    table = next(table.value for table in at.dataframe if "role" in table.value)
    assert set(table.role) == {"clustering input"} and table.p_value.isna().all()
    assert_healthy(at)


def test_empty_diagnostics_leave_sensitivity_available(monkeypatch, payloads):
    def respond(method, url, **kwargs):
        data = payloads[url.removeprefix(BASE)]
        if url.endswith("/missingness"):
            data = {**data, "mechanism_tests": [], "imputation_diagnostics": None}
        return httpx.Response(200, json=data)

    monkeypatch.setattr(httpx, "request", respond)
    at = details_app()
    assert_healthy(at)
    mi = at.container(key="section_analysis-1")
    assert len(mi.get("plotly_chart")) == 2
    assert [item.value for item in mi.expander[0].info] == [
        "No mechanism tests available.", "No imputation diagnostics available."]


def test_clustering_interactions_and_external_tests(monkeypatch):
    calls = []
    request = httpx.request
    def tracked(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return request(method, url, **kwargs)
    monkeypatch.setattr(httpx, "request", tracked)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    assert metrics(at)["Clustering N / Retained"] == "4,667 / 77.0%"
    assert metrics(at)["Smallest Cluster"] == "20.9%"
    headings = [h.value for h in at.container(key="section_analysis-3").subheader]
    assert [title for title in headings if title.startswith("Cluster ")] == [
        "Cluster 1 · 20.9%", "Cluster 2 · 43.7%", "Cluster 3 · 35.4%"]
    assert not any(title.startswith("Exploratory Cluster") for title in headings)
    assert "**Low activity · sedentary · high sugar / low fiber**" in [m.value for m in at.container(key="section_analysis-3").markdown]
    assert "PCA Projection" in headings and "Health & Demographic Differences" in headings
    charts = [json.loads(chart.proto.spec) for chart in at.container(key="section_analysis-3").get("plotly_chart")]
    heat = charts[0]["data"][0]
    assert heat["type"] == "heatmap" and heat["zmid"] == 0
    assert "Mean ± SD" in heat["hovertemplate"] and "Median (Q1–Q3)" in heat["hovertemplate"]
    assert heat["customdata"]
    assert charts[1]["layout"]["legend"]["groupclick"] == "togglegroup"
    assert sum(trace["marker"].get("symbol") == "x" for trace in charts[1]["data"]) == 3
    at.selectbox(key="cluster_mode").set_value("all")
    at.slider(key="cluster_k").set_value(4)
    at.selectbox(key="cluster_weighting").set_value("equal_group").run()
    assert_healthy(at)
    cluster_calls = [call for call in calls if call[1].endswith("/clustering/profiles")]
    assert cluster_calls[-1][2]["params"] == dict(mode="all", k=4, weighting="equal_group")
    assert len(cluster_calls) == 2
    content = [item.value for item in at.container(key="section_analysis-3") if item.type in ("warning", "subheader")]
    titles = [title for title in content if title.startswith("Exploratory Cluster")]
    assert len(titles) == 4
    warning = next(item for item in content if "independent validation" in item)
    assert content.index(warning) < content.index(titles[0])
    assert any("Live Clustering" in item.value for item in at.markdown)
    assert all(method == "GET" for method, _, _ in calls)
    assert_navigation(at)


def test_exploratory_cluster_cards(monkeypatch):
    responses = []
    request = httpx.request

    def tracked(method, url, **kwargs):
        response = request(method, url, **kwargs)
        if url.endswith("/clustering/profiles"):
            responses.append(response.json())
        return response

    monkeypatch.setattr(httpx, "request", tracked)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    for mode, k, weighting, widths in [
        ("lifestyle", 5, "equal_feature", [3, 2]),
        ("lifestyle", 8, "equal_feature", [4, 4]),
        ("lifestyle", 3, "equal_group", [3]),
        ("lifestyle_demo", 3, "equal_feature", [3]),
    ]:
        before = len(responses)
        at.selectbox(key="cluster_mode").set_value(mode)
        at.slider(key="cluster_k").set_value(k)
        at.selectbox(key="cluster_weighting").set_value(weighting).run()
        assert_healthy(at)
        assert len(responses) == before + 1
        payload = responses[-1]
        section = at.container(key="section_analysis-3")
        rows = [row for row in section.children.values() if row.type == "flex_container"
                and any(h.value.startswith("Exploratory Cluster") for h in row.subheader)]
        assert [len(row.get("column")) for row in rows] == widths
        cards = [card for card in section.get("flex_container") if (card.key or "").startswith("card_exploratory_")]
        assert len(cards) == k
        for card, cluster in zip(cards, payload["clusters"], strict=True):
            cid = cluster["cluster_id"]
            assert card.subheader[0].value == f"Exploratory Cluster {cid} · {cluster['cluster_share_pct']:.1f}%"
            values = [r for r in payload["heatmap"] if r["cluster"] == cid]
            top = sorted(values, key=lambda r: abs(r["standardized_mean"]), reverse=True)[:2]
            for line, feature in zip(card.markdown, top, strict=True):
                assert f"({feature['standardized_mean']:+.2f} SD)**" in line.value
                if feature["variable"] == "work_hours_wk":
                    assert "**Weekly work hours" in line.value
                    assert f"Mean {feature['mean']:.2f} h/week" in line.value
                elif "=" in feature["feature"]:
                    assert f"Share in cluster {feature['mean']:.1%}" in line.value
                    assert feature["variable"] not in line.value

    at.selectbox(key="cluster_mode").set_value("lifestyle").run()
    assert_healthy(at)
    assert not any(h.value.startswith("Exploratory Cluster") for h in at.container(key="section_analysis-3").subheader)
    assert len([h for h in at.container(key="section_analysis-3").subheader if h.value.startswith("Cluster ")]) == 3
    assert len(responses) == 5


def assert_missingness_view(at, rows, unit, count):
    card = at.container(key="card_overview_completeness")
    chart, = card.get("plotly_chart")
    spec = json.loads(chart.proto.spec)
    expected = [row for row in rows if 100 * (row["structural_skip_n"] + row["true_missing_n"]) >= row["total_n"]]
    assert len(expected) == count
    assert spec["layout"]["barmode"] == "stack" and not spec["layout"].get("barnorm")
    assert spec["layout"]["xaxis"]["range"] == [0, 25]
    assert [t["name"] for t in spec["data"]] == ["Structural Skip", "True Missing"]
    for trace, key in zip(spec["data"], ["structural_skip", "true_missing"], strict=True):
        assert [label.replace("<br>", " ") for label in trace["y"]] == [row["display_name"] for row in expected]
        assert trace["x"] == pytest.approx([row[key + "_pct"] for row in expected])
        for hover, row in zip(trace["customdata"], expected, strict=True):
            assert hover[1:3] == [f"{row[key + '_n']:,}", f"{row['total_n']:,}"]
            assert hover[3] == pytest.approx(row[key + "_pct"])
    note = card.markdown[-1].value
    assert f"Showing {count} of {len(rows)} {unit}" in note
    assert "(Rows with combined missingness below 1% are not shown.)" in note
    assert not card.warning


def test_missingness_threshold_uses_unrounded_sum_and_handles_empty_view(monkeypatch, payloads):
    rows = [
        dict(row, total_n=100000, structural_skip_n=600, structural_skip_pct=0.6,
             true_missing_n=n, true_missing_pct=n / 1000, observed_n=99400 - n, observed_pct=(99400 - n) / 1000)
        for row, n in zip(payloads["/overview"]["completeness_by_module"][:3], [399, 400, 401], strict=True)
    ]
    overview = dict(payloads["/overview"], completeness_by_module=rows, completeness_by_variable=rows[:1])

    def respond(method, url, **kwargs):
        return httpx.Response(200, json=overview if url.endswith("/overview") else payloads[url.removeprefix(BASE)])

    monkeypatch.setattr(httpx, "request", respond)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    assert_missingness_view(at, rows, "modules", 2)
    at.radio(key="completeness_view").set_value("By Core Variable").run()
    assert_healthy(at)
    card = at.container(key="card_overview_completeness")
    assert not card.get("plotly_chart") and "Showing 0 of 1" in card.info[0].value
    assert at.container(key="card_overview_sankey").get("plotly_chart")


def test_overview_charts_controls_and_global_presentation(payloads):
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    assert_navigation(at)
    overview = at.container(key="section_overview")
    overview_blocks = list(overview.children.values())
    assert overview_blocks[1].key == "card_preparation"
    assert overview_blocks[2].proto.component_name == "nhanes_cleaning_story"
    flow = at.container(key="card_preparation")
    assert re.findall(r"<strong>\d+ · (\w+)</strong>", flow.html[0].value) == [
        "Acquisition", "Standardization", "Integration", "Cleaning"]
    for detail in ["11,933 rows and 55 columns", "1,096 cells across 29 fields", "SEQN"]:
        assert detail in flow.html[0].value
    description = " ".join(item.value for item in flow.markdown)
    assert all(item in description for item in ["CDC/NCHS", "6,064", "Five imputations", "4,667"])
    assert {"Adult Exam Cohort", "NHANES Modules", "Core Analytic Features",
            "Lifestyle Clustering Cohort"}.isdisjoint(metrics(at))
    charts = [json.loads(c.proto.spec) for c in overview.get("plotly_chart")]
    assert [c["data"][0]["type"] for c in charts] == ["bar", "bar", "sankey", "bar"]
    assert len(charts[3]["data"]) == 6
    assert len(charts[3]["layout"]["shapes"]) == 14  # Six medians and eight reference cutoffs.
    assert_missingness_view(at, payloads["/overview"]["completeness_by_module"], "modules", 5)
    assert all("(" in label for label in charts[1]["data"][0]["y"])
    at.radio(key="completeness_view").set_value("By Core Variable").run()
    assert_healthy(at)
    chart = json.loads(at.container(key="section_overview").get("plotly_chart")[1].proto.spec)
    assert_missingness_view(at, payloads["/overview"]["completeness_by_variable"], "variables", 11)
    assert any("Income-to-poverty ratio (INDFMPIR)" == label.replace("<br>", " ") for label in chart["data"][0]["y"])
    for chart in at.get("plotly_chart"):
        spec = json.loads(chart.proto.spec)
        assert spec["layout"]["paper_bgcolor"] == "rgba(0,0,0,0)"
        assert spec["layout"]["plot_bgcolor"] == "rgba(0,0,0,0)"
        assert json.loads(chart.proto.config)["displayModeBar"] is False
        assert json.loads(chart.proto.config)["scrollZoom"] is False
        is_pca = any(trace["type"] == "scattergl" for trace in spec["data"])
        for key, axis in spec["layout"].items():
            if key.startswith(("xaxis", "yaxis")):
                assert axis["fixedrange"] is (not is_pca)


def test_shared_number_formatters_and_named_hover():
    import runpy
    funcs = runpy.run_path(str(APP))
    cases = [(8.512e-20, "8.5e-20"), (.000999, "1.0e-03"), (.001,"0.001"), (.009,"0.009"),
             (.01,"0.01"), (.3179,"0.32"), (None,"—"), (float("inf"),"—")]
    for value, expected in cases:
        assert funcs["format_p"](value) == expected
    assert funcs["format_count"](6064) == "6,064"
    assert funcs["format_number"](1.456) == "1.46"
    assert funcs["format_percent"](76.9624) == "77.0%"
    assert funcs["display_name"]("INDFMPIR") == "Income-to-poverty ratio (INDFMPIR)"
    assert "Variable: INDFMPIR" in funcs["hover_name"]("INDFMPIR")
    assert funcs["variable_label"]("RIAGENDR=2.0") == "Gender · Female"
