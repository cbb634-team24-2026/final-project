# Data Acquisition and Cleaning

## 1. Objective

This component prepares the NHANES August 2021–August 2023 data for downstream missingness diagnosis, regression and clustering analyses. The workflow integrates selected variables from nine NHANES modules into a participant-level dataset and normalizes noninformative response codes.

## 2. Files and workflow

| File | Purpose |
|---|---|
| `Data.ipynb` | Data acquisition, exploratory data inspection and initial variable selection |
| `build_nhanes_tidy.py` | XPT ingestion, format repair, variable selection, participant-level integration and metadata generation |
| `01_clean_codes.py` | Variable-specific special-code normalization and validation |
| `variable_metadata.csv` | Variable definitions, original names, source modules and measurement units |
| `cleaning_code_log.csv` | Variable-level audit of special-code replacements |

The processing workflow consists of three stages:

1. Download the nine official NHANES XPT files.
2. Run `build_nhanes_tidy.py` to construct the integrated participant-level dataset.
3. Run `01_clean_codes.py` to normalize special response codes and blanks to missing values.

`Data.ipynb` retains the original exploratory work. The two Python scripts provide the reproducible data-processing pipeline used by the downstream analyses.

## 3. Data acquisition

The raw data are obtained from the official
[CDC/NCHS NHANES August 2021–August 2023 release](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/).

| File | Content |
|---|---|
| `DEMO_L.xpt` | Demographics and survey design |
| `SLQ_L.xpt` | Sleep |
| `PAQ_L.xpt` | Physical activity |
| `DR1TOT_L.xpt` | Day 1 dietary intake |
| `BMX_L.xpt` | Body measurements |
| `DPQ_L.xpt` | Depression questionnaire |
| `HUQ_L.xpt` | General health |
| `FNQ_L.xpt` | Functioning and anxiety |
| `OCQ_L.xpt` | Occupation |

The acquisition cell in `Data.ipynb` uses `requests` to download these files, skipping files that are already present locally. Alternatively, the files can be downloaded directly from the CDC website.

## 4. Data processing

### Participant-level integration

`build_nhanes_tidy.py` reads the XPT files using `pandas.read_sas()` with UTF-8 decoding.

The script performs the following operations:

- Repairs SAS numeric zero representations by replacing nonmissing numerical values with absolute magnitude below `1e-50` with zero.
- Selects variables according to the predefined `DATA_SPECS` dictionary.
- Standardizes `SEQN` to `int64` and verifies participant ID uniqueness.
- Renames `BMXBMI` to `BMI` and `HUQ010` to `general_health`.
- Uses `DEMO_L` as the master table and performs one-to-one left joins with the remaining eight modules using `SEQN`.
- Generates variable metadata with source modules, original names, units and descriptions.

Special response codes are preserved at this stage for subsequent cleaning and questionnaire eligibility diagnosis.

### Special-code normalization

`01_clean_codes.py` applies variable-specific rules defined in `SPECIAL_CODES`, based on the NHANES codebooks.

Noninformative responses, including refused and unknown answers, as well as blank character values, are converted to missing values. Special codes are handled separately for each variable to avoid removing valid measurements or categories that use the same numbers.

The `PROTECTED_VALID_VALUES` dictionary identifies valid values whose counts must remain unchanged during cleaning.

No participants or columns are removed. Missing values are not imputed, and analytical features are not constructed at this stage. These operations are handled separately by the downstream analysis modules.

## 5. Run and reproduction

From the project root, activate the project environment and install the required dependencies if necessary:

```sh
python -m pip install numpy "pandas>=2.2,<3" requests
```

Download the nine XPT files into `data/raw/`. If using the acquisition cell in `Data.ipynb`, ensure its working directory is the project root or adjust the download path accordingly.

Generate the integrated dataset:

```sh
python data-cleaning/build_nhanes_tidy.py \
  --data-dir data/raw \
  --output-dir data-cleaning
```

Normalize special response codes:

```sh
python data-cleaning/01_clean_codes.py \
  --input data-cleaning/nhanes_tidy.csv \
  --output-dir data-cleaning
```

Input and output directories can be customized through the command-line arguments.

## 6. Outputs and validation

| Output | Description |
|---|---|
| `nhanes_tidy.csv` | Integrated dataset before special-code normalization |
| `nhanes_clean.csv` | Cleaned dataset used by downstream analyses |
| `variable_metadata.csv` | Metadata for all 55 selected variables |
| `cleaning_code_log.csv` | Special-code replacement counts and missing-value audit |

Both participant-level datasets contain 11,933 rows and 55 columns. The cleaning audit records 1,096 replacements across 29 variables.

The scripts perform validation checks to ensure:

- Participant IDs are nonmissing and unique during integration.
- Row counts remain unchanged during all merges.
- Metadata matches the integrated dataset's column names and order.
- No byte values or nonzero SAS zero representations remain.
- Cleaning preserves dataset dimensions and valid protected values.
- Configured special response codes no longer appear in the cleaned dataset.

Raw XPT files and generated participant-level CSV files are excluded from version control. The variable metadata and aggregate cleaning audit are retained in the repository.

The cleaned dataset is used by the
[missingness and regression pipeline](../missing-mechanism/README.md) and the [clustering analysis](../cluster-analysis/README.md). The original tidy dataset is also retained locally to support questionnaire routing and missingness diagnosis.

## 7. Design evolution and AI assistance

The data-processing workflow evolved from exploratory data acquisition and variable selection in `Data.ipynb` into a reproducible pipeline with separate integration and cleaning stages.

Variable-specific noninformative responses, such as refused and unknown answers, are converted to missing values to provide a consistent representation of unavailable information. Valid measurements and categories are preserved.

We deliberately defer missing-value treatment to downstream analyses rather than applying row deletion or imputation during initial cleaning. This preserves the full participant cohort and allows different analyses to adopt appropriate missing-data strategies, such as multiple imputation for regression or complete-case selection for clustering.

The original tidy dataset is also retained to preserve response codes and questionnaire routing information that may be lost during special-code normalization. This separation supports missingness diagnosis, reproducibility and analytical flexibility.

ChatGPT was used to support variable selection, code implementation, debugging, validation and documentation. The project team guided the research scope, variable selection,
cleaning rules and missing-data treatment decisions.