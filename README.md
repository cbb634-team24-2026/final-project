# NHANES 2021–2023 Informatics Pipeline

## Table of Contents

1. [Project Overview & Pipeline Architecture](#1-project-overview--pipeline-architecture)
2. [Repository Structure & Quick Start](#2-repository-structure--quick-start)
3. [Dataset, Acquisition, Permissions & Provider Quality](#3-dataset-acquisition-permissions--provider-quality)
4. [Data Standardization & Storage Format](#4-data-standardization--storage-format)
5. [Cleaning & Preprocessing Decisions and Tradeoffs](#5-cleaning--preprocessing-decisions-and-tradeoffs)
6. [Analyses & Validation](#6-analyses--validation)
7. [API Design](#7-api-design)
8. [Dashboard Design & Preview](#8-dashboard-design--preview)
9. [Scalability Plan (2N / 10N)](#9-scalability-plan-2n--10n)
10. [Limitations & Failure Modes](#10-limitations--failure-modes)
11. [Author Contributions](#11-author-contributions)

## 1. Project Overview & Pipeline Architecture

This project builds an end-to-end informatics pipeline from the CDC National Health and Nutrition Examination Survey (NHANES) August 2021–August 2023 public-use release. The planned system covers data acquisition, participant-level integration, codebook-based cleaning, an explicit API, and an interactive dashboard.

- Research theme: [_________________] (Enter the agreed project topic.)
- Project objective: [_________________] (Enter the primary research or product objective.)

```text
[1. Acquisition]       [2. Cleaning]          [3. Explicit API]      [4. Dashboard]
CDC XPT + codebooks -> tidy participant data -> documented endpoints -> interactive views
COMPLETED               COMPLETED               PLANNED                 PLANNED
```

## 2. Repository Structure & Quick Start

### Files maintained by this pipeline

```text
main
└── README.md                # Project overview and design document

data_processing
├── .gitignore               # Excludes local raw and generated data
├── Data.ipynb               # Original exploratory notebook
├── build_nhanes_tidy.py     # XPT ingestion, selection, validation, and merge
├── 01_clean_codes.py        # Codebook-based special-code normalization
├── variable_metadata.csv    # Variable names, modules, units, and descriptions
└── cleaning_code_log.csv    # Audited replacement counts by variable
```

Raw XPT files and generated participant-level CSV files are local artifacts and are not committed to the repository. The local copies were used to produce the dimensions and audit statistics documented below.

### Quick start

Requirements: Python 3.10 or later with `numpy` and `pandas`.

```bash
python -m pip install numpy pandas
```

Download the nine module XPT files from the [CDC/NCHS NHANES August 2021–August 2023 data files page](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/) and store them outside the repository. From the repository directory, run:

```bash
git switch data_processing
python build_nhanes_tidy.py --data-dir /path/to/nhanes-xpt --output-dir .
python 01_clean_codes.py --input nhanes_tidy.csv --output-dir .
```

The first command creates `nhanes_tidy.csv` and `variable_metadata.csv`. The second creates `nhanes_clean.csv` and `cleaning_code_log.csv`. Generated participant-level CSV files remain local; the tracked metadata and audit files are snapshots from a validated pipeline run.

API and dashboard startup commands: [_________________] (Add after implementation.)

## 3. Dataset, Acquisition, Permissions & Provider Quality

The integrated table contains 11,933 participants and 55 columns. `SEQN` is the unique participant key and appears once in the final table. Column definitions are maintained in [`variable_metadata.csv`](https://github.com/cbb634-team24-2026/final-project/blob/data_processing/variable_metadata.csv).

| Module | Content | Final columns |
|---|---|---:|
| `DEMO_L` | Demographics, survey weights, and survey design variables | 16 |
| `SLQ_L` | Sleep timing and duration | 6 |
| `PAQ_L` | Leisure-time physical activity and sedentary time | 7 |
| `DR1TOT_L` | Day 1 dietary recall status and nutrient totals | 9 |
| `BMX_L` | Body mass index | 1 |
| `DPQ_L` | PHQ-9 depressive symptom items | 9 |
| `HUQ_L` | Self-rated general health | 1 |
| `FNQ_L` | Anxiety frequency and severity | 2 |
| `OCQ_L` | Employment status, work hours, and work schedule | 4 |
| **Total** |  | **55** |

Topic selection rationale: [_________________] (Explain why this dataset and topic were selected.)

The source is the [CDC/NCHS NHANES August 2021–August 2023 public release](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/). The project uses public-use, de-identified records and does not use protected health information. The data may be used for teaching and public demonstration with appropriate source attribution.

CDC provides each module as an official SAS transport file (`.xpt`) with a corresponding HTML codebook (`.htm`). The codebooks define variable names, labels, response codes, target populations, frequencies, missing categories, and release revision information. This project pins one two-year release; any upstream revision should be reviewed against the code-specific cleaning rules before regeneration.

Dataset-specific limitations: [_________________] (Discuss coverage, self-report, survey design, and fit to the planned research question.)

## 4. Data Standardization & Storage Format

CSV is the current primary storage format because it is portable, human-readable, easy to inspect, and requires no additional binary storage dependency. At the dataset size reported above, CSV read and write performance is not a constraint. If data volume reaches 2N or 10N, the storage layer can be reassessed and migrated to Parquet or SQLite if needed.

Units and descriptions are stored in `variable_metadata.csv` rather than repeated as `*_unit` columns in the participant table. This keeps the fact table normalized, avoids storing identical unit strings for every participant, and provides one auditable location for variable provenance and interpretation.

## 5. Cleaning & Preprocessing Decisions and Tradeoffs

### Participant-level integration

`DEMO_L` is the base table because it contains the full cycle roster. Each of the remaining eight modules is joined to it by `SEQN` with a left join. Every merge uses `validate="one_to_one"`, and every source table must pass `assert SEQN.is_unique` after `SEQN` is converted to `int64`. The script also verifies that the row count never changes during merging.

### XPT format repair

`build_nhanes_tidy.py` reads each file with `pd.read_sas(path, encoding="utf-8")`, which decodes SAS character fields as normal Python strings instead of byte values such as `b'...'`. For numeric columns only, nonmissing values with absolute magnitude below `1e-50` are treated as SAS zero representations and restored to `0.0`. Existing missing values are not modified by this repair.

### Special-code normalization

`01_clean_codes.py` applies variable-specific rules derived from the official module codebooks. Refused, `Don't know`, other explicitly noninformative responses, and empty or whitespace-only character values are converted to `NaN`. The rules are not applied globally because values such as `7`, `9`, `77`, and `99` can be valid measurements or categories in other variables.

The complete variable-level record is available in [`cleaning_code_log.csv`](https://github.com/cbb634-team24-2026/final-project/blob/data_processing/cleaning_code_log.csv). The current run replaced 1,096 cells across 29 variables.

| Module | Variables affected | Cells replaced |
|---|---:|---:|
| `DEMO_L` | 3 | 417 |
| `SLQ_L` | 4 | 284 |
| `PAQ_L` | 5 | 195 |
| `DR1TOT_L` | 1 | 61 |
| `BMX_L` | 0 | 0 |
| `DPQ_L` | 9 | 74 |
| `HUQ_L` | 1 | 7 |
| `FNQ_L` | 2 | 24 |
| `OCQ_L` | 4 | 34 |
| **Total** | **29** | **1,096** |

### Deliberately retained information

- No global `dropna()` is applied, and no missing value is imputed.
- Official valid boundary values are preserved, including `RIDAGEYR == 80`, `DMDHHSIZ == 7`, `INDFMPIR == 5`, and `OCQ180 == 80`; the cleaning script asserts that their counts are unchanged after replacement.
- No derived variables, scores, unit conversions, transformations, or standardization are created at this stage.

Information loss and bias assessment: [_________________] (Explain potential information loss, bias, and why the decisions are acceptable for the planned analyses.)

## 6. Analyses & Validation

This section will define the research questions, outcomes, analysis subsets, statistical methods, and validation criteria after the analysis plan is agreed.

## 7. API Design

This section will specify explicit endpoint contracts, parameters, response schemas, error handling, and data-access boundaries after API development begins.

## 8. Dashboard Design & Preview

This section will document dashboard users, views, filters, interactions, and preview images after the interface is implemented.

## 9. Scalability Plan (2N / 10N)

This section will evaluate storage, processing, API, and rendering behavior at two and ten times the current data volume.

## 10. Limitations & Failure Modes

This section will document data, pipeline, API, dashboard, and operational failure modes after the remaining system components are implemented.

## 11. Author Contributions

[_________________] (List each team member and their specific contributions.)
