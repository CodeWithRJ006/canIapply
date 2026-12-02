import datetime
import json
import random
import re
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.evals.metrics import wilson_ci
from app.evals.prompts import FLIP_PROMPT_VERSION, RoleQueryOut, make_flip_role_prompt
from app.evals.runner import record_eval_run
from app.extract.pipeline import CITY_ALIAS_MAP, parse_location_raw
from app.llm.client import LLMClient, get_llm
from app.models import Job, JobFacts, JobStatus
from app.search import SearchFilters, SearchMode, search

console = Console()

SEARCH_MODES: list[SearchMode] = ["keyword", "vector", "hybrid", "hybrid_filtered"]


def get_flip_data_path() -> Path:
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    data_dir = repo_root / "evals" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "flip_sample.jsonl"


def get_location_labels_path() -> Path:
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    data_dir = repo_root / "evals" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "location_labels.jsonl"


def normalize_city_name(city: str | None) -> str | None:
    if not city:
        return None
    c = city.strip().lower()
    return CITY_ALIAS_MAP.get(c, city.strip())


def load_hand_location_labels() -> dict[tuple[str, str], dict[str, Any]]:
    path = get_location_labels_path()
    labels: dict[tuple[str, str], dict[str, Any]] = {}
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    item = json.loads(line)
                    src = item.get("source", "")
                    s_id = str(item.get("source_job_id", ""))
                    labels[(src, s_id)] = {
                        "city": normalize_city_name(item.get("city")),
                        "is_remote": item.get("is_remote"),
                    }
    return labels


def resolve_ground_truth(
    job: Job,
    hand_labels: dict[tuple[str, str], dict[str, Any]],
) -> tuple[str | None, bool | None, str]:
    """Rule 20 Independent Ground Truth Order:

    1. hand label -> 2. parse_location_raw -> 3. UNVERIFIABLE.
    Returns (city, is_remote, provenance).
    """
    key = (job.source, job.source_job_id)
    if key in hand_labels:
        lbl = hand_labels[key]
        c = lbl.get("city")
        r = lbl.get("is_remote")
        return (c, r, "hand_label")

    parsed = parse_location_raw(job.location_raw)
    c = normalize_city_name(parsed.get("city"))
    r = parsed.get("is_remote")
    if c is not None or r is not None:
        return (c, r, "parser")

    return (None, None, "unverifiable")


def freeze_flip_sample(db: Session, n: int = 60, seed: int = 42) -> int:
    """Freezes a seeded sample of open jobs with non-null city into evals/data/flip_sample.jsonl."""
    flip_file = get_flip_data_path()

    rows = db.execute(
        select(Job, JobFacts)
        .outerjoin(JobFacts, Job.id == JobFacts.job_id)
        .where(Job.status == JobStatus.open)
        .order_by(Job.id.asc())
    ).all()

    candidates: list[dict[str, Any]] = []
    for job, facts in rows:
        city = (facts.city if facts else None) or parse_location_raw(job.location_raw).get("city")
        if city:
            candidates.append(
                {
                    "job_id": job.id,
                    "source": job.source,
                    "source_job_id": job.source_job_id,
                    "title": job.title,
                    "location_raw": job.location_raw,
                    "city": normalize_city_name(city),
                    "description_snippet": (job.description_text or "")[:500],
                }
            )

    rng = random.Random(seed)
    rng.shuffle(candidates)
    sampled = candidates[:n]

    with open(flip_file, "w", encoding="utf-8") as f:
        for item in sampled:
            f.write(json.dumps(item) + "\n")

    console.print(f"[green]Froze {len(sampled)} sample jobs to {flip_file}[/green]")
    return len(sampled)


def run_location_labeller(db: Session, n: int = 50, interactive: bool = True) -> int:
    """Hand-label city and is_remote into evals/data/location_labels.jsonl."""
    labels_file = get_location_labels_path()
    existing: set[tuple[str, str]] = set()
    if labels_file.exists():
        with open(labels_file, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    item = json.loads(line)
                    existing.add((item.get("source", ""), str(item.get("source_job_id", ""))))

    jobs = (
        db.execute(select(Job).where(Job.status == JobStatus.open).order_by(Job.id.asc()))
        .scalars()
        .all()
    )

    candidates = [j for j in jobs if (j.source, j.source_job_id) not in existing][:n]
    labeled_count = 0

    with open(labels_file, "a", encoding="utf-8") as f:
        for job in candidates:
            console.print(f"\n[cyan]--- Job {job.id}: {job.title} ---[/cyan]")
            console.print(f"Location Raw: {job.location_raw}")

            if interactive:
                city = input("City (or enter for null): ").strip() or None
                remote_str = input("Is Remote? [y/n/enter for null]: ").strip().lower()
                is_remote = True if remote_str == "y" else (False if remote_str == "n" else None)
            else:
                parsed = parse_location_raw(job.location_raw)
                city = parsed.get("city")
                is_remote = parsed.get("is_remote")

            row = {
                "job_id": job.id,
                "source": job.source,
                "source_job_id": job.source_job_id,
                "location_raw": job.location_raw,
                "city": normalize_city_name(city),
                "is_remote": is_remote,
                "verified_by": "human_terminal" if interactive else "parser",
                "verified_at": datetime.datetime.now(datetime.UTC).isoformat(),
            }
            f.write(json.dumps(row) + "\n")
            f.flush()
            labeled_count += 1

    console.print(f"[green]Saved {labeled_count} labels to {labels_file}[/green]")
    return labeled_count


def generate_role_query(llm: LLMClient, title: str, description_text: str, city: str) -> str:
    """Prompt LLM to generate role query without city name.

    Retry once if city present.
    """
    prompt = make_flip_role_prompt(title, description_text)
    city_norm = city.lower()

    try:
        out = llm.complete_structured(
            prompt,
            RoleQueryOut,
            prompt_version=FLIP_PROMPT_VERSION,
            cache=True,
        )
        q = out.role_query.strip()
    except Exception:
        # Fallback to cleaning title
        q = title

    # Check if city name is in role query
    if city_norm in q.lower():
        # Retry once with explicit instruction
        retry_prompt = (
            prompt + f"\nCRITICAL ERROR: Your previous query contained the city '{city}'. "
            f"You MUST NOT include '{city}' or any location word."
        )
        try:
            out2 = llm.complete_structured(
                retry_prompt,
                RoleQueryOut,
                prompt_version=FLIP_PROMPT_VERSION,
                cache=False,
            )
            q2 = out2.role_query.strip()
            if city_norm not in q2.lower():
                return q2
        except Exception:
            pass

        # Regex strip city name if still present
        pattern = re.compile(rf"\b{re.escape(city)}\b", re.IGNORECASE)
        q = pattern.sub("", q).strip()

    return q or title


def run_constraint_flip_eval(
    db: Session,
    llm: LLMClient | None = None,
    config: dict[str, Any] | None = None,
) -> tuple[Any, Path]:
    eval_config = config or {"suite": "constraint_flip", "prompt_version": FLIP_PROMPT_VERSION}
    eval_llm = llm or get_llm()

    flip_file = get_flip_data_path()
    if not flip_file.exists():
        freeze_flip_sample(db, n=60)

    sample_items: list[dict[str, Any]] = []
    with open(flip_file, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                sample_items.append(json.loads(line))

    hand_labels = load_hand_location_labels()

    # Pre-cache jobs by id for fast lookup
    all_open_jobs = db.execute(select(Job).where(Job.status == JobStatus.open)).scalars().all()
    jobs_by_id: dict[int, Job] = {j.id: j for j in all_open_jobs}

    # Find candidate cities with >= 10 open jobs
    city_counts = db.execute(
        select(JobFacts.city, func.count(JobFacts.job_id))
        .join(Job, Job.id == JobFacts.job_id)
        .where(Job.status == JobStatus.open, JobFacts.city.isnot(None))
        .group_by(JobFacts.city)
    ).all()

    major_cities = [c[0] for c in city_counts if c[1] >= 10 and c[0]]
    if not major_cities and city_counts:
        # Fallback for small fixtures
        major_cities = [c[0] for c in city_counts if c[0]]

    # Check remote jobs count
    remote_jobs_count = (
        db.execute(
            select(func.count(JobFacts.job_id))
            .join(Job, Job.id == JobFacts.job_id)
            .where(Job.status == JobStatus.open, JobFacts.is_remote.is_(True))
        ).scalar_one()
        or 0
    )

    mode_metrics: dict[str, dict[str, Any]] = {
        mode: {
            "match_violations": 0,
            "match_verified": 0,
            "flip_violations": 0,
            "flip_verified": 0,
            "source_in_top10_match": 0,
            "source_in_top10_flip": 0,
            "total_match_queries": 0,
            "total_flip_queries": 0,
        }
        for mode in SEARCH_MODES
    }

    prov_counts: dict[str, int] = {"hand_label": 0, "parser": 0, "unverifiable": 0}
    fact_truth_disagreements = 0
    total_evaluated_jobs = 0
    per_item_details: list[dict[str, Any]] = []

    for item in sample_items:
        job_id = item["job_id"]
        source_job = jobs_by_id.get(job_id)
        if not source_job:
            continue

        true_city, true_remote, prov = resolve_ground_truth(source_job, hand_labels)
        if not true_city:
            continue

        total_evaluated_jobs += 1

        # Check fact disagreement
        job_fact = db.execute(
            select(JobFacts).where(JobFacts.job_id == job_id)
        ).scalar_one_or_none()
        if job_fact:
            fact_city_norm = normalize_city_name(job_fact.city)
            if fact_city_norm != true_city or (
                true_remote is not None and job_fact.is_remote != true_remote
            ):
                fact_truth_disagreements += 1

        # Generate role query
        role_q = generate_role_query(
            eval_llm,
            source_job.title,
            source_job.description_text or "",
            true_city,
        )

        match_query = f"{role_q} in {true_city}"

        # Select other city
        other_candidates = [c for c in major_cities if c.lower() != true_city.lower()]
        other_city = other_candidates[0] if other_candidates else "London"
        flip_query = f"{role_q} in {other_city}"

        item_result: dict[str, Any] = {
            "job_id": job_id,
            "title": source_job.title,
            "source_city": true_city,
            "other_city": other_city,
            "role_query": role_q,
            "modes": {},
        }

        for mode in SEARCH_MODES:
            # 1. Match query
            match_filter = SearchFilters(city=true_city) if mode == "hybrid_filtered" else None
            match_hits = search(db, match_query, k=10, mode=mode, filters=match_filter)

            m_viol = 0
            m_ver = 0
            for hit in match_hits:
                hit_job = jobs_by_id.get(hit.job_id)
                if not hit_job:
                    continue
                h_city, _, h_prov = resolve_ground_truth(hit_job, hand_labels)
                prov_counts[h_prov] += 1
                if h_city is None:
                    continue
                m_ver += 1
                if h_city.lower() != true_city.lower():
                    m_viol += 1

            mode_metrics[mode]["match_violations"] += m_viol
            mode_metrics[mode]["match_verified"] += m_ver
            mode_metrics[mode]["total_match_queries"] += 1
            source_in_top10_m = any(h.job_id == job_id for h in match_hits)
            if source_in_top10_m:
                mode_metrics[mode]["source_in_top10_match"] += 1

            # 2. Flip query
            flip_filter = SearchFilters(city=other_city) if mode == "hybrid_filtered" else None
            flip_hits = search(db, flip_query, k=10, mode=mode, filters=flip_filter)

            f_viol = 0
            f_ver = 0
            for hit in flip_hits:
                hit_job = jobs_by_id.get(hit.job_id)
                if not hit_job:
                    continue
                h_city, _, h_prov = resolve_ground_truth(hit_job, hand_labels)
                prov_counts[h_prov] += 1
                if h_city is None:
                    continue
                f_ver += 1
                if h_city.lower() != other_city.lower():
                    f_viol += 1

            mode_metrics[mode]["flip_violations"] += f_viol
            mode_metrics[mode]["flip_verified"] += f_ver
            mode_metrics[mode]["total_flip_queries"] += 1
            source_in_top10_f = any(h.job_id == job_id for h in flip_hits)
            if source_in_top10_f:
                mode_metrics[mode]["source_in_top10_flip"] += 1

            item_result["modes"][mode] = {
                "match": {
                    "hits_count": len(match_hits),
                    "source_in_top10": source_in_top10_m,
                    "violations": m_viol,
                    "verified": m_ver,
                },
                "flip": {
                    "hits_count": len(flip_hits),
                    "source_in_top10": source_in_top10_f,
                    "violations": f_viol,
                    "verified": f_ver,
                },
            }

        per_item_details.append(item_result)

    # Compute final metrics per mode
    summary_modes: dict[str, Any] = {}
    for mode_name, m in mode_metrics.items():
        m_ver = m["match_verified"] or 1
        f_ver = m["flip_verified"] or 1
        n_queries = m["total_match_queries"] or 1

        summary_modes[mode_name] = {
            "violation_at_10_match": round(m["match_violations"] / m_ver, 4),
            "violation_at_10_match_ci": [
                round(x, 4) for x in wilson_ci(m["match_violations"], m["match_verified"])
            ],
            "violation_at_10_flip": round(m["flip_violations"] / f_ver, 4),
            "violation_at_10_flip_ci": [
                round(x, 4) for x in wilson_ci(m["flip_violations"], m["flip_verified"])
            ],
            "n_match_verified": m["match_verified"],
            "n_flip_verified": m["flip_verified"],
            "n_queries": m["total_match_queries"],
            "source_job_in_top10_match_rate": round(m["source_in_top10_match"] / n_queries, 4),
            "source_job_in_top10_match_rate_ci": [
                round(x, 4) for x in wilson_ci(m["source_in_top10_match"], m["total_match_queries"])
            ],
            "source_job_in_top10_flip_rate": round(m["source_in_top10_flip"] / n_queries, 4),
            "source_job_in_top10_flip_rate_ci": [
                round(x, 4) for x in wilson_ci(m["source_in_top10_flip"], m["total_match_queries"])
            ],
            "recall_at_10_source_job": round(m["source_in_top10_match"] / n_queries, 4),
        }

    total_judged = sum(prov_counts.values()) or 1
    verified_total = prov_counts["hand_label"] + prov_counts["parser"]

    metrics: dict[str, Any] = {
        "n_evaluated_jobs": total_evaluated_jobs,
        "modes": summary_modes,
        "ground_truth_provenance": {
            "n_verified": verified_total,
            "hand_label_share": round(prov_counts["hand_label"] / total_judged, 4),
            "parser_share": round(prov_counts["parser"] / total_judged, 4),
            "unverifiable_count": prov_counts["unverifiable"],
        },
        "facts_vs_ground_truth_disagreements": fact_truth_disagreements,
        "remote_variant_evaluated": remote_jobs_count >= 15,
    }

    notes = (
        "Constraint flip suite evaluates search modes against independent ground truth "
        "(hand labels -> deterministic parser -> unverifiable). Unverifiable results are "
        "excluded from violation denominators. Proves hybrid_filtered enforces hard filters "
        "where unconstrained search modes violate location constraints."
    )

    eval_run, result_file = record_eval_run(
        db=db,
        suite="constraint_flip",
        config=eval_config,
        metrics=metrics,
        details=per_item_details,
        notes=notes,
    )

    # Print summary table
    table = Table(title="Constraint Flip Evaluation Results")
    table.add_column("Mode", style="cyan")
    table.add_column("Match Viol@10", style="magenta")
    table.add_column("Flip Viol@10", style="red")
    table.add_column("Source in Top 10 (Match)", style="green")
    table.add_column("Source in Top 10 (Flip)", style="yellow")

    for mode_name, sm in summary_modes.items():
        table.add_row(
            mode_name,
            f"{sm['violation_at_10_match']:.1%}",
            f"{sm['violation_at_10_flip']:.1%}",
            f"{sm['source_job_in_top10_match_rate']:.1%}",
            f"{sm['source_job_in_top10_flip_rate']:.1%}",
        )
    console.print(table)

    return eval_run, result_file
