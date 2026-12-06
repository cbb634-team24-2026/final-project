#!/usr/bin/env python3
"""Normalize NHANES special response codes and blank strings to missing values.

The rules in this script are variable-specific and are based on the official
CDC NHANES August 2021-August 2023 codebooks. The script does not drop rows,
impute missing values, create derived variables, or modify the tidy source
files.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


TEXT_COLUMNS = [
    "SLQ300",
    "SLQ310",
    "SLQ320",
    "SLQ330",
    "PAD790U",
    "PAD810U",
]


# Only variable-specific noninformative response codes are listed here.
# Valid values that happen to resemble special codes are intentionally omitted.
SPECIAL_CODES: dict[str, list[int | str]] = {
    "DMDBORN4": [77, 99],
    "DMDEDUC2": [7, 9],
    "DMDMARTZ": [77, 99],
    "RIDEXPRG": [3],
    "SLQ300": ["77777", "99999"],
    "SLQ310": ["77777", "99999"],
    "SLQ320": ["77777", "99999"],
    "SLQ330": ["77777", "99999"],
    "PAD790Q": [7777, 9999],
    "PAD800": [7777, 9999],
    "PAD810Q": [7777, 9999],
    "PAD820": [7777, 9999],
    "PAD680": [7777, 9999],
    "DR1_300": [7, 9],
    "DPQ010": [7, 9],
    "DPQ020": [7, 9],
    "DPQ030": [7, 9],
    "DPQ040": [7, 9],
    "DPQ050": [7, 9],
    "DPQ060": [7, 9],
    "DPQ070": [7, 9],
    "DPQ080": [7, 9],
    "DPQ090": [7, 9],
    "general_health": [7, 9],
    "FNQ510": [7, 9],
    "FNQ520": [7, 9],
    "OCD150": [7, 9],
    "OCQ180": [77777, 99999],
    "OCQ215": [77, 99],
    "OCQ383": [77, 99],
}


# These values are valid categories, measured values, or top-coded values.
# Their counts must remain unchanged after cleaning.
PROTECTED_VALID_VALUES: dict[str, list[int | float]] = {
    "RIDAGEYR": [7, 9, 77, 80],
    "RIDRETH3": [7],
    "DMDHHSIZ": [7],
    "INDFMPIR": [5],
    "SLD012": [2, 14],
    "SLD013": [2, 14],
    "DR1DAY": [7],
    "OCQ180": [5, 80],
    "OCQ215": [7],
    "OCQ383": [7],
}


def parse_args() -> argparse.Namespace:
    """Parse command-line paths."""
    script_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Convert NHANES special response codes and blanks to NaN."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=script_dir / "nhanes_tidy.csv",
        help="Path to the tidy NHANES CSV input.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=script_dir,
        help="Directory for cleaned data and the cleaning audit log.",
    )
    return parser.parse_args()


def validate_required_columns(df: pd.DataFrame) -> None:
    """Confirm that every configured variable exists in the input table."""
    required = set(TEXT_COLUMNS) | set(SPECIAL_CODES) | set(PROTECTED_VALID_VALUES)
    missing = sorted(required.difference(df.columns))
    if missing:
        raise KeyError(f"Input data is missing configured columns: {missing}")


def blank_string_mask(series: pd.Series) -> pd.Series:
    """Identify nonmissing empty or whitespace-only strings."""
    if not (
        pd.api.types.is_object_dtype(series.dtype)
        or pd.api.types.is_string_dtype(series.dtype)
    ):
        return pd.Series(False, index=series.index)
    return series.notna() & series.astype("string").str.fullmatch(r"\s*", na=False)


def count_protected_values(
    df: pd.DataFrame,
) -> dict[tuple[str, int | float], int]:
    """Count valid values that must not be recoded."""
    return {
        (variable, value): int(df[variable].eq(value).sum())
        for variable, values in PROTECTED_VALID_VALUES.items()
        for value in values
    }


def clean_codes(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return a cleaned copy and a variable-level replacement audit table."""
    cleaned = df.copy()
    protected_before = count_protected_values(cleaned)
    audit_records: list[dict[str, object]] = []

    for variable in cleaned.columns:
        series = cleaned[variable]
        missing_before = int(series.isna().sum())
        replacement_mask = blank_string_mask(series)
        replaced_labels: list[int | str] = []

        if bool(replacement_mask.any()):
            replaced_labels.append("<blank>")

        for code in SPECIAL_CODES.get(variable, []):
            code_mask = series.eq(code).fillna(False)
            if bool(code_mask.any()):
                replacement_mask = replacement_mask | code_mask
                replaced_labels.append(code)

        n_replaced = int(replacement_mask.sum())
        if n_replaced == 0:
            continue

        cleaned.loc[replacement_mask, variable] = np.nan
        missing_after = int(cleaned[variable].isna().sum())
        if missing_after - missing_before != n_replaced:
            raise AssertionError(
                f"Unexpected missing-value change for {variable}: "
                f"before={missing_before}, after={missing_after}, "
                f"replaced={n_replaced}"
            )

        audit_records.append(
            {
                "variable": variable,
                "replaced_codes": json.dumps(replaced_labels, ensure_ascii=True),
                "n_replaced": n_replaced,
                "missing_before": missing_before,
                "missing_after": missing_after,
            }
        )

    protected_after = count_protected_values(cleaned)
    if protected_after != protected_before:
        changed = {
            key: (protected_before[key], protected_after[key])
            for key in protected_before
            if protected_before[key] != protected_after[key]
        }
        raise AssertionError(f"Protected valid values were changed: {changed}")

    for variable in TEXT_COLUMNS:
        if bool(blank_string_mask(cleaned[variable]).any()):
            raise AssertionError(f"Blank strings remain in {variable}")

    for variable, codes in SPECIAL_CODES.items():
        for code in codes:
            if bool(cleaned[variable].eq(code).fillna(False).any()):
                raise AssertionError(f"Special code {code!r} remains in {variable}")

    audit = pd.DataFrame.from_records(
        audit_records,
        columns=[
            "variable",
            "replaced_codes",
            "n_replaced",
            "missing_before",
            "missing_after",
        ],
    )
    return cleaned, audit


def main() -> None:
    """Run code cleaning, export outputs, and print validation results."""
    args = parse_args()
    input_path = args.input.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    if not input_path.is_file():
        raise FileNotFoundError(f"Input CSV does not exist: {input_path}")

    clean_csv_path = output_dir / "nhanes_clean.csv"
    audit_path = output_dir / "cleaning_code_log.csv"
    if input_path == clean_csv_path.resolve():
        raise ValueError("The input file cannot also be an output file")

    # Empty CSV fields are parsed as NaN; the cleaning function also catches
    # any nonempty fields that contain only whitespace.
    tidy = pd.read_csv(input_path, keep_default_na=True)
    validate_required_columns(tidy)
    original_shape = tidy.shape

    clean, audit = clean_codes(tidy)

    if clean.shape != original_shape:
        raise AssertionError(
            f"Shape changed from {original_shape} to {clean.shape}"
        )
    if not clean["SEQN"].is_unique:
        raise AssertionError("SEQN is not unique after cleaning")

    clean.to_csv(clean_csv_path, index=False)
    audit.to_csv(audit_path, index=False)

    csv_check = pd.read_csv(clean_csv_path)
    if csv_check.shape != clean.shape:
        raise AssertionError("The exported dataset has an unexpected shape")

    print("Validation summary")
    print("------------------")
    print(f"nhanes_tidy shape: {original_shape}")
    print(f"nhanes_clean shape: {clean.shape}")
    print(f"Shape unchanged: {clean.shape == original_shape}")
    print(f"Rows unchanged: {len(clean) == len(tidy)}")
    print(f"Columns unchanged: {list(clean.columns) == list(tidy.columns)}")
    print("Protected valid values unchanged: True")
    print()
    print("Complete cleaning code log")
    print("--------------------------")
    if audit.empty:
        print("No replacements were required.")
    else:
        print(audit.to_string(index=False))
    print()
    print("Output files")
    print("------------")
    print(clean_csv_path)
    print(audit_path)


if __name__ == "__main__":
    main()
