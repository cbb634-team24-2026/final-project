"""Public request/response contracts; CSV provenance columns are retained."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

Outcome = Literal["phq9", "general_health", "anxiety"]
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
    bmi: float = Field(gt=0, le=100)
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


class ErrorResponse(BaseModel):
    detail: str
