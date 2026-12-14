"""Read-only API over saved results and the existing five-imputation pipeline."""
from functools import lru_cache
import importlib.util
import hashlib
import json
from pathlib import Path
import sys
from threading import RLock

from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
import numpy as np
import pandas as pd
from scipy.special import expit
import sklearn
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from statsmodels.tools.sm_exceptions import PerfectSeparationWarning
from threadpoolctl import threadpool_limits

from .overview import build_overview

from .schemas import (
    ErrorResponse, Gender, HealthResponse, MissingnessResponse, Outcome,
    RegressionParameters, RegressionResponse, RiskProfile, RiskResponse,
    SensitivityResponse, ClusteringResponse, ClusteringMode, ClusteringWeighting, OverviewResponse,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "missing-mechanism"
RAW_PATH = ROOT / "final-project-data_processing" / "nhanes_clean.csv"
PRECOMPUTED = (
    "missingness_breakdown.csv", "missingness_mechanism_tests.csv",
    "imputation_diagnostics.csv", "analysis1_forest_results.csv",
    "sensitivity_3a_comparisons.csv", "sensitivity_3a_mnar_tipping.csv",
)
FIT_LOCK = RLock()  # threadpool_limits changes process-wide BLAS settings.
app = FastAPI(title="NHANES Analysis API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False,
                   allow_methods=["GET", "POST"], allow_headers=["*"])
router = APIRouter(prefix="/api/v1", responses={
    503: {"model": ErrorResponse}, 422: {"description": "Invalid parameters or unidentifiable model"},
})


def read_csv(path):
    try:
        return pd.read_csv(path, float_precision="round_trip")
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        raise HTTPException(503, f"Analysis data unavailable or invalid: {path.name}") from exc


def records(frame):
    """Convert nonfinite values to null and embedded CSV JSON to native objects."""
    cleaned = frame.astype(object)
    finite_or_text = pd.notna(cleaned) & ~cleaned.isin([np.inf, -np.inf])
    rows = cleaned.where(finite_or_text, None).to_dict(orient="records")
    for row in rows:
        for key, value in row.items():
            if isinstance(value, str) and (key.endswith("_json") or key.endswith("_per_imputation")
                                           or key == "flipping_deltas"):
                row[key] = json.loads(value)
    return rows


def mi_paths():
    return tuple(DATA_DIR / "imputed_data" / f"nhanes_mi_{i}.csv" for i in range(1, 6))


def available(path):
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def data_signature():
    paths = (*mi_paths(), RAW_PATH)
    missing = [p.name for p in paths if not available(p)]
    if missing:
        raise HTTPException(503, "Live recomputation requires all five MI datasets "
                            "(nhanes_mi_1.csv through nhanes_mi_5.csv) and nhanes_clean.csv. "
                            "Unavailable: " + ", ".join(missing))
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths)


@lru_cache(maxsize=3)
def pipeline(gender="all"):
    # Separate module globals prevent concurrent sex-specific requests from
    # changing the all-participant design. Register before executing dataclasses.
    name = f"_nhanes_regression_api_{gender}"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "missing-mechanism" / "04_regression_and_sensitivity.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    if gender != "all":
        module.CATEGORIES = {**module.CATEGORIES, "RIAGENDR": [int(gender)]}
    return module


@lru_cache(maxsize=1)
def analytic_datasets(signature):
    raw = read_csv(Path(signature[-1][0]))
    frames = []
    for path, _, _ in signature[:-1]:
        data = read_csv(Path(path))
        if not data.SEQN.is_unique or not np.array_equal(data.SEQN, raw.SEQN):
            raise HTTPException(503, "MI participant identifiers do not match the original dataset.")
        frames.append(pipeline().build_analytic_features(data, original_df=raw))
    return tuple(frames)


@lru_cache(maxsize=128)
def live_regression(outcome, threshold, diet, age_min, age_max, gender, signature):
    with FIT_LOCK, threadpool_limits(limits=1):
        engine = pipeline(gender)
        fits = []
        for features in analytic_datasets(signature):
            keep = features.RIDAGEYR.between(age_min, age_max)
            if gender != "all":
                keep &= features.RIAGENDR.eq(int(gender))
            a = features.loc[keep].copy()
            if outcome == "phq9":
                a["api_outcome"] = a.phq9_score.ge(threshold).astype(float).where(a.phq9_score.notna())
            elif outcome == "anxiety":
                a["api_outcome"] = a.FNQ510.isin([1, 2]).astype(float).where(a.FNQ510.isin([1, 2, 3, 4, 5]))
            else:
                a["api_outcome"] = a.poor_general_health
            fits.append(engine.fit_model(a, "api_outcome", diet=diet))
        return records(engine.add_references(engine.pool_fits(fits)))


@router.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(precomputed_ready=all(available(DATA_DIR / f) for f in PRECOMPUTED),
                          live_recompute_available=all(available(p) for p in (*mi_paths(), RAW_PATH)))


@router.get("/missingness", response_model=MissingnessResponse)
def missingness(module: str | None = None, include_imputation_diag: bool = True):
    breakdown = read_csv(DATA_DIR / "missingness_breakdown.csv")
    tests = read_csv(DATA_DIR / "missingness_mechanism_tests.csv")
    diag = read_csv(DATA_DIR / "imputation_diagnostics.csv") if include_imputation_diag else None
    if module is not None:
        # Accept both the released module name (DPQ_L) and its short name (DPQ).
        selected = module.strip().upper()
        mask = breakdown.module.str.upper().isin([selected, selected + "_L"])
        if not mask.any():
            raise HTTPException(422, f"Unknown module: {module}")
        breakdown = breakdown.loc[mask]
        variables = breakdown.variable
        tests = tests.loc[tests.variable.isin(variables)]
        if diag is not None:
            diag = diag.loc[diag.variable.isin(variables)]
    return dict(module=module, breakdown=records(breakdown), mechanism_tests=records(tests),
                imputation_diagnostics=None if diag is None else records(diag))


@router.get("/analysis1/regression", response_model=RegressionResponse)
def regression(outcome: Outcome = "phq9", phq9_threshold: int = Query(10, ge=5, le=15),
               include_diet: bool = False, age_min: int = Query(20, ge=20, le=80),
               age_max: int = Query(80, ge=20, le=80), gender: Gender = "all"):
    if age_min > age_max:
        raise HTTPException(422, "age_min must be less than or equal to age_max")
    params = RegressionParameters(outcome=outcome, phq9_threshold=phq9_threshold,
                                  include_diet=include_diet, age_min=age_min, age_max=age_max, gender=gender)
    model = ("1C" if include_diet else "1A") if outcome == "phq9" else (
        "1B" if outcome == "general_health" and not include_diet else outcome + ("_diet" if include_diet else ""))
    fast = (phq9_threshold == 10 and age_min == 20 and age_max == 80 and gender == "all"
            and model in ["1A", "1B", "1C"])
    omitted = []
    if fast:
        table = read_csv(DATA_DIR / "analysis1_forest_results.csv")
        result = records(table.loc[table.model.eq(model)])
        if not result:
            raise HTTPException(503, f"Precomputed Model {model} is unavailable")
    else:
        signature = data_signature()  # Always check files, even on cache hits.
        try:
            result = live_regression(outcome, phq9_threshold, include_diet, age_min, age_max, gender, signature)
        except (ValueError, RuntimeError, np.linalg.LinAlgError, PerfectSeparationWarning) as exc:
            raise HTTPException(422, f"Cannot estimate this subgroup model: {exc}") from exc
        if gender != "all":
            omitted = ["RIAGENDR (constant within the selected gender subgroup)"]
    return dict(mode="precomputed" if fast else "live_rubin_pooled", model=model,
                parameters=params, results=result, omitted_terms=omitted)


@router.get("/sensitivity/3a", response_model=SensitivityResponse)
def sensitivity(setting: str | None = None, mnar_delta: int = Query(0, ge=-4, le=4)):
    comparisons = read_csv(DATA_DIR / "sensitivity_3a_comparisons.csv")
    curve = read_csv(DATA_DIR / "sensitivity_3a_mnar_tipping.csv")
    settings = comparisons.setting.unique().tolist()
    if setting is not None:
        if setting not in settings:
            raise HTTPException(422, f"Unknown setting; choose one of {settings}")
        comparisons = comparisons.loc[comparisons.setting.eq(setting)]
    return dict(setting=setting, available_settings=settings, mnar_delta=mnar_delta,
                comparisons=records(comparisons), tipping_point=records(curve.loc[curve.delta.eq(mnar_delta)]),
                offset_curve=records(curve))


def profile_terms(profile):
    sleep = "<7h" if profile.sleep_hrs < 7 else ">9h" if profile.sleep_hrs > 9 else "7-9h"
    bmi = ("Underweight (<18.5)" if profile.bmi < 18.5 else "Normal (18.5-24.9)"
           if profile.bmi < 25 else "Overweight (25-29.9)" if profile.bmi < 30 else "Obese (>=30)")
    work = {"Full-time": "Full-time (35-45h)", "Part-time": "Part-time (<35h)",
            "Overwork": "Overwork (>45h)", "Not working": "Not working"}[profile.work_status]
    return {f"sleep_cat[{sleep}]": 1.0, f"bmi_cat[{bmi}]": 1.0, f"work_hours_cat[{work}]": 1.0,
            "sedentary_hrs_day": profile.sedentary_hrs,
            "meets_pa_guidelines": float(profile.mvpa_min_wk >= 150)}


@router.post("/profile/risk-calculator", response_model=RiskResponse)
def risk_calculator(profile: RiskProfile):
    table = read_csv(DATA_DIR / "analysis1_forest_results.csv")
    model = table.loc[table.model.eq("1A")]
    beta = model.set_index("term").log_OR.to_dict()
    required = ["Intercept", "RIDAGEYR_per10", "RIAGENDR[2]", "INDFMPIR",
                *pipeline().CORE]
    if any(term not in beta or not np.isfinite(beta[term]) for term in required):
        raise HTTPException(503, "The precomputed Model 1A coefficient vector is incomplete or invalid")
    baseline = profile.model_copy(update=dict(sleep_hrs=8, sedentary_hrs=4, mvpa_min_wk=150,
                                               work_status="Full-time", bmi=22))
    reference_terms = {f"{col}[{cats[0]}]" for col, cats in pipeline().CATEGORIES.items()}

    def coefficient(term):
        return 0.0 if term in reference_terms else beta[term]

    personal, reference = profile_terms(profile), profile_terms(baseline)
    fixed = (beta["Intercept"] + beta["RIDAGEYR_per10"] * profile.age / 10
             + beta["RIAGENDR[2]"] * (profile.gender == 2) + beta["INDFMPIR"] * profile.indfmpir)
    def score(terms):
        return fixed + sum(coefficient(term) * value for term, value in terms.items())

    probability, base_probability = float(expit(score(personal))), float(expit(score(reference)))
    drivers = []
    for group in ["sleep_cat", "sedentary_hrs_day", "meets_pa_guidelines", "work_hours_cat", "bmi_cat"]:
        def contribution(terms):
            return sum(coefficient(k) * v for k, v in terms.items() if k.split("[")[0] == group)

        drivers.append(dict(behavior=group, log_odds_increment=contribution(personal) - contribution(reference)))
    return dict(predicted_probability=probability, baseline_probability=base_probability,
                matched_cluster=matched_lifestyle_cluster(profile),
                relative_risk_ratio=probability / base_probability, risk_drivers=drivers,
                baseline_profile=baseline, assumed_covariates={"RIDRETH3": 3, "DMDEDUC2": 5, "DMDMARTZ": 1},
                interpretation="Model-based cross-sectional PHQ-9 >=10 probability; not a validated clinical prediction. "
                "Relative risk ratio is predicted_probability / baseline_probability, not an odds ratio. "
                "Age, gender, and income are held fixed; unprovided covariates use model reference categories.")


# Clustering is complete-case and unweighted; its feature weights are distance weights.
CLUSTER_DIR = ROOT / "cluster-analysis"
CLUSTER_LABELS = ["Low activity · sedentary · high sugar / low fiber",
                  "Active · regular sleep · older adults",
                  "Full-time work · weekend catch-up sleep · younger adults"]


def clustering_signature():
    cleaner = next((ROOT / name for name in ("data-cleaning", "final-project-data_processing")
                    if (ROOT / name / "01_clean_codes.py").is_file()), ROOT / "data-cleaning")
    paths = (cleaner / "nhanes_clean.csv", CLUSTER_DIR / "clustering.py",
             DATA_DIR / "04_regression_and_sensitivity.py", cleaner / "01_clean_codes.py")
    if not all(available(p) for p in paths):
        raise HTTPException(503, "Clustering requires nhanes_clean.csv and the clustering/feature-engineering modules.")
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths)


@lru_cache(maxsize=1)
def clustering_inputs(signature):
    spec = importlib.util.spec_from_file_location("_nhanes_clustering_api", signature[1][0])
    engine = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = engine
    spec.loader.exec_module(engine)
    data, _, source = engine.load_clustering_data(Path(signature[0][0]))
    audit = engine.skewness_audit(data)
    logs = tuple(audit.loc[audit["transform"].eq("log1p"), "variable"])
    return engine, data, logs, hashlib.sha256(source.read_bytes()).hexdigest()


@lru_cache(maxsize=16)
def clustering_fit(signature, mode="lifestyle", k=3, weighting="equal_feature"):
    engine, data, logs, _ = clustering_inputs(signature)
    return engine.run_clustering(data, mode, k, weighting, log_columns=logs)


def artifact_signature():
    paths = [CLUSTER_DIR / "outputs" / name for name in
             ("run_manifest.json", "k_evaluation.csv", "weighting_comparison.csv")]
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths if available(p))


@lru_cache(maxsize=2)
def clustering_precomputed(signature, artifacts):
    """Reuse aggregate evaluations only when provenance and the reproduced fit agree."""
    if len(artifacts) != 3:
        return None
    engine, data, logs, digest = clustering_inputs(signature)
    try:
        manifest = json.loads(Path(artifacts[0][0]).read_text())
        if (manifest["input_sha256"] != digest or manifest["log_columns"] != list(logs)
                or manifest["random_state"] != 42 or manifest["n_init"] != 20
                or manifest["versions"]["scikit-learn"] != sklearn.__version__):
            return None
        grid, comparison = (pd.read_csv(Path(item[0])) for item in artifacts[1:])
        if set(grid.k) != set(range(2, 9)) or len(grid) != 7 or len(comparison) != 9:
            return None
        expected = {(mode, weight) for mode in engine.feature_sets for weight in engine.WEIGHTINGS}
        if set(zip(comparison["mode"], comparison.weighting)) != expected or not comparison.k.eq(3).all():
            return None
        baseline = comparison.loc[comparison["mode"].eq("lifestyle") & comparison.weighting.eq("equal_feature")].iloc[0]
        actual = clustering_fit(signature)[2]
        if not all(np.isclose(baseline[key], actual[key], rtol=1e-10) for key in
                   ("n_samples", "inertia", "silhouette", "calinski_harabasz")):
            return None
        return grid, comparison
    except (OSError, ValueError, KeyError, IndexError):
        return None


@lru_cache(maxsize=1)
def clustering_k_grid(signature):
    engine, data, logs, _ = clustering_inputs(signature)
    return engine.evaluate_k(data, log_columns=logs)[0]


@lru_cache(maxsize=7)
def clustering_weight_grid(signature, k):
    engine, data, logs, _ = clustering_inputs(signature)
    return engine.compare_weightings(data, k, log_columns=logs,
                                     baseline_result=clustering_fit(signature, k=k))[0]


def cluster_descriptions(data, primary):
    result = []
    for c, group in data.groupby("cluster", sort=True):
        result.append(dict(cluster_id=int(c + 1),
            label=CLUSTER_LABELS[int(c)] if primary else f"Cluster {c + 1}",
            description=(f"Sleep {group.sleep_avg_hrs.mean():.1f} h/day; "
                         f"activity median {group.mvpa_min_wk.median():.0f} min/week; "
                         f"sedentary {group.sedentary_hrs_day.mean():.1f} h/day; "
                         f"work {group.work_hours_wk.mean():.1f} h/week."),
            cluster_share_pct=100 * len(group) / len(data), n=len(group)))
    return result


@lru_cache(maxsize=16)
def clustering_payload(signature, artifacts, mode, k, weighting):
    engine, _, _, _ = clustering_inputs(signature)
    data, model, metrics, X = clustering_fit(signature, mode, k, weighting)
    inputs = engine.feature_sets[mode]
    tests = engine.external_difference_tests(data, [c for c in engine.demo_cols + engine.health_cols if c not in inputs])
    table1, _ = engine.profile_table(data, tests, input_columns=inputs)
    test_lookup = {row["variable"]: row for row in records(tests)}
    # Display raw-scale z means; categorical inputs use one indicator per level.
    # These descriptive z scores are distinct from the log/weight-adjusted fit space.
    heatmap = []
    for variable in inputs:
        series = data[variable].astype(float)
        levels = sorted(series.unique()) if variable in engine.categorical_cols else [None]
        for level in levels:
            values = series.eq(level).astype(float) if level is not None else series
            sd = values.std(ddof=0)
            standardized = (values - values.mean()) / sd if sd > 0 else values * 0
            for c in sorted(data.cluster.unique()):
                v = values.loc[data.cluster.eq(c)]
                heatmap.append(dict(variable=variable, feature=f"{variable}={level:g}" if level is not None else variable,
                    cluster=int(c + 1), standardized_mean=standardized.loc[v.index].mean(),
                    mean=v.mean(), sd=v.std(), median=v.median(), q1=v.quantile(.25), q3=v.quantile(.75),
                    mean_sd=f"{v.mean():.2f} ± {v.std():.2f}",
                    median_iqr=f"{v.median():.2f} ({v.quantile(.25):.2f}–{v.quantile(.75):.2f})"))
    pca = PCA(n_components=2, svd_solver="full")
    points = pd.DataFrame(pca.fit_transform(X), columns=["pc1", "pc2"])
    points["cluster"] = data.cluster.to_numpy() + 1
    # Stratified fixed-seed sampling, at most 1,200 points and no participant identifiers.
    points = pd.concat([group.sample(min(len(group), 1200 // k), random_state=42)
                        for _, group in points.groupby("cluster")], ignore_index=True)
    centers = pd.DataFrame(pca.transform(pd.DataFrame(model.cluster_centers_, columns=X.columns)),
                           columns=["pc1", "pc2"])
    centers["cluster"] = np.arange(1, k + 1)
    external = []
    for variable in ["RIDAGEYR", "INDFMPIR", "BMI", "phq9_score", "general_health"]:
        test = test_lookup.get(variable, {})
        for c, group in data.groupby("cluster", sort=True):
            v = group[variable].dropna()
            external.append(dict(variable=variable, cluster=int(c + 1), observed_n=len(v),
                mean=v.mean(), sd=v.std(), median=v.median(), q1=v.quantile(.25), q3=v.quantile(.75),
                poor_health_pct=100 * v.isin([4, 5]).mean() if variable == "general_health" and len(v) else None,
                used_for_clustering=variable in inputs, test=test.get("test"),
                p_value=test.get("p_value"), bh_q_value=test.get("bh_q_value")))
    saved = clustering_precomputed(signature, artifacts)
    grid = saved[0] if saved is not None else clustering_k_grid(signature)
    comparison = saved[1] if saved is not None and k == 3 else clustering_weight_grid(signature, k)
    primary = (mode, k, weighting) == ("lifestyle", 3, "equal_feature")
    return dict(execution_mode="precomputed" if primary and saved is not None else "live",
        parameters=dict(mode=mode, k=k, weighting=weighting), metrics=records(pd.DataFrame([metrics]))[0],
        heatmap=records(pd.DataFrame(heatmap)),
        pca=dict(variance_ratio=list(records(pd.DataFrame([pca.explained_variance_ratio_]))[0].values()),
                 centers=records(centers), points=records(points)),
        external_summary=records(pd.DataFrame(external)), k_evaluation=records(grid),
        weighting_comparison=records(comparison), table1=records(table1), clusters=cluster_descriptions(data, primary))


@router.get("/clustering/profiles", response_model=ClusteringResponse)
def clustering_profiles(mode: ClusteringMode = "lifestyle", k: int = Query(3, ge=2, le=8),
                        weighting: ClusteringWeighting = "equal_feature"):
    try:
        with FIT_LOCK, threadpool_limits(limits=1):
            return clustering_payload(clustering_signature(), artifact_signature(), mode, k, weighting)
    except (OSError, ImportError) as exc:
        raise HTTPException(503, "Clustering data or dependencies are unavailable.") from exc
    except (ValueError, KeyError, np.linalg.LinAlgError) as exc:
        raise HTTPException(422, f"Cannot estimate this clustering configuration: {exc}") from exc


@lru_cache(maxsize=1)
def cluster_match_transform(signature):
    engine, _, logs, _ = clustering_inputs(signature)
    data, model, _, X = clustering_fit(signature)
    raw = data[engine.lifestyle_cols].astype(float)
    transformed = raw.copy()
    selected_logs = [c for c in raw if c in logs]
    transformed[selected_logs] = np.log1p(transformed[selected_logs])
    scaler = StandardScaler().fit(transformed)
    # Primary lifestyle/equal_feature has ten continuous columns and unit weights.
    if not np.allclose(scaler.transform(transformed), X.to_numpy()):
        raise ValueError("Profile transform does not reproduce the primary clustering space")
    return raw.median(), selected_logs, scaler, model, cluster_descriptions(data, True)


def matched_lifestyle_cluster(profile):
    try:
        with FIT_LOCK, threadpool_limits(limits=1):
            medians, logs, scaler, model, descriptions = cluster_match_transform(clustering_signature())
            values = medians.copy()
            values.update(pd.Series(dict(sleep_avg_hrs=profile.sleep_hrs,
                sedentary_hrs_day=profile.sedentary_hrs, mvpa_min_wk=profile.mvpa_min_wk,
                work_hours_wk={"Not working": 0, "Part-time": 20, "Full-time": 40, "Overwork": 50}[profile.work_status])))
            row = pd.DataFrame([values])
            row[logs] = np.log1p(row[logs])
            distances = np.linalg.norm(model.cluster_centers_ - scaler.transform(row), axis=1)
            return descriptions[int(distances.argmin())]
    except (HTTPException, OSError, ImportError, ValueError, KeyError):
        # The optional enhancement must not disable the existing regression calculator.
        return None


@lru_cache(maxsize=2)
def overview_payload(signature):
    engine, data, _, _ = clustering_inputs(signature)
    raw = read_csv(Path(signature[0][0]))
    return build_overview(raw, data, engine, records)


@router.get("/overview", response_model=OverviewResponse)
def overview():
    try:
        with FIT_LOCK, threadpool_limits(limits=1):
            return overview_payload(clustering_signature())
    except (OSError, ImportError) as exc:
        raise HTTPException(503, "Overview data or feature-engineering dependencies are unavailable.") from exc
    except (ValueError, KeyError) as exc:
        raise HTTPException(503, f"Overview source data are invalid: {exc}") from exc


app.include_router(router)
