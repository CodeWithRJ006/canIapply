from collections import Counter
from typing import Annotated

import httpx
import typer
from rich.console import Console
from rich.table import Table
from sqlalchemy import func, select

from app.db import SessionLocal
from app.ingest.client import DEFAULT_USER_AGENT
from app.ingest.engine import IngestionEngine, load_companies
from app.models import Job, JobStatus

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


if __name__ == "__main__":
    cli_app()
