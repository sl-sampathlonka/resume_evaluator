from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine():
    settings = get_settings()
    url = settings.database_url
    connect_args = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(url, connect_args=connect_args)


engine = _make_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app import db_models  # noqa: F401
    from app.services.jd_service import migrate_schema, seed_default_jds

    settings = get_settings()
    settings.data_root_path().mkdir(parents=True, exist_ok=True)
    settings.uploads_path().mkdir(parents=True, exist_ok=True)
    migrate_schema(engine)
    Base.metadata.create_all(bind=engine)
    migrate_schema(engine)

    db = SessionLocal()
    try:
        seed_default_jds(db)
    finally:
        db.close()
