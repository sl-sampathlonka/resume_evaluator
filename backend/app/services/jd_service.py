from __future__ import annotations

import logging
import re
from datetime import UTC, datetime

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db_models import JobDescriptionRecord
from app.jds import DEFAULT_RUBRICS, JD_REGISTRY, JDS_DIR, SYSTEM_JD_KEYS

logger = logging.getLogger(__name__)


def _default_text_for_key(key: str) -> str:
    path = JDS_DIR / f"{key}.md"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return ""


def migrate_schema(engine: Engine) -> None:
    """Add new columns to existing SQLite databases without Alembic."""
    insp = inspect(engine)
    if insp.has_table("job_descriptions"):
        cols = {c["name"] for c in insp.get_columns("job_descriptions")}
        with engine.begin() as conn:
            if "evaluation_rubric" not in cols:
                conn.execute(text("ALTER TABLE job_descriptions ADD COLUMN evaluation_rubric TEXT"))
            if "is_system" not in cols:
                conn.execute(text("ALTER TABLE job_descriptions ADD COLUMN is_system BOOLEAN DEFAULT 0"))
            if "created_at" not in cols:
                conn.execute(text("ALTER TABLE job_descriptions ADD COLUMN created_at DATETIME"))

    if insp.has_table("evaluation_items"):
        cols = {c["name"] for c in insp.get_columns("evaluation_items")}
        with engine.begin() as conn:
            if "jd_rubric" not in cols:
                conn.execute(text("ALTER TABLE evaluation_items ADD COLUMN jd_rubric TEXT"))


def _mark_system_jds(db: Session) -> None:
    for key in SYSTEM_JD_KEYS:
        row = db.get(JobDescriptionRecord, key)
        if row:
            row.is_system = True
    db.commit()


def sync_system_jd_samples(db: Session) -> None:
    """Refresh system JD text and default rubrics from bundled markdown files."""
    for key in SYSTEM_JD_KEYS:
        row = db.get(JobDescriptionRecord, key)
        if not row:
            continue
        row.text = _default_text_for_key(key)
        row.evaluation_rubric = DEFAULT_RUBRICS.get(key)
        row.updated_at = datetime.now(UTC)
    db.commit()
    logger.info("Synced sample text and rubrics for system JDs")


def seed_default_jds(db: Session) -> None:
    """Insert predefined system JDs from markdown when missing."""
    existing_keys = {r.key for r in db.query(JobDescriptionRecord).all()}
    added = 0
    for key, name in JD_REGISTRY.items():
        if key in existing_keys:
            continue
        db.add(
            JobDescriptionRecord(
                key=key,
                name=name,
                text=_default_text_for_key(key),
                evaluation_rubric=DEFAULT_RUBRICS.get(key),
                is_system=True,
            )
        )
        added += 1
    if added:
        db.commit()
        logger.info("Seeded %d system job descriptions", added)
    _mark_system_jds(db)


def list_jds(db: Session) -> list[JobDescriptionRecord]:
    return db.query(JobDescriptionRecord).order_by(
        JobDescriptionRecord.is_system.desc(),
        JobDescriptionRecord.name,
    ).all()


def get_jd_by_key(db: Session, key: str) -> JobDescriptionRecord | None:
    return db.get(JobDescriptionRecord, key)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return slug[:48] or "role"


def _unique_key(db: Session, base: str) -> str:
    candidate = base
    n = 2
    while db.get(JobDescriptionRecord, candidate):
        candidate = f"{base}_{n}"
        n += 1
    return candidate


def create_jd(
    db: Session,
    *,
    name: str,
    text: str = "",
    evaluation_rubric: str | None = None,
) -> JobDescriptionRecord:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("JD name is required.")
    base = _slugify(clean_name)
    if base in SYSTEM_JD_KEYS:
        base = f"role_{base}"
    key = _unique_key(db, base)
    row = JobDescriptionRecord(
        key=key,
        name=clean_name,
        text=text,
        evaluation_rubric=evaluation_rubric,
        is_system=False,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_jd(
    db: Session,
    key: str,
    *,
    name: str | None = None,
    text: str | None = None,
    evaluation_rubric: str | None = None,
    rubric_provided: bool = False,
) -> JobDescriptionRecord:
    row = db.get(JobDescriptionRecord, key)
    if not row:
        raise ValueError(f"Unknown JD key: {key}")
    if name is not None:
        clean = name.strip()
        if not clean:
            raise ValueError("JD name cannot be empty.")
        row.name = clean
    if text is not None:
        row.text = text
    if rubric_provided:
        row.evaluation_rubric = evaluation_rubric
    row.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return row


def delete_jd(db: Session, key: str) -> None:
    row = db.get(JobDescriptionRecord, key)
    if not row:
        raise ValueError(f"Unknown JD key: {key}")
    if row.is_system:
        raise ValueError(f"System JD '{row.name}' cannot be deleted.")
    db.delete(row)
    db.commit()
