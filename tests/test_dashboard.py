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
PROFILE = dict(sleep_hrs=6, sedentary_hrs=8, mvpa_min_wk=30,
               work_status="Not working", bmi=31, age=45, gender=2, indfmpir=2)
TABS = ["01 · MI & Sensitivity (Analysis 1)",
        "02 · Multivariable Regression (Analysis 2)",
        "03 · Clustering & Risk Profiler (Analysis 3)"]
CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]")


@pytest.fixture(autouse=True)
def fresh_cache():
    st.cache_data.clear()
    yield
    st.cache_data.clear()


@pytest.fixture(scope="module")
def payloads():
    results = {}
    for route in ["/health", "/missingness", "/analysis1/regression", "/sensitivity/3a"]:
        response = httpx.get(BASE + route, timeout=90)
        assert response.status_code == 200, response.text
        results[route] = response.json()
    response = httpx.post(BASE + "/profile/risk-calculator", json=PROFILE, timeout=90)
    assert response.status_code == 200, response.text
    results["/profile/risk-calculator"] = response.json()
    return results


def assert_healthy(at):
    assert not at.exception, [exc.message for exc in at.exception]
    assert not at.error, [error.value for error in at.error]
    assert not CJK.search(str(at)), "Rendered elements must contain no Chinese characters"
    for chart in at.get("plotly_chart"):
        assert not CJK.search(chart.proto.spec), "Chart labels and hover text must be English"


def submit(at):
    next(button for button in at.button if button.label == "Calculate Risk").click().run()


def metrics(at):
    return {metric.label: metric.value for metric in at.metric}


def test_http_only_architecture():
    tree = ast.parse(APP.read_text())
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            imports.update(names)
            assert not any(name.startswith(("api", "importlib")) for name in names)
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
    assert 'result["interpretation"]' not in APP.read_text()


def test_documented_analysis_order_and_planned_clustering():
    readme = APP.parents[1].joinpath("README.md").read_text()
    headings = re.findall(r"^#{2,3} (6\.\d[^\n]+)", readme, re.M)
    assert headings == [
        "6.1 Analysis 1: Missingness Diagnosis, Multiple Imputation & Sensitivity Analysis",
        "6.1.1 Missingness Diagnosis",
        "6.1.2 Multiple Imputation under MAR",
        "6.1.3 Sensitivity & MNAR Tipping-Point Analysis",
        "6.2 Analysis 2: Multivariable Logistic Regression",
        "6.2.1 Analytic Cohort & Lifestyle Feature Engineering",
        "6.2.2 Core Models & Rubin-Pooled Results (Models 1A, 1B, 1C)",
        "6.2.3 Interactive Threshold & Subgroup Extensions (via API)",
        "6.3 Analysis 3: K-Means Lifestyle Clustering & Risk Profiling (Planned)",
    ]
    dashboard_doc = APP.with_name("README.md").read_text()
    for label in TABS:
        assert label in readme and label in dashboard_doc
    planned = readme.split("## 6.3 ", 1)[1].split("## 7.", 1)[0]
    assert "Status: Planned (Next Pipeline Stage)" in planned
    assert "Silhouette" in planned and "ARI" in planned
    assert "regression-based outputs, not cluster results" in planned
    api_doc = readme.split("## 7. API Design", 1)[1].split("## 8.", 1)[0]
    assert set(re.findall(r"\| (?:GET|POST) \| `([^`]+)`", api_doc)) == {
        "/api/v1/health", "/api/v1/missingness", "/api/v1/analysis1/regression",
        "/api/v1/sensitivity/3a", "/api/v1/profile/risk-calculator"}
    assert "uvicorn api.main:app --reload" in readme
    assert "streamlit run dashboard/app.py" in readme


def test_live_tabs_controls_and_profile(monkeypatch):
    calls = []
    request = httpx.request
    def tracked(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return request(method, url, **kwargs)
    monkeypatch.setattr(httpx, "request", tracked)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert_healthy(at)
    assert calls[0][1] == BASE + "/health"
    assert [tab.label for tab in at.tabs] == TABS
    assert len(at.get("plotly_chart")) == 4
    assert [len(tab.get("plotly_chart")) for tab in at.tabs] == [3, 1, 0]
    assert [heading.value for heading in at.tabs[2].subheader][0] == "Individual Lifestyle Risk Profiler"
    assert any(heading.value == "Lifestyle Phenotype Clustering (K-Means — Pending)"
               for heading in at.tabs[2].subheader)
    assert any("Planned (Next Pipeline Stage)" in item.value for item in at.tabs[2].markdown)
    assert at.tabs[0].slider(key="mnar_delta").value == 0
    assert at.tabs[1].selectbox(key="outcome").options == ["Depression PHQ-9", "Poor General Health", "Anxiety"]
    assert at.tabs[2].number_input(key="sleep").value == 8.0
    assert [expander.label for expander in at.expander] == ["Full Coefficient Table"]
    assert not at.get("json")
    assert metrics(at)["Cohort N"] == "6,064"
    assert metrics(at)["Total Variables"] == "55"
    assert metrics(at)["Analytic N"] == "6,064"
    assert metrics(at)["Imputations (m=5)"] == "5"
    assert any("Precomputed (Model 1A)" in item.value for item in at.markdown)
    forest = json.loads(at.tabs[1].get("plotly_chart")[0].proto.spec)
    assert forest["layout"]["xaxis"]["type"] == "log"
    assert forest["layout"]["paper_bgcolor"] == "white"
    assert any(shape.get("x0") == 1 for shape in forest["layout"]["shapes"])
    reference = next(item for item in forest["layout"]["annotations"] if item["text"] == "OR = 1.0")
    assert reference["x"] == 0 and reference["xref"] == "x"
    assert 1 in forest["layout"]["xaxis"]["tickvals"]
    assert all("error_x" in trace for trace in forest["data"])
    assert {trace["marker"]["color"] for trace in forest["data"]} <= {"#0D9488", "#E11D48", "#334155"}
    at.selectbox(key="module").set_value("DPQ_L").run()
    assert_healthy(at)
    assert metrics(at)["Total Variables"] == "9"
    expected = httpx.get(BASE + "/missingness", params={"module": "DPQ_L"}, timeout=90).json()
    assert metrics(at)["Total Structural NAs"] == f"{sum(row['structural_na_n'] for row in expected['breakdown']):,}"
    assert metrics(at)["Total True NAs"] == f"{sum(row['true_na_n'] for row in expected['breakdown']):,}"
    diagnostic = next(table.value for table in at.dataframe if "Imputed Mean" in table.value)
    assert len(diagnostic) == 9 and all(name.startswith("DPQ") for name in diagnostic.Variable)
    at.toggle(key="include_diag").set_value(False).run()
    assert_healthy(at)
    assert not any("Imputed Mean" in table.value for table in at.dataframe)
    at.slider(key="threshold").set_value(12).run()
    assert_healthy(at)
    assert any("Live Rubin-Pooled" in item.value for item in at.markdown)
    at.selectbox(key="outcome").set_value("anxiety")
    at.slider(key="ages").set_value((30, 60))
    at.selectbox(key="reg_gender").set_value("2").run()
    assert_healthy(at)
    assert at.slider(key="threshold").disabled
    reg_calls = [call for call in calls if call[1].endswith("/analysis1/regression")]
    assert reg_calls[-1][2]["params"] == dict(outcome="anxiety", phq9_threshold=10,
        include_diet=False, age_min=30, age_max=60, gender="2")
    assert any("Omitted Terms:" in warning.value and "RIAGENDR" in warning.value for warning in at.warning)
    at.selectbox(key="setting").set_value("Complete_Case")
    at.slider(key="mnar_delta").set_value(2).run()
    assert_healthy(at)
    current = next(table.value for table in at.dataframe if "Significance Flip" in table.value)
    assert set(current.Shift) == {2}
    assert current.loc[current.Exposure.eq("Sleep | >9 h"), "Significance Flip"].iloc[0]
    assert metrics(at)["Flipped Terms"] == "1"
    at.number_input(key="sleep").set_value(6.0)
    at.number_input(key="sedentary").set_value(8.0)
    at.number_input(key="activity").set_value(30.0)
    at.selectbox(key="work").set_value("Not working")
    at.number_input(key="bmi").set_value(31.0)
    at.selectbox(key="profile_gender").set_value(2)
    submit(at)
    assert_healthy(at)
    post_calls = [call for call in calls if call[0] == "POST"]
    assert len(post_calls) == 1 and post_calls[0][2]["json"] == PROFILE
    result = httpx.post(BASE + "/profile/risk-calculator", json=PROFILE, timeout=90).json()
    assert metrics(at)["Predicted Risk"] == f"{result['predicted_probability']:.1%}"
    assert metrics(at)["Healthy Baseline"] == f"{result['baseline_probability']:.1%}"
    assert metrics(at)["Relative Risk"] == f"{result['relative_risk_ratio']:.2f}x"
    assert len(at.get("plotly_chart")) == 5
    assert [len(tab.get("plotly_chart")) for tab in at.tabs] == [3, 1, 1]
    assert {call[1].removeprefix(BASE) for call in calls} == {
        "/health", "/missingness", "/analysis1/regression", "/sensitivity/3a", "/profile/risk-calculator"}
    drivers = json.loads(at.tabs[2].get("plotly_chart")[0].proto.spec)
    assert drivers["layout"]["xaxis"]["range"][0] == -drivers["layout"]["xaxis"]["range"][1]
    assert not at.get("json")
    at.run()
    assert_healthy(at)
    assert sum(call[0] == "POST" for call in calls) == 1


def test_disconnected_backend_is_friendly(monkeypatch):
    def disconnected(*args, **kwargs):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(httpx, "request", disconnected)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    assert not at.exception
    assert any("Unable to connect to the API" in error.value for error in at.error)
    assert any("Disconnected" in item.value for item in at.markdown)
    assert not at.tabs


@pytest.mark.parametrize("route,status,detail", [
    ("/health", 503, "Service temporarily unavailable"),
    ("/missingness", 503, "Missing missingness_breakdown.csv"),
    ("/analysis1/regression", 422, "Insufficient subgroup sample"),
    ("/sensitivity/3a", 503, "Missing MNAR data"),
    ("/profile/risk-calculator", 422, [{"loc": ["body", "age"], "msg": "Invalid age"}]),
])
def test_endpoint_errors_render_detail(monkeypatch, payloads, route, status, detail):
    def respond(method, url, **kwargs):
        suffix = url.removeprefix(BASE)
        return httpx.Response(status if suffix == route else 200,
                              json={"detail": detail} if suffix == route else payloads[suffix])
    monkeypatch.setattr(httpx, "request", respond)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    if route == "/profile/risk-calculator":
        submit(at)
    assert not at.exception
    assert any(f"HTTP {status}" in error.value for error in at.error)
    expected = "body.age: Invalid age" if isinstance(detail, list) else detail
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
    assert calls.count(BASE + "/missingness") == 2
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


def test_failed_resubmission_clears_previous_result(monkeypatch, payloads):
    fail_profile = False
    def respond(method, url, **kwargs):
        suffix = url.removeprefix(BASE)
        if fail_profile and method == "POST":
            return httpx.Response(503, json={"detail": "Model coefficients unavailable"})
        return httpx.Response(200, json=payloads[suffix])
    monkeypatch.setattr(httpx, "request", respond)
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    submit(at)
    assert_healthy(at)
    assert metrics(at)["Predicted Risk"] != "-"
    fail_profile = True
    submit(at)
    assert not at.exception
    assert any("Model coefficients unavailable" in error.value for error in at.error)
    assert metrics(at)["Predicted Risk"] == "-"
    assert len(at.get("plotly_chart")) == 4
