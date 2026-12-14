from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db, init_db, reset_engine
from app.config import get_settings


@pytest.fixture()
def db(tmp_path, monkeypatch) -> Iterator[Session]:
    """A session bound to a throwaway SQLite file.

    The settings cache and the engine cache both have to be cleared, otherwise the
    application keeps pointing at the developer's real xhs_pla.db.
    """
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("LLM_BACKEND", "mock")
    monkeypatch.setenv("WORK_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEDIA_DIR", str(tmp_path / "media"))
    monkeypatch.setenv("EXPORT_DIR", str(tmp_path / "exports"))

    get_settings.cache_clear()
    reset_engine()
    init_db()

    session = get_db().__next__()
    try:
        yield session
    finally:
        session.close()
        reset_engine()
        get_settings.cache_clear()


@pytest.fixture()
def client(db) -> Iterator[TestClient]:
    """A TestClient whose dependency override points at the test database."""
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(_test_router(), prefix="/api")

    def _override() -> Iterator[Session]:
        session = get_db().__next__()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c


def _test_router():
    """Build a throwaway router wired to the real routers, if they are importable.

    Individual modules own their routers, so this helper is assembled lazily and simply
    returns an empty router when a module is not present yet.
    """
    from fastapi import APIRouter

    router = APIRouter()
    for module_path in (
        "app.api.hotspots",
        "app.api.topics",
        "app.api.scripts",
        "app.api.videos",
        "app.api.publish",
    ):
        try:
            module = __import__(module_path, fromlist=["router"])
        except Exception:
            continue
        sub = getattr(module, "router", None)
        if sub is not None:
            router.include_router(sub)
    return router
