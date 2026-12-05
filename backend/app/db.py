"""Database engine/session management (SQLAlchemy 2.x)."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from .config import get_settings
from .models import Base

_engine = None
_SessionLocal = None


def get_engine():
    global _engine
    if _engine is None:
        url = get_settings().DATABASE_URL
        kwargs = {"pool_pre_ping": True, "future": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
            if ":memory:" not in url:
                db_path = url.replace("sqlite:///", "", 1)
                parent = Path(db_path).parent
                if str(parent) not in ("", "."):
                    parent.mkdir(parents=True, exist_ok=True)
            _engine = create_engine(url, **kwargs)

            @event.listens_for(_engine, "connect")
            def _fk_pragma(dbapi_conn, _rec):
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA foreign_keys=ON")
                cur.close()
        else:
            _engine = create_engine(url, **kwargs)
    return _engine


def get_sessionmaker():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False, future=True)
    return _SessionLocal


def init_db() -> None:
    """Create tables if missing (dev/test convenience; production uses Alembic)."""
    Base.metadata.create_all(bind=get_engine())


def reset_engine_for_tests(url: str = "sqlite://") -> None:
    """Test helper: point the app at a fresh in-memory/database engine."""
    global _engine, _SessionLocal
    _engine = create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)

    @event.listens_for(_engine, "connect")
    def _fk_pragma(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False, future=True)
    Base.metadata.create_all(bind=_engine)


def get_db():
    Session = get_sessionmaker()
    db = Session()
    try:
        yield db
    finally:
        db.close()
