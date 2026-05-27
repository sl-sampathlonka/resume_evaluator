from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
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
            try:
                return get_provider(EvalProvider.bedrock_claude.value, settings=settings)
            except Exception as exc:
                logger.warning("Bedrock OCR fallback unavailable: %s", exc)
        logger.info("No OCR fallback provider configured; proceeding without OCR fallback.")
        return None
    return get_provider(provider, settings=settings, model_id=model_id)


def process_batch(batch_id: str, settings: Settings) -> None:
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        batch = db.get(EvaluationBatch, batch_id)
        if not batch:
            logger.error("Batch not found: %s", batch_id)
            return

        try:
            ocr_provider = _get_ocr_provider(settings, batch.provider, batch.model_id)
        except Exception as exc:
            logger.exception("Failed to initialize OCR provider: %s", exc)
            for item in batch.items:
                if item.status == ItemStatus.in_progress.value:
                    item.status = ItemStatus.failed.value
                    item.error_message = f"OCR provider init failed: {exc}"
                    item.completed_at = datetime.now(UTC)
            db.commit()
            _update_batch_status(db, batch)
            return

        file_cache: dict[str, tuple[str, list]] = {}
        extraction_errors: dict[str, str] = {}
        pending_items = [i for i in batch.items if i.status == ItemStatus.in_progress.value]

        # Extract each file at most once; reused across multiple JD evaluations.
        unique_file_paths = {str(Path(i.file_path)): Path(i.file_path) for i in pending_items}
        for cache_key, file_path in unique_file_paths.items():
            try:
                extracted = extract_cv_content(file_path, ocr_provider=ocr_provider)
                file_cache[cache_key] = (extracted.text, extracted.page_images)
            except Exception as exc:
                logger.exception("File extraction failed: %s", file_path)
                extraction_errors[cache_key] = str(exc)

        def _evaluate_one(payload: dict) -> dict:
            eval_provider = get_provider(batch.provider, settings=settings, model_id=batch.model_id)
            raw = eval_provider.evaluate_cv(
                cv_text=payload["cv_text"],
                jd_text=payload["jd_text"],
                custom_instructions=merge_evaluation_instructions(
                    payload["jd_rubric"],
                    batch.custom_instructions,
                ),
                page_images=payload["page_images"] or None,
            )
            scores = parse_evaluation_response(raw)
            return {
                "item_id": payload["item_id"],
                "ok": True,
                "scores": scores.model_dump(),
                "summary": scores.summary,
                "cv_text": payload["cv_text"],
            }

        work_payloads: list[dict] = []
        for item in pending_items:
            file_path = Path(item.file_path)
            cache_key = str(file_path)
            if cache_key in extraction_errors:
                item.status = ItemStatus.failed.value
                item.error_message = extraction_errors[cache_key]
                item.completed_at = datetime.now(UTC)
                continue
            cv_text, page_images = file_cache[cache_key]
            work_payloads.append(
                {
                    "item_id": item.id,
                    "cv_text": cv_text,
                    "page_images": page_images,
                    "jd_text": item.jd_text,
                    "jd_rubric": item.jd_rubric,
                }
            )

        results: dict[str, dict] = {}
        failures: dict[str, str] = {}
        concurrency = max(1, settings.batch_eval_concurrency)

        if work_payloads:
            if concurrency == 1:
                for payload in work_payloads:
                    try:
                        out = _evaluate_one(payload)
                        results[out["item_id"]] = out
                    except Exception as exc:
                        logger.exception("Item failed: %s", payload["item_id"])
                        failures[payload["item_id"]] = str(exc)
            else:
                workers = min(concurrency, len(work_payloads))
                logger.info(
                    "Processing batch %s with concurrency=%s (%s items)",
                    batch_id,
                    workers,
                    len(work_payloads),
                )
                with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="eval-item") as pool:
                    future_map = {pool.submit(_evaluate_one, p): p["item_id"] for p in work_payloads}
                    for fut in as_completed(future_map):
                        item_id = future_map[fut]
                        try:
                            out = fut.result()
                            results[item_id] = out
                        except Exception as exc:
                            logger.exception("Item failed: %s", item_id)
                            failures[item_id] = str(exc)

        for item in pending_items:
            if item.status != ItemStatus.in_progress.value:
                continue
            if item.id in failures:
                item.status = ItemStatus.failed.value
                item.error_message = failures[item.id]
                item.completed_at = datetime.now(UTC)
                continue
            out = results.get(item.id)
            if not out:
                item.status = ItemStatus.failed.value
                item.error_message = "Evaluation result missing."
                item.completed_at = datetime.now(UTC)
                continue
            item.extracted_text = out["cv_text"]
            item.scores = out["scores"]
            item.evaluation_summary = out["summary"]
            item.status = ItemStatus.done.value
            item.completed_at = datetime.now(UTC)
            item.error_message = None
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
