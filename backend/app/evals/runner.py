import datetime
import hashlib
import json
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import EvalRun, Job, JobEmbedding, JobFacts, JobStatus


def compute_dataset_snapshot(db: Session) -> dict[str, Any]:
    """Computes dataset snapshot (open jobs, facts, embeddings, sorted sha256 digest)."""
    # 1. Open jobs count
    open_jobs = (
        db.execute(select(func.count(Job.id)).where(Job.status == JobStatus.open)).scalar_one() or 0
    )

    # 2. Facts count for open jobs
    facts_count = (
        db.execute(
            select(func.count(JobFacts.job_id))
            .join(Job, Job.id == JobFacts.job_id)
            .where(Job.status == JobStatus.open)
        ).scalar_one()
        or 0
    )

    # 3. Embeddings count for open jobs
    embeddings_count = (
        db.execute(
            select(func.count(JobEmbedding.job_id))
            .join(Job, Job.id == JobEmbedding.job_id)
            .where(Job.status == JobStatus.open)
        ).scalar_one()
        or 0
    )

    # 4. SHA-256 over sorted (job_id, content_hash)
    rows = db.execute(
        select(Job.id, Job.content_hash).where(Job.status == JobStatus.open).order_by(Job.id.asc())
    ).fetchall()

    hasher = hashlib.sha256()
    for row in rows:
        j_id = row[0]
        c_hash = row[1] or ""
        hasher.update(f"{j_id}:{c_hash}\n".encode())

    sha256_digest = hasher.hexdigest()

    return {
        "open_jobs": open_jobs,
        "facts": facts_count,
        "embeddings": embeddings_count,
        "sha256": sha256_digest,
    }


def record_eval_run(
    db: Session,
    suite: str,
    config: dict[str, Any],
    metrics: dict[str, Any],
    details: Any,
    notes: str = "",
) -> tuple[EvalRun, Path]:
    """Writes an eval_runs row AND evals/results/{suite}-{UTC timestamp}.json."""
    snapshot = compute_dataset_snapshot(db)
    now_utc = datetime.datetime.now(datetime.UTC)
    timestamp_str = now_utc.strftime("%Y%m%dT%H%M%SZ")

    eval_run = EvalRun(
        suite=suite,
        config=config,
        metrics=metrics,
        details=details if isinstance(details, (dict, list)) else {"details": details},
        dataset_snapshot=snapshot,
        git_sha=settings.GIT_SHA,
        created_at=now_utc,
    )
    db.add(eval_run)
    db.commit()
    db.refresh(eval_run)

    # Resolve repo root directory (caniapply/)
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    results_dir = repo_root / "evals" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    result_file = results_dir / f"{suite}-{timestamp_str}.json"
    result_payload = {
        "id": eval_run.id,
        "suite": suite,
        "config": config,
        "dataset_snapshot": snapshot,
        "git_sha": settings.GIT_SHA,
        "metrics": metrics,
        "details": details,
        "notes": notes,
        "created_at": now_utc.isoformat(),
    }
    result_file.write_text(json.dumps(result_payload, indent=2), encoding="utf-8")

    return eval_run, result_file
