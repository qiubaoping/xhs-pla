from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..seed import seed
from .deps import DbSession

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post("/seed")
def seed_demo(db: Session = DbSession) -> dict[str, object]:
    """Populate the workbench with demo content so it is not empty on first run.

    Idempotent: hotspots are matched on external_id, so calling it twice does not
    duplicate anything.
    """
    created = seed(db)
    return {"ok": True, "created": created}
