"""Public request/response contracts; CSV provenance columns are retained."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

Outcome = Literal["phq9", "general_health", "anxiety", "obesity"]
Gender = Literal["all", "1", "2"]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    precomputed_ready: bool
    live_recompute_available: bool
    cohort_n: int = 6064


class VariableRecord(BaseModel):
    model_config = ConfigDict(extra="allow")
    __pydantic_extra__: dict[str, JsonValue] = Field(init=False)
    variable: str


class MissingnessResponse(BaseModel):
    module: str | None
    breakdown: list[VariableRecord]
    mechanism_tests: list[VariableRecord]
    imputation_diagnostics: list[VariableRecord] | None


class Coefficient(BaseModel):
    model_config = ConfigDict(extra="allow")
    __pydantic_extra__: dict[str, JsonValue] = Field(init=False)
    term: str
    log_OR: float
    OR: float
    CI_low: float
    CI_high: float
    SE: float | None
    p_value: float | None
    FMI: float | None
    N: float
    m: int
    is_reference: bool
    N_per_imputation: list[int]
    events_per_imputation: list[int]


class RegressionParameters(BaseModel):
    outcome: Outcome = "phq9"
    phq9_threshold: int = Field(10, ge=5, le=15)
    include_diet: bool = False
    adjust_bmi: bool = False
    age_min: int = Field(20, ge=20, le=80)
    age_max: int = Field(80, ge=20, le=80)
    gender: Gender = "all"


class RegressionResponse(BaseModel):
    mode: Literal["precomputed", "live_rubin_pooled"]
    model: str
    parameters: RegressionParameters
    results: list[Coefficient]
    omitted_terms: list[str] = Field(default_factory=list)


class SensitivityResponse(BaseModel):
    setting: str | None
    available_settings: list[str]
    mnar_delta: int
    comparisons: list[Coefficient]
    tipping_point: list[Coefficient]
    offset_curve: list[Coefficient]


class RiskProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    sleep_hrs: float = Field(ge=0, le=24)
    sedentary_hrs: float = Field(ge=0, le=24)
    mvpa_min_wk: float = Field(ge=0, le=10080)
    work_status: Literal["Full-time", "Part-time", "Overwork", "Not working"]
    bmi: float | None = Field(None, gt=0, le=100, description="Legacy input, ignored by Model 1A")
    age: int = Field(ge=20, le=80)
    gender: Literal[1, 2]
    indfmpir: float = Field(ge=0, le=5)


class RiskDriver(BaseModel):
    behavior: str
    log_odds_increment: float


class RiskResponse(BaseModel):
    model: Literal["1A"] = "1A"
    predicted_probability: float
    baseline_probability: float
    relative_risk_ratio: float
    risk_drivers: list[RiskDriver]
    baseline_profile: RiskProfile
    assumed_covariates: dict[str, int]
    interpretation: str
    matched_cluster: dict[str, JsonValue] | None = None


class ErrorResponse(BaseModel):
    detail: str


ClusteringMode = Literal["lifestyle", "lifestyle_demo", "all"]
ClusteringWeighting = Literal["equal_feature", "equal_group", "lifestyle_focused"]


class ClusteringParameters(BaseModel):
    mode: ClusteringMode = "lifestyle"
    k: int = Field(3, ge=2, le=8)
    weighting: ClusteringWeighting = "equal_feature"


class ClusteringMetrics(BaseModel):
    n_samples: int
    retention_pct: float | None
    n_encoded_features: int
    inertia: float | None
    silhouette: float | None
    calinski_harabasz: float | None
    min_cluster_n: int


class ClusteringPCA(BaseModel):
    variance_ratio: list[float | None]
    centers: list[dict[str, JsonValue]]
    points: list[dict[str, JsonValue]]


class ClusteringResponse(BaseModel):
    execution_mode: Literal["precomputed", "live"]
    parameters: ClusteringParameters
    metrics: ClusteringMetrics
    heatmap: list[dict[str, JsonValue]]
    pca: ClusteringPCA
    external_summary: list[dict[str, JsonValue]]
    k_evaluation: list[dict[str, JsonValue]]
    weighting_comparison: list[dict[str, JsonValue]]
    table1: list[dict[str, JsonValue]]
    clusters: list[dict[str, JsonValue]] = Field(default_factory=list)


class OverviewVariable(BaseModel):
    code: str
    label: str
    display_name: str
    module: str
    domain: Literal["Lifestyle", "Demographics", "Health & Psych"]
    analytic_role: Literal["Core Exposure", "Covariate", "Health Outcome"]
    unit_or_coding: str


class OverviewResponse(BaseModel):
    cohort_n: int
    total_n: int
    cohort_funnel: list[dict[str, JsonValue]]
    variables: list[OverviewVariable]
    modules: list[dict[str, str]]
    variable_labels: dict[str, str]
    completeness_by_module: list[dict[str, JsonValue]]
    completeness_by_variable: list[dict[str, JsonValue]]
    distributions: list[dict[str, JsonValue]]
    completeness_basis: str
    funnel_note: str
