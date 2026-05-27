from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import Settings
from app.db_models import EvaluationBatch, EvaluationItem
from app.providers.base import get_provider
from app.schemas import BatchStatus, ItemStatus
from app.services.cv_extractor import extract_cv_content
from app.services.evaluator import merge_evaluation_instructions, parse_evaluation_response

logger = logging.getLogger(__name__)


def _get_ocr_provider(settings: Settings, provider: str, model_id: str | None):
    """Use Gemini for OCR fallback when primary provider is text-only vLLM."""
    from app.schemas import EvalProvider

    if provider == EvalProvider.vllm.value and not settings.vllm_supports_vision:
        if settings.google_api_key or settings.gemini_use_vertexai:
            return get_provider(EvalProvider.gemini.value, settings=settings)
        if settings.aws_region and settings.bedrock_claude_model_id:
            return get_provider(EvalProvider.bedrock_claude.value, settings=settings)
    return get_provider(provider, settings=settings, model_id=model_id)


def process_batch(batch_id: str, settings: Settings) -> None:
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        batch = db.get(EvaluationBatch, batch_id)
        if not batch:
            logger.error("Batch not found: %s", batch_id)
            return

        eval_provider = get_provider(batch.provider, settings=settings, model_id=batch.model_id)
        ocr_provider = _get_ocr_provider(settings, batch.provider, batch.model_id)

        file_cache: dict[str, tuple[str, list]] = {}

        for item in batch.items:
            if item.status != ItemStatus.in_progress.value:
                continue
            try:
                file_path = Path(item.file_path)
                cache_key = str(file_path)
                if cache_key not in file_cache:
                    extracted = extract_cv_content(file_path, ocr_provider=ocr_provider)
                    file_cache[cache_key] = (extracted.text, extracted.page_images)
                cv_text, page_images = file_cache[cache_key]
                item.extracted_text = cv_text

                raw = eval_provider.evaluate_cv(
                    cv_text=cv_text,
                    jd_text=item.jd_text,
                    custom_instructions=merge_evaluation_instructions(
                        item.jd_rubric,
                        batch.custom_instructions,
                    ),
                    page_images=page_images or None,
                )
                scores = parse_evaluation_response(raw)
                item.scores = scores.model_dump()
                item.evaluation_summary = scores.summary
                item.status = ItemStatus.done.value
                item.completed_at = datetime.now(UTC)
                item.error_message = None
            except Exception as exc:
                logger.exception("Item failed: %s", item.id)
                item.status = ItemStatus.failed.value
                item.error_message = str(exc)
                item.completed_at = datetime.now(UTC)
            db.commit()

        _update_batch_status(db, batch)
    finally:
        db.close()


def _update_batch_status(db: Session, batch: EvaluationBatch) -> None:
    items = batch.items
    if not items:
        batch.status = BatchStatus.failed.value
    elif any(i.status == ItemStatus.in_progress.value for i in items):
        batch.status = BatchStatus.in_progress.value
    elif all(i.status == ItemStatus.failed.value for i in items):
        batch.status = BatchStatus.failed.value
    else:
        batch.status = BatchStatus.done.value
    db.commit()
