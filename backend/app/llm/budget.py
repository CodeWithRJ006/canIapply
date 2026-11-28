import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.llm.types import BudgetExceeded


def check_and_increment_daily_budget(
    db: Session,
    cap: int | None = None,
    today: datetime.date | None = None,
) -> int:
    """Atomically checks and increments today's LLM usage.

    Uses an atomic Postgres upsert:
    INSERT INTO llm_usage_daily (day, calls, updated_at)
    VALUES (:day, 1, :now)
    ON CONFLICT (day) DO UPDATE
    SET calls = llm_usage_daily.calls + 1, updated_at = :now
    WHERE llm_usage_daily.calls < :cap
    RETURNING calls;

    If no row is returned, the daily cap has been reached -> raises BudgetExceeded.
    """
    if cap is None:
        cap = settings.LLM_DAILY_CAP
    if today is None:
        today = datetime.datetime.now(datetime.UTC).date()

    now = datetime.datetime.now(datetime.UTC)

    stmt = text(
        """
        INSERT INTO llm_usage_daily (day, calls, updated_at)
        VALUES (:day, 1, :now)
        ON CONFLICT (day) DO UPDATE
        SET calls = llm_usage_daily.calls + 1, updated_at = :now
        WHERE llm_usage_daily.calls < :cap
        RETURNING calls;
        """
    )

    result = db.execute(stmt, {"day": today, "now": now, "cap": cap})
    row = result.fetchone()
    if row is None:
        db.rollback()
        raise BudgetExceeded(f"Daily LLM call budget of {cap} reached for {today}")

    calls = int(row[0])
    db.commit()
    return calls
