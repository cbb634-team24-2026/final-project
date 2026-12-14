"""Regression checks for the preserved NHANES logic and new aggregate outputs."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import warnings

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "nhanes-clustering-mpl"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import nbformat
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import adjusted_rand_score
from sklearn.preprocessing import StandardScaler

import clustering as ca

HERE = Path(__file__).resolve().parent


def test_special_codes_are_variable_specific():
    raw = pd.DataFrame({"DMDEDUC2": [7, 9, 77, 99, 5], "general_health": [7, 9, 77, 99, 1],
                        "RIDRETH3": [7, 1, 2, 3, 4], "DMDHHSIZ": [7] * 5,
                        "RIDAGEYR": [77] * 5, "OCQ180": [80, 77777, 99999, 40, 0]})
    original = raw.copy(deep=True)
    clean, audit = ca.sanitize_source(raw)
    assert clean.DMDEDUC2.isna().sum() == clean.general_health.isna().sum() == 4
    assert clean.RIDRETH3.iloc[0] == 7 and clean.DMDHHSIZ.eq(7).all()
    assert clean.RIDAGEYR.eq(77).all() and clean.OCQ180.iloc[0] == 80
    assert clean.OCQ180.isna().sum() == 2
    assert audit.replaced_n.sum() == 10
    pd.testing.assert_frame_equal(raw, original)


def test_preserve_skip_rules_diet_and_pa_repair():
    data = pd.DataFrame({"SLD012": [6.] * 6, "SLD013": [8.] * 6, "pa_repaired": [True, False, False, False, False, False],
                         "mvpa_min_wk": [120., 0., 150., 30., 40., 50.], "DR1TKCAL": [2000., 0., 2000., 2000., 2000., 2000.],
                         "valid_diet": [True, True, False, True, True, True], "DR1TPROT": [100.] * 6,
                         "DR1TSFAT": [20.] * 6, "OCQ180": [np.nan, 40., np.nan, np.nan, np.nan, np.nan],
                         "OCD150": [2., 1., 1., np.nan, 3., 4.], "FNQ510": [5., 1., 2., np.nan, 3., 4.],
                         "FNQ520": [np.nan, 2., 3., np.nan, 1., np.nan]})
    for col in ca.feature_sets["all"]:
        if col not in data:
            data[col] = 1.
    original = data.copy(deep=True)
    result = ca.derive_clustering_features(data)
    assert result.sleep_duration_diff.eq(2).all()
    assert np.isnan(result.mvpa_min_wk.iloc[0]) and result.mvpa_min_wk.iloc[1] == 0
    assert result.energy_kcal.iloc[1:3].isna().all()
    assert result.protein_kcal_pct.iloc[0] == 20 and result.satfat_kcal_pct.iloc[0] == 9
    assert result.work_hours_wk.iloc[[0, 4, 5]].eq(0).all()
    assert result.work_hours_wk.iloc[2:4].isna().all()
    np.testing.assert_equal(result.anxiety_frequency.to_numpy(), [0., 4., 3., np.nan, 2., 1.])
    np.testing.assert_equal(result.anxiety_intensity.to_numpy(), [0., 3., 2., np.nan, 1., np.nan])
    pd.testing.assert_frame_equal(data, original)


def synthetic_data(n=120):
    rng = np.random.default_rng(42)
    data = pd.DataFrame({col: rng.uniform(1, 4, n) for col in ca.feature_sets["all"]})
    for col in ca.categorical_cols:
        data[col] = np.tile([1., 2.], n // 2)
    for col in ca.ordinal_cols:
        data[col] = np.tile([1., 2., 3.], n // 3)
    data["cluster"] = np.repeat([0, 1, 2], n // 3)
    data["phq9_score"] = np.r_[np.zeros(n - 4), [2., 5., 10., 27.]]
    return data


def test_log_transform_before_scaling_preserves_raw_values():
    data = synthetic_data()
    data["mvpa_min_wk"] = np.r_[np.zeros(115), [50, 150, 300, 500, 10000]]
    original = data.copy(deep=True)
    audit = ca.skewness_audit(data)
    log_cols = audit.loc[audit["transform"].eq("log1p"), "variable"].tolist()
    assert "mvpa_min_wk" in log_cols
    assert not set(ca.ordinal_cols) & set(log_cols)
    X = ca.prepare_clustering_data(data, "lifestyle", log_columns=log_cols)
    expected = StandardScaler().fit_transform(np.log1p(data[["mvpa_min_wk"]])).ravel()
    np.testing.assert_allclose(X.mvpa_min_wk, expected)
    pd.testing.assert_frame_equal(data, original)


def test_one_hot_distance_and_all_weights():
    data = synthetic_data()
    X = ca.prepare_clustering_data(data, "all")
    block = X.filter(like="RIAGENDR_")
    assert np.square(block.iloc[0] - block.iloc[1]).sum() == pytest.approx(1.)
    baseline = ca.prepare_clustering_data(data, "lifestyle")
    np.testing.assert_allclose(ca.prepare_clustering_data(data, "lifestyle", "equal_group"), baseline / np.sqrt(10))
    np.testing.assert_allclose(ca.prepare_clustering_data(data, "lifestyle", "lifestyle_focused"), baseline * np.sqrt(2 / 10))
    for scheme in ca.WEIGHTINGS:
        weighted = ca.prepare_clustering_data(data, "all", scheme)
        for group, cols in ca.feature_groups.items():
            weight = 1 if scheme == "equal_feature" else (2 if scheme == "lifestyle_focused" and group == "lifestyle" else 1) / len(cols)
            for col in cols:
                names = [name for name in X if name == col or name.startswith(col + "_")]
                np.testing.assert_allclose(weighted[names], X[names] * np.sqrt(weight))


def test_external_tests_table_denominators_and_raw_units():
    data = synthetic_data()
    data.loc[0, "RIAGENDR"] = np.nan
    tests = ca.external_difference_tests(data)
    methods = tests.set_index("variable").test
    assert methods.phq9_score == "Kruskal-Wallis" and methods.RIDAGEYR == "ANOVA"
    assert methods.DMDEDUC2 == methods.general_health == "Chi-square"
    assert set(tests.variable) == set(ca.demo_cols + ca.health_cols)
    assert tests.p_value.between(0, 1).all() and tests.bh_q_value.between(0, 1).all()
    table, numeric = ca.profile_table(data, tests)
    assert table.loc[table.role.eq("clustering input"), "p_value"].isna().all()
    gender = table.loc[table.variable.eq("RIAGENDR")]
    assert gender.loc[gender.statistic.eq("Observed n"), "Cluster 1"].iloc[0] == "39"
    assert gender.loc[gender.statistic.eq("Level 1, n (% observed)"), "Cluster 1"].iloc[0] == "19 (48.7%)"
    actual = numeric.loc[numeric.variable.eq("mvpa_min_wk") & numeric.group.eq("Cluster 1")].iloc[0]
    assert actual["mean"] == pytest.approx(data.loc[data.cluster.eq(0), "mvpa_min_wk"].mean())
    assert table.iloc[0]["Cluster 1"] == "40 (33.3%)"


def test_degenerate_external_tests_return_status_without_warnings():
    data = synthetic_data()
    data["BMI"] = 22.
    data["general_health"] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        tests = ca.external_difference_tests(data).set_index("variable")
    assert tests.loc["BMI", "test"] == "Not estimable"
    assert tests.loc["general_health", "test"] == "Not estimable"


@pytest.fixture(scope="module")
def real_primary():
    data, _, source = ca.load_clustering_data()
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest = json.loads((HERE / "outputs/run_manifest.json").read_text())
    result = ca.run_clustering(data, "lifestyle", manifest["selected_k"], log_columns=manifest["log_columns"])
    yield data, manifest, result
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before == manifest["input_sha256"]


def test_executed_outputs_match_actual_raw_data(real_primary):
    original, manifest, result = real_primary
    data, model, metrics, X = result
    k_grid = pd.read_csv(HERE / "outputs/k_evaluation.csv")
    schemes = pd.read_csv(HERE / "outputs/weighting_comparison.csv")
    assert k_grid.k.tolist() == list(range(2, 9)) and len(schemes) == 9
    assert manifest["selected_k"] == k_grid.loc[k_grid.silhouette.idxmax(), "k"]
    assert model.random_state == 42 and model.n_init == 20
    pd.testing.assert_frame_equal(data[ca.lifestyle_cols], original.loc[data.index, ca.lifestyle_cols])
    tests = ca.external_difference_tests(data)
    table, numeric = ca.profile_table(data, tests)
    saved = pd.read_csv(HERE / "outputs/cluster_continuous_summary.csv")
    pd.testing.assert_frame_equal(numeric, saved, check_exact=False, rtol=1e-10, atol=1e-10)
    assert metrics["n_samples"] == schemes.iloc[0].n_samples
    assert metrics["silhouette"] == pytest.approx(schemes.iloc[0].silhouette)
    assert np.isfinite(X).all().all()


def test_pca_named_centers_emit_no_warning(real_primary):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        fig, variance = ca.plot_clusters(real_primary[2])
        fig.canvas.draw()
        plt.close(fig)
    assert 0 < variance.sum() <= 100


def test_notebook_completed_every_cell_without_stderr():
    nb = nbformat.read(HERE / "cluster_analysis.ipynb", as_version=4)
    cells = [cell for cell in nb.cells if cell.cell_type == "code"]
    assert all(cell.execution_count for cell in cells)
    for cell in cells:
        for output in cell.get("outputs", []):
            assert output.output_type != "error"
            assert not (output.output_type == "stream" and output.name == "stderr" and output.text.strip())
    report = json.loads((HERE / "outputs/execution_validation.json").read_text())
    assert report == dict(executed_code_cells=len(cells), errors=0, stderr_outputs=0, warnings_policy="error")
