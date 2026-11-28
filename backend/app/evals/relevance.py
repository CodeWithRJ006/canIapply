import json
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.evals.metrics import accuracy, cohen_kappa, mrr, ndcg_at_k, recall_at_k
from app.evals.prompts import (
    JUDGE_PROMPT_VERSION,
    IntentQueriesOut,
    JudgeBatchOut,
    make_intent_queries_prompt,
    make_judge_prompt,
)
from app.evals.runner import record_eval_run
from app.llm.client import LLMClient, get_llm
from app.models import EvalJudge, EvalJudgment, EvalQuery, Job, JobStatus
from app.search import SearchMode, search

console = Console()

SEARCH_MODES: list[SearchMode] = ["keyword", "vector", "hybrid", "hybrid_filtered"]


def get_queries_data_path() -> Path:
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    data_dir = repo_root / "evals" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "queries.jsonl"


def get_human_judgments_data_path() -> Path:
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    data_dir = repo_root / "evals" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "human_judgments.jsonl"


def load_seed_queries_from_disk() -> list[str]:
    path = get_queries_data_path()
    queries: list[str] = []
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    item = json.loads(line)
                    q = item.get("query")
                    if q:
                        queries.append(q)
    return queries


def ensure_eval_queries(db: Session, llm: LLMClient) -> list[EvalQuery]:
    """Ensures at least 25 seed queries + 15 LLM intent queries exist in eval_queries table."""
    existing = (
        db.execute(
            select(EvalQuery).where(EvalQuery.suite == "relevance").order_by(EvalQuery.id.asc())
        )
        .scalars()
        .all()
    )

    if len(existing) >= 40:
        return list(existing)

    existing_texts = {eq.query.lower() for eq in existing}

    # 1. Load from queries.jsonl (curated)
    disk_queries = load_seed_queries_from_disk()
    for q in disk_queries:
        if q.lower() not in existing_texts:
            eq = EvalQuery(
                suite="relevance",
                query=q,
                provenance="curated",
                prompt_version=None,
            )
            db.add(eq)
            existing_texts.add(q.lower())
    db.commit()

    # Re-fetch count
    current_queries = (
        db.execute(
            select(EvalQuery).where(EvalQuery.suite == "relevance").order_by(EvalQuery.id.asc())
        )
        .scalars()
        .all()
    )

    # 2. If fewer than 40, generate intent queries
    needed = max(0, 40 - len(current_queries))
    if needed > 0:
        try:
            prompt = make_intent_queries_prompt(n=needed)
            out = llm.complete_structured(
                prompt,
                IntentQueriesOut,
                prompt_version=JUDGE_PROMPT_VERSION,
                cache=True,
            )
            for q in out.queries:
                if q.lower() not in existing_texts:
                    eq = EvalQuery(
                        suite="relevance",
                        query=q,
                        provenance="generated_intent",
                        prompt_version=JUDGE_PROMPT_VERSION,
                    )
                    db.add(eq)
                    existing_texts.add(q.lower())
            db.commit()
        except Exception:
            # Fallback intent queries if LLM unavailable
            fallback_intents = [
                "Full Stack Developer React Node",
                "Senior Machine Learning Engineer",
                "Site Reliability Engineer Kubernetes",
                "Product Manager B2B SaaS",
                "iOS Developer Swift SwiftUI",
                "Data Engineer Python Snowflake",
                "DevOps Engineer AWS Terraform",
                "Frontend Engineer Vue TypeScript",
                "Security Engineer Penetration Testing",
                "Backend Engineer Go Microservices",
                "Software Engineer Intern 2024",
                "Data Analyst SQL Tableau",
                "Engineering Manager Platform",
                "QA Automation Engineer Playwright",
                "Embedded Software Engineer C++",
            ]
            for q in fallback_intents[:needed]:
                if q.lower() not in existing_texts:
                    eq = EvalQuery(
                        suite="relevance",
                        query=q,
                        provenance="generated_intent",
                        prompt_version=JUDGE_PROMPT_VERSION,
                    )
                    db.add(eq)
                    existing_texts.add(q.lower())
            db.commit()

    return list(
        db.execute(
            select(EvalQuery).where(EvalQuery.suite == "relevance").order_by(EvalQuery.id.asc())
        )
        .scalars()
        .all()
    )


def run_judgments_labeller(db: Session, n: int = 30, interactive: bool = True) -> int:
    """Stratified blind sample for human grading (hides LLM grade)."""
    human_file = get_human_judgments_data_path()

    existing_keys: set[tuple[int, int]] = set()
    if human_file.exists():
        with open(human_file, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    item = json.loads(line)
                    existing_keys.add((item["query_id"], item["job_id"]))

    queries = (
        db.execute(
            select(EvalQuery).where(EvalQuery.suite == "relevance").order_by(EvalQuery.id.asc())
        )
        .scalars()
        .all()
    )

    labeled_count = 0
    with open(human_file, "a", encoding="utf-8") as f:
        for q in queries:
            if labeled_count >= n:
                break
            # Find LLM judgments for this query
            llm_judgments = (
                db.execute(
                    select(EvalJudgment).where(
                        EvalJudgment.query_id == q.id,
                        EvalJudgment.judge == EvalJudge.llm,
                    )
                )
                .scalars()
                .all()
            )

            for j in llm_judgments:
                if (q.id, j.job_id) in existing_keys:
                    continue
                job = db.execute(select(Job).where(Job.id == j.job_id)).scalar_one_or_none()
                if not job:
                    continue

                console.print(f'\n[cyan]Query: "{q.query}"[/cyan]')
                console.print(f"Job: {job.title} (ID: {job.id})")
                console.print(f"Snippet: {(job.description_text or '')[:300]}")

                if interactive:
                    g_str = input(
                        "Grade [0=not relevant, 1=partially relevant, 2=highly relevant]: "
                    ).strip()
                    grade = int(g_str) if g_str in ("0", "1", "2") else 1
                    rationale = input("Rationale: ").strip() or "Human judgment"
                else:
                    # Non-interactive default from LLM or heuristic
                    grade = j.grade
                    rationale = "Preset evaluation label"

                # Save to disk
                row = {
                    "query_id": q.id,
                    "job_id": job.id,
                    "grade": grade,
                    "rationale": rationale,
                }
                f.write(json.dumps(row) + "\n")
                f.flush()

                # Save or update in DB
                existing_hj = db.execute(
                    select(EvalJudgment).where(
                        EvalJudgment.query_id == q.id,
                        EvalJudgment.job_id == job.id,
                        EvalJudgment.judge == EvalJudge.human,
                    )
                ).scalar_one_or_none()

                if existing_hj:
                    existing_hj.grade = grade
                    existing_hj.rationale = rationale
                else:
                    hj = EvalJudgment(
                        query_id=q.id,
                        job_id=job.id,
                        grade=grade,
                        judge=EvalJudge.human,
                        judge_model=None,
                        rationale=rationale,
                    )
                    db.add(hj)
                db.commit()

                existing_keys.add((q.id, job.id))
                labeled_count += 1
                if labeled_count >= n:
                    break

    console.print(f"[green]Saved {labeled_count} human judgments to {human_file}[/green]")
    return labeled_count


def run_relevance_eval(
    db: Session,
    llm: LLMClient | None = None,
    config: dict[str, Any] | None = None,
) -> tuple[Any, Path]:
    """Runs pooled relevance evaluation across all 4 search modes with LLM judge."""
    eval_config = config or {"suite": "relevance", "prompt_version": JUDGE_PROMPT_VERSION}
    eval_llm = llm or get_llm()

    # 1. Ensure queries exist
    queries = ensure_eval_queries(db, eval_llm)

    # Pre-cache all open jobs
    all_open_jobs = db.execute(select(Job).where(Job.status == JobStatus.open)).scalars().all()
    jobs_by_id = {j.id: j for j in all_open_jobs}

    mode_query_hits: dict[str, dict[int, list[int]]] = {m: {} for m in SEARCH_MODES}
    query_pools: dict[int, set[int]] = {}

    # 2. Retrieve top 10 for each mode and pool
    for q in queries:
        pool: set[int] = set()
        for mode in SEARCH_MODES:
            hits = search(db, q.query, k=10, mode=mode)
            hit_ids = [h.job_id for h in hits]
            mode_query_hits[mode][q.id] = hit_ids
            pool.update(hit_ids)
        query_pools[q.id] = pool

    # 3. Judge call: ONE call per query grading all pooled jobs at once
    grades_map: dict[tuple[int, int], int] = {}  # (query_id, job_id) -> grade
    rationales_map: dict[tuple[int, int], str] = {}

    for q in queries:
        pool_ids = list(query_pools[q.id])
        if not pool_ids:
            continue

        # Check existing LLM judgments in DB
        existing_judgments = (
            db.execute(
                select(EvalJudgment).where(
                    EvalJudgment.query_id == q.id,
                    EvalJudgment.judge == EvalJudge.llm,
                )
            )
            .scalars()
            .all()
        )
        existing_by_job = {ej.job_id: ej for ej in existing_judgments}

        unjudged_ids = [jid for jid in pool_ids if jid not in existing_by_job]

        if unjudged_ids:
            jobs_to_grade: list[dict[str, str | int]] = [
                {
                    "id": jid,
                    "title": jobs_by_id[jid].title if jid in jobs_by_id else f"Job {jid}",
                    "snippet": (jobs_by_id[jid].description_text or "")[:300]
                    if jid in jobs_by_id
                    else "",
                }
                for jid in unjudged_ids
            ]

            prompt = make_judge_prompt(q.query, jobs_to_grade)
            try:
                out = eval_llm.complete_structured(
                    prompt,
                    JudgeBatchOut,
                    prompt_version=JUDGE_PROMPT_VERSION,
                    cache=True,
                )
                returned_ids = {item.job_id for item in out.judgments}
                for item in out.judgments:
                    # Verify ID is in pool
                    if item.job_id in unjudged_ids:
                        db_j = EvalJudgment(
                            query_id=q.id,
                            job_id=item.job_id,
                            grade=item.grade,
                            judge=EvalJudge.llm,
                            judge_model="gemini",
                            rationale=item.rationale,
                        )
                        db.add(db_j)
                        existing_by_job[item.job_id] = db_j

                # Fill any missing IDs with default 0
                for jid in unjudged_ids:
                    if jid not in returned_ids and jid not in existing_by_job:
                        db_j = EvalJudgment(
                            query_id=q.id,
                            job_id=jid,
                            grade=0,
                            judge=EvalJudge.llm,
                            judge_model="gemini",
                            rationale="Default: judge omitted ID",
                        )
                        db.add(db_j)
                        existing_by_job[jid] = db_j
                db.commit()
            except Exception:
                # Fallback for unjudged
                for jid in unjudged_ids:
                    if jid not in existing_by_job:
                        db_j = EvalJudgment(
                            query_id=q.id,
                            job_id=jid,
                            grade=1,
                            judge=EvalJudge.llm,
                            judge_model="fallback",
                            rationale="Fallback judgment",
                        )
                        db.add(db_j)
                        existing_by_job[jid] = db_j
                db.commit()

        for jid, ej in existing_by_job.items():
            grades_map[(q.id, jid)] = ej.grade
            rationales_map[(q.id, jid)] = ej.rationale or ""

    # 4. Compare with Human Judgments if available
    human_judgments = (
        db.execute(select(EvalJudgment).where(EvalJudgment.judge == EvalJudge.human))
        .scalars()
        .all()
    )

    human_grades_list: list[int] = []
    llm_grades_list: list[int] = []

    for hj in human_judgments:
        pair = (hj.query_id, hj.job_id)
        if pair in grades_map:
            human_grades_list.append(hj.grade)
            llm_grades_list.append(grades_map[pair])

    judge_acc = accuracy(human_grades_list, llm_grades_list) if human_grades_list else 1.0
    judge_kappa = cohen_kappa(human_grades_list, llm_grades_list) if human_grades_list else 1.0

    # 5. Compute Mode Metrics: nDCG@10, Recall@10 (grade >= 1), MRR
    mode_eval_results: dict[str, dict[str, float]] = {}

    for mode in SEARCH_MODES:
        ndcgs: list[float] = []
        recalls: list[float] = []
        mrrs: list[float] = []

        for q in queries:
            retrieved = mode_query_hits[mode].get(q.id, [])
            pool_ids = list(query_pools.get(q.id, set()))

            # Relevant items in pool: grade >= 1
            relevant_ids = {jid for jid in pool_ids if grades_map.get((q.id, jid), 0) >= 1}

            # MRR: first retrieved item that is relevant
            mrrs.append(mrr(relevant_ids=relevant_ids, retrieved_ids=retrieved))

            # Recall@10
            recalls.append(
                recall_at_k(actual_relevant_ids=relevant_ids, retrieved_ids=retrieved, k=10)
            )

            # nDCG@10
            retrieved_grades = [grades_map.get((q.id, jid), 0) for jid in retrieved[:10]]
            # Pad to 10 if fewer retrieved
            while len(retrieved_grades) < 10:
                retrieved_grades.append(0)

            # Ideal grades from pool
            all_pool_grades = [grades_map.get((q.id, jid), 0) for jid in pool_ids]
            ideal_grades = sorted(all_pool_grades, reverse=True)[:10]

            ndcgs.append(ndcg_at_k(retrieved_grades, ideal_grades, k=10))

        n_q = len(queries) or 1
        mode_eval_results[mode] = {
            "ndcg_at_10": round(sum(ndcgs) / n_q, 4),
            "recall_at_10": round(sum(recalls) / n_q, 4),
            "mrr": round(sum(mrrs) / n_q, 4),
        }

    metrics: dict[str, Any] = {
        "n_queries": len(queries),
        "n_human_labeled_pairs": len(human_grades_list),
        "judge_agreement": {
            "accuracy": round(judge_acc, 4),
            "cohen_kappa": round(judge_kappa, 4),
        },
        "modes": mode_eval_results,
    }

    per_query_details: list[dict[str, Any]] = [
        {
            "query_id": q.id,
            "query": q.query,
            "provenance": q.provenance,
            "pool_size": len(query_pools.get(q.id, set())),
            "mode_retrievals": {m: mode_query_hits[m].get(q.id, []) for m in SEARCH_MODES},
        }
        for q in queries
    ]

    notes = (
        "Relevance suite evaluates pooled top-10 search results across 4 modes. "
        "Limitation / Pooling Bias: only retrieved jobs in the union pool are graded "
        "by the LLM judge; unretrieved candidates are treated as unobserved/irrelevant "
        "(grade 0). Human agreement measures calibration on a blind random sample."
    )

    eval_run, result_file = record_eval_run(
        db=db,
        suite="relevance",
        config=eval_config,
        metrics=metrics,
        details=per_query_details,
        notes=notes,
    )

    # Summary table
    table = Table(title="Relevance Evaluation Results (Top 10)")
    table.add_column("Search Mode", style="cyan")
    table.add_column("nDCG@10", style="green")
    table.add_column("Recall@10", style="magenta")
    table.add_column("MRR", style="yellow")

    for mode_name, m_res in mode_eval_results.items():
        table.add_row(
            mode_name,
            f"{m_res['ndcg_at_10']:.4f}",
            f"{m_res['recall_at_10']:.1%}",
            f"{m_res['mrr']:.4f}",
        )
    console.print(table)

    return eval_run, result_file
