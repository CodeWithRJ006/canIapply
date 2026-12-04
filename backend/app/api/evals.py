from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import EvalRun

router = APIRouter(prefix="/evals", tags=["evals"])


class EvalRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    suite: str
    config: dict[str, Any]
    metrics: dict[str, Any]
    dataset_snapshot: dict[str, Any]
    git_sha: str
    created_at: str | None


class EvalRunDetailOut(EvalRunOut):
    details: Any | None = None


class MethodologyOut(BaseModel):
    content: str


def get_methodology_path() -> Path:
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    candidate = repo_root / "evals" / "METHODOLOGY.md"
    if candidate.exists():
        return candidate
    return Path(__file__).resolve().parent.parent / "evals" / "METHODOLOGY.md"


@router.get("/runs", response_model=list[EvalRunOut])
def list_eval_runs(
    suite: str | None = None,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(EvalRun).order_by(EvalRun.created_at.desc())
    if suite:
        stmt = stmt.where(EvalRun.suite == suite)

    runs = db.execute(stmt).scalars().all()
    return [
        {
            "id": r.id,
            "suite": r.suite,
            "config": r.config,
            "metrics": r.metrics,
            "dataset_snapshot": r.dataset_snapshot,
            "git_sha": r.git_sha,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in runs
    ]


@router.get("/runs/{id}", response_model=EvalRunDetailOut)
def get_eval_run(
    id: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run = db.get(EvalRun, id)
    if not run:
        raise HTTPException(status_code=404, detail="Eval run not found")

    return {
        "id": run.id,
        "suite": run.suite,
        "config": run.config,
        "metrics": run.metrics,
        "details": run.details,
        "dataset_snapshot": run.dataset_snapshot,
        "git_sha": run.git_sha,
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }


@router.get("/methodology", response_model=MethodologyOut)
def get_methodology() -> dict[str, Any]:
    path = get_methodology_path()
    content = ""
    if path.exists():
        content = path.read_text(encoding="utf-8")
    else:
        content = "# CanIApply Evaluation Methodology\n\nMethodology details pending."

    return {
        "content": content,
    }
