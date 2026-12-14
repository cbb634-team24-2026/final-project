#!/usr/bin/env python3
"""Offline logistic regression, Rubin pooling, and MNAR grid sensitivity.

All source CSVs are read-only. See README for estimands and limitations.
Dependencies: numpy, pandas, scipy, statsmodels, threadpoolctl.
The user-approved PA unit repair policy defaults to intensity-specific mode.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import tempfile
import warnings

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
from statsmodels.tools.sm_exceptions import PerfectSeparationWarning
from threadpoolctl import threadpool_limits

DPQ = [f"DPQ{i:03d}" for i in range(10, 100, 10)]
ALPHA = 0.05
# First category is always the reference; codes are never treated as slopes.
CATEGORIES = {
    "sleep_cat": ["7-9h", "<7h", ">9h"],
    "work_hours_cat": ["Full-time (35-45h)", "Not working",
                       "Part-time (<35h)", "Overwork (>45h)"],
    "bmi_cat": ["Normal (18.5-24.9)", "Underweight (<18.5)",
                "Overweight (25-29.9)", "Obese (>=30)"],
    "RIAGENDR": [1, 2], "RIDRETH3": [3, 1, 2, 4, 6, 7],
    "DMDEDUC2": [5, 1, 2, 3, 4], "DMDMARTZ": [1, 2, 3],
}
CONTINUOUS = ["sedentary_hrs_day", "meets_pa_guidelines", "RIDAGEYR_per10", "INDFMPIR"]
DIET_TERMS = ["sugar_kcal_pct_per10", "fiber_per_1000kcal_per5"]
CORE = [f"{col}[{cat}]" for col in ["sleep_cat", "work_hours_cat"]
        for cat in CATEGORIES[col][1:]] + ["sedentary_hrs_day", "meets_pa_guidelines"]


# API outcome -> (derived column, primary model, diet extension).
MODELS = {
    "phq9": ("phq9_depressed_10", "1A", "1C"),
    "general_health": ("poor_general_health", "1B", "1B_diet"),
    "anxiety": ("frequent_anxiety", "1D", "1D_diet"),
    "obesity": ("obesity", "1E", "1E_diet"),
}


def build_analytic_features(df, *, original_df=None, pa_unit_policy="mode"):
    """Same feature logic for raw and MI; repair flags permit strict raw CC.

    Returns only age>=20 MEC participants, retaining SEQN and original columns.
    Unit repair: intensity-specific unit mode, or intensity-specific weekly
    minute median. Duration donors have positive frequency and valid unit and
    duration in the current baseline adult MEC dataset. No source cell is edited.
    original_df enables the requested *imputed employment* fallback specifically.
    """
    a = df.loc[df.RIDAGEYR.ge(20) & df.RIDSTATR.eq(2)].copy()
    a["is_pregnant"] = a.RIDEXPRG.eq(1)
    a["valid_diet"] = a.DR1DRSTZ.eq(1)
    a["phq9_score"] = a[DPQ].sum(axis=1, min_count=9)
    a["phq9_depressed_10"] = a.phq9_score.ge(10).astype(float).where(a.phq9_score.notna())
    a["poor_general_health"] = a.general_health.isin([4, 5]).astype(float).where(
        a.general_health.isin([1, 2, 3, 4, 5]))
    a["frequent_anxiety"] = a.FNQ510.isin([1, 2]).astype(float).where(a.FNQ510.isin([1, 2, 3, 4, 5]))
    a["obesity"] = a.BMI.ge(30).astype(float).where(a.BMI.notna())
    a["sleep_avg_hrs"] = (5 * a.SLD012 + 2 * a.SLD013) / 7
    a["sleep_cat"] = pd.Series(np.nan, index=a.index, dtype=object)
    a.loc[a.sleep_avg_hrs.lt(7), "sleep_cat"] = "<7h"
    a.loc[a.sleep_avg_hrs.between(7, 9), "sleep_cat"] = "7-9h"
    a.loc[a.sleep_avg_hrs.gt(9), "sleep_cat"] = ">9h"
    a["work_hours_cat"] = pd.Series(np.nan, index=a.index, dtype=object)
    employed = a.OCD150.eq(1)
    a.loc[a.OCD150.isin([2, 3, 4]), "work_hours_cat"] = "Not working"
    a.loc[employed & a.OCQ180.lt(35), "work_hours_cat"] = "Part-time (<35h)"
    a.loc[employed & a.OCQ180.between(35, 45), "work_hours_cat"] = "Full-time (35-45h)"
    a.loc[employed & a.OCQ180.gt(45), "work_hours_cat"] = "Overwork (>45h)"
    original = df if original_df is None else original_df
    missing_work_ids = original.loc[original.OCD150.isna(), "SEQN"]
    a["work_hours_fallback"] = employed & a.OCQ180.isna() & a.SEQN.isin(missing_work_ids)
    a.loc[a.work_hours_fallback, "work_hours_cat"] = "Full-time (35-45h)"
    a["sedentary_hrs_day"] = a.PAD680 / 60
    a["pa_repaired"] = False
    audit = {}
    factors = {"D": 7.0, "W": 1.0, "M": 1 / 4.33, "Y": 1 / 52.14}
    for name, q, u, duration in [("moderate", "PAD790Q", "PAD790U", "PAD800"),
                                 ("vigorous", "PAD810Q", "PAD810U", "PAD820")]:
        positive = a[q].gt(0)
        units = a[u].astype("string").str.strip().str.upper()
        valid_duration = a[duration].notna() & a[duration].ge(0)
        donors = positive & units.isin(factors) & valid_duration
        bad_duration = positive & ~valid_duration
        bad_unit = positive & ~units.isin(factors)
        if not donors.any() and (bad_duration.any() or bad_unit.any()):
            raise ValueError(f"No valid {name} activity donors")
        median_duration = float(a.loc[donors, duration].median())
        mode_unit = units.loc[donors].mode().iloc[0] if donors.any() else pd.NA
        median_weekly = float((a.loc[donors, q] * units.loc[donors].map(factors).astype(float)
                               * a.loc[donors, duration]).median())
        durations = a[duration].mask(bad_duration, median_duration)
        if bad_unit.any() and pa_unit_policy not in ["mode", "weekly-median"]:
            raise ValueError("Positive PA frequency has missing units: explicitly choose --pa-unit-policy")
        repaired_units = units.mask(bad_unit, mode_unit)
        minutes = a[q] * repaired_units.map(factors).astype(float) * durations
        if pa_unit_policy == "weekly-median":
            minutes = minutes.mask(bad_unit, median_weekly)
        minutes = minutes.mask(a[q].eq(0), 0.0).where(a[q].ge(0))
        a[f"{name}_min_wk"] = minutes
        a[f"{name}_duration_filled"] = bad_duration
        a[f"{name}_unit_filled"] = bad_unit
        a["pa_repaired"] |= bad_duration | bad_unit
        audit[name] = {"duration_filled_n": int(bad_duration.sum()),
                       "unit_filled_n": int(bad_unit.sum()),
                       "donor_n": int(donors.sum()), "duration_median": median_duration,
                       "unit_mode": str(mode_unit), "weekly_minutes_median": median_weekly}
    # User-specified unweighted sum of moderate and vigorous minutes (no x2).
    a["mvpa_min_wk"] = a.moderate_min_wk + a.vigorous_min_wk
    a["meets_pa_guidelines"] = a.mvpa_min_wk.ge(150).astype(float).where(a.mvpa_min_wk.notna())
    a["bmi_cat"] = pd.cut(a.BMI, [-np.inf, 18.5, 25, 30, np.inf], right=False,
                          labels=["Underweight (<18.5)", "Normal (18.5-24.9)",
                                  "Overweight (25-29.9)", "Obese (>=30)"])
    energy = a.DR1TKCAL.where(a.DR1TKCAL.gt(0) & a.valid_diet)
    a["sugar_kcal_pct"] = a.DR1TSUGR * 4 / energy * 100
    a["fiber_per_1000kcal"] = a.DR1TFIBE / (energy / 1000)
    a["sugar_kcal_pct_per10"] = a.sugar_kcal_pct / 10
    a["fiber_per_1000kcal_per5"] = a.fiber_per_1000kcal / 5
    a["RIDAGEYR_per10"] = a.RIDAGEYR / 10
    for col, cats in CATEGORIES.items():
        if not a[col].dropna().isin(cats).all():
            raise ValueError(f"Unexpected category: {col}")
        a[col] = pd.Categorical(a[col], categories=cats)
    a.attrs["feature_audit"] = {"baseline_n": len(a), "pa": audit,
                                 "pa_repaired_n": int(a.pa_repaired.sum()),
                                 "work_fallback_n": int(a.work_hours_fallback.sum())}
    return a


@dataclass
class Fit:
    beta: pd.Series
    covariance: pd.DataFrame
    n: int
    events: int
    ids: tuple
    source_n: int


def design_matrix(a, outcome, *, diet=False, strict_cc=False, weighted=False, adjust_bmi=False):
    if adjust_bmi and outcome == "obesity":
        raise ValueError("BMI defines obesity and cannot also be a predictor")
    categories = [c for c in CATEGORIES if adjust_bmi or c != "bmi_cat"]
    cols = categories + CONTINUOUS + (DIET_TERMS if diet else [])
    keep = a[cols + [outcome]].notna().all(axis=1)
    if diet:
        keep &= a.valid_diet
    if strict_cc:
        keep &= ~a.pa_repaired & ~a.work_hours_fallback
    if weighted:
        keep &= a.WTMEC2YR.notna() & a.WTMEC2YR.gt(0)
    b = a.loc[keep]
    if strict_cc:
        assert not b.pa_repaired.any() and not b.work_hours_fallback.any()
    x = pd.DataFrame({"Intercept": np.ones(len(b))}, index=b.index)
    for col in categories:
        for cat in CATEGORIES[col][1:]:
            x[f"{col}[{cat}]"] = b[col].eq(cat).astype(float)
    for col in CONTINUOUS + (DIET_TERMS if diet else []):
        x[col] = b[col].astype(float)
    if len(b) <= x.shape[1] or np.linalg.matrix_rank(x.to_numpy()) < x.shape[1]:
        raise ValueError("Insufficient sample or rank-deficient model; no silent term dropping")
    if b[outcome].nunique() != 2 or not np.isfinite(x.to_numpy()).all():
        raise ValueError("Outcome must have two classes; design must be finite")
    return b, x


def fit_model(a, outcome="phq9_depressed_10", *, diet=False, strict_cc=False, weighted=False, adjust_bmi=False):
    b, x = design_matrix(a, outcome, diet=diet, strict_cc=strict_cc, weighted=weighted,
                         adjust_bmi=adjust_bmi)
    kwargs = {"freq_weights": b.WTMEC2YR.to_numpy()} if weighted else {}
    with warnings.catch_warnings():
        warnings.simplefilter("error", PerfectSeparationWarning)
        result = sm.GLM(b[outcome].astype(float), x, family=sm.families.Binomial(), **kwargs).fit(
            maxiter=200, tol=1e-10, cov_type="HC0" if weighted else "nonrobust")
    if not result.converged or not np.isfinite(result.params).all():
        raise RuntimeError("Logistic fit did not converge to finite coefficients")
    covariance = result.cov_params()
    assert np.isfinite(covariance.to_numpy()).all() and (np.diag(covariance) > 0).all()
    return Fit(result.params, covariance, len(b), int(b[outcome].sum()), tuple(b.SEQN), len(a))


def pool_fits(fits):
    """Pool log odds and full covariance matrices, then exponentiate intervals.

    Uses original Rubin large-complete-sample t degrees of freedom, appropriate
    to the asymptotic GLM inference requested here (not Barnard-Rubin).
    lambda=(1+1/m)B/T; df=(m-1)/lambda^2;
    FMI=lambda+(1-lambda)*2/(df+3), distinct from lambda.
    """
    m = len(fits)
    terms = fits[0].beta.index
    assert all(f.beta.index.equals(terms) for f in fits)
    q = np.stack([f.beta.to_numpy() for f in fits])
    w_matrix = np.mean([f.covariance.to_numpy() for f in fits], axis=0)
    w = np.diag(w_matrix)
    if m > 1:
        b_matrix = np.atleast_2d(np.cov(q, rowvar=False, ddof=1))
        t_matrix = w_matrix + (1 + 1 / m) * b_matrix
        b, total = np.diag(b_matrix), np.diag(t_matrix)
        lam = (1 + 1 / m) * b / total
        df = np.full(len(terms), np.inf)
        np.divide(m - 1, lam ** 2, out=df, where=lam > 0)
        fmi = lam + (1 - lam) * 2 / (df + 3)
        method = "Rubin_large_complete_sample_t"
    else:
        b, total = np.full(len(terms), np.nan), w
        lam = fmi = np.full(len(terms), np.nan)
        df = np.full(len(terms), np.inf)
        method = "single_fit_normal_Wald"
    mean, se = q.mean(axis=0), np.sqrt(total)
    critical = stats.t.ppf(0.975, df)
    result = pd.DataFrame({"term": terms, "log_OR": mean, "SE": se,
        "W": w, "B": b, "T": total, "df": df, "lambda": lam, "FMI": fmi,
        "OR": np.exp(mean), "CI_low": np.exp(mean - critical * se),
        "CI_high": np.exp(mean + critical * se),
        "p_value": 2 * stats.t.sf(np.abs(mean / se), df)})
    result["m"] = m
    result["N"] = np.mean([f.n for f in fits])
    result["N_min"] = min(f.n for f in fits)
    result["N_max"] = max(f.n for f in fits)
    result["N_per_imputation"] = json.dumps([f.n for f in fits])
    result["events_per_imputation"] = json.dumps([f.events for f in fits])
    result["excluded_n_per_imputation"] = json.dumps([f.source_n - f.n for f in fits])
    result["inference"] = method
    result["core_exposure"] = result.term.isin(CORE)
    result["is_reference"] = False
    result["reference"] = result.term.map(
        lambda s: str(CATEGORIES[s.split("[")[0]][0]) if "[" in s else "")
    result["term_group"] = result.term.str.split("[").str[0]
    return result


def add_references(result):
    refs = []
    for col, cats in CATEGORIES.items():
        if col not in result.term_group.values:
            continue
        row = result.iloc[0].to_dict()
        for stat in ["SE", "W", "B", "T", "df", "lambda", "FMI", "p_value"]:
            row[stat] = np.nan
        row.update(term=f"{col}[{cats[0]}]", log_OR=0.0, OR=1.0, CI_low=1.0,
                   CI_high=1.0, is_reference=True, core_exposure=False,
                   reference=str(cats[0]), term_group=col)
        refs.append(row)
    return pd.concat([result, pd.DataFrame(refs)], ignore_index=True)


def tipping_annotations(tipping):
    tipping = tipping.copy()
    base = tipping.loc[tipping.delta.eq(0)].set_index("term")
    tipping["baseline_p_value"] = tipping.term.map(base.p_value)
    tipping["baseline_OR"] = tipping.term.map(base.OR)
    tipping["significant"] = tipping.p_value.lt(ALPHA)
    tipping["baseline_significant"] = tipping.baseline_p_value.lt(ALPHA)
    tipping["significance_flip"] = tipping.significant.ne(tipping.baseline_significant)
    tipping["flip_type"] = np.select(
        [tipping.significance_flip & tipping.significant,
         tipping.significance_flip & ~tipping.significant],
        ["gained_significance", "lost_significance"], default="no_flip")
    tipping["OR_direction_flip"] = (tipping.OR.gt(1) != tipping.baseline_OR.gt(1))
    for term, group in tipping.groupby("term", sort=False):
        flips = group.loc[group.significance_flip, "delta"].tolist()
        negative, positive = [d for d in flips if d < 0], [d for d in flips if d > 0]
        mask = tipping.term.eq(term)
        tipping.loc[mask, "nearest_negative_tip"] = max(negative) if negative else np.nan
        tipping.loc[mask, "nearest_positive_tip"] = min(positive) if positive else np.nan
        tipping.loc[mask, "flipping_deltas"] = json.dumps(flips)
        tipping.loc[mask, "tipping_conclusion"] = (
            f"Significance flips on tested grid at delta={flips}" if flips
            else "No significance flip on tested integer grid [-4,4]")
    tipping["alpha"] = ALPHA
    return tipping


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=here.parent / "final-project-data_processing/nhanes_clean.csv")
    parser.add_argument("--mi-dir", type=Path, default=here / "imputed_data")
    parser.add_argument("--output-dir", type=Path, default=here)
    parser.add_argument("--pa-unit-policy", choices=["mode", "weekly-median"], default="mode",
                        help="Default: user-approved intensity-specific most frequent unit")
    args = parser.parse_args()
    paths = [args.input] + [args.mi_dir / f"nhanes_mi_{k}.csv" for k in range(1, 6)]
    hashes = {p: digest(p) for p in paths}
    datasets = [pd.read_csv(p, float_precision="round_trip") for p in paths]
    raw, mi = datasets[0], datasets[1:]
    for d in datasets:
        assert d.shape == (11933, 55) and d.columns.equals(raw.columns)
        # MI CSV serialization may represent unchanged integer IDs as floats.
        np.testing.assert_array_equal(d.SEQN.to_numpy(), raw.SEQN.to_numpy())
        assert d.SEQN.notna().all() and d.SEQN.is_unique
    for d in mi:
        for col in raw:
            observed = raw[col].notna()
            pd.testing.assert_series_equal(d.loc[observed, col], raw.loc[observed, col], check_dtype=False)
    features = [build_analytic_features(d, original_df=raw, pa_unit_policy=args.pa_unit_policy)
                for d in datasets]
    original, analytic = features[0], features[1:]
    repair_counts = []
    for k, a in enumerate(features):
        name = "original" if k == 0 else f"MI{k}"
        for intensity, audit in a.attrs["feature_audit"]["pa"].items():
            repair_counts.append({"dataset": name, "intensity": intensity, **audit})
        print(f"Feature audit {'original' if k == 0 else f'MI{k}'}: "
              + json.dumps(a.attrs["feature_audit"], ensure_ascii=False), flush=True)
    print("\nPHYSICAL-ACTIVITY REPAIR COUNTS (participants per intensity; columns may overlap)")
    print(pd.DataFrame(repair_counts).to_string(index=False), flush=True)
    missing_ids = set(original.loc[original[DPQ].isna().any(axis=1), "SEQN"])
    print(f"MNAR target: {len(missing_ids)} original incomplete-PHQ9 adult MEC participants", flush=True)
    all_main, bmi_checks = [], []
    with threadpool_limits(limits=1):
        for outcome, primary, extension in MODELS.values():
            for diet, model in [(False, primary), (True, extension)]:
                fits = [fit_model(a, outcome, diet=diet) for a in analytic]
                if model == "1A":
                    baseline = fits
                result = add_references(pool_fits(fits)).assign(model=model, outcome=outcome)
                assert not result.term_group.eq("bmi_cat").any()
                assert result.core_exposure.sum() == len(CORE)
                all_main.append(result)
                print(f"Model {model} ({outcome}) pooled; N={[f.n for f in fits]}", flush=True)
                if outcome != "obesity":
                    adjusted = [fit_model(a, outcome, diet=diet, adjust_bmi=True) for a in analytic]
                    assert all((f.ids, f.events) == (g.ids, g.events) for f, g in zip(fits, adjusted))
                    if model == "1A":
                        bmi_baseline = adjusted
                    bmi_checks.append(add_references(pool_fits(adjusted)).assign(
                        model=model, outcome=outcome, setting="BMI_adjusted"))
        forest = pd.concat(all_main, ignore_index=True)
        bmi_sensitivity = pd.concat(bmi_checks, ignore_index=True)
        comparisons = []
        settings = {
            "MAR_MI": baseline,
            "BMI_adjusted": bmi_baseline,
            "Complete_Case": [fit_model(original, strict_cc=True)],
            "WTMEC2YR_freq_HC0": [fit_model(a, weighted=True) for a in analytic],
            "Exclude_pregnant": [fit_model(a.loc[~a.is_pregnant]) for a in analytic],
        }
        for setting, fits in settings.items():
            result = pool_fits(fits)
            result["setting"] = setting
            result["outcome"] = "phq9_depressed_10"
            result["inference_note"] = (
                "Raw population frequency weights + HC0; NOT design-based survey inference"
                if setting == "WTMEC2YR_freq_HC0" else "Unweighted observational association")
            comparisons.append(result)
        comparisons = pd.concat(comparisons, ignore_index=True)
        tipping = []
        for delta in range(-4, 5):
            delta_fits = []
            for i, a in enumerate(analytic):
                shifted = a.copy()
                target = shifted.SEQN.isin(missing_ids)
                assert int(target.sum()) == len(missing_ids)
                assert shifted.loc[target, "phq9_score"].notna().all()
                shifted.loc[target, "phq9_score"] = (a.loc[target, "phq9_score"] + delta).clip(0, 27)
                shifted["phq9_depressed_10"] = shifted.phq9_score.ge(10).astype(float).where(shifted.phq9_score.notna())
                pd.testing.assert_series_equal(shifted.loc[~target, "phq9_score"], a.loc[~target, "phq9_score"])
                pd.testing.assert_frame_equal(shifted[DPQ], a[DPQ])
                fit = fit_model(shifted)
                assert fit.ids == baseline[i].ids
                if delta == 0:
                    np.testing.assert_allclose(fit.beta, baseline[i].beta, rtol=0, atol=1e-12)
                    np.testing.assert_allclose(fit.covariance, baseline[i].covariance, rtol=0, atol=1e-12)
                delta_fits.append(fit)
            result = pool_fits(delta_fits)
            result = result.loc[result.core_exposure].copy()
            result["delta"] = delta
            result["shifted_participants_n"] = len(missing_ids)
            tipping.append(result)
            print(f"MNAR delta={delta:+d}: events={[f.events for f in delta_fits]}", flush=True)
    tipping = tipping_annotations(pd.concat(tipping, ignore_index=True))
    tables = {"analysis1_forest_results.csv": forest,
              "sensitivity_bmi_adjusted.csv": bmi_sensitivity,
              "sensitivity_3a_comparisons.csv": comparisons,
              "sensitivity_3a_mnar_tipping.csv": tipping}
    for table in tables.values():
        table["pa_unit_policy"] = args.pa_unit_policy
        table["clean_sha256"] = hashes[args.input]
        table["mi_sha256_json"] = json.dumps([hashes[p] for p in paths[1:]])
        table["script_sha256"] = digest(__file__)
        estimated = table.loc[~table.is_reference]
        assert estimated[["log_OR", "SE", "OR", "CI_low", "CI_high", "p_value"]].notna().all().all()
        assert np.isfinite(estimated[["OR", "CI_low", "CI_high"]]).all().all()
        assert (estimated.CI_low <= estimated.OR).all() and (estimated.OR <= estimated.CI_high).all()
        assert estimated.p_value.between(0, 1).all()
    assert len(tipping) == 9 * len(CORE)
    assert not tipping.loc[tipping.delta.eq(0), "significance_flip"].any()
    assert all(digest(p) == h for p, h in hashes.items()), "Input mutation detected"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="regression-stage-", dir=args.output_dir) as temp:
        for name, table in tables.items():
            path = Path(temp) / name
            table.to_csv(path, index=False)
            loaded = pd.read_csv(path, float_precision="round_trip")
            assert loaded.shape == table.shape
            np.testing.assert_array_equal(loaded.OR, table.OR)
        for name in tables:
            (Path(temp) / name).replace(args.output_dir / name)
    show = ["term", "N", "OR", "CI_low", "CI_high", "p_value", "FMI"]
    with pd.option_context("display.max_rows", None, "display.max_columns", None, "display.width", 220):
        for model in forest.model.unique():
            print(f"\nMODEL {model}: Rubin-pooled results (reference rows have OR=1 by definition)")
            print(forest.loc[forest.model.eq(model), show].to_string(index=False, float_format=lambda x: f"{x:.6g}"))
        print("\nBMI-ADJUSTED SENSITIVITY: CORE EXPOSURES")
        print(bmi_sensitivity.loc[bmi_sensitivity.core_exposure, ["model"] + show].to_string(index=False))
        print("\nCORE EXPOSURES: FIVE PHQ-9 SENSITIVITY SETTINGS")
        print(comparisons.loc[comparisons.core_exposure, ["setting"] + show].to_string(index=False, float_format=lambda x: f"{x:.6g}"))
        print("\nMNAR GRID: OR AND P VALUES (unadjusted, two-sided alpha=0.05)")
        for term in CORE:
            g = tipping.loc[tipping.term.eq(term)]
            print(f"\n{term}")
            print(g[["delta", "OR", "CI_low", "CI_high", "p_value", "significance_flip"]].to_string(index=False, float_format=lambda x: f"{x:.6g}"))
            print(g.tipping_conclusion.iloc[0])
    print("\nPASS: six source shapes and SEQN alignment; all original observations preserved;")
    print("PASS: converged finite fits; same MNAR participants at every delta; delta=0 equals MAR;")
    print("PASS: strict complete-case sample contains no PA-repaired or work-fallback records;")
    print("PASS: originally complete PHQ9 and every DPQ item unchanged; 63 MNAR exposure rows;")
    print("PASS: all six source hashes unchanged; four CSVs staged and reloaded without numeric loss.")
    print("CAUTION: frequency-weight HC0 is not NHANES complex-survey inference; PA is raw moderate+vigorous minutes.")
    print("Tipping points are tested integer-grid significance flips, not exact continuous or causal thresholds.")
    for name, table in tables.items():
        print(f"Saved {args.output_dir / name}: {len(table)} rows")


if __name__ == "__main__":
    main()
