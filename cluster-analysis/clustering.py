"""Complete-case, unweighted NHANES lifestyle clustering and external profiles.

Feature weights scale Euclidean distances; they are not NHANES survey weights.
All input data stay unchanged. Only aggregate tables and figures are exported.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import calinski_harabasz_score, silhouette_score
from sklearn.preprocessing import StandardScaler
from statsmodels.stats.multitest import multipletests
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
RANDOM_STATE, N_INIT, SKEW_THRESHOLD = 42, 20, 1.0
lifestyle_cols = ["sleep_avg_hrs", "sleep_duration_diff", "mvpa_min_wk",
                  "sedentary_hrs_day", "energy_kcal", "protein_kcal_pct",
                  "sugar_kcal_pct", "fiber_per_1000kcal", "satfat_kcal_pct", "work_hours_wk"]
demo_cols = ["RIDAGEYR", "RIAGENDR", "RIDRETH3", "DMDEDUC2", "DMDMARTZ",
             "DMDHHSIZ", "INDFMPIR", "DMDBORN4"]
health_cols = ["BMI", "phq9_score", "general_health", "anxiety_frequency", "anxiety_intensity"]
categorical_cols = ["RIAGENDR", "RIDRETH3", "DMDMARTZ", "DMDBORN4"]
ordinal_cols = ["DMDEDUC2", "general_health", "anxiety_frequency", "anxiety_intensity"]
continuous_cols = lifestyle_cols + ["RIDAGEYR", "DMDHHSIZ", "INDFMPIR", "BMI", "phq9_score"]
feature_groups = {"lifestyle": lifestyle_cols, "demographics": demo_cols, "health": health_cols}
feature_sets = {"lifestyle": lifestyle_cols, "lifestyle_demo": lifestyle_cols + demo_cols,
                "all": lifestyle_cols + demo_cols + health_cols}
WEIGHTINGS = ("equal_feature", "equal_group", "lifestyle_focused")
# Restrict categorical domains, not every occurrence of numbers like 7 or 9.
VALID_CODES = {
    "RIAGENDR": [1, 2], "RIDRETH3": [1, 2, 3, 4, 6, 7], "DMDEDUC2": [1, 2, 3, 4, 5],
    "DMDMARTZ": [1, 2, 3], "DMDBORN4": [1, 2], "general_health": [1, 2, 3, 4, 5],
    "FNQ510": [1, 2, 3, 4, 5], "FNQ520": [1, 2, 3], "OCD150": [1, 2, 3, 4],
    **{f"DPQ{i:03d}": [0, 1, 2, 3] for i in range(10, 100, 10)},
}


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def cleaning_directory():
    for name in ("data-cleaning", "final-project-data_processing"):
        path = ROOT / name
        if (path / "01_clean_codes.py").is_file():
            return path
    raise FileNotFoundError("The codebook cleaning module is missing from the project.")


def sanitize_source(df):
    """Audit residual special codes and invalid categorical values on a copy."""
    cleaner = load_module(cleaning_directory() / "01_clean_codes.py", "_cluster_cleaner")
    data = df.copy()
    audit = []
    variables = sorted(set(cleaner.SPECIAL_CODES) | set(VALID_CODES))
    for col in variables:
        if col not in data:
            continue
        original = data[col]
        special = original.isin(cleaner.SPECIAL_CODES.get(col, []))
        invalid = pd.Series(False, index=data.index)
        if col in VALID_CODES:
            numeric = pd.to_numeric(original, errors="coerce")
            invalid = original.notna() & ~numeric.isin(VALID_CODES[col])
            data[col] = numeric.astype(float)
        mask = special | invalid
        data.loc[mask, col] = np.nan
        audit.append(dict(variable=col, special_code_n=int(special.sum()),
                          invalid_domain_n=int((invalid & ~special).sum()), replaced_n=int(mask.sum()),
                          replaced_values="; ".join(map(str, original[mask].unique()))))
        assert not data[col].isin(cleaner.SPECIAL_CODES.get(col, [])).any()
    # These are legitimate values, including race code 7 and household size 7.
    for col, values in cleaner.PROTECTED_VALID_VALUES.items():
        if col in df:
            for value in values:
                assert df[col].eq(value).sum() == data[col].eq(value).sum(), (col, value)
    return data, pd.DataFrame(audit)


def derive_clustering_features(df_features):
    data = df_features.copy()
    data["sleep_duration_diff"] = (data.SLD012 - data.SLD013).abs()
    # Undo the shared pipeline's deterministic PA repairs for complete-case clustering.
    data.loc[data.pa_repaired, "mvpa_min_wk"] = np.nan
    energy = data.DR1TKCAL.where(data.DR1TKCAL.gt(0) & data.valid_diet)
    data["energy_kcal"] = energy
    data["protein_kcal_pct"] = data.DR1TPROT * 4 / energy * 100
    data["satfat_kcal_pct"] = data.DR1TSFAT * 9 / energy * 100
    # Questionnaire skips create genuine structural zeros, not statistical imputations.
    data["work_hours_wk"] = data.OCQ180.where(data.OCD150.eq(1))
    data.loc[data.OCD150.isin([2, 3, 4]), "work_hours_wk"] = 0
    data["anxiety_frequency"] = data.FNQ510.map({1: 4, 2: 3, 3: 2, 4: 1, 5: 0})
    data["anxiety_intensity"] = data.FNQ520.map({1: 1, 3: 2, 2: 3})
    data.loc[data.FNQ510.eq(5), "anxiety_intensity"] = 0
    data[feature_sets["all"]] = data[feature_sets["all"]].replace([np.inf, -np.inf], np.nan)
    return data


def load_clustering_data(input_path=None):
    if input_path is None:
        candidates = [ROOT / name / "nhanes_clean.csv"
                      for name in ("data-cleaning", "final-project-data_processing")]
        input_path = next((path for path in candidates if path.is_file()), None)
        if input_path is None:
            raise FileNotFoundError("Generate nhanes_clean.csv before running clustering.")
    source = Path(input_path).resolve()
    raw = pd.read_csv(source)
    clean, audit = sanitize_source(raw)
    pipeline = load_module(ROOT / "missing-mechanism/04_regression_and_sensitivity.py",
                           "_cluster_feature_module")
    features = pipeline.build_analytic_features(clean)
    data = derive_clustering_features(features)
    if not data.SEQN.is_unique:
        raise ValueError("Participant IDs must be unique.")
    return data, audit, source


def skewness_audit(data, columns=continuous_cols, threshold=SKEW_THRESHOLD):
    """Prespecify transforms on observed adult data, shared across all mode comparisons."""
    rows = []
    for col in columns:
        values = pd.to_numeric(data[col], errors="raise").dropna()
        skew = float(values.skew()) if len(values) >= 3 and values.nunique() > 1 else 0.0
        use_log = bool(len(values) and values.ge(0).all() and skew > threshold)
        transformed = np.log1p(values) if use_log else values
        after = float(transformed.skew()) if len(values) >= 3 and values.nunique() > 1 else 0.0
        rows.append(dict(variable=col, observed_n=len(values), min_value=values.min(),
                         skew_before=skew, transform="log1p" if use_log else "identity", skew_after=after))
    return pd.DataFrame(rows)


def prepare_clustering_data(data, mode, weighting="equal_feature", *, log_columns=()):
    if mode not in feature_sets or weighting not in WEIGHTINGS:
        raise ValueError("Unknown feature set or weighting option.")
    cols = feature_sets[mode]
    if data[cols].isna().any().any():
        raise ValueError("Select complete cases for the requested feature set before preparation.")
    X = pd.DataFrame(index=data.index)
    for group, group_cols in feature_groups.items():
        selected = [col for col in group_cols if col in cols]
        if not selected:
            continue
        weight = (1.0 if weighting == "equal_feature" else
                  (2.0 if weighting == "lifestyle_focused" and group == "lifestyle" else 1.0) / len(selected))
        multiplier = np.sqrt(weight)
        for col in selected:
            if col in categorical_cols:
                encoded = pd.get_dummies(data[col], prefix=col, dtype=float)
                # Different categories have squared distance one before feature weighting.
                X = pd.concat([X, encoded * multiplier / np.sqrt(2)], axis=1)
            else:
                values = data[[col]].astype(float).copy()
                if col in log_columns:
                    if values[col].lt(0).any():
                        raise ValueError(f"log1p requires nonnegative values: {col}")
                    values[col] = np.log1p(values[col])
                X[col] = StandardScaler().fit_transform(values).ravel() * multiplier
    if not np.isfinite(X.to_numpy()).all():
        raise ValueError("Prepared clustering matrix contains nonfinite values.")
    return X


def run_clustering(cluster_data, mode, k=3, weighting="equal_feature", *, log_columns=()):
    data = cluster_data.dropna(subset=feature_sets[mode]).copy()
    X = prepare_clustering_data(data, mode, weighting, log_columns=log_columns)
    if not 2 <= k < len(data) or len(X.drop_duplicates()) < k:
        raise ValueError("k must be at least 2 and smaller than the number of usable unique samples.")
    model = KMeans(n_clusters=k, random_state=42, n_init=20)
    with threadpool_limits(limits=1):
        data["cluster"] = model.fit_predict(X)
        if data.cluster.nunique() != k:
            raise ValueError("K-means returned fewer clusters than requested.")
        silhouette = silhouette_score(X, data.cluster)  # Exact full-sample score.
        ch = calinski_harabasz_score(X, data.cluster)
    metrics = dict(mode=mode, k=k, weighting=weighting, n_samples=len(data),
                   retention_pct=100 * len(data) / len(cluster_data), n_encoded_features=X.shape[1],
                   inertia=float(model.inertia_), silhouette=float(silhouette), calinski_harabasz=float(ch),
                   min_cluster_n=int(data.cluster.value_counts().min()), iterations=int(model.n_iter_))
    return data, model, metrics, X


def evaluate_k(data, *, log_columns=()):
    results = {k: run_clustering(data, "lifestyle", k, log_columns=log_columns) for k in range(2, 9)}
    table = pd.DataFrame([result[2] for result in results.values()])
    # Quantified rule: highest silhouette, with smaller k breaking ties. CH is supporting evidence.
    selected_k = int(table.sort_values(["silhouette", "k"], ascending=[False, True]).iloc[0].k)
    return table, selected_k, results


def compare_weightings(data, k, *, log_columns=(), baseline_result=None):
    results = {}
    for mode in feature_sets:
        for weighting in WEIGHTINGS:
            if mode == "lifestyle" and weighting == "equal_feature" and baseline_result is not None:
                result = baseline_result
            else:
                result = run_clustering(data, mode, k, weighting, log_columns=log_columns)
            results[(mode, weighting)] = result
    return pd.DataFrame([result[2] for result in results.values()]), results


def external_difference_tests(data, variables=None):
    """Omnibus tests for excluded variables; defaults to the primary lifestyle fit.

    API feature-set extensions pass only variables absent from their fit.
    """
    rows = []
    clusters = sorted(data.cluster.unique())
    for col in (demo_cols + health_cols if variables is None else variables):
        series = pd.to_numeric(data[col], errors="raise")
        observed = series.dropna()
        categorical = col in categorical_cols + ordinal_cols
        groups = [series.loc[data.cluster.eq(c)].dropna().to_numpy() for c in clusters]
        row = dict(variable=col, observed_n=len(observed), missing_n=int(series.isna().sum()),
                   skewness=np.nan, test="", statistic=np.nan, p_value=np.nan,
                   min_expected_n=np.nan, expected_lt5_pct=np.nan, test_note="")
        if observed.nunique() < 2 or any(len(group) < 2 for group in groups):
            row.update(test="Not estimable", test_note="Insufficient observations or no variation")
        elif categorical:
            counts = pd.crosstab(data.cluster, series).reindex(index=clusters, fill_value=0)
            statistic, p, _, expected = stats.chi2_contingency(counts, correction=False)
            sparse_pct = float(100 * (expected < 5).mean())
            row.update(test="Chi-square", statistic=float(statistic), p_value=float(p),
                       min_expected_n=float(expected.min()), expected_lt5_pct=sparse_pct,
                       test_note="Sparse expected cells; asymptotic p-value" if sparse_pct > 20 or expected.min() < 1 else "")
        else:
            skew = float(observed.skew())
            skewed = abs(skew) > SKEW_THRESHOLD
            if skewed:
                statistic, p = stats.kruskal(*groups)
                method = "Kruskal-Wallis"
            elif all(np.ptp(group) == 0 for group in groups):
                # Avoid scipy's constant-input warning; do not invent a finite ANOVA.
                statistic, p, method = np.nan, np.nan, "Not estimable"
                row["test_note"] = "Zero within-group variance"
            else:
                statistic, p = stats.f_oneway(*groups)
                method = "ANOVA"
            row.update(skewness=skew, test=method, statistic=float(statistic), p_value=float(p))
        rows.append(row)
    table = pd.DataFrame(rows, columns=["variable", "observed_n", "missing_n", "skewness",
        "test", "statistic", "p_value", "min_expected_n", "expected_lt5_pct", "test_note"])
    table["bh_q_value"] = np.nan
    valid = table.p_value.notna()
    if valid.any():
        table.loc[valid, "bh_q_value"] = multipletests(table.loc[valid, "p_value"], method="fdr_bh")[1]
    return table


def profile_table(data, tests, input_columns=None):
    """Raw-scale Table 1, including available denominators and external-only p-values."""
    clusters = sorted(data.cluster.unique())
    subsets = {"Overall": data, **{f"Cluster {c + 1}": data.loc[data.cluster.eq(c)] for c in clusters}}
    input_columns = lifestyle_cols if input_columns is None else input_columns
    lookup = tests.set_index("variable")
    rows, numeric = [], []
    def append(variable, role, statistic, values, with_test=False):
        row = dict(variable=variable, role=role, statistic=statistic, **values,
                   test="", p_value=np.nan, bh_q_value=np.nan, test_note="")
        if with_test:
            test = lookup.loc[variable]
            row.update({key: test[key] for key in ["test", "p_value", "bh_q_value", "test_note"]})
        rows.append(row)
    append("Participants", "sample", "n (% of analysis sample)",
           {name: f"{len(sub)} ({100 * len(sub) / len(data):.1f}%)" for name, sub in subsets.items()})
    for col in feature_sets["all"]:
        role = "clustering input" if col in input_columns else "external"
        categorical = col in categorical_cols + ordinal_cols
        values = {name: pd.to_numeric(sub[col], errors="raise").dropna() for name, sub in subsets.items()}
        append(col, role, "Observed n", {name: str(len(v)) for name, v in values.items()}, with_test=role == "external")
        append(col, role, "Missing n (% of cluster)", {
            name: f"{len(sub) - len(values[name])} ({100 * (len(sub) - len(values[name])) / len(sub):.1f}%)"
            for name, sub in subsets.items()})
        if categorical:
            for level in sorted(pd.to_numeric(data[col], errors="raise").dropna().unique()):
                append(col, role, f"Level {level:g}, n (% observed)", {
                    name: f"{int(v.eq(level).sum())} ({100 * v.eq(level).mean():.1f}%)" if len(v) else "NA"
                    for name, v in values.items()})
        else:
            append(col, role, "Mean ± SD", {name: f"{v.mean():.2f} ± {v.std(ddof=1):.2f}" if len(v) else "NA"
                                           for name, v in values.items()})
            append(col, role, "Median (Q1–Q3)", {
                name: f"{v.median():.2f} ({v.quantile(.25):.2f}–{v.quantile(.75):.2f})" if len(v) else "NA"
                for name, v in values.items()})
            for name, v in values.items():
                numeric.append(dict(variable=col, group=name, observed_n=len(v), mean=v.mean(), sd=v.std(ddof=1),
                                    median=v.median(), q1=v.quantile(.25), q3=v.quantile(.75)))
    return pd.DataFrame(rows), pd.DataFrame(numeric)


def plot_k_evaluation(table, selected_k):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    for ax, col, title in zip(axes, ["inertia", "silhouette"], ["Elbow: Inertia (SSE)", "Silhouette score"]):
        ax.plot(table.k, table[col], marker="o", color="#0D9488")
        ax.axvline(selected_k, color="#E11D48", linestyle="--", label=f"Selected k = {selected_k}")
        ax.set(xlabel="Number of clusters (k)", ylabel=title, title=title, xticks=table.k)
        ax.legend()
    return fig


def plot_clusters(result):
    import matplotlib.pyplot as plt
    data, model, metrics, X = result
    with threadpool_limits(limits=1):
        pca = PCA(n_components=2, svd_solver="full")
        projected = pca.fit_transform(X)
        # Preserve feature names when projecting centers; no warning suppression.
        centers = pd.DataFrame(model.cluster_centers_, columns=X.columns)
        centers_pca = pca.transform(centers)
    variance = pca.explained_variance_ratio_ * 100
    fig, ax = plt.subplots(figsize=(8, 5), layout="constrained")
    for c in sorted(data.cluster.unique()):
        mask = data.cluster.eq(c)
        ax.scatter(projected[mask, 0], projected[mask, 1], label=f"Cluster {c + 1}", alpha=.35, s=12)
    ax.scatter(centers_pca[:, 0], centers_pca[:, 1], marker="X", s=180, color="black", label="Centers")
    ax.set(xlabel=f"PC1 ({variance[0]:.1f}%)", ylabel=f"PC2 ({variance[1]:.1f}%)",
           title=f"K-means: {metrics['mode']} | k={metrics['k']} | {metrics['weighting']}")
    ax.legend()
    return fig, variance


def plot_profiles(data, columns, title):
    import matplotlib.pyplot as plt
    import seaborn as sns
    scaled = pd.DataFrame(StandardScaler().fit_transform(data[columns]), columns=columns, index=data.index)
    profiles = scaled.assign(cluster=data.cluster).groupby("cluster").mean()
    profiles.index = [f"Cluster {c + 1}" for c in profiles.index]
    fig, ax = plt.subplots(figsize=(8, max(3.5, len(columns) * .5)), layout="constrained")
    # Symmetric bounds already center zero; avoid seaborn's deprecated colormap mutation.
    sns.heatmap(profiles.T, annot=True, fmt=".2f", cmap="RdBu_r",
                vmin=-1.2, vmax=1.2, ax=ax, cbar_kws={"label": "Raw-scale standardized mean"})
    ax.set_title(title)
    return fig
