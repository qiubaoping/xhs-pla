from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..llm import LLMClient, get_llm


def db_session() -> Iterator[Session]:
    yield from get_db()


DbSession = Depends(db_session)


def llm_client() -> LLMClient:
    return get_llm()


LLM = Depends(llm_client)