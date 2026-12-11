#!/usr/bin/env python3
"""Build a participant-level tidy NHANES 2021-2023 dataset.

The script deliberately limits cleaning to low-level XPT format repair,
variable selection, two requested renames, and one-to-one left joins. NHANES
special response codes and missing values are preserved without recoding.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


# Each tuple is:
# (original NHANES variable, final variable, unit/scale, description)
DATA_SPECS = {
    "DEMO_L": {
        "filename": "DEMO_L.xpt",
        "variables": [
            ("SEQN", "SEQN", "ID", "Unique NHANES participant identifier used for cross-module linkage"),
            ("RIDSTATR", "RIDSTATR", "Category code", "Interview and MEC examination completion status"),
            ("RIDEXMON", "RIDEXMON", "Category code", "Six-month period in which the MEC examination occurred"),
            ("RIAGENDR", "RIAGENDR", "Category code", "Participant gender"),
            ("RIDAGEYR", "RIDAGEYR", "Years", "Age at screening; participants aged 80 years or older are coded as 80"),
            ("RIDRETH3", "RIDRETH3", "Category code", "Race and Hispanic origin with a separate non-Hispanic Asian category"),
            ("DMDBORN4", "DMDBORN4", "Category code", "Country-of-birth category: United States or elsewhere"),
            ("DMDEDUC2", "DMDEDUC2", "Category code", "Highest education level among participants aged 20 years or older"),
            ("DMDMARTZ", "DMDMARTZ", "Category code", "Marital status among participants aged 20 years or older"),
            ("RIDEXPRG", "RIDEXPRG", "Category code", "Pregnancy status at examination among females aged 20 to 44 years"),
            ("DMDHHSIZ", "DMDHHSIZ", "People", "Total household size; 7 represents seven or more people"),
            ("INDFMPIR", "INDFMPIR", "Ratio", "Ratio of family income to the poverty threshold; 5 represents 5 or greater"),
            ("WTINT2YR", "WTINT2YR", "Survey weight", "Full-sample two-year interview weight"),
            ("WTMEC2YR", "WTMEC2YR", "Survey weight", "Full-sample two-year MEC examination weight"),
            ("SDMVSTRA", "SDMVSTRA", "Survey design code", "Masked pseudo-stratum used for variance estimation"),
            ("SDMVPSU", "SDMVPSU", "Survey design code", "Masked pseudo-PSU used for variance estimation"),
        ],
    },
    "SLQ_L": {
        "filename": "SLQ_L.xpt",
        "variables": [
            ("SEQN", "SEQN", "ID", "Unique NHANES participant identifier used for cross-module linkage"),
            ("SLQ300", "SLQ300", "HH:MM", "Usual sleep time on weekdays or workdays"),
            ("SLQ310", "SLQ310", "HH:MM", "Usual wake time on weekdays or workdays"),
            ("SLD012", "SLD012", "Hours", "Usual sleep duration on weekdays or workdays"),
            ("SLQ320", "SLQ320", "HH:MM", "Usual sleep time on weekends"),
            ("SLQ330", "SLQ330", "HH:MM", "Usual wake time on weekends"),
            ("SLD013", "SLD013", "Hours", "Usual sleep duration on weekends"),
        ],
    },
    "PAQ_L": {
        "filename": "PAQ_L.xpt",
        "variables": [
            ("SEQN", "SEQN", "ID", "Unique NHANES participant identifier used for cross-module linkage"),
            ("PAD790Q", "PAD790Q", "Count", "Reported frequency of moderate-intensity leisure-time physical activity"),
            ("PAD790U", "PAD790U", "Time-unit code", "Frequency unit for moderate activity: day, week, month, or year"),
            ("PAD800", "PAD800", "Minutes/session", "Duration of each moderate-intensity leisure-time activity session"),
            ("PAD810Q", "PAD810Q", "Count", "Reported frequency of vigorous-intensity leisure-time physical activity"),
            ("PAD810U", "PAD810U", "Time-unit code", "Frequency unit for vigorous activity: day, week, month, or year"),
            ("PAD820", "PAD820", "Minutes/session", "Duration of each vigorous-intensity leisure-time activity session"),
            ("PAD680", "PAD680", "Minutes/day", "Usual sedentary time on a typical day, excluding sleep"),
        ],
    },
    "DR1TOT_L": {
        "filename": "DR1TOT_L.xpt",
        "variables": [
            ("SEQN", "SEQN", "ID", "Unique NHANES participant identifier used for cross-module linkage"),
            ("WTDRD1", "WTDRD1", "Survey weight", "Day 1 dietary recall sample weight"),
            ("DR1DRSTZ", "DR1DRSTZ", "Status code", "Day 1 dietary recall quality and completion status"),
            ("DR1DAY", "DR1DAY", "Day-of-week code", "Day of the week represented by the Day 1 dietary recall"),
            ("DR1_300", "DR1_300", "Category code", "Whether yesterday's food intake was more than, the same as, or less than usual"),
            ("DR1TKCAL", "DR1TKCAL", "kcal/day", "Total Day 1 energy intake"),
            ("DR1TPROT", "DR1TPROT", "g/day", "Total Day 1 protein intake"),
            ("DR1TSUGR", "DR1TSUGR", "g/day", "Total Day 1 sugar intake"),
            ("DR1TFIBE", "DR1TFIBE", "g/day", "Total Day 1 dietary fiber intake"),
            ("DR1TSFAT", "DR1TSFAT", "g/day", "Total Day 1 saturated fatty acid intake"),
        ],
    },
    "BMX_L": {
        "filename": "BMX_L.xpt",
        "variables": [
            ("SEQN", "SEQN", "ID", "Unique NHANES participant identifier used for cross-module linkage"),
            ("BMXBMI", "BMI", "kg/m²", "Body mass index: weight in kilograms divided by height in meters squared"),
        ],
    },
    "DPQ_L": {
        "filename": "DPQ_L.xpt",
        "variables": [
            ("SEQN", "SEQN", "ID", "Unique NHANES participant identifier used for cross-module linkage"),
            ("DPQ010", "DPQ010", "0–3 points", "Frequency of little interest or pleasure over the past two weeks"),
            ("DPQ020", "DPQ020", "0–3 points", "Frequency of feeling down, depressed, or hopeless over the past two weeks"),
            ("DPQ030", "DPQ030", "0–3 points", "Frequency of sleep problems or sleeping too much over the past two weeks"),
            ("DPQ040", "DPQ040", "0–3 points", "Frequency of tiredness or low energy over the past two weeks"),
            ("DPQ050", "DPQ050", "0–3 points", "Frequency of poor appetite or overeating over the past two weeks"),
            ("DPQ060", "DPQ060", "0–3 points", "Frequency of negative self-perception over the past two weeks"),
            ("DPQ070", "DPQ070", "0–3 points", "Frequency of trouble concentrating over the past two weeks"),
            ("DPQ080", "DPQ080", "0–3 points", "Frequency of psychomotor slowing or restlessness over the past two weeks"),
            ("DPQ090", "DPQ090", "0–3 points", "Frequency of thoughts of death or self-harm over the past two weeks"),
        ],
    },
    "HUQ_L": {
        "filename": "HUQ_L.xpt",
        "variables": [
            ("SEQN", "SEQN", "ID", "Unique NHANES participant identifier used for cross-module linkage"),
            ("HUQ010", "general_health", "1–5 category", "Self-rated general health: excellent, very good, good, fair, or poor"),
        ],
    },
    "FNQ_L": {
        "filename": "FNQ_L.xpt",
        "variables": [
            ("SEQN", "SEQN", "ID", "Unique NHANES participant identifier used for cross-module linkage"),
            ("FNQ510", "FNQ510", "Frequency category", "Frequency of feeling worried, nervous, or anxious"),
            ("FNQ520", "FNQ520", "Severity category", "Intensity of worry, nervousness, or anxiety during the most recent episode"),
        ],
    },
    "OCQ_L": {
        "filename": "OCQ_L.xpt",
        "variables": [
            ("SEQN", "SEQN", "ID", "Unique NHANES participant identifier used for cross-module linkage"),
            ("OCD150", "OCD150", "Category code", "Work or employment status during the previous week"),
            ("OCQ180", "OCQ180", "Hours/week", "Total hours worked at all jobs or businesses during the previous week"),
            ("OCQ215", "OCQ215", "Days/week", "Usual number of workdays per week"),
            ("OCQ383", "OCQ383", "Reason category", "Main reason for not working during the previous week"),
        ],
    },
}


def load_xpt(path: Path) -> pd.DataFrame:
    """Read one XPT file and repair SAS numeric zero representations."""
    df = pd.read_sas(path, encoding="utf-8")

    numeric_columns = df.select_dtypes(include=[np.number]).columns
    if len(numeric_columns) > 0:
        numeric = df.loc[:, numeric_columns]
        tiny_values = numeric.abs().lt(1e-50) & numeric.notna()
        df.loc[:, numeric_columns] = numeric.mask(tiny_values, 0.0)

    if "SEQN" not in df.columns:
        raise AssertionError(f"{path.name} does not contain SEQN")
    if df["SEQN"].isna().any():
        raise AssertionError(f"{path.name} contains missing SEQN values")

    df["SEQN"] = df["SEQN"].astype("int64")
    if not df["SEQN"].is_unique:
        duplicates = df.loc[df["SEQN"].duplicated(keep=False), "SEQN"].tolist()
        raise AssertionError(
            f"{path.name} contains duplicate SEQN values: {duplicates[:10]}"
        )

    return df


def select_variables(
    df: pd.DataFrame, module: str, variables: list[tuple[str, str, str, str]]
) -> pd.DataFrame:
    """Strictly select requested variables and apply requested renames."""
    original_columns = [original for original, _, _, _ in variables]
    missing_columns = [column for column in original_columns if column not in df.columns]
    if missing_columns:
        raise KeyError(f"{module} is missing requested columns: {missing_columns}")

    rename_map = {
        original: final
        for original, final, _, _ in variables
        if original != final
    }
    return df.loc[:, original_columns].rename(columns=rename_map).copy()


def build_metadata() -> pd.DataFrame:
    """Create one metadata record for every final master-table variable."""
    records = []
    seen_variables: set[str] = set()

    for module, spec in DATA_SPECS.items():
        for original, final, unit, description in spec["variables"]:
            # SEQN appears in every source but only once in the merged table.
            if final in seen_variables:
                if final != "SEQN":
                    raise AssertionError(f"Duplicate final variable in metadata: {final}")
                continue
            records.append(
                {
                    "module": module,
                    "variable": final,
                    "original_variable": original,
                    "unit": unit,
                    "description": description,
                }
            )
            seen_variables.add(final)

    return pd.DataFrame.from_records(
        records,
        columns=[
            "module",
            "variable",
            "original_variable",
            "unit",
            "description",
        ],
    )


def contains_bytes(df: pd.DataFrame) -> bool:
    """Return True if any dataframe cell contains bytes or bytearray."""
    byte_mask = df.map(lambda value: isinstance(value, (bytes, bytearray)))
    return bool(byte_mask.to_numpy().any())


def contains_nonzero_tiny_values(df: pd.DataFrame) -> bool:
    """Return True if any numeric value is nonzero with abs(value) < 1e-50."""
    numeric = df.select_dtypes(include=[np.number])
    if numeric.empty:
        return False
    tiny_nonzero = (
        numeric.abs().lt(1e-50) & numeric.ne(0) & numeric.notna()
    )
    return bool(tiny_nonzero.to_numpy().any())


def semantic_missing_mask(df: pd.DataFrame) -> pd.DataFrame:
    """Identify NaN/NA and SAS blank character values without changing data."""
    missing = df.isna()
    text_columns = df.select_dtypes(include=["object", "string"]).columns
    for column in text_columns:
        missing.loc[:, column] = missing[column] | df[column].eq("")
    return missing


def parse_args() -> argparse.Namespace:
    script_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Merge selected NHANES 2021-2023 XPT files into a tidy table."
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=script_dir.parent / "data",
        help="Directory containing the nine XPT files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=script_dir,
        help="Directory for nhanes_tidy and variable_metadata outputs.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_dir = args.data_dir.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    expected_paths = {
        module: data_dir / spec["filename"]
        for module, spec in DATA_SPECS.items()
    }
    missing_files = [str(path) for path in expected_paths.values() if not path.is_file()]
    if missing_files:
        raise FileNotFoundError(f"Missing XPT files: {missing_files}")

    selected_tables: dict[str, pd.DataFrame] = {}
    print(f"Input directory: {data_dir}")
    for module, spec in DATA_SPECS.items():
        table = load_xpt(expected_paths[module])
        selected = select_variables(table, module, spec["variables"])
        selected_tables[module] = selected
        print(
            f"Loaded {module}: raw_shape={table.shape}, "
            f"selected_shape={selected.shape}, SEQN_unique=True"
        )

    demo_rows = len(selected_tables["DEMO_L"])
    nhanes_tidy = selected_tables["DEMO_L"].copy()

    for module in list(DATA_SPECS)[1:]:
        before_rows = len(nhanes_tidy)
        nhanes_tidy = nhanes_tidy.merge(
            selected_tables[module],
            on="SEQN",
            how="left",
            validate="one_to_one",
            sort=False,
        )
        if len(nhanes_tidy) != before_rows:
            raise AssertionError(
                f"Row count changed after left joining {module}: "
                f"{before_rows} -> {len(nhanes_tidy)}"
            )

    variable_metadata = build_metadata()
    if variable_metadata["variable"].tolist() != nhanes_tidy.columns.tolist():
        raise AssertionError("Metadata variable order does not match tidy table columns")

    bytes_found = contains_bytes(nhanes_tidy)
    tiny_nonzero_found = contains_nonzero_tiny_values(nhanes_tidy)

    if bytes_found:
        raise AssertionError("The merged dataframe contains bytes values")
    if tiny_nonzero_found:
        raise AssertionError(
            "The merged dataframe contains nonzero values with abs(value) < 1e-50"
        )
    if len(nhanes_tidy) != demo_rows:
        raise AssertionError(
            f"Merged row count {len(nhanes_tidy)} does not equal DEMO_L rows {demo_rows}"
        )
    if nhanes_tidy["SEQN"].dtype != np.dtype("int64"):
        raise AssertionError(f"Final SEQN dtype is {nhanes_tidy['SEQN'].dtype}, not int64")
    if not nhanes_tidy["SEQN"].is_unique:
        raise AssertionError("Final SEQN values are not unique")

    csv_path = output_dir / "nhanes_tidy.csv"
    metadata_path = output_dir / "variable_metadata.csv"

    nhanes_tidy.to_csv(csv_path, index=False)
    variable_metadata.to_csv(metadata_path, index=False)

    # pd.read_sas(..., encoding="utf-8") decodes SAS blank character values as
    # empty strings. Keep those raw values unchanged in the outputs, but count
    # them as empty when reporting non-empty counts and missing rates.
    missing_mask = semantic_missing_mask(nhanes_tidy)
    missing_summary = pd.DataFrame(
        {
            "non_empty_count": (~missing_mask).sum().astype("int64"),
            "missing_count": missing_mask.sum().astype("int64"),
            "missing_rate": missing_mask.mean(),
        }
    )
    missing_summary.index.name = "variable"

    print("\nValidation summary")
    print("------------------")
    print(f"nhanes_tidy shape: {nhanes_tidy.shape}")
    print(f"DEMO_L row count: {demo_rows}")
    print(f"Row count matches DEMO_L: {len(nhanes_tidy) == demo_rows}")
    print(f"SEQN dtype: {nhanes_tidy['SEQN'].dtype}")
    print(f"Contains bytes values: {bytes_found}")
    print(f"Contains nonzero abs(value) < 1e-50: {tiny_nonzero_found}")
    print(f"Metadata rows: {len(variable_metadata)}")
    print("\nNon-empty counts and missing rates")
    print("-----------------------------------")
    with pd.option_context("display.max_rows", None, "display.width", 120):
        print(missing_summary.to_string(float_format=lambda value: f"{value:.6f}"))

    print("\nOutput files")
    print("------------")
    print(csv_path)
    print(metadata_path)


if __name__ == "__main__":
    main()
