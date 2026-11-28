import json
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.evals.metrics import accuracy
from app.evals.runner import record_eval_run
from app.extract.pipeline import CITY_ALIAS_MAP
from app.models import Company, EmploymentType, Job, JobFacts, JobStatus

console = Console()


def get_extraction_data_path() -> Path:
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    data_dir = repo_root / "evals" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "extraction_labels.jsonl"


def normalize_eval_city(city: str | None) -> str | None:
    if not city:
        return None
    c = city.strip().lower()
    return CITY_ALIAS_MAP.get(c, city.strip())


def run_extraction_eval(
    db: Session,
    config: dict[str, Any] | None = None,
) -> Any:
    """Evaluates job_facts against committed ground truth in extraction_labels.jsonl."""
    eval_config = config or {"suite": "extraction"}
    labels_file = get_extraction_data_path()

    labeled_rows: list[dict[str, Any]] = []
    if labels_file.exists():
        with open(labels_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    labeled_rows.append(json.loads(line))

    true_city: list[str | None] = []
    pred_city: list[str | None] = []

    true_remote: list[bool | None] = []
    pred_remote: list[bool | None] = []

    true_emp: list[str | None] = []
    pred_emp: list[str | None] = []

    true_gmin: list[int | None] = []
    pred_gmin: list[int | None] = []

    true_gmax: list[int | None] = []
    pred_gmax: list[int | None] = []

    confusion_matrix: dict[str, dict[str, int]] = {
        e.value: {e2.value: 0 for e2 in EmploymentType} for e in EmploymentType
    }

    per_item_details: list[dict[str, Any]] = []

    for item in labeled_rows:
        source = item.get("source")
        source_job_id = str(item.get("source_job_id"))

        job_row = db.execute(
            select(Job, JobFacts)
            .outerjoin(JobFacts, Job.id == JobFacts.job_id)
            .where(Job.source == source, Job.source_job_id == source_job_id)
        ).first()

        if not job_row:
            continue

        job, facts = job_row
        p_city = normalize_eval_city(facts.city) if facts else None
        t_city = normalize_eval_city(item.get("city"))
        true_city.append(t_city)
        pred_city.append(p_city)

        p_remote = facts.is_remote if facts else None
        t_remote = item.get("is_remote")
        true_remote.append(t_remote)
        pred_remote.append(p_remote)

        p_emp = facts.employment_type.value if facts and facts.employment_type else "unknown"
        t_emp = item.get("employment_type") or "unknown"
        true_emp.append(t_emp)
        pred_emp.append(p_emp)

        if t_emp in confusion_matrix and p_emp in confusion_matrix[t_emp]:
            confusion_matrix[t_emp][p_emp] += 1

        p_gmin = facts.grad_year_min if facts else None
        t_gmin = item.get("grad_year_min")
        true_gmin.append(t_gmin)
        pred_gmin.append(p_gmin)

        p_gmax = facts.grad_year_max if facts else None
        t_gmax = item.get("grad_year_max")
        true_gmax.append(t_gmax)
        pred_gmax.append(p_gmax)

        per_item_details.append(
            {
                "source": source,
                "source_job_id": source_job_id,
                "title": job.title,
                "true": {
                    "city": t_city,
                    "is_remote": t_remote,
                    "employment_type": t_emp,
                    "grad_year_min": t_gmin,
                    "grad_year_max": t_gmax,
                },
                "pred": {
                    "city": p_city,
                    "is_remote": p_remote,
                    "employment_type": p_emp,
                    "grad_year_min": p_gmin,
                    "grad_year_max": p_gmax,
                },
            }
        )

    # Calculate per-field accuracy
    acc_city = accuracy(true_city, pred_city)
    acc_remote = accuracy(true_remote, pred_remote)
    acc_emp = accuracy(true_emp, pred_emp)
    acc_gmin = accuracy(true_gmin, pred_gmin)
    acc_gmax = accuracy(true_gmax, pred_gmax)
    overall_acc = (acc_city + acc_remote + acc_emp + acc_gmin + acc_gmax) / 5.0

    # Coverage across all open jobs in DB
    total_open_facts = (
        db.execute(
            select(func.count(JobFacts.job_id))
            .join(Job, Job.id == JobFacts.job_id)
            .where(Job.status == JobStatus.open)
        ).scalar_one()
        or 1
    )

    non_null_city = (
        db.execute(
            select(func.count(JobFacts.job_id))
            .join(Job, Job.id == JobFacts.job_id)
            .where(Job.status == JobStatus.open, JobFacts.city.isnot(None))
        ).scalar_one()
        or 0
    )

    non_null_remote = (
        db.execute(
            select(func.count(JobFacts.job_id))
            .join(Job, Job.id == JobFacts.job_id)
            .where(Job.status == JobStatus.open, JobFacts.is_remote.isnot(None))
        ).scalar_one()
        or 0
    )

    non_null_grad = (
        db.execute(
            select(func.count(JobFacts.job_id))
            .join(Job, Job.id == JobFacts.job_id)
            .where(
                Job.status == JobStatus.open,
                (JobFacts.grad_year_min.isnot(None) | JobFacts.grad_year_max.isnot(None)),
            )
        ).scalar_one()
        or 0
    )

    known_emp = (
        db.execute(
            select(func.count(JobFacts.job_id))
            .join(Job, Job.id == JobFacts.job_id)
            .where(
                Job.status == JobStatus.open,
                JobFacts.employment_type != EmploymentType.unknown,
            )
        ).scalar_one()
        or 0
    )

    coverage = {
        "city_coverage": round(non_null_city / total_open_facts, 4),
        "is_remote_coverage": round(non_null_remote / total_open_facts, 4),
        "grad_year_coverage": round(non_null_grad / total_open_facts, 4),
        "employment_type_coverage": round(known_emp / total_open_facts, 4),
    }

    metrics = {
        "n_labeled": len(labeled_rows),
        "overall_accuracy": round(overall_acc, 4),
        "accuracy_city": round(acc_city, 4),
        "accuracy_is_remote": round(acc_remote, 4),
        "accuracy_employment_type": round(acc_emp, 4),
        "accuracy_grad_year_min": round(acc_gmin, 4),
        "accuracy_grad_year_max": round(acc_gmax, 4),
        "coverage": coverage,
        "employment_type_confusion_matrix": confusion_matrix,
    }

    notes = (
        "Extraction suite compares LLM-extracted job_facts against committed hand labels. "
        "Coverage measures non-null attribute rates across all open jobs."
    )

    eval_run, result_file = record_eval_run(
        db=db,
        suite="extraction",
        config=eval_config,
        metrics=metrics,
        details=per_item_details,
        notes=notes,
    )

    # Print summary table
    table = Table(title="Extraction Evaluation Results")
    table.add_column("Field", style="cyan")
    table.add_column("Accuracy", style="green")
    table.add_column("Coverage", style="magenta")

    table.add_row("City", f"{metrics['accuracy_city']:.1%}", f"{coverage['city_coverage']:.1%}")
    table.add_row(
        "Remote",
        f"{metrics['accuracy_is_remote']:.1%}",
        f"{coverage['is_remote_coverage']:.1%}",
    )
    table.add_row(
        "Employment Type",
        f"{metrics['accuracy_employment_type']:.1%}",
        f"{coverage['employment_type_coverage']:.1%}",
    )
    table.add_row(
        "Grad Year Min",
        f"{metrics['accuracy_grad_year_min']:.1%}",
        f"{coverage['grad_year_coverage']:.1%}",
    )
    table.add_row("Grad Year Max", f"{metrics['accuracy_grad_year_max']:.1%}", "-")
    table.add_row("OVERALL", f"{metrics['overall_accuracy']:.1%}", "-")
    console.print(table)

    return eval_run, result_file


def run_extraction_labeller(
    db: Session,
    n: int = 50,
    interactive: bool = True,
) -> int:
    """Stratified sampling across companies to create or extend extraction_labels.jsonl."""
    labels_file = get_extraction_data_path()

    existing_keys: set[tuple[str, str]] = set()
    if labels_file.exists():
        with open(labels_file, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    d = json.loads(line)
                    existing_keys.add((d.get("source", ""), str(d.get("source_job_id", ""))))

    # Stratified sample across companies
    companies = db.execute(select(Company)).scalars().all()
    if not companies:
        console.print("[red]No companies found in database.[/red]")
        return 0

    per_company = max(1, n // len(companies))
    candidates: list[Job] = []

    for comp in companies:
        jobs = (
            db.execute(
                select(Job)
                .where(Job.company_id == comp.id, Job.status == JobStatus.open)
                .order_by(Job.id.asc())
                .limit(per_company * 2)
            )
            .scalars()
            .all()
        )

        for j in jobs:
            if (j.source, j.source_job_id) not in existing_keys:
                candidates.append(j)
                if len(candidates) >= n:
                    break
        if len(candidates) >= n:
            break

    labeled_count = 0
    with open(labels_file, "a", encoding="utf-8") as f:
        for job in candidates[:n]:
            console.print(f"\n[bold cyan]--- Job {job.id} | {job.title} ---[/bold cyan]")
            console.print(f"Location Raw: {job.location_raw}")
            console.print(f"Description snippet: {job.description_text[:300]}")

            if interactive:
                city = input("City (or enter for null): ").strip() or None
                remote_str = input("Is Remote? [y/n/enter for null]: ").strip().lower()
                is_remote = True if remote_str == "y" else (False if remote_str == "n" else None)
                emp_type = (
                    input("Employment type [full_time/internship/contract/unknown]: ").strip()
                    or "unknown"
                )
                gmin_str = input("Grad year min (or enter for null): ").strip()
                gmin = int(gmin_str) if gmin_str.isdigit() else None
                gmax_str = input("Grad year max (or enter for null): ").strip()
                gmax = int(gmax_str) if gmax_str.isdigit() else None
            else:
                # Automatic/fixture default fallback
                city = job.location_raw
                is_remote = False
                emp_type = "full_time"
                gmin = None
                gmax = None

            row = {
                "source": job.source,
                "source_job_id": job.source_job_id,
                "city": city,
                "is_remote": is_remote,
                "employment_type": emp_type,
                "grad_year_min": gmin,
                "grad_year_max": gmax,
            }
            f.write(json.dumps(row) + "\n")
            f.flush()
            labeled_count += 1

    msg = f"Successfully labeled and appended {labeled_count} items to {labels_file}"
    console.print(f"[green]{msg}[/green]")
    return labeled_count
