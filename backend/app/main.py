from __future__ import annotations

import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import starlette.requests
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from starlette.datastructures import FormData

_log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, _log_level, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

_MAX_PART_SIZE = 50 * 1024 * 1024
_original_get_form = starlette.requests.Request._get_form


async def _patched_get_form(
    self: starlette.requests.Request,
    *,
    max_files: int | float = 1000,
    max_fields: int | float = 1000,
    max_part_size: int = _MAX_PART_SIZE,
) -> "FormData":
    return await _original_get_form(
        self,
        max_files=max_files,
        max_fields=max_fields,
        max_part_size=max_part_size,
    )


starlette.requests.Request._get_form = _patched_get_form  # type: ignore[method-assign]

from app.config import Settings, get_settings
from app.database import get_db, init_db
from app.db_models import EvaluationBatch, EvaluationItem
from app.schemas import (
    BatchCreatedResponse,
    BatchStatus,
    ErrorResponse,
    EvalProvider,
    EvaluationBatchDetail,
    EvaluationBatchSummary,
    EvaluationHistoryResponse,
    EvaluationItemResponse,
    EvaluationScores,
    HealthResponse,
    ItemStatus,
    JobDescriptionCreate,
    JobDescriptionInfo,
    JobDescriptionUpdate,
    JobDescriptionsResponse,
    ProviderInfo,
    ProvidersResponse,
    VllmActionResponse,
    VllmStatusResponse,
)
from app.services.batch_worker import process_batch
from app.services import vllm_manager
from app.services.jd_service import create_jd, delete_jd, get_jd_by_key, list_jds, update_jd
from app.utils.storage import dedupe_path, extension_of, is_allowed_file, safe_filename

from app.utils.aws import aws_credentials_available


def _provider_configured(settings: Settings, p: EvalProvider) -> tuple[bool, str | None]:
    if p == EvalProvider.gemini:
        if settings.gemini_use_vertexai:
            ok = bool(settings.google_api_key) or bool(settings.google_cloud_project)
            return ok, None if ok else "Set GOOGLE_API_KEY or GOOGLE_CLOUD_PROJECT for Vertex AI"
        ok = bool(settings.google_api_key)
        return ok, None if ok else "Set GOOGLE_API_KEY in .env (get key from Google AI Studio)"
    if p == EvalProvider.bedrock_claude:
        if not (settings.aws_region and settings.bedrock_claude_model_id):
            return False, "Set AWS_REGION and BEDROCK_CLAUDE_MODEL_ID"
        return aws_credentials_available(settings)
    ok = bool(settings.vllm_base_url and settings.vllm_model)
    return ok, None if ok else "Set VLLM_BASE_URL and VLLM_MODEL"


def _jd_to_info(row) -> JobDescriptionInfo:
    return JobDescriptionInfo(
        key=row.key,
        name=row.name,
        text=row.text,
        evaluation_rubric=row.evaluation_rubric,
        is_system=row.is_system,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _resolve_jds(
    db: Session,
    jd_keys: list[str],
) -> list[tuple[str, str, str, str | None]]:
    resolved: list[tuple[str, str, str, str | None]] = []
    seen: set[str] = set()
    for key in jd_keys:
        key = key.strip()
        if not key or key in seen:
            continue
        seen.add(key)
        jd = get_jd_by_key(db, key)
        if not jd:
            raise HTTPException(status_code=422, detail=f"Unknown JD key: {key}")
        text = jd.text.strip()
        if not text:
            raise HTTPException(
                status_code=422,
                detail=f"JD '{jd.name}' has no text. Add content in Manage JDs first.",
            )
        resolved.append((jd.key, jd.name, text, jd.evaluation_rubric))
    if not resolved:
        raise HTTPException(status_code=422, detail="At least one JD must be selected.")
    return resolved


def _item_to_response(item: EvaluationItem) -> EvaluationItemResponse:
    scores = None
    if item.scores:
        scores = EvaluationScores.model_validate(item.scores)
    return EvaluationItemResponse(
        id=item.id,
        file_name=item.file_name,
        loaded_at=item.loaded_at,
        jd_key=item.jd_key,
        jd_name=item.jd_name,
        status=item.status,
        scores=scores,
        evaluation_summary=item.evaluation_summary,
        error_message=item.error_message,
        completed_at=item.completed_at,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("Database initialized")
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Soulax CV Evaluation API",
        version="0.1.0",
        lifespan=lifespan,
        description="Batch CV evaluation against job descriptions using Gemini, Claude, or vLLM.",
    )
    settings = get_settings()
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse()

    @app.get("/api/providers", response_model=ProvidersResponse)
    def providers(s: Settings = Depends(get_settings)) -> ProvidersResponse:
        labels = {
            EvalProvider.gemini: "Soulax",
            EvalProvider.bedrock_claude: "Soulax",
            EvalProvider.vllm: "Soulax",
        }
        rows: list[ProviderInfo] = []
        for p in EvalProvider:
            configured, detail = _provider_configured(s, p)
            if p == EvalProvider.gemini:
                default_mid, mids = s.gemini_models_for_providers()
            elif p == EvalProvider.bedrock_claude:
                default_mid, mids = s.bedrock_claude_models_for_providers()
            else:
                default_mid, mids = s.vllm_model, [s.vllm_model]
            rows.append(
                ProviderInfo(
                    id=p.value,
                    label=labels[p],
                    configured=configured,
                    enabled=p.value not in s.disabled_provider_ids(),
                    detail=detail if not configured else None,
                    default_model_id=default_mid,
                    model_options=mids,
                )
            )
        return ProvidersResponse(providers=rows)

    @app.get("/api/vllm/status", response_model=VllmStatusResponse)
    def vllm_status(s: Settings = Depends(get_settings)) -> VllmStatusResponse:
        st = vllm_manager.get_status(s)
        return VllmStatusResponse(
            state=st.state.value,
            container_running=st.container_running,
            api_reachable=st.api_reachable,
            model_id=st.model_id,
            container_name=st.container_name,
            health_url=st.health_url,
            message=st.message,
            load_in_progress=st.load_in_progress,
        )

    @app.post("/api/vllm/load", response_model=VllmActionResponse)
    def vllm_load(s: Settings = Depends(get_settings)) -> VllmActionResponse:
        ok, msg = vllm_manager.load_model(s)
        if not ok:
            raise HTTPException(status_code=500, detail=msg)
        return VllmActionResponse(ok=True, message=msg)

    @app.post("/api/vllm/stop", response_model=VllmActionResponse)
    def vllm_stop(s: Settings = Depends(get_settings)) -> VllmActionResponse:
        ok, msg = vllm_manager.stop_model(s)
        if not ok:
            raise HTTPException(status_code=500, detail=msg)
        return VllmActionResponse(ok=True, message=msg)

    @app.get("/api/jds", response_model=JobDescriptionsResponse)
    def list_jds_endpoint(db: Session = Depends(get_db)) -> JobDescriptionsResponse:
        rows = list_jds(db)
        return JobDescriptionsResponse(jds=[_jd_to_info(r) for r in rows])

    @app.post("/api/jds", response_model=JobDescriptionInfo, status_code=201)
    def create_jd_endpoint(
        body: JobDescriptionCreate,
        db: Session = Depends(get_db),
    ) -> JobDescriptionInfo:
        try:
            row = create_jd(
                db,
                name=body.name,
                text=body.text,
                evaluation_rubric=body.evaluation_rubric,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _jd_to_info(row)

    @app.put("/api/jds/{jd_key}", response_model=JobDescriptionInfo)
    def update_jd_endpoint(
        jd_key: str,
        body: JobDescriptionUpdate,
        db: Session = Depends(get_db),
    ) -> JobDescriptionInfo:
        fields = body.model_fields_set
        if not fields:
            raise HTTPException(status_code=422, detail="Provide at least one field to update.")
        try:
            row = update_jd(
                db,
                jd_key,
                name=body.name,
                text=body.text,
                evaluation_rubric=body.evaluation_rubric,
                rubric_provided="evaluation_rubric" in fields,
            )
        except ValueError as exc:
            status = 404 if "Unknown" in str(exc) else 422
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        return _jd_to_info(row)

    @app.delete("/api/jds/{jd_key}", status_code=204)
    def delete_jd_endpoint(jd_key: str, db: Session = Depends(get_db)) -> None:
        try:
            delete_jd(db, jd_key)
        except ValueError as exc:
            status = 404 if "Unknown" in str(exc) else 403
            raise HTTPException(status_code=status, detail=str(exc)) from exc

    @app.post("/api/evaluate/batch", response_model=BatchCreatedResponse)
    async def evaluate_batch(
        background_tasks: BackgroundTasks,
        files: Annotated[list[UploadFile], File(description="CV files")],
        jd_keys: Annotated[list[str], Form(description="JD keys to evaluate against")],
        provider: str = Form(...),
        custom_jd_text: str | None = Form(None),  # deprecated; ignored — use Manage JDs
        custom_instructions: str | None = Form(None),
        model_id: str | None = Form(None),
        s: Settings = Depends(get_settings),
        db: Session = Depends(get_db),
    ) -> BatchCreatedResponse:
        if not files:
            raise HTTPException(status_code=422, detail="At least one CV file is required.")
        if len(files) > s.max_files_per_batch:
            raise HTTPException(
                status_code=422,
                detail=f"Maximum {s.max_files_per_batch} files per batch.",
            )

        try:
            prov = EvalProvider(provider)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid provider: {provider}") from exc

        if prov.value in s.disabled_provider_ids():
            raise HTTPException(
                status_code=400,
                detail=f"Provider '{provider}' is disabled. Select an enabled model in the UI.",
            )

        ok, msg = _provider_configured(s, prov)
        if not ok:
            raise HTTPException(status_code=400, detail=msg or "Provider not configured")
        if prov == EvalProvider.vllm and not vllm_manager.api_is_reachable(s):
            raise HTTPException(status_code=400, detail="vLLM server not reachable. Load the model first.")

        override_model = model_id.strip() if model_id and model_id.strip() else None
        jds = _resolve_jds(db, jd_keys)

        max_bytes = s.max_upload_mb * 1024 * 1024
        batch_id = str(uuid.uuid4())
        batch_dir = s.uploads_path() / batch_id
        batch_dir.mkdir(parents=True, exist_ok=True)

        saved_files: list[tuple[str, Path]] = []
        for upload in files:
            if not upload.filename:
                continue
            if not is_allowed_file(upload.filename):
                raise HTTPException(
                    status_code=422,
                    detail=f"Unsupported file type: {upload.filename}",
                )
            data = await upload.read()
            if len(data) > max_bytes:
                raise HTTPException(
                    status_code=422,
                    detail=f"File {upload.filename} exceeds {s.max_upload_mb} MB limit.",
                )
            fname = safe_filename(upload.filename)
            dest = dedupe_path(batch_dir, fname)
            dest.write_bytes(data)
            saved_files.append((fname, dest))

        if not saved_files:
            raise HTTPException(status_code=422, detail="No valid files uploaded.")

        total_items = len(saved_files) * len(jds)
        batch = EvaluationBatch(
            id=batch_id,
            provider=prov.value,
            model_id=override_model,
            custom_instructions=custom_instructions,
            status=BatchStatus.in_progress.value,
            total_items=total_items,
        )
        db.add(batch)

        now = datetime.now(UTC)
        for fname, path in saved_files:
            for jd_key, jd_name, jd_text, jd_rubric in jds:
                item = EvaluationItem(
                    batch_id=batch_id,
                    file_name=fname,
                    file_path=str(path),
                    loaded_at=now,
                    jd_key=jd_key,
                    jd_name=jd_name,
                    jd_text=jd_text,
                    jd_rubric=jd_rubric,
                    status=ItemStatus.in_progress.value,
                )
                db.add(item)
        db.commit()

        background_tasks.add_task(process_batch, batch_id, s)
        return BatchCreatedResponse(
            batch_id=batch_id,
            total_items=total_items,
            status=BatchStatus.in_progress.value,
        )

    @app.get("/api/evaluations", response_model=EvaluationHistoryResponse)
    def list_evaluations(
        skip: int = 0,
        limit: int = 50,
        db: Session = Depends(get_db),
    ) -> EvaluationHistoryResponse:
        q = db.query(EvaluationBatch).order_by(EvaluationBatch.created_at.desc())
        total = q.count()
        batches = q.offset(skip).limit(limit).all()
        summaries: list[EvaluationBatchSummary] = []
        for b in batches:
            completed = sum(1 for i in b.items if i.status == ItemStatus.done.value)
            failed = sum(1 for i in b.items if i.status == ItemStatus.failed.value)
            summaries.append(
                EvaluationBatchSummary(
                    id=b.id,
                    created_at=b.created_at,
                    provider=b.provider,
                    model_id=b.model_id,
                    status=b.status,
                    total_items=b.total_items,
                    completed_items=completed,
                    failed_items=failed,
                )
            )
        return EvaluationHistoryResponse(batches=summaries, total=total)

    @app.get("/api/evaluations/{batch_id}", response_model=EvaluationBatchDetail)
    def get_evaluation(batch_id: str, db: Session = Depends(get_db)) -> EvaluationBatchDetail:
        batch = db.get(EvaluationBatch, batch_id)
        if not batch:
            raise HTTPException(status_code=404, detail="Batch not found.")
        return EvaluationBatchDetail(
            id=batch.id,
            created_at=batch.created_at,
            provider=batch.provider,
            model_id=batch.model_id,
            custom_instructions=batch.custom_instructions,
            status=batch.status,
            total_items=batch.total_items,
            items=[_item_to_response(i) for i in batch.items],
        )

    @app.get("/api/evaluations/{batch_id}/items/{item_id}", response_model=EvaluationItemResponse)
    def get_evaluation_item(
        batch_id: str,
        item_id: str,
        db: Session = Depends(get_db),
    ) -> EvaluationItemResponse:
        item = db.get(EvaluationItem, item_id)
        if not item or item.batch_id != batch_id:
            raise HTTPException(status_code=404, detail="Item not found.")
        return _item_to_response(item)

    @app.exception_handler(HTTPException)
    async def http_exc_handler(request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(detail=str(exc.detail)).model_dump(),
        )

    return app


app = create_app()
