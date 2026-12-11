#!/usr/bin/env python3
"""Offline, eligibility-restricted chained-equation multiple imputation.

Run: python 03_multiple_imputation.py
Dependencies: numpy, pandas, scipy, statsmodels, scikit-learn==1.10.0,
              threadpoolctl (installed with scikit-learn).

The original build_rules(clean, raw) is imported from the adjacent 02 script.
Masks are frozen BEFORE imputation; imputed upstream answers never expand them.
Only the 27 requested core columns are modeled; the other 28 remain unchanged.
There are 5 independent chains (42..46), each with 10 sweeps and BayesianRidge
posterior sampling. No fitted model or participant data is sent to a service.

Why a small IterativeImputer subclass is necessary:
The stock class treats every input NaN as imputable and has no per-variable
eligibility argument. Its scheduling, initialization and posterior sampling are
retained. A per-feature adapter restricts TRAINING and PREDICTION to eligible
people, encodes nominal predictors as one-hot blocks, and calls the stock
_impute_one_feature on that temporary eligible-only design matrix. Structural
NA is never a regression response or a posterior-draw destination. Finite
placeholders in the internal computational matrix are NOT imputations: they
are ignored by the predictor encoder, represented by availability indicators,
and never exported. The output is built from the untouched clean table.

The adapter uses a private sklearn method and therefore pins/checks version
1.10.0. Only offline fit_transform is supported; transform/new-data prediction
is deliberately disabled. Nominal/ordinal TARGETS still use the user-requested
Gaussian BayesianRidge approximation with rounding/clipping. This is not a
multinomial/ordinal-logit imputation model or proof of proper MI coverage.

User-approved exception policy (2026-12-10): retain the two original observed
values outside the masks: SEQN 142107/PAD820=60 and SEQN 139392/OCQ383=7.
All originally missing out-of-mask cells stay missing; every original observed
value stays unchanged. Newly discovered exceptions cause a fail-fast error.

MAR is an assumption; DPQ masks retain the upstream documented limitations.
The 10 sweeps are the requested run length, not an assertion of convergence.
Survey design, MNAR sensitivity and downstream Rubin pooling are not performed.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import os
from pathlib import Path
import platform
import sys
import tempfile
import warnings

import numpy as np
import pandas as pd
import scipy
import sklearn
import statsmodels
from threadpoolctl import threadpool_limits

# Kept explicitly as requested; sklearn 1.10 makes the enabling import optional.
with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message="Since version 1.10, it is not needed.*")
    from sklearn.experimental import enable_iterative_imputer  # noqa: F401
from sklearn.impute import IterativeImputer
from sklearn.linear_model import BayesianRidge


SEEDS = (42, 43, 44, 45, 46)
SWEEPS = 10
SKLEARN_VERSION = "1.10.0"
DPQ = [f"DPQ{i:03d}" for i in range(10, 100, 10)]
CORE = ["RIDAGEYR", "RIAGENDR", "RIDRETH3", "DMDBORN4", "DMDHHSIZ",
        "INDFMPIR", "DMDEDUC2", "DMDMARTZ"] + DPQ + [
        "general_health", "FNQ510", "BMI", "SLD012", "SLD013", "PAD680",
        "PAD790Q", "PAD810Q", "OCD150", "OCQ180"]
EXCLUDED = ["SEQN", "WTINT2YR", "WTMEC2YR", "WTDRD1", "SDMVSTRA", "SDMVPSU",
            "RIDSTATR", "RIDEXMON", "SLQ300", "SLQ310", "SLQ320", "SLQ330",
            "PAD790U", "PAD810U", "RIDEXPRG", "DR1DRSTZ", "DR1DAY", "DR1_300"]
NUTRIENTS = ["DR1TKCAL", "DR1TPROT", "DR1TSUGR", "DR1TFIBE", "DR1TSFAT"]
NOMINAL = {"RIAGENDR": [1, 2], "RIDRETH3": [1, 2, 3, 4, 6, 7],
           "DMDBORN4": [1, 2], "DMDMARTZ": [1, 2, 3], "OCD150": [1, 2, 3, 4]}
INTEGER_CODES = {"RIDAGEYR", "RIAGENDR", "RIDRETH3", "DMDBORN4", "DMDHHSIZ",
                 "DMDEDUC2", "DMDMARTZ", "general_health", "FNQ510", "OCD150", *DPQ}
APPROVED_EXCEPTIONS = {(142107, "PAD820"): 60.0, (139392, "OCQ383"): 7.0}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_rules_module(path):
    spec = importlib.util.spec_from_file_location("nhanes_missingness_rules", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def bounds_for(clean):
    bounds = {
        "RIDAGEYR": (0, 80), "RIAGENDR": (1, 2), "RIDRETH3": (1, 7),
        "DMDBORN4": (1, 2), "DMDHHSIZ": (1, 7), "INDFMPIR": (0, 5),
        "DMDEDUC2": (1, 5), "DMDMARTZ": (1, 3), "general_health": (1, 5),
        "FNQ510": (1, 5), "BMI": (10, 80), "SLD012": (2, 14),
        "SLD013": (2, 14), "OCD150": (1, 4), "OCQ180": (1, 80),
    }
    bounds.update({c: (0, 3) for c in DPQ})
    bounds.update({c: (0, float(clean[c].max())) for c in ["PAD680", "PAD790Q", "PAD810Q"]})
    assert set(bounds) == set(CORE)
    return bounds


def legalize(values, column, bounds):
    """Round half up, then bound, ONLY for original missing cells/draws."""
    values = np.asarray(values, dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"Nonfinite draws for {column}")
    if column in INTEGER_CODES:
        values = np.floor(values + 0.5)
    values = np.clip(values, *bounds[column])
    if column == "RIDRETH3":  # no category 5; complete in the current input
        levels = np.asarray(NOMINAL[column])
        values = levels[np.abs(values[:, None] - levels).argmin(axis=1)]
    return values


class EligibilityIterativeImputer(IterativeImputer):
    """Stock IterativeImputer with eligible-only per-feature regression designs.

    The inherited public constructor is unchanged: estimator=BayesianRidge(),
    sample_posterior=True, max_iter=10, random_state=seed. configure() supplies
    frozen eligibility metadata, not participant outcomes to be exported.
    """

    def configure(self, clean, eligible, bounds, seed):
        if sklearn.__version__ != SKLEARN_VERSION:
            raise RuntimeError(f"This adapter is tested with sklearn=={SKLEARN_VERSION}; found {sklearn.__version__}")
        expected = ["self", "X_filled", "mask_missing_values", "feat_idx", "neighbor_feat_idx", "estimator", "fit_mode", "params"]
        if list(inspect.signature(IterativeImputer._impute_one_feature).parameters) != expected:
            raise RuntimeError("The sklearn per-feature API changed; revalidate before running")
        self.columns_ = list(CORE)
        self.eligibility_ = eligible[CORE].to_numpy(dtype=bool)
        self.original_missing_ = clean[CORE].isna().to_numpy()
        self.draw_mask_ = self.eligibility_ & self.original_missing_
        self.bounds_ = bounds
        self.chain_seed_ = seed
        self.updates_ = {c: 0 for c in CORE}
        self.trace_ = []
        return self

    def _encode_predictors(self, X, rows, neighbor_indices, training):
        """No nominal code magnitude and no fabricated structural value enters X."""
        blocks = []
        for idx in neighbor_indices:
            name = self.columns_[idx]
            available = self.eligibility_[rows, idx]
            values = X[rows, idx]
            if name in NOMINAL:
                codes = legalize(values, name, self.bounds_)
                # Every valid category has its own column; intercept + ridge
                # tolerates a redundant block. Structural entries are all zero.
                block = (codes[:, None] == np.array(NOMINAL[name])[None, :]).astype(float)
                block[~available] = 0.0
                blocks.append(block)
            else:
                valid_train = available & training
                if valid_train.any():
                    center = float(values[valid_train].mean())
                    scale = float(values[valid_train].std())
                    if scale < 1e-12:
                        scale = 1.0
                    encoded = np.zeros(len(rows))
                    encoded[available] = (values[available] - center) / scale
                    blocks.append(encoded[:, None])
            blocks.append(available.astype(float)[:, None])
        features = np.column_stack(blocks)
        # A level absent in the observed training responses cannot support a
        # slope. Remove constant training columns, including eligibility flags
        # constant within the current target's population.
        varying = np.ptp(features[training], axis=0) > 1e-12
        features = features[:, varying]
        if features.shape[1] == 0:
            raise ValueError("No varying eligible predictors")
        assert np.isfinite(features).all()
        return features

    def _impute_one_feature(self, X_filled, mask_missing_values, feat_idx,
                            neighbor_feat_idx, estimator=None, fit_mode=True, params=None):
        if not fit_mode:
            raise NotImplementedError("This offline adapter only supports fit_transform")
        name = self.columns_[feat_idx]
        assert np.array_equal(mask_missing_values[:, feat_idx], self.draw_mask_[:, feat_idx])
        rows = np.flatnonzero(self.eligibility_[:, feat_idx])
        missing = mask_missing_values[rows, feat_idx]
        if not missing.any():
            raise AssertionError("skip_complete=True must omit complete columns")
        training = ~missing
        if training.sum() < 2:
            raise ValueError(f"Insufficient observed eligible responses: {name}")
        neighbors = [j for j in neighbor_feat_idx if j != feat_idx]
        if name == "OCD150":
            # OCQ180's availability is determined by the original OCD150 answer;
            # using it to predict that answer would create routing leakage.
            neighbors = [j for j in neighbors if self.columns_[j] != "OCQ180"]
        features = self._encode_predictors(X_filled, rows, neighbors, training)
        local = np.column_stack([X_filled[rows, feat_idx], features])
        local_missing = np.zeros(local.shape, dtype=bool)
        local_missing[:, 0] = missing
        # Defaults are infinite sampling bounds for EVERY column. Column 0 of
        # this local design is the target regardless of its global column index.
        assert np.isneginf(self._min_value).all() and np.isposinf(self._max_value).all()
        local, fitted = super()._impute_one_feature(
            local, local_missing, 0, np.arange(1, local.shape[1]),
            estimator=None, fit_mode=True, params=params or {},
        )
        draws = local[missing, 0]
        bounded = legalize(draws, name, self.bounds_)
        destination_rows = rows[missing]
        assert self.draw_mask_[destination_rows, feat_idx].all()
        # No original observation or ineligible location is updated here.
        X_filled[destination_rows, feat_idx] = bounded
        self.updates_[name] += 1
        self.trace_.append(dict(
            seed=self.chain_seed_, sweep=self.updates_[name], variable=name,
            observed_training_n=int(training.sum()), imputed_n=len(bounded),
            encoded_predictors_n=features.shape[1],
            imp_mean=float(bounded.mean()), imp_sd=float(bounded.std(ddof=1)),
            imp_median=float(np.median(bounded)),
            raw_draw_outside_bounds_n=int(((draws < self.bounds_[name][0]) | (draws > self.bounds_[name][1])).sum()),
        ))
        return X_filled, fitted

    def transform(self, X, **params):
        raise NotImplementedError("Offline fit_transform only; do not reuse these adapted models for new rows")


def preflight(clean, raw, module, data_dir, breakdown_path):
    module.validate_inputs(clean, raw, data_dir)
    rules = module.build_rules(clean, raw)
    eligible = pd.DataFrame({c: rules[c].eligible_mask for c in clean}, index=clean.index)
    assert eligible.dtypes.eq(bool).all()
    targets = eligible[CORE] & clean[CORE].isna()
    audit = pd.read_csv(breakdown_path).set_index("variable")
    assert set(audit.index) == set(clean)
    for c in clean:
        assert int(audit.loc[c, "total_n"]) == len(clean)
        assert int(audit.loc[c, "eligible_n"]) == int(eligible[c].sum()), c
        assert int(audit.loc[c, "true_na_n"]) == int((eligible[c] & clean[c].isna()).sum()), c
    assert not set(CORE) & set(EXCLUDED)
    exceptions = {}
    for c in clean:
        for idx in clean.index[~eligible[c] & clean[c].notna()]:
            exceptions[(int(clean.at[idx, "SEQN"]), c)] = float(clean.at[idx, c])
    if exceptions != APPROVED_EXCEPTIONS:
        raise ValueError(f"Unexpected eligibility conflicts; existing approval only covers {APPROVED_EXCEPTIONS}; found {exceptions}")
    for c in CORE:
        assert not ((~eligible[c]) & clean[c].notna()).any(), c
        observed = clean.loc[eligible[c], c].dropna()
        assert len(observed) >= 2, c
    for c in NUTRIENTS:
        assert int((eligible[c] & clean[c].isna()).sum()) == 0, c
    return eligible, targets, audit


def validate_output(original, output, eligible, targets, bounds):
    assert original.shape == output.shape == (11933, 55)
    assert list(output) == list(original)
    assert np.array_equal(output.SEQN.to_numpy(), original.SEQN.to_numpy())
    assert output.SEQN.is_unique
    not_modeled = [c for c in original if c not in CORE]
    pd.testing.assert_frame_equal(output[not_modeled], original[not_modeled], check_dtype=False, check_exact=True)
    accidental_fills = 0
    original_observed_changed = 0
    for c in original:
        outside_original_na = (~eligible[c]) & original[c].isna()
        accidental_fills += int(output.loc[outside_original_na, c].notna().sum())
        assert output.loc[outside_original_na, c].isna().all(), c
        observed = original[c].notna()
        pd.testing.assert_series_equal(output.loc[observed, c], original.loc[observed, c], check_dtype=False, check_exact=True)
        if c in CORE:
            assert output.loc[~eligible[c], c].isna().all(), c
            assert output.loc[eligible[c], c].notna().all(), c
            actual_fill = original[c].isna() & output[c].notna()
            assert actual_fill.equals(targets[c]), c
            v = output.loc[targets[c], c].to_numpy(dtype=float)
            assert np.isfinite(v).all()
            assert ((v >= bounds[c][0]) & (v <= bounds[c][1])).all(), c
            if c in INTEGER_CODES:
                assert (v == np.floor(v)).all(), c
            if c in NOMINAL:
                assert np.isin(v, NOMINAL[c]).all(), c
    assert accidental_fills == 0
    return dict(rows=len(output), columns=output.shape[1], seqn_order_unchanged=True,
                structural_or_unknown_na_filled_n=accidental_fills,
                eligible_na_remaining_core_n=int((eligible[CORE] & output[CORE].isna()).to_numpy().sum()),
                original_observed_changed_n=original_observed_changed,
                approved_observed_outside_mask_preserved_n=len(APPROVED_EXCEPTIONS),
                imputed_cells_n=int(targets.to_numpy().sum()),
                unmodeled_columns_unchanged=True, assertions_passed=True)


def run_chain(clean, eligible, targets, bounds, seed):
    matrix = clean[CORE].to_numpy(dtype=float, copy=True)
    for j, name in enumerate(CORE):
        observed = clean.loc[eligible[name], name].dropna()
        # Finite computational placeholders allow sklearn's missing-value mask
        # to contain ONLY true NA. They never become responses or exported data.
        matrix[~eligible[name].to_numpy(), j] = observed.median()
    assert np.array_equal(np.isnan(matrix), targets.to_numpy())
    imputer = EligibilityIterativeImputer(
        estimator=BayesianRidge(), sample_posterior=True, max_iter=SWEEPS,
        random_state=seed, initial_strategy="median", skip_complete=True,
        imputation_order="ascending", keep_empty_features=True,
    ).configure(clean, eligible, bounds, seed)
    fitted = imputer.fit_transform(matrix)
    assert imputer.n_iter_ == SWEEPS
    # The matrix placeholders and observed values must also remain untouched.
    assert np.array_equal(fitted[~targets.to_numpy()], matrix[~targets.to_numpy()])
    result = clean.copy(deep=True)
    for j, name in enumerate(CORE):
        mask = targets[name]
        if mask.any():
            assert imputer.updates_[name] == SWEEPS
            result.loc[mask, name] = legalize(fitted[mask.to_numpy(), j], name, bounds)
        # Restoring masks is mandatory even though no out-of-mask draw exists.
        result.loc[~eligible[name], name] = np.nan
    # All other columns remain byte-value equivalent in memory. Preserve the
    # user's two observed exceptions while restoring EVERY originally absent
    # out-of-mask cell across all 55 columns.
    for name in result:
        result.loc[(~eligible[name]) & clean[name].isna(), name] = np.nan
    return result, imputer.trace_


def diagnostics_table(clean, outputs, eligible, targets, audit):
    records = []
    for c in CORE:
        mask = targets[c]
        if not mask.any():
            continue
        n = int(mask.sum())
        assert n == int(audit.loc[c, "true_na_n"])
        observed = clean.loc[eligible[c] & clean[c].notna(), c].astype(float)
        draws = [out.loc[mask, c].astype(float) for out in outputs]
        records.append(dict(variable=c, imputed_n=n,
                            obs_mean=observed.mean(), obs_sd=observed.std(ddof=1), obs_median=observed.median(),
                            imp_mean_avg=np.mean([x.mean() for x in draws]),
                            imp_sd_avg=np.mean([x.std(ddof=1) for x in draws]),
                            imp_median_avg=np.mean([x.median() for x in draws])))
    return pd.DataFrame(records)


def read_export(path, text_columns):
    # Round-trip parsing preserves the original double-precision observations,
    # including survey weights, rather than merely comparing rounded displays.
    return pd.read_csv(path, dtype={c: "string" for c in text_columns}, float_precision="round_trip")


def main():
    here = Path(__file__).resolve().parent
    data_dir = here.parent / "final-project-data_processing"
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=data_dir / "nhanes_clean.csv")
    parser.add_argument("--routing-input", type=Path, default=data_dir / "nhanes_tidy.csv")
    parser.add_argument("--breakdown", type=Path, default=here / "missingness_breakdown.csv")
    parser.add_argument("--output-dir", type=Path, default=here)
    args = parser.parse_args()
    paths = [args.input.resolve(), args.routing_input.resolve(), args.breakdown.resolve(), here / "02_missingness_diagnosis.py"]
    hashes = {p: digest(p) for p in paths}
    module = load_rules_module(paths[-1])
    clean, raw = module.read_csv(paths[0]), module.read_csv(paths[1])
    eligible, targets, audit = preflight(clean, raw, module, data_dir, args.breakdown)
    if "input_sha256" in audit:
        assert audit.input_sha256.eq(hashes[paths[0]]).all(), "Breakdown belongs to another clean input"
    bounds = bounds_for(clean)
    print(f"Full input: {clean.shape}; core columns: {len(CORE)}; actual imputation targets: {int(targets.any().sum())}", flush=True)
    print(f"Eligible missing cells per dataset: {int(targets.to_numpy().sum()):,}; masks frozen before imputation.", flush=True)
    print(f"Approved observed exceptions (preserved): {APPROVED_EXCEPTIONS}", flush=True)
    print(f"Python {platform.python_version()}; sklearn {sklearn.__version__}; numpy {np.__version__}; pandas {pd.__version__}; scipy {scipy.__version__}; statsmodels {statsmodels.__version__}", flush=True)
    outputs, traces, validation = [], [], []
    with threadpool_limits(limits=1):
        for number, seed in enumerate(SEEDS, 1):
            print(f"Running chain {number}/5: seed={seed}, {SWEEPS} sweeps ...", flush=True)
            output, trace = run_chain(clean, eligible, targets, bounds, seed)
            checks = validate_output(clean, output, eligible, targets, bounds)
            outputs.append(output)
            traces.extend(trace)
            validation.append(dict(dataset=f"nhanes_mi_{number}.csv", seed=seed, sweeps=SWEEPS,
                                   **checks, input_sha256=hashes[paths[0]],
                                   rules_sha256=hashes[paths[-1]], script_sha256=digest(__file__),
                                   python_version=platform.python_version(), sklearn_version=sklearn.__version__,
                                   numpy_version=np.__version__, pandas_version=pd.__version__,
                                   scipy_version=scipy.__version__))
            print(f"  PASS: {checks['imputed_cells_n']:,} fills; 0 structural/unknown fills; 0 observed changes; 0 eligible core NA.", flush=True)
    # Distinct independent posterior draws; do not label deterministic copies MI.
    flattened = [out[CORE].to_numpy()[targets.to_numpy()] for out in outputs]
    for i in range(len(outputs)):
        for j in range(i):
            assert not np.array_equal(flattened[i], flattened[j]), "Two MI datasets are identical"
    diagnostic = diagnostics_table(clean, outputs, eligible, targets, audit)
    trace_table = pd.DataFrame(traces)
    assert len(trace_table) == len(SEEDS) * SWEEPS * int(targets.any().sum())
    assert all(digest(p) == value for p, value in hashes.items()), "A source file changed"
    destination = args.output_dir.expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    output_data = destination / "imputed_data"
    output_data.mkdir(exist_ok=True)
    # Validate ALL staged exports before replacing any final deliverable.
    with tempfile.TemporaryDirectory(prefix=".mi-stage-", dir=destination) as temporary:
        staging = Path(temporary)
        for number, output in enumerate(outputs, 1):
            path = staging / f"nhanes_mi_{number}.csv"
            output.to_csv(path, index=False)
            reloaded = read_export(path, module.TEXT_COLUMNS)
            validate_output(clean, reloaded, eligible, targets, bounds)
            pd.testing.assert_frame_equal(output, reloaded, check_dtype=False, check_exact=True)
            validation[number - 1]["export_roundtrip_passed"] = True
            validation[number - 1]["output_sha256"] = digest(path)
        tables = {"imputation_diagnostics.csv": diagnostic,
                  "imputation_validation.csv": pd.DataFrame(validation),
                  "imputation_trace.csv": trace_table}
        for name, table in tables.items():
            table.to_csv(staging / name, index=False)
            pd.testing.assert_frame_equal(table, pd.read_csv(staging / name, float_precision="round_trip"), check_dtype=False)
        assert all(digest(p) == value for p, value in hashes.items()), "A source file changed"
        for path in staging.iterdir():
            final = output_data / path.name if path.name.startswith("nhanes_mi_") else destination / path.name
            if final.resolve() in paths:
                raise ValueError("An output would overwrite a source")
            os.replace(path, final)
    print("\nIMPUTATION DIAGNOSTICS (statistics of imputed cells only; averages across 5 datasets)")
    print(diagnostic.to_string(index=False, float_format=lambda x: f"{x:.6f}"))
    print("\nALL VALIDATION CHECKS PASSED:")
    print("- Five files each 11,933 x 55; original column order and SEQN order retained.")
    print("- Zero fills of originally missing out-of-mask cells; zero out-of-mask values in core targets.")
    print("- Two user-approved pre-existing observed routing exceptions retained unchanged.")
    print("- Zero remaining eligible NA for all 27 core columns; each actual fill count matches the breakdown.")
    print("- 100% of original observations and all 28 unmodeled columns preserved, including CSV round trips.")
    print("- All imputed values meet requested bounds/codes; 5 datasets are pairwise distinct.")
    print("- Original clean/tidy inputs, eligibility script and breakdown hashes unchanged.")
    print("- Full per-file checks/versions/hashes: imputation_validation.csv; sweep traces: imputation_trace.csv.")
    print("MAR and Gaussian categorical-target approximations remain assumptions; 10 sweeps do not establish convergence.")
    print(f"Saved datasets: {output_data}\nSaved diagnostics: {destination / 'imputation_diagnostics.csv'}")


if __name__ == "__main__":
    main()
