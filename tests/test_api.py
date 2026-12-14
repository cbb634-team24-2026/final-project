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
    ("anxiety", False, "1D", 6064), ("obesity", False, "1E", 6064),
    ("general_health", True, "1B_diet", 4793), ("anxiety", True, "1D_diet", 4793),
    ("obesity", True, "1E_diet", 4793),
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
    assert not any(r["term_group"] in {"BMI", "bmi_cat"} for r in result["results"])
    assert sum(r["core_exposure"] for r in result["results"]) == 7
    if outcome == "obesity":
        events = []
        for path in main.mi_paths():
            df = main.read_csv(path)
            eligible = df.RIDSTATR.eq(2) & df.RIDAGEYR.ge(20)
            if diet:
                eligible &= df.DR1DRSTZ.eq(1) & df.DR1TKCAL.gt(0)
            events.append(int(df.loc[eligible, "BMI"].ge(30).sum()))
        assert result["results"][0]["events_per_imputation"] == events
    for row in result["results"]:
        assert row["N"] == n and row["N_per_imputation"] == [n] * 5
        assert row["OR"] == expected.loc[row["term"], "OR"]
    assert any(row["p_value"] is None for row in result["results"] if row["is_reference"])


@pytest.mark.parametrize("outcome", ["phq9", "general_health", "anxiety", "obesity"])
def test_live_pooling_reproduces_precomputed(client, outcome):
    live = main.live_regression(outcome, 10, False, 20, 80, "all", main.data_signature())
    fast = estimates(get(client, "/analysis1/regression", outcome=outcome))
    assert {r["term"] for r in live if not r["is_reference"]} == set(fast)
    for row in live:
        if not row["is_reference"]:
            for field in ["log_OR", "SE", "OR", "CI_low", "CI_high", "p_value", "FMI"]:
                assert row[field] == pytest.approx(fast[row["term"]][field], rel=1e-7, abs=1e-9)


@pytest.mark.parametrize("params", [
    {"phq9_threshold": 12}, {"outcome": "obesity", "gender": "2"}, {"age_min": 30, "age_max": 60},
    {"gender": "1"}, {"gender": "2"}, {"phq9_threshold": 8, "include_diet": True},
    {"outcome": "general_health", "include_diet": True, "age_min": 30},
    {"outcome": "obesity", "include_diet": True, "age_max": 65},
    {"outcome": "anxiety", "age_min": 30, "age_max": 60, "gender": "2"},
])
def test_live_regression_real_five_imputations(client, params):
    result = get(client, "/analysis1/regression", **params)
    assert result["mode"] == "live_rubin_pooled"
    rows = estimates(result)
    assert all(row["m"] == 5 for row in rows.values())
    assert not any(r["term_group"] == "bmi_cat" for r in result["results"])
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
        positive = (data.BMI.ge(30) if outcome == "obesity" else
                    data.FNQ510.isin([1, 2]) if outcome == "anxiety" else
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


def test_bmi_threshold_missingness_and_no_leakage():
    engine = main.pipeline()
    raw = main.read_csv(main.RAW_PATH)
    ids = raw.index[raw.RIDSTATR.eq(2) & raw.RIDAGEYR.ge(20)][:3]
    raw.loc[ids, "BMI"] = [29.99, 30.0, math.nan]
    features = engine.build_analytic_features(raw)
    assert features.loc[ids[:2], "obesity"].tolist() == [0, 1]
    assert pd.isna(features.loc[ids[2], "obesity"])
    with pytest.raises(ValueError, match="BMI defines obesity"):
        engine.design_matrix(features, "obesity", adjust_bmi=True)
    cc, x = engine.design_matrix(features, "phq9_depressed_10", strict_cc=True)
    assert cc.BMI.isna().any() and not any("bmi" in c.lower() for c in x)
    assert not cc.pa_repaired.any() and not cc.work_hours_fallback.any()


@pytest.mark.parametrize("outcome", ["phq9", "general_health", "anxiety"])
@pytest.mark.parametrize("diet", [False, True])
def test_bmi_sensitivity_same_cohort(client, outcome, diet):
    params = dict(outcome=outcome, include_diet=diet)
    primary = estimates(get(client, "/analysis1/regression", **params))
    adjusted = get(client, "/analysis1/regression", **params, adjust_bmi=True)
    rows = estimates(adjusted)
    assert adjusted["parameters"]["adjust_bmi"]
    assert len(rows.keys() - primary.keys()) == 3
    assert all(t.startswith("bmi_cat[") for t in rows.keys() - primary.keys())
    assert {t for t,r in rows.items() if r["core_exposure"]} == set(main.pipeline().CORE)
    assert len(main.pipeline().CORE) == 7
    for field in ["N_per_imputation", "events_per_imputation"]:
        assert rows["Intercept"][field] == primary["Intercept"][field]
    live = main.live_regression(outcome, 10, diet, 20, 80, "all", main.data_signature(), True)
    for row in live:
        if not row["is_reference"]:
            assert row["OR"] == pytest.approx(rows[row["term"]]["OR"])
    subgroup = get(client, "/analysis1/regression", **params, gender="2", adjust_bmi=True)
    assert subgroup["mode"] == "live_rubin_pooled"
    assert "bmi_cat[Obese (>=30)]" in estimates(subgroup)
    assert not any(r["term_group"] == "RIAGENDR" for r in subgroup["results"])


def test_mnar_full_curve_and_five_settings(client):
    result = get(client, "/sensitivity/3a", mnar_delta=2)
    assert set(result["available_settings"]) == {"MAR_MI", "BMI_adjusted", "Complete_Case", "WTMEC2YR_freq_HC0", "Exclude_pregnant"}
    assert len(result["comparisons"]) == 113
    assert len(result["offset_curve"]) == 63 and len(result["tipping_point"]) == 7
    assert {row["delta"] for row in result["offset_curve"]} == set(range(-4, 5))
    assert all(row["delta"] == 2 for row in result["tipping_point"])
    sleep = next(row for row in result["tipping_point"] if row["term"] == "sleep_cat[>9h]")
    assert sleep["significance_flip"] and sleep["nearest_positive_tip"] == 2
    assert sleep["flipping_deltas"] == [-4, -3, -2, -1, 2, 3]
    for setting in result["available_settings"]:
        filtered = get(client, "/sensitivity/3a", setting=setting)
        assert len(filtered["comparisons"]) == (25 if setting == "BMI_adjusted" else 22)
        assert sum(r["core_exposure"] for r in filtered["comparisons"]) == 7
        assert any(r["term_group"] == "bmi_cat" for r in filtered["comparisons"]) == (setting == "BMI_adjusted")
        if setting == "Complete_Case":
            assert filtered["comparisons"][0]["N"] == 4465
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
             + beta["work_hours_cat[Not working]"])
    assert result["predicted_probability"] == pytest.approx(1 / (1 + math.exp(-logit)))
    p, b = result["predicted_probability"], result["baseline_probability"]
    assert 0 < b < p < 1
    assert {d["behavior"] for d in result["risk_drivers"]} == {
        "sleep_cat", "work_hours_cat", "sedentary_hrs_day", "meets_pa_guidelines"}
    legacy_free = {k:v for k,v in PROFILE.items() if k != "bmi"}
    assert client.post(PREFIX + "/profile/risk-calculator", json=legacy_free).json() == result
    assert result["relative_risk_ratio"] == pytest.approx(p / b)
    assert sum(d["log_odds_increment"] for d in result["risk_drivers"]) == pytest.approx(
        math.log(p / (1 - p)) - math.log(b / (1 - b)))
    base = client.post(PREFIX + "/profile/risk-calculator", json=result["baseline_profile"]).json()
    assert base["relative_risk_ratio"] == 1
    assert all(d["log_odds_increment"] == 0 for d in base["risk_drivers"])
    assert result["assumed_covariates"] == {"RIDRETH3": 3, "DMDEDUC2": 5, "DMDMARTZ": 1}


@pytest.mark.parametrize("updates,term", [
    ({"sleep_hrs": 7}, None), ({"sleep_hrs": 9}, None), ({"sleep_hrs": 9.1}, "sleep_cat[>9h]"),
    ({"bmi": 18.4}, None), ({"bmi": 18.5}, None),
    ({"bmi": 25}, None), ({"bmi": 30}, None),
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
    ("/analysis1/regression", {"outcome": "obesity", "adjust_bmi": True}),
    ("/analysis1/regression", {"outcome": "obesity", "gender": "2", "adjust_bmi": True}),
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
    assert len(spec["paths"]) == 7
    assert all("200" in operation["responses"] for path in spec["paths"].values() for operation in path.values())


def test_clustering_default_contract_and_saved_results(client):
    result = get(client, "/clustering/profiles")
    assert result["execution_mode"] == "precomputed"
    assert result["parameters"] == dict(mode="lifestyle", k=3, weighting="equal_feature")
    assert result["metrics"]["n_samples"] == 4667
    assert result["metrics"]["silhouette"] == pytest.approx(.1141494273469922)
    assert result["metrics"]["min_cluster_n"] == 977
    assert len(result["heatmap"]) == 30 and len(result["table1"]) > 100
    assert sum(c["n"] for c in result["clusters"]) == 4667
    assert sum(c["cluster_share_pct"] for c in result["clusters"]) == pytest.approx(100)
    pca = result["pca"]
    assert len(pca["centers"]) == 3 and 3 <= len(pca["points"]) <= 1200
    assert 0 < sum(pca["variance_ratio"]) <= 1
    assert {p["cluster"] for p in pca["points"]} == {1, 2, 3}
    assert all(set(p) == {"pc1", "pc2", "cluster"} for p in pca["points"])
    assert [row["k"] for row in result["k_evaluation"]] == list(range(2, 9))
    assert len(result["weighting_comparison"]) == 9
    raw = pd.read_csv(main.CLUSTER_DIR / "outputs" / "cluster_continuous_summary.csv")
    for cell in result["heatmap"]:
        row = raw.loc[raw.variable.eq(cell["variable"]) & raw.group.eq(f"Cluster {cell['cluster']}")].iloc[0]
        assert cell["mean"] == pytest.approx(row["mean"])
        assert cell["median"] == pytest.approx(row["median"])
    assert all(row["bh_q_value"] is not None for row in result["external_summary"])


@pytest.mark.parametrize("mode,k,weighting,n,dimensions", [
    ("lifestyle", 2, "equal_group", 4667, 10),
    ("lifestyle_demo", 3, "lifestyle_focused", 4133, 27),
    ("all", 4, "equal_feature", 3743, 32),
])
def test_clustering_live_roles_and_cache(client, monkeypatch, mode, k, weighting, n, dimensions):
    params = dict(mode=mode, k=k, weighting=weighting)
    result = get(client, "/clustering/profiles", **params)
    assert result["execution_mode"] == "live"
    assert result["parameters"] == params
    assert result["metrics"]["n_samples"] == n
    assert result["metrics"]["n_encoded_features"] == dimensions
    assert len(result["pca"]["centers"]) == k
    assert {row["k"] for row in result["weighting_comparison"]} == {k}
    for row in result["external_summary"]:
        if row["used_for_clustering"]:
            assert row["test"] is None and row["p_value"] is None and row["bh_q_value"] is None
    if mode == "all":
        assert not any(row["role"] == "external" for row in result["table1"])
        assert all(row["p_value"] is None for row in result["table1"])
    engine = main.clustering_inputs(main.clustering_signature())[0]
    def no_repeat(*args, **kwargs):
        raise AssertionError("Repeated request must not read or refit")
    monkeypatch.setattr(engine, "run_clustering", no_repeat)
    monkeypatch.setattr(engine, "load_clustering_data", no_repeat)
    assert get(client, "/clustering/profiles", **params) == result


@pytest.mark.parametrize("params", [{"mode": "bad"}, {"k": 1}, {"k": 9}, {"weighting": "bad"}])
def test_clustering_invalid_queries(client, params):
    assert client.get(PREFIX + "/clustering/profiles", params=params).status_code == 422


def test_clustering_unavailable_preserves_health_and_risk(client, monkeypatch, tmp_path):
    original = get(client, "/health")
    monkeypatch.setattr(main, "CLUSTER_DIR", tmp_path)
    response = client.get(PREFIX + "/clustering/profiles")
    assert response.status_code == 503 and "Clustering requires" in response.json()["detail"]
    assert get(client, "/health") == original
    response = client.post(PREFIX + "/profile/risk-calculator", json=PROFILE)
    assert response.status_code == 200 and response.json()["matched_cluster"] is None


@pytest.mark.parametrize("work,hours", [("Not working", 0), ("Part-time", 20), ("Full-time", 40), ("Overwork", 50)])
def test_risk_match_uses_training_space(client, work, hours):
    import numpy as np
    profile = {**PROFILE, "work_status": work}
    response = client.post(PREFIX + "/profile/risk-calculator", json=profile)
    assert response.status_code == 200
    match = response.json()["matched_cluster"]
    signature = main.clustering_signature()
    engine, _, logs, _ = main.clustering_inputs(signature)
    data, model, _, X = main.clustering_fit(signature)
    training = data[engine.lifestyle_cols].astype(float).copy()
    person = training.median()
    person.update(pd.Series(dict(sleep_avg_hrs=6, sedentary_hrs_day=8, mvpa_min_wk=30, work_hours_wk=hours)))
    for column in training:
        if column in logs:
            training[column] = np.log1p(training[column])
            person[column] = np.log1p(person[column])
    standardized = (person - training.mean()) / training.std(ddof=0)
    expected = int(np.linalg.norm(model.cluster_centers_ - standardized.to_numpy(), axis=1).argmin()) + 1
    assert match["cluster_id"] == expected
    assert match["cluster_share_pct"] == pytest.approx(100 * data.cluster.eq(expected - 1).mean())
    assert match["label"] and match["description"]


def test_clustering_nonfinite_values_become_null(client, monkeypatch):
    import numpy as np
    engine = main.clustering_inputs(main.clustering_signature())[0]
    original = engine.external_difference_tests
    def nonfinite(*args, **kwargs):
        table = original(*args, **kwargs)
        table.loc[:, "p_value"] = np.inf
        table.loc[:, "bh_q_value"] = np.nan
        return table
    main.clustering_payload.cache_clear()
    monkeypatch.setattr(engine, "external_difference_tests", nonfinite)
    try:
        result = get(client, "/clustering/profiles")
        assert all(row["p_value"] is None and row["bh_q_value"] is None for row in result["external_summary"])
        assert all(row["p_value"] is None for row in result["table1"])
    finally:
        main.clustering_payload.cache_clear()


def test_clustering_without_precomputed_artifacts(client, monkeypatch):
    monkeypatch.setattr(main, "artifact_signature", lambda: ())
    result = get(client, "/clustering/profiles")
    assert result["execution_mode"] == "live"
    assert len(result["k_evaluation"]) == 7
    assert len(result["weighting_comparison"]) == 9
    assert result["metrics"]["n_samples"] == 4667


def test_overview_funnel_dictionary_and_json(client):
    result = get(client, "/overview")
    assert result["cohort_n"] == 6064 and result["total_n"] == 11933
    assert [r["n"] for r in result["cohort_funnel"]] == [11933, 6064, 4793, 4667, 3743]
    assert [r["pct_of_baseline"] for r in result["cohort_funnel"]] == pytest.approx(
        [100*n/6064 for n in [11933,6064,4793,4667,3743]])
    assert result["cohort_funnel"][0]["pct_of_baseline"] > 100
    assert {r["parent"] for r in result["cohort_funnel"][2:]} == {"adult"}
    variables = result["variables"]
    assert len(variables) == len({v["code"] for v in variables}) == 23
    bmi = next(v for v in variables if v["code"] == "BMI")
    assert bmi["analytic_role"] == "Health Outcome" and "≥30" in bmi["unit_or_coding"]
    assert len(result["modules"]) == 9
    assert {v["module"] for v in variables} == {m["code"] for m in result["modules"]}
    assert {v["domain"] for v in variables} == {"Lifestyle", "Demographics", "Health & Psych"}
    assert all(v["display_name"] == f"{v['label']} ({v['code']})" and v["unit_or_coding"] for v in variables)
    assert result["variable_labels"]["INDFMPIR"] == "Income-to-poverty ratio"


def test_overview_completeness_denominators_and_structural_zeros(client):
    result = get(client, "/overview")
    signature = main.clustering_signature()
    engine, data, _, _ = main.clustering_inputs(signature)
    rows = {r["code"]: r for r in result["completeness_by_variable"]}
    assert len(rows) == 23
    for row in rows.values():
        assert row["total_n"] == 6064
        assert sum(row[k+"_n"] for k in ["observed", "structural_skip", "true_missing"]) == row["total_n"]
        assert sum(row[k+"_pct"] for k in ["observed", "structural_skip", "true_missing"]) == pytest.approx(100)
        assert row["observed_n"] == int(data[row["code"]].notna().sum())
    assert rows["work_hours_wk"]["structural_skip_n"] == 0
    assert rows["anxiety_intensity"]["structural_skip_n"] == 0
    assert data.loc[data.OCD150.isin([2,3,4]), "work_hours_wk"].eq(0).all()
    assert data.loc[data.FNQ510.eq(5), "anxiety_intensity"].eq(0).all()
    assert rows["energy_kcal"]["structural_skip_n"] == int((data.DR1DRSTZ.notna() & ~data.valid_diet).sum())
    for module in result["completeness_by_module"]:
        selected = [r for r in rows.values() if r["module"] == module["module"]]
        assert module["n_features"] == len(selected)
        assert module["total_n"] == 6064 * len(selected)
        for key in ["observed_n", "structural_skip_n", "true_missing_n"]:
            assert module[key] == sum(r[key] for r in selected)


def test_overview_histograms_match_raw_scale(client):
    import numpy as np
    data = main.clustering_inputs(main.clustering_signature())[1]
    result = get(client, "/overview")
    expected = {"sleep_avg_hrs":[7,9], "mvpa_min_wk":[150], "sedentary_hrs_day":[],
                "work_hours_wk":[35,45], "phq9_score":[10], "BMI":[25,30]}
    assert len(result["distributions"]) == 6
    for dist in result["distributions"]:
        raw = data[dist["code"]].dropna().astype(float)
        assert dist["thresholds"] == expected[dist["code"]]
        assert dist["n_observed"] == sum(dist["counts"]) == len(raw)
        assert dist["n_missing"] == 6064-len(raw)
        assert len(dist["bin_edges"]) == len(dist["counts"])+1
        assert np.diff(dist["bin_edges"]).min() > 0
        assert np.histogram(raw, bins=dist["bin_edges"])[0].tolist() == dist["counts"]
        assert dist["median"] == pytest.approx(raw.median())
        assert dist["q1"] == pytest.approx(raw.quantile(.25))
        assert dist["q3"] == pytest.approx(raw.quantile(.75))
        assert dist["skewness"] == pytest.approx(raw.skew())
    assert next(d for d in result["distributions"] if d["code"] == "mvpa_min_wk")["clustering_transform"] == "log1p"


def test_overview_cache_and_unavailable_data(client, monkeypatch, tmp_path):
    result = get(client, "/overview")
    def no_read(*args, **kwargs):
        raise AssertionError("Overview cache should not reread or recompute")
    monkeypatch.setattr(main, "read_csv", no_read)
    monkeypatch.setattr(main, "build_overview", no_read)
    assert get(client, "/overview") == result
    monkeypatch.setattr(main, "CLUSTER_DIR", tmp_path)
    assert client.get(PREFIX + "/overview").status_code == 503


@pytest.mark.parametrize("nonfinite", [float("nan"), float("inf"), float("-inf")])
def test_overview_nonfinite_summaries_are_null(client, monkeypatch, nonfinite):
    main.overview_payload.cache_clear()
    monkeypatch.setattr(pd.Series, "skew", lambda *args, **kwargs: nonfinite)
    try:
        result = get(client, "/overview")
        assert all(d["skewness"] is None for d in result["distributions"])
    finally:
        main.overview_payload.cache_clear()
