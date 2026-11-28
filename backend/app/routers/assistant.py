"""Offline operational assistant endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import assistant
from ..services.auth import viewer

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


class QueryIn(BaseModel):
    text: str = Field(max_length=500)
    lang: str = Field(default="fr", pattern="^(fr|en|ar)$")


class ConfirmIn(BaseModel):
    action_id: str = Field(min_length=8, max_length=40)
    lang: str = Field(default="fr", pattern="^(fr|en|ar)$")


@router.post("/query")
def query(body: QueryIn, db: Session = Depends(get_db), user=Depends(viewer)):
    return assistant.handle(db, body.text, body.lang, user)


@router.post("/confirm")
def confirm(body: ConfirmIn, db: Session = Depends(get_db), user=Depends(viewer)):
    # role is re-checked inside: viewers can query but never execute
    return assistant.confirm(db, body.action_id, body.lang, user)


@router.get("/examples")
def examples(lang: str = "fr", user=Depends(viewer)):
    return {"examples": assistant.EXAMPLES.get(lang, assistant.EXAMPLES["fr"])}
