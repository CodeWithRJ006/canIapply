import datetime
from collections import Counter
from typing import Annotated

import httpx
import typer
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn
from rich.table import Table
from sqlalchemy import func, select

from app.db import SessionLocal
from app.embeddings import get_embedder
from app.evals.constraint_flip import (
    freeze_flip_sample,
    run_constraint_flip_eval,
    run_location_labeller,
)
from app.evals.extraction import run_extraction_eval, run_extraction_labeller
from app.evals.fit import run_fit_eval
from app.evals.relevance import run_judgments_labeller, run_relevance_eval
from app.extract.pipeline import extract_job_facts
from app.extract.prompts import PROMPT_VERSION
from app.ingest.client import DEFAULT_USER_AGENT
from app.ingest.engine import IngestionEngine, load_companies
from app.llm.client import get_llm
from app.models import EmploymentType, Job, JobEmbedding, JobFacts, JobStatus

cli_app = typer.Typer(help="CanIApply CLI commands")
console = Console()


@cli_app.command(name="ingest")
def ingest(
    company: Annotated[
        str | None, typer.Option("--company", help="Specific company name to ingest")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Simulate ingest without modifying database")
    ] = False,
) -> None:
    """Ingest job postings from configured Greenhouse and Lever boards."""
    all_companies = load_companies()
    if not all_companies:
        console.print("[red]No companies found in config/companies.yaml[/red]")
        raise typer.Exit(code=1)

    if company:
        companies = [c for c in all_companies if c.name.lower() == company.lower()]
        if not companies:
            console.print(f"[red]Company '{company}' not found in configuration.[/red]")
            raise typer.Exit(code=1)
    else:
        companies = all_companies

    console.print(
        f"[cyan]Starting ingestion for {len(companies)} company/companies"
        f"{' (DRY RUN)' if dry_run else ''}...[/cyan]"
    )

    db = SessionLocal()
    try:
        engine = IngestionEngine()
        summary = engine.run(db=db, companies=companies, dry_run=dry_run)

        # Print rich summary table
        table = Table(title="Ingestion Summary")
        table.add_column("Metric", style="cyan", no_wrap=True)
        table.add_column("Value", style="magenta")

        table.add_row("Companies Successful", str(summary.companies_ok))
        table.add_row("Companies Failed", str(summary.companies_failed))
        table.add_row("New Jobs", str(summary.jobs_new))
        table.add_row("Updated Jobs", str(summary.jobs_updated))
        table.add_row("Expired Jobs", str(summary.jobs_expired))

        duration = (
            (summary.finished_at - summary.started_at).total_seconds() if summary.finished_at else 0
        )
        table.add_row("Duration (seconds)", f"{duration:.2f}")

        console.print(table)

        if summary.errors:
            console.print("[red]Company Errors:[/red]")
            for token, err in summary.errors.items():
                console.print(f"  - [bold]{token}[/bold]: {err}")
    finally:
        db.close()


@cli_app.command(name="validate-companies")
def validate_companies() -> None:
    """Hits each board token and lists failing tokens with status codes."""
    companies = load_companies()
    if not companies:
        console.print("[red]No companies found in config/companies.yaml[/red]")
        raise typer.Exit(code=1)

    table = Table(title="Company Board Token Validation")
    table.add_column("Company", style="cyan")
    table.add_column("Source", style="blue")
    table.add_column("Token", style="white")
    table.add_column("Status", style="magenta")
    table.add_column("Result", style="green")

    with httpx.Client(timeout=10.0, headers={"User-Agent": DEFAULT_USER_AGENT}) as client:
        for comp in companies:
            if comp.source == "greenhouse":
                url = f"https://boards-api.greenhouse.io/v1/boards/{comp.token}/jobs?content=false"
            elif comp.source == "lever":
                url = f"https://api.lever.co/v0/postings/{comp.token}?mode=json"
            else:
                table.add_row(comp.name, comp.source, comp.token, "ERR", "[red]Unsupported[/red]")
                continue

            try:
                resp = client.get(url)
                status_code = resp.status_code
                if status_code == 200:
                    table.add_row(
                        comp.name, comp.source, comp.token, str(status_code), "[green]OK[/green]"
                    )
                else:
                    table.add_row(
                        comp.name, comp.source, comp.token, str(status_code), "[red]FAIL[/red]"
                    )
            except Exception as exc:
                table.add_row(comp.name, comp.source, comp.token, "ERR", f"[red]{exc}[/red]")

    console.print(table)


@cli_app.command(name="index-stats")
def index_stats() -> None:
    """Prints open jobs count and the top cities by count from location_raw."""
    db = SessionLocal()
    try:
        total_open = (
            db.execute(select(func.count(Job.id)).where(Job.status == JobStatus.open)).scalar() or 0
        )

        console.print(
            f"[bold cyan]Total Open Jobs:[/bold cyan] [bold green]{total_open}[/bold green]\n"
        )

        # Fetch location_raw of open jobs
        locations = (
            db.execute(select(Job.location_raw).where(Job.status == JobStatus.open)).scalars().all()
        )

        city_counter: Counter[str] = Counter()
        for loc in locations:
            if not loc:
                continue
            # location_raw can contain multiple cities separated by semicolon or comma
            parts = [p.strip() for p in loc.split(";")]
            for part in parts:
                if part:
                    city_counter[part] += 1

        table = Table(title="Top Cities by Open Job Count (from location_raw)")
        table.add_column("City / Location", style="cyan")
        table.add_column("Open Jobs", style="green")

        for loc, count in city_counter.most_common(20):
            table.add_row(loc, str(count))

        console.print(table)

        # Gate G1 check: cities with >= 10 open jobs
        g1_cities = [(loc, c) for loc, c in city_counter.items() if c >= 10]
        if g1_cities:
            count_len = len(g1_cities)
            console.print(
                f"\n[bold yellow]Gate G1 Check - Cities with >= 10 open jobs "
                f"({count_len}):[/bold yellow]"
            )
            for loc, count in sorted(g1_cities, key=lambda x: x[1], reverse=True):
                console.print(f"  • {loc}: {count}")
        else:
            console.print(
                "\n[yellow]Gate G1 Check: No cities currently have >= 10 open jobs.[/yellow]"
            )

    finally:
        db.close()


@cli_app.command(name="embed")
def embed() -> None:
    """Embeds open jobs with no embedding or a stale content_hash."""
    embedder = get_embedder()
    db = SessionLocal()
    try:
        # Find open jobs that either have no embedding or embedding content_hash != job content_hash
        stmt = (
            select(Job)
            .outerjoin(JobEmbedding, Job.id == JobEmbedding.job_id)
            .where(
                Job.status == JobStatus.open,
                (JobEmbedding.job_id.is_(None)) | (JobEmbedding.content_hash != Job.content_hash),
            )
            .order_by(Job.id)
        )
        jobs_to_embed = list(db.execute(stmt).scalars().all())

        if not jobs_to_embed:
            console.print("[green]All open jobs are already embedded and up-to-date.[/green]")
            return

        total = len(jobs_to_embed)
        console.print(f"[cyan]Found {total} open jobs requiring embeddings...[/cyan]")

        batch_size = 32
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("[green]Embedding jobs...", total=total)

            for i in range(0, total, batch_size):
                batch_jobs = jobs_to_embed[i : i + batch_size]
                # job text = title + newline + first 2000 chars of description
                texts = [f"{job.title}\n{job.description_text[:2000]}" for job in batch_jobs]
                vectors = embedder.embed(texts)

                now = datetime.datetime.now(datetime.UTC)
                for job, vec in zip(batch_jobs, vectors, strict=True):
                    existing_emb = db.get(JobEmbedding, job.id)
                    if existing_emb is None:
                        new_emb = JobEmbedding(
                            job_id=job.id,
                            model="BAAI/bge-small-en-v1.5",
                            embedding=vec,
                            content_hash=job.content_hash,
                            created_at=now,
                        )
                        db.add(new_emb)
                    else:
                        existing_emb.embedding = vec
                        existing_emb.content_hash = job.content_hash
                        existing_emb.created_at = now

                db.commit()
                progress.advance(task, advance=len(batch_jobs))

        console.print(f"[bold green]Successfully embedded {total} jobs.[/bold green]")
    finally:
        db.close()


@cli_app.command(name="extract")
def extract(
    limit: Annotated[
        int | None, typer.Option("--limit", help="Maximum number of jobs to extract")
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Force re-extraction of all jobs")] = False,
) -> None:
    """Extracts structured job facts for open jobs with missing or stale facts."""
    llm = get_llm()
    db = SessionLocal()
    try:
        # Find open jobs with no facts or stale content_hash (or all if force)
        stmt = (
            select(Job)
            .outerjoin(JobFacts, Job.id == JobFacts.job_id)
            .where(Job.status == JobStatus.open)
        )
        if not force:
            stmt = stmt.where(
                (JobFacts.job_id.is_(None)) | (JobFacts.content_hash != Job.content_hash)
            )
        stmt = stmt.order_by(Job.id)
        if limit is not None:
            stmt = stmt.limit(limit)

        jobs_to_extract = list(db.execute(stmt).scalars().all())
        if not jobs_to_extract:
            console.print("[green]All open jobs already have up-to-date facts extracted.[/green]")
            return

        total = len(jobs_to_extract)
        console.print(f"[cyan]Extracting facts for {total} jobs...[/cyan]")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("[green]Extracting facts...", total=total)

            for job in jobs_to_extract:
                facts_out, failures = extract_job_facts(
                    llm=llm,
                    title=job.title,
                    location_raw=job.location_raw,
                    description_text=job.description_text,
                )

                now = datetime.datetime.now(datetime.UTC)
                emp_type_str = facts_out.employment_type or "unknown"
                emp_type_enum = EmploymentType(emp_type_str)

                existing_facts = db.get(JobFacts, job.id)
                if existing_facts is None:
                    new_facts = JobFacts(
                        job_id=job.id,
                        city=facts_out.city,
                        country=facts_out.country,
                        is_remote=facts_out.is_remote,
                        employment_type=emp_type_enum,
                        grad_year_min=facts_out.grad_year_min,
                        grad_year_max=facts_out.grad_year_max,
                        degree_requirements=facts_out.degree_requirements,
                        stipend_text=facts_out.stipend_text,
                        evidence=facts_out.evidence,
                        confidence=facts_out.confidence,
                        evidence_failures=failures if failures else None,
                        model=getattr(llm, "model", "default"),
                        prompt_version=PROMPT_VERSION,
                        content_hash=job.content_hash,
                        extracted_at=now,
                    )
                    db.add(new_facts)
                else:
                    existing_facts.city = facts_out.city
                    existing_facts.country = facts_out.country
                    existing_facts.is_remote = facts_out.is_remote
                    existing_facts.employment_type = emp_type_enum
                    existing_facts.grad_year_min = facts_out.grad_year_min
                    existing_facts.grad_year_max = facts_out.grad_year_max
                    existing_facts.degree_requirements = facts_out.degree_requirements
                    existing_facts.stipend_text = facts_out.stipend_text
                    existing_facts.evidence = facts_out.evidence
                    existing_facts.confidence = facts_out.confidence
                    existing_facts.evidence_failures = failures if failures else None
                    existing_facts.model = getattr(llm, "model", "default")
                    existing_facts.prompt_version = PROMPT_VERSION
                    existing_facts.content_hash = job.content_hash
                    existing_facts.extracted_at = now

                db.commit()
                progress.advance(task, advance=1)

        console.print(f"[bold green]Successfully extracted facts for {total} jobs.[/bold green]")
    finally:
        db.close()


eval_app = typer.Typer(help="Run evaluation suites")
label_app = typer.Typer(help="Run data labelling tools")


@eval_app.command("extraction")
def eval_extraction() -> None:
    """Run extraction evaluation suite."""
    db = SessionLocal()
    try:
        run_extraction_eval(db)
    finally:
        db.close()


@eval_app.command("constraint-flip")
def eval_constraint_flip() -> None:
    """Run constraint-flip evaluation suite."""
    db = SessionLocal()
    try:
        run_constraint_flip_eval(db)
    finally:
        db.close()


@eval_app.command("flip-sample")
def eval_flip_sample(
    n: Annotated[int, typer.Option("--n", help="Number of sample jobs to freeze")] = 60,
) -> None:
    """Freeze a seeded sample of open jobs with non-null city."""
    db = SessionLocal()
    try:
        freeze_flip_sample(db, n=n)
    finally:
        db.close()


@eval_app.command("relevance")
def eval_relevance() -> None:
    """Run pooled relevance evaluation suite."""
    db = SessionLocal()
    try:
        run_relevance_eval(db)
    finally:
        db.close()


@eval_app.command("fit")
def eval_fit() -> None:
    """Run fit check evaluation suite."""
    db = SessionLocal()
    try:
        run_fit_eval(db)
    finally:
        db.close()


@eval_app.command("all")
def eval_all() -> None:
    """Run all evaluation suites sequentially."""
    db = SessionLocal()
    try:
        console.print("[bold cyan]=== 1. Extraction Suite ===[/bold cyan]")
        run_extraction_eval(db)
        console.print("\n[bold cyan]=== 2. Constraint-Flip Suite ===[/bold cyan]")
        run_constraint_flip_eval(db)
        console.print("\n[bold cyan]=== 3. Relevance Suite ===[/bold cyan]")
        run_relevance_eval(db)
        console.print("\n[bold cyan]=== 4. Fit Suite ===[/bold cyan]")
        run_fit_eval(db)
    finally:
        db.close()


@label_app.command("extraction")
def label_extraction(
    n: Annotated[int, typer.Option("--n", help="Number of jobs to label")] = 50,
) -> None:
    """Stratified extraction labeller across companies."""
    db = SessionLocal()
    try:
        run_extraction_labeller(db, n=n, interactive=True)
    finally:
        db.close()


@label_app.command("locations")
def label_locations(
    n: Annotated[int, typer.Option("--n", help="Number of locations to label")] = 50,
) -> None:
    """Hand-label locations for independent ground truth."""
    db = SessionLocal()
    try:
        run_location_labeller(db, n=n, interactive=True)
    finally:
        db.close()


@label_app.command("judgments")
def label_judgments(
    n: Annotated[int, typer.Option("--n", help="Number of judgments to label")] = 30,
) -> None:
    """Stratified blind human judgments labeller."""
    db = SessionLocal()
    try:
        run_judgments_labeller(db, n=n, interactive=True)
    finally:
        db.close()


cli_app.add_typer(eval_app, name="eval")
cli_app.add_typer(label_app, name="label")


if __name__ == "__main__":
    cli_app()
