from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class EvalProvider(str, Enum):
    gemini = "gemini"
    bedrock_claude = "bedrock_claude"
    vllm = "vllm"


class BatchStatus(str, Enum):
    in_progress = "in_progress"
    done = "done"
    failed = "failed"


class ItemStatus(str, Enum):
    in_progress = "in_progress"
    done = "done"
    failed = "failed"


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"


class ErrorResponse(BaseModel):
    detail: str
    code: str = "http_error"


class ProviderInfo(BaseModel):
    id: str
    label: str
    configured: bool
    enabled: bool = True
    detail: str | None = None
    default_model_id: str | None = None
    model_options: list[str] = Field(default_factory=list)


class ProvidersResponse(BaseModel):
    providers: list[ProviderInfo]


class VllmStatusResponse(BaseModel):
    state: str
    container_running: bool
    api_reachable: bool
    model_id: str | None = None
    container_name: str
    health_url: str
    message: str | None = None
    load_in_progress: bool = False


class VllmActionResponse(BaseModel):
    ok: bool
    message: str


class JobDescriptionInfo(BaseModel):
    key: str
    name: str
    text: str
    evaluation_rubric: str | None = None
    is_system: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class JobDescriptionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=256)
    text: str = ""
    evaluation_rubric: str | None = None


class JobDescriptionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=256)
    text: str | None = None
    evaluation_rubric: str | None = None


class JobDescriptionsResponse(BaseModel):
    jds: list[JobDescriptionInfo]


class EvaluationMetrics(BaseModel):
    skills_match: int = Field(ge=0, le=100)
    experience_match: int = Field(ge=0, le=100)
    education_match: int = Field(ge=0, le=100)
    role_fit: int = Field(ge=0, le=100)
    evidence_strength: int | None = Field(default=None, ge=0, le=100)


class EvaluationScores(BaseModel):
    overall_score: int = Field(ge=0, le=100)
    metrics: EvaluationMetrics
    recommendation: str
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    summary: str


class EvaluationItemResponse(BaseModel):
    id: str
    file_name: str
    loaded_at: datetime
    jd_key: str
    jd_name: str
    status: str
    scores: EvaluationScores | None = None
    evaluation_summary: str | None = None
    error_message: str | None = None
    completed_at: datetime | None = None


class EvaluationBatchSummary(BaseModel):
    id: str
    created_at: datetime
    provider: str
    model_id: str | None
    status: str
    total_items: int
    completed_items: int
    failed_items: int


class EvaluationBatchDetail(BaseModel):
    id: str
    created_at: datetime
    provider: str
    model_id: str | None
    custom_instructions: str | None
    status: str
    total_items: int
    items: list[EvaluationItemResponse]


class EvaluationHistoryResponse(BaseModel):
    batches: list[EvaluationBatchSummary]
    total: int


class BatchCreatedResponse(BaseModel):
    batch_id: str
    total_items: int
    status: str
