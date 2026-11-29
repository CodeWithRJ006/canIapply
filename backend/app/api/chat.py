import datetime
from typing import Any

import structlog
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm.attributes import flag_modified

from app.agent.loop import run_agent_loop
from app.db import get_db
from app.models import ChatMessage
from app.models import Session as SessionModel
from app.session import get_session

logger = structlog.get_logger()
router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    resume_text: str | None = Field(default=None, max_length=25000)


class StepOut(BaseModel):
    tool: str
    args: dict[str, Any]
    result_summary: str
    latency_ms: int
    error: str | None = None


class ReplyOut(BaseModel):
    message: str
    cited_job_ids: list[int] = Field(default_factory=list)


class ChatResponse(BaseModel):
    reply: ReplyOut
    steps: list[StepOut]
    preferences: dict[str, Any]


class ChatMessageOut(BaseModel):
    id: int
    role: str
    content: str
    tool_calls: list[dict[str, Any]] | dict[str, Any] | None = None
    created_at: datetime.datetime


class PreferencesResponse(BaseModel):
    ok: bool
    preferences: dict[str, Any]


@router.post("", response_model=ChatResponse)
def chat_turn(
    req: ChatRequest,
    session: SessionModel = Depends(get_session),
    db: DbSession = Depends(get_db),
) -> ChatResponse:
    """Multi-step conversational agent turn.

    resume_text is used in memory for this request only, never stored, never logged.
    """
    logger.info(
        "chat_turn_request",
        session_id=str(session.id),
        message_length=len(req.message),
        has_resume=bool(req.resume_text),
    )

    reply, steps = run_agent_loop(
        message=req.message,
        session=session,
        db=db,
        resume_text=req.resume_text,
    )

    db.refresh(session)

    return ChatResponse(
        reply=ReplyOut(message=reply.message, cited_job_ids=reply.cited_job_ids),
        steps=[
            StepOut(
                tool=s.tool,
                args=s.args,
                result_summary=s.result_summary,
                latency_ms=s.latency_ms,
                error=s.error,
            )
            for s in steps
        ],
        preferences=session.preferences or {},
    )


@router.get("/history", response_model=list[ChatMessageOut])
def get_chat_history(
    session: SessionModel = Depends(get_session),
    db: DbSession = Depends(get_db),
) -> list[ChatMessageOut]:
    """Returns stored chat history for the current session."""
    messages = (
        db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        )
        .scalars()
        .all()
    )

    return [
        ChatMessageOut(
            id=m.id,
            role=m.role.value if hasattr(m.role, "value") else str(m.role),
            content=m.content,
            tool_calls=m.tool_calls,
            created_at=m.created_at,
        )
        for m in messages
    ]


@router.get("/preferences", response_model=PreferencesResponse)
def get_preferences(
    session: SessionModel = Depends(get_session),
) -> PreferencesResponse:
    """Returns stored remembered preferences for the current session."""
    return PreferencesResponse(ok=True, preferences=session.preferences or {})


@router.delete("/preferences/{key}", response_model=PreferencesResponse)
def delete_preference(
    key: str,
    session: SessionModel = Depends(get_session),
    db: DbSession = Depends(get_db),
) -> PreferencesResponse:
    """Deletes a stored user preference key for this session."""
    prefs = session.preferences or {}
    if key in prefs:
        prefs.pop(key, None)
        session.preferences = prefs
        flag_modified(session, "preferences")
        db.commit()
        db.refresh(session)

    return PreferencesResponse(ok=True, preferences=session.preferences or {})
