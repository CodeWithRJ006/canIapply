import uuid
from typing import Annotated

from fastapi import Cookie, Depends, Request, Response
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.models import Session as SessionModel

SESSION_COOKIE_NAME = "sid"


def get_session(
    request: Request,
    response: Response,
    db: DbSession = Depends(get_db),
    sid: Annotated[str | None, Cookie()] = None,
) -> SessionModel:
    """FastAPI dependency reading an httpOnly cookie 'sid' (uuid; created if missing).

    SameSite=Lax; Secure when not on localhost. Reused by later phases.
    """
    session_obj: SessionModel | None = None

    if sid:
        try:
            session_uuid = uuid.UUID(sid)
            session_obj = db.get(SessionModel, session_uuid)
        except (ValueError, TypeError):
            session_obj = None

    if session_obj is None:
        new_uuid = uuid.uuid4()
        session_obj = SessionModel(id=new_uuid, preferences={})
        db.add(session_obj)
        db.commit()
        db.refresh(session_obj)

        hostname = request.url.hostname or ""
        is_secure = hostname not in ("localhost", "127.0.0.1", "testserver")

        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=str(session_obj.id),
            httponly=True,
            samesite="lax",
            secure=is_secure,
            path="/",
        )

    return session_obj
