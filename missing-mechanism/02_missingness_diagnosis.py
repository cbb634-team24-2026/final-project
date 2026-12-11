#!/usr/bin/env python3
"""Audit the full NHANES August 2021-August 2023 public-use clean table.

Requirements: numpy, pandas, scipy, statsmodels. No network access is needed.
Run: python 02_missingness_diagnosis.py

The companion nhanes_tidy.csv is read ONLY to recover routing codes erased by
01_clean_codes.py. The clean table remains the source of all response outcomes.
No participants are removed from the input, and neither input is modified.

Definitions:
* eligible_mask is the observable public-use eligibility rule for each variable.
* structural_na_n counts missing cells outside the age/exam/routing/release rule.
  Disclosure suppression and skips triggered by a parent refusal are separately
  identified subsets of structural NA, not substantive absence of a condition.
* true_na_n = sum(eligible_mask & clean_value.isna()). This is RESIDUAL missingness,
  not proof of item refusal. Module nonresponse, derivation failures and unavailable
  eligibility information can remain; in particular DPQ language/proxy eligibility
  is not recoverable from these 55 columns.
* Unknown parent routing is a third category, never silently structural or true NA.
  Thus total_na_n = structural_na_n + true_na_n + unknown_eligibility_na_n.
* Observed values contradicting a routing rule are flagged, never used to rewrite
  that rule. All 55 variables have explicit rules; there is no fallback rule.

Models are exploratory, unweighted binomial-logit maximum-likelihood models of
residual missingness. Age is linear (per 10 years), sex/race are categorical.
Overall and adjusted covariate p-values use nested-model likelihood-ratio tests.
These are not design-based NHANES population tests, Little's MCAR test, or a way
to establish MAR versus MNAR. Non-significance does not establish MCAR.

Official rules checked 2026-12-09; URLs and rule limitations accompany each row.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import importlib.util
import json
from pathlib import Path
import warnings

import numpy as np
import pandas as pd
from scipy.stats import chi2, rankdata
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests


CODEBOOK_ROOT = "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/"
QUESTIONNAIRE_ROOT = "https://wwwn.cdc.gov/nchs/data/nhanes/public/2021/questionnaires/"
COVARIATES = ["RIDAGEYR", "RIAGENDR", "RIDRETH3"]
DPQ = [f"DPQ{i:03d}" for i in range(10, 100, 10)]
TEXT_COLUMNS = ["SLQ300", "SLQ310", "SLQ320", "SLQ330", "PAD790U", "PAD810U"]


@dataclass
class Rule:
    eligible_mask: pd.Series
    unknown_mask: pd.Series
    suppressed_mask: pd.Series
    parent_nonresponse_skip_mask: pd.Series
    expression: str
    note: str = ""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype={c: "string" for c in TEXT_COLUMNS})


def validate_inputs(clean: pd.DataFrame, raw: pd.DataFrame, script_dir: Path) -> None:
    if clean.shape != (11933, 55):
        raise ValueError(f"Expected the complete 11933 x 55 table; got {clean.shape}")
    if not clean.SEQN.is_unique or clean.SEQN.isna().any():
        raise ValueError("SEQN must be nonmissing and unique")
    if not clean.SEQN.equals(raw.SEQN) or list(clean) != list(raw):
        raise ValueError("Clean/tidy rows and columns must match exactly, including SEQN order")
    # Verify that raw routing values actually belong to this clean input, rather
    # than accepting a stale companion table. Reuse the existing cleaning rules.
    spec = importlib.util.spec_from_file_location("clean_codes", script_dir / "01_clean_codes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    expected, _ = module.clean_codes(raw)
    pd.testing.assert_frame_equal(clean, expected, check_dtype=False)
    if clean[COVARIATES + ["RIDSTATR"]].isna().any().any():
        raise ValueError("Eligibility covariates must be complete in this release")
    if not clean.RIDSTATR.isin([1, 2]).all():
        raise ValueError("Unexpected RIDSTATR codes")


def build_rules(d: pd.DataFrame, raw: pd.DataFrame) -> dict[str, Rule]:
    """Return a boolean eligible_mask for every column, plus separate audit masks."""
    age, mec = d.RIDAGEYR, d.RIDSTATR.eq(2)
    all_rows = pd.Series(True, index=d.index)
    no_rows = ~all_rows
    rules: dict[str, Rule] = {}

    def add(names, mask, expression, note="", unknown=None, suppressed=None, parent_skip=None):
        for name in names.split() if isinstance(names, str) else names:
            if name in rules:
                raise AssertionError(f"Duplicate rule: {name}")
            rules[name] = Rule(
                mask.astype(bool), no_rows.copy() if unknown is None else unknown.astype(bool),
                no_rows.copy() if suppressed is None else suppressed.astype(bool),
                no_rows.copy() if parent_skip is None else parent_skip.astype(bool), expression, note,
            )

    add("SEQN RIDSTATR RIAGENDR RIDAGEYR RIDRETH3 DMDBORN4 DMDHHSIZ INDFMPIR WTINT2YR SDMVSTRA SDMVPSU",
        all_rows, "All interviewed participants")
    add("WTMEC2YR", all_rows, "All interviewed participants",
        "WTMEC2YR=0 for non-examined participants is a valid published value, not NA.")
    add("RIDEXMON", mec, "RIDSTATR == 2")
    add("DMDEDUC2 DMDMARTZ", age.ge(20), "RIDAGEYR >= 20")
    add("RIDEXPRG", mec & age.between(20, 44) & d.RIAGENDR.eq(2),
        "RIDSTATR == 2 & RIAGENDR == 2 & 20 <= RIDAGEYR <= 44",
        "Public-release age restriction; raw code 3 is indeterminate, not necessarily item refusal. Non-examined code 3 is structural under the exam-conditional estimand.")

    # Do not exclude every SLD==14 record: exactly 14 hours can have released
    # times. Require the paired original blanks AND a released extreme duration.
    for start, end, duration in [("SLQ300", "SLQ310", "SLD012"), ("SLQ320", "SLQ330", "SLD013")]:
        suppression = age.ge(16) & d[duration].isin([2, 14]) & raw[start].isna() & raw[end].isna()
        add([start, end], age.ge(16) & ~suppression,
            f"RIDAGEYR >= 16 & NOT ({duration} in [2,14] & raw {start}/{end} both blank)",
            "Public-release eligibility: paired blank times with released extreme duration identify disclosure suppression; suppression is separately counted within structural NA.",
            suppressed=suppression)
        add([duration], age.ge(16), "RIDAGEYR >= 16",
            "Derived from paired times; residual missingness includes unavailable inputs, not a separately refused duration question.")

    add("PAD790Q PAD810Q PAD680", age.ge(18), "RIDAGEYR >= 18",
        "Residual NA can include CDC editing of implausible activity totals.")
    for parent, unit, duration in [("PAD790Q", "PAD790U", "PAD800"), ("PAD810Q", "PAD810U", "PAD820")]:
        base = age.ge(18)
        valid_positive = raw[parent].gt(0) & ~raw[parent].isin([7777, 9999])
        unknown = base & raw[parent].isna()
        add([unit, duration], base & valid_positive,
            f"RIDAGEYR >= 18 & raw {parent} > 0 & raw {parent} not in [7777,9999]",
            "Zero frequency and explicit parent refusal/don't-know skip this item. A truly blank parent leaves eligibility unknown; an observed child does not overwrite the rule.",
            unknown=unknown, parent_skip=base & raw[parent].isin([7777, 9999]))

    add("WTDRD1 DR1DRSTZ", mec, "RIDSTATR == 2",
        "Recall status is available even when recall was not done. WTDRD1=0 is valid, including incomplete/not-done recalls.")
    add("DR1DAY DR1_300", mec & d.DR1DRSTZ.isin([1, 2, 4]),
        "RIDSTATR == 2 & DR1DRSTZ in [1,2,4]",
        "Recall metadata include unreliable recalls and breast-fed infants; do not restrict these fields to status 1.",
        unknown=mec & d.DR1DRSTZ.isna())
    add("DR1TKCAL DR1TPROT DR1TSUGR DR1TFIBE DR1TSFAT", mec & d.DR1DRSTZ.eq(1),
        "RIDSTATR == 2 & DR1DRSTZ == 1",
        "Conditional on a reliable recall; excluded status 2/4/5 includes unusable/not-done recalls, not evidence of no dietary selection bias.",
        unknown=mec & d.DR1DRSTZ.isna())
    add("BMI", mec & age.ge(2), "RIDSTATR == 2 & RIDAGEYR >= 2",
        "BMX protocol uses screening age. Residual NA can include failed measurements, editing, amputation-related suppression and undisclosed pregnancy outside ages 20-44; these causes cannot be resolved from the 55 columns. Do not exclude all pregnancies.")
    add(DPQ, mec & age.ge(18), "RIDSTATR == 2 & RIDAGEYR >= 18",
        "Observable public-use proxy only: reading English/Spanish and no proxy/interpreter are required but not identifiable in these 55 columns. Residual NA may include unobserved ineligibility and whole-module nonresponse; not confirmed pure item nonresponse.")
    add("general_health", all_rows, "All interviewed participants")
    add("FNQ510", age.ge(18), "RIDAGEYR >= 18")
    add("FNQ520", age.ge(18) & raw.FNQ510.isin([1, 2, 3, 4]),
        "RIDAGEYR >= 18 & raw FNQ510 in [1,2,3,4]",
        "Never (5), refused (7), and don't know (9) skip severity; a blank parent has unknown routing.",
        unknown=age.ge(18) & raw.FNQ510.isna(),
        parent_skip=age.ge(18) & raw.FNQ510.isin([7, 9]))
    add("OCD150", age.ge(16), "RIDAGEYR >= 16",
        "Employment status itself is asked of all participants aged 16+, not just workers.")
    for child, codes in [("OCQ180", [1]), ("OCQ215", [1, 2]), ("OCQ383", [4])]:
        add([child], age.ge(16) & raw.OCD150.isin(codes),
            f"RIDAGEYR >= 16 & raw OCD150 in {codes}",
            "OCQ180: actually worked last week; OCQ215: employed including temporarily absent; OCQ383: not working (not looking for work). Unexpected observed values are flagged without changing the rule.",
            unknown=age.ge(16) & raw.OCD150.isna(),
            parent_skip=age.ge(16) & raw.OCD150.isin([7, 9]))
    if set(rules) != set(d):
        raise AssertionError(f"Unmapped columns: {set(d) ^ set(rules)}")
    for name, rule in rules.items():
        if (rule.eligible_mask & rule.unknown_mask).any():
            raise AssertionError(f"Overlapping eligibility states: {name}")
    return rules


def breakdown_table(d, raw, rules, metadata, input_hash):
    records = []
    dpq_all_blank = raw[DPQ].isna().all(axis=1)
    for col in d:
        rule = rules[col]
        missing = d[col].isna()
        eligible = rule.eligible_mask
        structural = ~eligible & ~rule.unknown_mask
        n, m = int(eligible.sum()), int((eligible & missing).sum())
        module = metadata.loc[col, "module"]
        original = metadata.loc[col, "original_variable"]
        rec = dict(
            variable=col, total_n=len(d), eligible_n=n,
            structural_na_n=int((structural & missing).sum()), true_na_n=m,
            true_na_pct=100 * m / n if n else np.nan,
            total_na_n=int(missing.sum()),
            unknown_eligibility_n=int(rule.unknown_mask.sum()),
            unknown_eligibility_na_n=int((rule.unknown_mask & missing).sum()),
            release_suppressed_na_n=int((rule.suppressed_mask & missing).sum()),
            parent_nonresponse_skip_na_n=int((rule.parent_nonresponse_skip_mask & missing).sum()),
            eligible_observed_n=int((eligible & ~missing).sum()),
            observed_outside_rule_n=int((structural & ~missing).sum()),
            observed_unknown_eligibility_n=int((rule.unknown_mask & ~missing).sum()),
            true_na_special_code_n=int((eligible & missing & raw[col].notna()).sum()),
            true_na_raw_blank_n=int((eligible & missing & raw[col].isna()).sum()),
            dpq_all_items_raw_blank_n=int((eligible & dpq_all_blank).sum()) if col in DPQ else 0,
            observed_min_age=d.loc[~missing, "RIDAGEYR"].min(),
            observed_max_age=d.loc[~missing, "RIDAGEYR"].max(),
            module=module, eligible_rule=rule.expression, eligibility_note=rule.note,
            codebook_url=f"{CODEBOOK_ROOT}{module}.htm#{original}",
            questionnaire_url=f"{QUESTIONNAIRE_ROOT}{module.replace('_', '-')}-508.pdf" if module in ["PAQ_L", "OCQ_L"] else "",
            input_sha256=input_hash,
        )
        assert rec["total_na_n"] == rec["structural_na_n"] + m + rec["unknown_eligibility_na_n"]
        assert n == rec["eligible_observed_n"] + m
        assert m == rec["true_na_special_code_n"] + rec["true_na_raw_blank_n"]
        records.append(rec)
    return pd.DataFrame(records)


def design_matrix(sub):
    x = pd.DataFrame({"Intercept": 1.0}, index=sub.index)
    groups, omitted = {}, []
    for cov in COVARIATES:
        if sub[cov].nunique() <= 1:
            omitted.append(cov + ": constant")
            continue
        if cov == "RIDAGEYR":
            block = pd.DataFrame({"RIDAGEYR_per10_centered": (sub[cov] - sub[cov].mean()) / 10})
        else:
            block = pd.get_dummies(sub[cov].astype(int), prefix=cov, drop_first=True, dtype=float)
        groups[cov] = list(block)
        x = pd.concat([x, block], axis=1)
    if np.linalg.matrix_rank(x.to_numpy()) != x.shape[1]:
        raise ValueError("Rank-deficient design matrix")
    return x, groups, omitted


def fit_glm(y, x):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fit = sm.GLM(y, x, family=sm.families.Binomial()).fit(maxiter=200, tol=1e-10)
    if not fit.converged or not np.isfinite(fit.params).all():
        raise ValueError("Logistic maximum likelihood did not converge")
    if any("separation" in str(w.message).lower() for w in caught):
        raise ValueError("Separation detected; ordinary MLE p-values are not reliable")
    if not np.isfinite(fit.bse).all() or float(fit.bse.max()) > 100:
        raise ValueError("Unstable standard errors / possible separation")
    return fit, "; ".join(str(w.message) for w in caught)


def mechanism_table(d, breakdown, rules, threshold):
    records = []
    for row in breakdown.loc[breakdown.true_na_pct.ge(threshold)].itertuples():
        col = row.variable
        sub = d.loc[rules[col].eligible_mask, COVARIATES]
        complete = sub.notna().all(axis=1)
        sub = sub.loc[complete]
        y = d.loc[sub.index, col].isna().astype(int)
        result = dict(variable=col, eligible_n=row.eligible_n, true_na_n=row.true_na_n,
                      true_na_pct=row.true_na_pct, model_n=len(sub), missing_model_n=int(y.sum()),
                      covariate_missing_excluded_n=int((~complete).sum()),
                      covariates_used="", omitted_covariates="", status="", mcfadden_r2=np.nan,
                      auc_apparent=np.nan, lr_stat=np.nan, lr_df=np.nan, overall_lr_p=np.nan,
                      RIDAGEYR_lr_p=np.nan, RIAGENDR_lr_p=np.nan, RIDRETH3_lr_p=np.nan,
                      coefficient_wald_p_json="", min_outcome_category_cell_n=np.nan,
                      model_warnings="", interpretation="", eligibility_limit=row.eligibility_note)
        try:
            if y.nunique() < 2:
                raise ValueError("Outcome has no variation")
            x, groups, omitted = design_matrix(sub)
            result.update(covariates_used=" + ".join(groups), omitted_covariates="; ".join(omitted))
            if not groups:
                raise ValueError("No varying predictors")
            full, warning = fit_glm(y, x)
            null, _ = fit_glm(y, x[["Intercept"]])
            lr = max(0.0, 2 * (full.llf - null.llf))
            df = x.shape[1] - 1
            pred = full.predict(x)
            n1, n0 = int(y.sum()), int((1 - y).sum())
            auc = (rankdata(pred)[y.to_numpy() == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
            cell_counts = [pd.crosstab(sub[c], y).reindex(columns=[0, 1], fill_value=0).to_numpy().min()
                           for c in groups if c != "RIDAGEYR"]
            min_cell = int(min(cell_counts)) if cell_counts else np.nan
            if cell_counts and min_cell < 5:
                warning += "; Sparse category/outcome cells (<5); asymptotic p-values need caution"
            result.update(status="ok", mcfadden_r2=1 - full.llf / null.llf,
                          auc_apparent=float(auc), lr_stat=lr, lr_df=df,
                          overall_lr_p=float(chi2.sf(lr, df)), min_outcome_category_cell_n=min_cell,
                          coefficient_wald_p_json=json.dumps({k: float(v) for k, v in full.pvalues.items()}, sort_keys=True),
                          model_warnings=warning.strip("; "))
            for cov, columns in groups.items():
                reduced, _ = fit_glm(y, x.drop(columns=columns))
                result[cov + "_lr_p"] = float(chi2.sf(max(0, 2 * (full.llf - reduced.llf)), len(columns)))
            result["interpretation"] = (
                "Observed-covariate association; evidence against MCAR under model assumptions; MAR vs MNAR unresolved"
                if result["overall_lr_p"] < 0.05 else
                "No association detected with these covariates; MCAR not established; MAR vs MNAR unresolved"
            )
        except (ValueError, np.linalg.LinAlgError) as error:
            # Do not report partially computed inferential results from a failed model.
            for key in ["mcfadden_r2", "auc_apparent", "lr_stat", "lr_df", "overall_lr_p"] + [c + "_lr_p" for c in COVARIATES]:
                result[key] = np.nan
            result.update(status="not_estimable", model_warnings=str(error), coefficient_wald_p_json="")
        records.append(result)
    table = pd.DataFrame(records)
    if table.empty:
        return pd.DataFrame(columns=["variable", "eligible_n", "true_na_n", "true_na_pct", "status", "overall_lr_p"])
    table["overall_bh_q"] = np.nan
    ok = table.status.eq("ok") & table.overall_lr_p.notna()
    if ok.any():
        table.loc[ok, "overall_bh_q"] = multipletests(table.loc[ok, "overall_lr_p"], method="fdr_bh")[1]
    return table


def main():
    script_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=script_dir / "nhanes_clean.csv")
    parser.add_argument("--routing-input", type=Path, help="Pre-cleaning CSV; defaults to nhanes_tidy.csv beside input")
    parser.add_argument("--output-dir", type=Path, default=script_dir)
    parser.add_argument("--threshold", type=float, default=2.0, help="Minimum eligible missingness percentage for models")
    args = parser.parse_args()
    if not 0 <= args.threshold <= 100:
        parser.error("--threshold must be between 0 and 100")
    input_path = args.input.expanduser().resolve()
    routing_path = (args.routing_input or input_path.with_name("nhanes_tidy.csv")).expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    inputs = [input_path, routing_path]
    hashes = {p: sha256(p) for p in inputs}
    d, raw = read_csv(input_path), read_csv(routing_path)
    validate_inputs(d, raw, script_dir)
    metadata = pd.read_csv(script_dir / "variable_metadata.csv").set_index("variable")
    if set(metadata.index) != set(d):
        raise ValueError("Metadata does not match input columns")
    rules = build_rules(d, raw)
    breakdown = breakdown_table(d, raw, rules, metadata, hashes[input_path])
    tests = mechanism_table(d, breakdown, rules, args.threshold)
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, table in [("missingness_breakdown.csv", breakdown), ("missingness_mechanism_tests.csv", tests)]:
        dest = output_dir / name
        if dest.resolve() in inputs:
            raise ValueError("An output would overwrite an input")
        table.to_csv(dest, index=False, float_format="%.12g")
        reloaded = pd.read_csv(dest)
        if list(reloaded) != list(table) or len(reloaded) != len(table):
            raise AssertionError(f"Export verification failed: {name}")
    assert all(sha256(p) == digest for p, digest in hashes.items()), "Input file changed"
    print(f"Full input: {d.shape[0]:,} rows x {d.shape[1]} columns; no adult prefilter.")
    print(f"Input SHA-256 unchanged: {hashes[input_path]}")
    print("\nALL VARIABLES WITH TRUE_NA > 0 (descending eligible missingness %)")
    cols = ["variable", "total_n", "eligible_n", "structural_na_n", "true_na_n", "true_na_pct",
            "unknown_eligibility_na_n", "release_suppressed_na_n", "observed_min_age"]
    ordered = breakdown.loc[breakdown.true_na_n.gt(0)].sort_values(["true_na_pct", "variable"], ascending=[False, True])
    print(ordered[cols].to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    print("\nFULL MISSINGNESS MECHANISM RESULTS (all columns; unweighted exploratory logistic models)")
    print(tests.to_string(index=False, max_colwidth=None, float_format=lambda v: f"{v:.8g}"))
    print("\nELIGIBILITY EXCEPTIONS (rules are not altered to fit observed values)")
    for col, rule in rules.items():
        flag = ~rule.eligible_mask & d[col].notna()
        if flag.any():
            print(d.loc[flag, ["SEQN", "RIDAGEYR", col]].assign(variable=col).to_string(index=False))
    print("\nUnknown parent routing is separate from structural and true NA. DPQ eligibility is an observable proxy; residual NA is not confirmed pure item nonresponse.")
    print("Structural NA includes public-release suppression and conditional module/recall exclusions. These exclusions do not establish absence of selection bias.")
    print("Significant logistic associations challenge MCAR under model assumptions; they cannot establish MAR or exclude MNAR. AUC is in-sample. LR p-values do not adjust for NHANES survey design.")
    print(f"\nSaved: {output_dir / 'missingness_breakdown.csv'}\nSaved: {output_dir / 'missingness_mechanism_tests.csv'}")


if __name__ == "__main__":
    main()
