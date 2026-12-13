"""Integration tests against the actual saved CSVs and all five MI datasets."""
import hashlib
import json
import math

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from api import main

PREFIX = "/api/v1"


@pytest.fixture(scope="module")
def client():
    paths = list(main.DATA_DIR.rglob("*.csv")) + [main.RAW_PATH]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    with TestClient(main.app) as test_client:
        yield test_client
    assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def get(client, route, **params):
    response = client.get(PREFIX + route, params=params)
    assert response.status_code == 200, response.text
    # Strict JSON decoding rejects JavaScript NaN/Infinity tokens.
    def reject_constant(value):
        raise AssertionError(f"Non-standard JSON constant: {value}")
    return json.loads(response.text, parse_constant=reject_constant)


def estimates(payload):
    return {row["term"]: row for row in payload["results"] if not row["is_reference"]}


def test_health(client):
    assert get(client, "/health") == dict(status="ok", precomputed_ready=True,
                                         live_recompute_available=True, cohort_n=6064)


def test_health_and_503_without_data(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    data = get(client, "/health")
    assert not data["precomputed_ready"] and not data["live_recompute_available"]
    response = client.get(PREFIX + "/analysis1/regression", params={"phq9_threshold": 11})
    assert response.status_code == 503
    assert "all five MI datasets" in response.json()["detail"]
    assert client.get(PREFIX + "/missingness").status_code == 503
    assert client.get(PREFIX + "/analysis1/regression").status_code == 503
    assert client.get(PREFIX + "/sensitivity/3a").status_code == 503
    assert client.post(PREFIX + "/profile/risk-calculator", json=PROFILE).status_code == 503


def test_missingness_filters_nulls_and_optional_diagnostics(client, monkeypatch):
    all_data = get(client, "/missingness")
    assert len(all_data["breakdown"]) == 55
    assert all_data["mechanism_tests"] and all_data["imputation_diagnostics"]
    assert any(value is None for row in all_data["breakdown"] for value in row.values())
    dpq = get(client, "/missingness", module="DPQ")
    assert len(dpq["breakdown"]) == 9
    assert all(row["module"] == "DPQ_L" for row in dpq["breakdown"])
    assert all(row["variable"].startswith("DPQ") for row in dpq["mechanism_tests"] + dpq["imputation_diagnostics"])
    assert dpq["breakdown"] == get(client, "/missingness", module="DPQ_L")["breakdown"]
    reader = main.read_csv
    def without_diag(path):
        assert path.name != "imputation_diagnostics.csv"
        return reader(path)
    monkeypatch.setattr(main, "read_csv", without_diag)
    assert get(client, "/missingness", include_imputation_diag=False)["imputation_diagnostics"] is None


@pytest.mark.parametrize("outcome,diet,model,n", [
    ("phq9", False, "1A", 6064), ("general_health", False, "1B", 6064), ("phq9", True, "1C", 4793),
])
def test_fast_regression_matches_saved_results(client, monkeypatch, outcome, diet, model, n):
    def no_live(*args, **kwargs):
        pytest.fail("Fast path must not load or fit MI data")
    monkeypatch.setattr(main, "live_regression", no_live)
    result = get(client, "/analysis1/regression", outcome=outcome, include_diet=diet)
    assert result["mode"] == "precomputed" and result["model"] == model
    expected = main.read_csv(main.DATA_DIR / "analysis1_forest_results.csv")
    expected = expected.loc[expected.model.eq(model)].set_index("term")
    assert len(result["results"]) == len(expected)
    for row in result["results"]:
        assert row["N"] == n and row["N_per_imputation"] == [n] * 5
        assert row["OR"] == expected.loc[row["term"], "OR"]
    assert any(row["p_value"] is None for row in result["results"] if row["is_reference"])


def test_live_pooling_reproduces_precomputed(client):
    live = main.live_regression("phq9", 10, False, 20, 80, "all", main.data_signature())
    fast = estimates(get(client, "/analysis1/regression"))
    for row in live:
        if not row["is_reference"]:
            for field in ["log_OR", "SE", "OR", "CI_low", "CI_high", "p_value", "FMI"]:
                assert row[field] == pytest.approx(fast[row["term"]][field], rel=1e-7, abs=1e-9)


@pytest.mark.parametrize("params", [
    {"phq9_threshold": 12}, {"outcome": "anxiety"}, {"age_min": 30, "age_max": 60},
    {"gender": "1"}, {"gender": "2"}, {"phq9_threshold": 8, "include_diet": True},
    {"outcome": "general_health", "include_diet": True},
    {"outcome": "anxiety", "age_min": 30, "age_max": 60, "gender": "2"},
])
def test_live_regression_real_five_imputations(client, params):
    result = get(client, "/analysis1/regression", **params)
    assert result["mode"] == "live_rubin_pooled"
    rows = estimates(result)
    assert all(row["m"] == 5 for row in rows.values())
    assert all(0 < row["CI_low"] <= row["OR"] <= row["CI_high"] for row in rows.values())
    assert all(0 <= row["p_value"] <= 1 for row in rows.values())
    if "gender" in params:
        assert result["omitted_terms"]
        assert "RIAGENDR[2]" not in rows
    if params.get("include_diet"):
        assert "sugar_kcal_pct_per10" in rows
    # Independently count selected records/events directly from the raw MI CSVs.
    counts, events = [], []
    for path in main.mi_paths():
        data = pd.read_csv(path)
        mask = data.RIDSTATR.eq(2) & data.RIDAGEYR.between(params.get("age_min", 20), params.get("age_max", 80))
        if "gender" in params:
            mask &= data.RIAGENDR.eq(int(params["gender"]))
        if params.get("include_diet"):
            mask &= data.DR1DRSTZ.eq(1) & data.DR1TKCAL.gt(0)
        data = data.loc[mask]
        outcome = params.get("outcome", "phq9")
        positive = (data.FNQ510.isin([1, 2]) if outcome == "anxiety" else
                    data.general_health.isin([4, 5]) if outcome == "general_health" else
                    data[[f"DPQ{i:03d}" for i in range(10, 100, 10)]].sum(axis=1, min_count=9).ge(params.get("phq9_threshold", 10)))
        counts.append(len(data))
        events.append(int(positive.sum()))
    assert rows["Intercept"]["N_per_imputation"] == counts
    assert rows["Intercept"]["events_per_imputation"] == events


def test_live_cache_and_missing_one_imputation(client, monkeypatch, tmp_path):
    params = {"phq9_threshold": 11}
    first = get(client, "/analysis1/regression", **params)
    info = main.live_regression.cache_info()
    assert get(client, "/analysis1/regression", **params) == first
    assert main.live_regression.cache_info().hits == info.hits + 1
    paths = main.mi_paths()
    monkeypatch.setattr(main, "mi_paths", lambda: (*paths[:4], tmp_path / "nhanes_mi_5.csv"))
    assert not get(client, "/health")["live_recompute_available"]
    response = client.get(PREFIX + "/analysis1/regression", params=params)
    assert response.status_code == 503
    assert "nhanes_mi_5.csv" in response.json()["detail"]
    assert get(client, "/analysis1/regression")["mode"] == "precomputed"


def test_mnar_full_curve_and_four_settings(client):
    result = get(client, "/sensitivity/3a", mnar_delta=2)
    assert set(result["available_settings"]) == {"MAR_MI", "Complete_Case", "WTMEC2YR_freq_HC0", "Exclude_pregnant"}
    assert len(result["comparisons"]) == 100
    assert len(result["offset_curve"]) == 90 and len(result["tipping_point"]) == 10
    assert {row["delta"] for row in result["offset_curve"]} == set(range(-4, 5))
    assert all(row["delta"] == 2 for row in result["tipping_point"])
    sleep = next(row for row in result["tipping_point"] if row["term"] == "sleep_cat[>9h]")
    assert sleep["significance_flip"] and sleep["nearest_positive_tip"] == 2
    assert sleep["flipping_deltas"] == [-4, -3, -2, -1, 2, 3]
    for setting in result["available_settings"]:
        filtered = get(client, "/sensitivity/3a", setting=setting)
        assert len(filtered["comparisons"]) == 25
        assert {row["setting"] for row in filtered["comparisons"]} == {setting}
        assert filtered["offset_curve"] == result["offset_curve"]
    fast = estimates(get(client, "/analysis1/regression"))
    for row in get(client, "/sensitivity/3a")["tipping_point"]:
        assert row["OR"] == pytest.approx(fast[row["term"]]["OR"])
        assert not row["significance_flip"]


PROFILE = dict(sleep_hrs=6, sedentary_hrs=8, mvpa_min_wk=30,
               work_status="Not working", bmi=31, age=45, gender=2, indfmpir=2)


def test_risk_probability_ratio_and_log_odds_decomposition(client):
    response = client.post(PREFIX + "/profile/risk-calculator", json=PROFILE)
    assert response.status_code == 200, response.text
    result = response.json()
    beta = {k: v["log_OR"] for k, v in estimates(get(client, "/analysis1/regression")).items()}
    logit = (beta["Intercept"] + beta["RIDAGEYR_per10"] * 4.5 + beta["RIAGENDR[2]"]
             + beta["INDFMPIR"] * 2 + beta["sleep_cat[<7h]"] + beta["sedentary_hrs_day"] * 8
             + beta["work_hours_cat[Not working]"] + beta["bmi_cat[Obese (>=30)]"])
    assert result["predicted_probability"] == pytest.approx(1 / (1 + math.exp(-logit)))
    p, b = result["predicted_probability"], result["baseline_probability"]
    assert 0 < b < p < 1
    assert result["relative_risk_ratio"] == pytest.approx(p / b)
    assert sum(d["log_odds_increment"] for d in result["risk_drivers"]) == pytest.approx(
        math.log(p / (1 - p)) - math.log(b / (1 - b)))
    base = client.post(PREFIX + "/profile/risk-calculator", json=result["baseline_profile"]).json()
    assert base["relative_risk_ratio"] == 1
    assert all(d["log_odds_increment"] == 0 for d in base["risk_drivers"])
    assert result["assumed_covariates"] == {"RIDRETH3": 3, "DMDEDUC2": 5, "DMDMARTZ": 1}


@pytest.mark.parametrize("updates,term", [
    ({"sleep_hrs": 7}, None), ({"sleep_hrs": 9}, None), ({"sleep_hrs": 9.1}, "sleep_cat[>9h]"),
    ({"bmi": 18.4}, "bmi_cat[Underweight (<18.5)]"), ({"bmi": 18.5}, None),
    ({"bmi": 25}, "bmi_cat[Overweight (25-29.9)]"), ({"bmi": 30}, "bmi_cat[Obese (>=30)]"),
    ({"mvpa_min_wk": 150}, None), ({"mvpa_min_wk": 149}, "meets_pa_guidelines"),
    ({"work_status": "Part-time"}, "work_hours_cat[Part-time (<35h)]"),
    ({"work_status": "Overwork"}, "work_hours_cat[Overwork (>45h)]"),
])
def test_risk_category_boundaries(client, updates, term):
    profile = dict(PROFILE, sleep_hrs=8, sedentary_hrs=4, mvpa_min_wk=150, work_status="Full-time", bmi=22)
    profile.update(updates)
    result = client.post(PREFIX + "/profile/risk-calculator", json=profile).json()
    delta = sum(row["log_odds_increment"] for row in result["risk_drivers"])
    expected = estimates(get(client, "/analysis1/regression"))[term]["log_OR"] if term else 0
    if term == "meets_pa_guidelines":
        expected = -expected
    assert delta == pytest.approx(expected)


@pytest.mark.parametrize("route,params", [
    ("/analysis1/regression", {"outcome": "invalid"}),
    ("/analysis1/regression", {"phq9_threshold": 4}),
    ("/analysis1/regression", {"phq9_threshold": 16}),
    ("/analysis1/regression", {"age_min": 19}),
    ("/analysis1/regression", {"age_max": 81}),
    ("/analysis1/regression", {"age_min": 60, "age_max": 30}),
    ("/analysis1/regression", {"gender": "3"}),
    ("/analysis1/regression", {"age_min": 20, "age_max": 20}),
    ("/missingness", {"module": "invalid"}),
    ("/sensitivity/3a", {"setting": "invalid"}),
    ("/sensitivity/3a", {"mnar_delta": 5}),
    ("/sensitivity/3a", {"mnar_delta": -5}),
])
def test_invalid_queries(client, route, params):
    assert client.get(PREFIX + route, params=params).status_code == 422


@pytest.mark.parametrize("change", [{"sleep_hrs": -1}, {"sedentary_hrs": 25}, {"mvpa_min_wk": -1},
                                    {"age": 19}, {"gender": 3}, {"work_status": "unknown"},
                                    {"bmi": 0}, {"indfmpir": 6}, {"unexpected": 1}])
def test_invalid_profile(client, change):
    assert client.post(PREFIX + "/profile/risk-calculator", json={**PROFILE, **change}).status_code == 422


def test_cors_and_openapi(client):
    response = client.options(PREFIX + "/profile/risk-calculator", headers={
        "Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Content-Type"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-credentials" not in response.headers
    spec = client.get("/openapi.json").json()
    assert len(spec["paths"]) == 5
    assert all("200" in operation["responses"] for path in spec["paths"].values() for operation in path.values())
