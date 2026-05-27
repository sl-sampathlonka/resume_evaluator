from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> str:
    backend_root = Path(__file__).resolve().parents[1]
    return str((backend_root / "data").resolve())


def _default_database_url() -> str:
    data_dir = Path(_default_data_dir())
    return f"sqlite:///{data_dir / 'cv_evaluator.db'}"


def _comma_separated_nonempty(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return []
    return [p.strip() for p in raw.split(",") if p.strip()]


def _dedupe_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in items:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


_REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(
            str(_REPO_ROOT / ".env"),
            str(_REPO_ROOT / "backend" / ".env"),
            ".env",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    google_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GOOGLE_API_KEY", "GEMINI_API_KEY", "google_api_key"),
    )
    gemini_model: str = Field(
        default="gemini-2.0-flash",
        validation_alias=AliasChoices("GEMINI_MODEL", "gemini_model"),
    )
    gemini_model_options: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GEMINI_MODEL_OPTIONS", "gemini_model_options"),
    )
    gemini_use_vertexai: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "GEMINI_USE_VERTEXAI",
            "GOOGLE_GENAI_USE_VERTEXAI",
            "gemini_use_vertexai",
        ),
    )
    google_cloud_project: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GOOGLE_CLOUD_PROJECT", "google_cloud_project"),
    )
    google_cloud_location: str = Field(
        default="us-central1",
        validation_alias=AliasChoices("GOOGLE_CLOUD_LOCATION", "google_cloud_location"),
    )

    aws_region: str | None = None
    aws_profile: str | None = None
    bedrock_claude_model_id: str | None = None
    bedrock_claude_model_options: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "BEDROCK_CLAUDE_MODEL_OPTIONS",
            "bedrock_claude_model_options",
        ),
    )

    vllm_base_url: str = Field(
        default="http://localhost:8000/v1",
        validation_alias=AliasChoices("VLLM_BASE_URL", "vllm_base_url"),
    )
    vllm_model: str = Field(
        default="google/gemma-3-27b-it",
        validation_alias=AliasChoices("VLLM_MODEL", "vllm_model"),
    )
    vllm_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("VLLM_API_KEY", "vllm_api_key"),
    )
    vllm_supports_vision: bool = Field(
        default=False,
        validation_alias=AliasChoices("VLLM_SUPPORTS_VISION", "vllm_supports_vision"),
    )
    vllm_container_name: str = Field(
        default="vllm-vedic-gemma",
        validation_alias=AliasChoices("VLLM_CONTAINER_NAME", "vllm_container_name"),
    )
    vllm_start_script: str = Field(
        default="scripts/start_vllm_gemma4.sh",
        validation_alias=AliasChoices("VLLM_START_SCRIPT", "vllm_start_script"),
    )
    vllm_container_image: str = Field(
        default="vllm/vllm-openai:gemma4-cu130",
        validation_alias=AliasChoices("VLLM_CONTAINER_IMAGE", "vllm_container_image"),
    )
    model_cache_dir: str = Field(
        default="/home/svarupa2/model_cache",
        validation_alias=AliasChoices("MODEL_CACHE_DIR", "model_cache_dir"),
    )
    hf_token: str | None = Field(
        default=None,
        validation_alias=AliasChoices("HF_TOKEN", "hf_token"),
    )
    sudo_password: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SUDO_PASSWORD", "Password", "sudo_password"),
    )
    api_host: str = Field(
        default="0.0.0.0",
        validation_alias=AliasChoices("API_HOST", "api_host"),
    )
    api_port: int = Field(
        default=8080,
        validation_alias=AliasChoices("API_PORT", "api_port"),
    )

    max_upload_mb: int = Field(
        default=10,
        validation_alias=AliasChoices("MAX_UPLOAD_MB", "max_upload_mb"),
    )
    max_files_per_batch: int = Field(
        default=20,
        validation_alias=AliasChoices("MAX_FILES_PER_BATCH", "max_files_per_batch"),
    )
    eval_request_timeout_seconds: int = Field(
        default=180,
        validation_alias=AliasChoices(
            "EVAL_REQUEST_TIMEOUT_SECONDS",
            "eval_request_timeout_seconds",
        ),
    )
    batch_eval_concurrency: int = Field(
        default=6,
        validation_alias=AliasChoices("BATCH_EVAL_CONCURRENCY", "batch_eval_concurrency"),
    )
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        validation_alias=AliasChoices("CORS_ORIGINS", "cors_origins"),
    )
    database_url: str = Field(
        default_factory=_default_database_url,
        validation_alias=AliasChoices("DATABASE_URL", "database_url"),
    )
    data_dir: str = Field(
        default_factory=_default_data_dir,
        validation_alias=AliasChoices("DATA_DIR", "data_dir"),
    )
    disabled_providers: str = Field(
        default="bedrock_claude,vllm",
        validation_alias=AliasChoices("DISABLED_PROVIDERS", "disabled_providers"),
    )

    def data_root_path(self) -> Path:
        return Path(self.data_dir).expanduser().resolve()

    def uploads_path(self) -> Path:
        return self.data_root_path() / "uploads"

    def gemini_models_for_providers(self) -> tuple[str | None, list[str]]:
        default = self.gemini_model
        opts = _dedupe_order(_comma_separated_nonempty(self.gemini_model_options) + [default])
        return default, opts

    def bedrock_claude_models_for_providers(self) -> tuple[str | None, list[str]]:
        d = self.bedrock_claude_model_id
        opts = _dedupe_order(_comma_separated_nonempty(self.bedrock_claude_model_options) + ([d] if d else []))
        return d, opts

    def disabled_provider_ids(self) -> set[str]:
        return set(_comma_separated_nonempty(self.disabled_providers))


@lru_cache
def get_settings() -> Settings:
    return Settings()
