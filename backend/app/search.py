import datetime
from dataclasses import dataclass
from typing import Any, Literal

import structlog
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.embeddings import get_embedder

logger = structlog.get_logger(__name__)

SearchMode = Literal["keyword", "vector", "hybrid", "hybrid_filtered"]


@dataclass
class SearchFilters:
    city: str | None = None
    remote: bool | None = None
    include_remote: bool = False  # city OR is_remote when true
    employment_type: str | None = None
    grad_year: int | None = None  # contains grad_year or both bounds null


@dataclass
class SearchHit:
    job_id: int
    title: str
    company: str
    city: str | None
    is_remote: bool | None
    employment_type: str
    posted_at: datetime.datetime | None
    score: float
    rank: int
    eligibility_stated: bool
    grad_year_min: int | None = None
    grad_year_max: int | None = None
    url: str | None = None


def configure_hnsw_session(session: Session) -> None:
    """Sets local HNSW search parameters for current transaction."""
    try:
        session.execute(text("SET LOCAL hnsw.ef_search = 100"))
        session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    except SQLAlchemyError as exc:
        logger.warning("hnsw_session_config_failed", error=str(exc))


def build_filter_clauses(
    filters: SearchFilters | None,
) -> tuple[str, dict[str, Any]]:
    if not filters:
        return "", {}

    clauses: list[str] = []
    params: dict[str, Any] = {}

    # City & Remote filtering
    if filters.include_remote and filters.city:
        clauses.append("((jf.city = :city) OR (jf.is_remote IS TRUE))")
        params["city"] = filters.city
    else:
        if filters.city:
            clauses.append("jf.city = :city")
            params["city"] = filters.city
        if filters.remote is not None:
            clauses.append("jf.is_remote = :remote")
            params["remote"] = filters.remote

    # Employment Type
    if filters.employment_type:
        clauses.append("jf.employment_type = :employment_type")
        params["employment_type"] = filters.employment_type

    # Graduation Year (stated bounds contain grad_year, or both bounds null)
    if filters.grad_year is not None:
        clauses.append(
            """(
                (jf.grad_year_min IS NULL AND jf.grad_year_max IS NULL)
                OR (
                    (jf.grad_year_min IS NULL OR jf.grad_year_min <= :grad_year)
                    AND (jf.grad_year_max IS NULL OR jf.grad_year_max >= :grad_year)
                )
            )"""
        )
        params["grad_year"] = filters.grad_year

    if not clauses:
        return "", {}

    return " AND " + " AND ".join(clauses), params


def compute_violations(hit: SearchHit, filters: SearchFilters | None) -> list[str]:
    """Computes constraint violations in code against the requested filters."""
    if not filters:
        return []

    violates: list[str] = []

    # City & Remote
    if filters.include_remote and filters.city:
        if hit.city != filters.city and not hit.is_remote:
            violates.append(f"city: {hit.city or 'unknown'}")
    else:
        if filters.city is not None and hit.city != filters.city:
            violates.append(f"city: {hit.city or 'unknown'}")
        if filters.remote is not None and hit.is_remote != filters.remote:
            violates.append(
                f"remote: {str(hit.is_remote).lower() if hit.is_remote is not None else 'unknown'}"
            )

    # Employment Type
    if filters.employment_type is not None and hit.employment_type != filters.employment_type:
        violates.append(f"type: {hit.employment_type}")

    # Graduation Year (violates if job states bounds and candidate year is outside them)
    if filters.grad_year is not None:
        if hit.grad_year_min is not None and hit.grad_year_min > filters.grad_year:
            violates.append(f"grad_year: min {hit.grad_year_min}")
        elif hit.grad_year_max is not None and hit.grad_year_max < filters.grad_year:
            violates.append(f"grad_year: max {hit.grad_year_max}")

    return violates


def search(
    session: Session,
    query: str,
    *,
    k: int = 10,
    mode: SearchMode = "hybrid_filtered",
    filters: SearchFilters | None = None,
) -> list[SearchHit]:
    """Search open jobs using keyword, vector, hybrid, or hybrid_filtered mode.

    Open jobs only.
    eligibility_stated is false when the job has no grad-year bounds.
    """
    if mode == "keyword":
        return _search_keyword(session, query, k=k)
    elif mode == "vector":
        vec_results = _search_vector(session, query, k=k)
        return [hit for hit, _ in vec_results]
    elif mode == "hybrid":
        return _search_hybrid(session, query, k=k, filtered=False, filters=None)
    elif mode == "hybrid_filtered":
        return _search_hybrid(session, query, k=k, filtered=True, filters=filters)
    else:
        raise ValueError(f"Unknown search mode: {mode}")


def _search_keyword(
    session: Session,
    query: str,
    k: int,
) -> list[SearchHit]:
    """Keyword search using PostgreSQL full-text search (ts_rank_cd)."""
    sql = text(
        """
        SELECT
            j.id AS job_id,
            j.title,
            j.url,
            c.name AS company,
            jf.city,
            jf.is_remote,
            COALESCE(jf.employment_type::text, 'unknown') AS employment_type,
            j.posted_at,
            ts_rank_cd(j.tsv, websearch_to_tsquery('english', :query)) AS rank_score,
            (jf.grad_year_min IS NOT NULL OR jf.grad_year_max IS NOT NULL) AS eligibility_stated,
            jf.grad_year_min,
            jf.grad_year_max
        FROM jobs j
        JOIN companies c ON c.id = j.company_id
        LEFT JOIN job_facts jf ON jf.job_id = j.id
        WHERE j.status = 'open'
          AND j.tsv @@ websearch_to_tsquery('english', :query)
        ORDER BY rank_score DESC, j.id ASC
        LIMIT :k
        """
    )
    rows = session.execute(sql, {"query": query, "k": k}).fetchall()

    hits: list[SearchHit] = []
    for rank, row in enumerate(rows, start=1):
        hits.append(
            SearchHit(
                job_id=row.job_id,
                title=row.title,
                company=row.company,
                city=row.city,
                is_remote=row.is_remote,
                employment_type=row.employment_type,
                posted_at=row.posted_at,
                score=float(row.rank_score),
                rank=rank,
                eligibility_stated=bool(row.eligibility_stated),
                grad_year_min=row.grad_year_min,
                grad_year_max=row.grad_year_max,
                url=getattr(row, "url", None),
            )
        )
    return hits


def _search_vector(
    session: Session,
    query: str,
    k: int,
    filter_sql: str = "",
    filter_params: dict[str, Any] | None = None,
) -> list[tuple[SearchHit, float]]:
    """Vector search using pgvector cosine distance (embedding <=> :qvec)."""
    configure_hnsw_session(session)

    embedder = get_embedder()
    qvec = embedder.embed([query])[0]
    qvec_str = "[" + ",".join(str(x) for x in qvec) + "]"

    params: dict[str, Any] = {"qvec": qvec_str, "k": k}
    if filter_params:
        params.update(filter_params)

    sql = text(
        f"""
        SELECT
            j.id AS job_id,
            j.title,
            j.url,
            c.name AS company,
            jf.city,
            jf.is_remote,
            COALESCE(jf.employment_type::text, 'unknown') AS employment_type,
            j.posted_at,
            (je.embedding <=> CAST(:qvec AS vector)) AS distance,
            (jf.grad_year_min IS NOT NULL OR jf.grad_year_max IS NOT NULL) AS eligibility_stated,
            jf.grad_year_min,
            jf.grad_year_max
        FROM jobs j
        JOIN companies c ON c.id = j.company_id
        JOIN job_embeddings je ON je.job_id = j.id
        LEFT JOIN job_facts jf ON jf.job_id = j.id
        WHERE j.status = 'open'
        {filter_sql}
        ORDER BY distance ASC, j.id ASC
        LIMIT :k
        """
    )
    rows = session.execute(sql, params).fetchall()

    hits: list[tuple[SearchHit, float]] = []
    for rank, row in enumerate(rows, start=1):
        dist = float(row.distance)
        hit = SearchHit(
            job_id=row.job_id,
            title=row.title,
            company=row.company,
            city=row.city,
            is_remote=row.is_remote,
            employment_type=row.employment_type,
            posted_at=row.posted_at,
            score=1.0 - dist,  # Cosine similarity
            rank=rank,
            eligibility_stated=bool(row.eligibility_stated),
            grad_year_min=row.grad_year_min,
            grad_year_max=row.grad_year_max,
            url=getattr(row, "url", None),
        )
        hits.append((hit, dist))
    return hits


def compute_rrf_fused_ranks(
    keyword_candidate_ids: list[int],
    vector_candidate_ids: list[int],
    vector_distances: dict[int, float],
    k_constant: int = 60,
) -> list[tuple[int, float, float]]:
    """Computes Reciprocal Rank Fusion (RRF) scores:

    score = sum(1 / (k_constant + rank)).
    Returns list of (job_id, rrf_score, vector_distance) sorted by score desc,
    ties broken by vector_distance asc, then job_id asc.
    """
    scores: dict[int, float] = {}

    for rank, job_id in enumerate(keyword_candidate_ids, start=1):
        scores[job_id] = scores.get(job_id, 0.0) + 1.0 / (k_constant + rank)

    for rank, job_id in enumerate(vector_candidate_ids, start=1):
        scores[job_id] = scores.get(job_id, 0.0) + 1.0 / (k_constant + rank)

    # Sort by rrf_score desc, vector distance asc, job_id asc
    sorted_items = sorted(
        scores.items(),
        key=lambda item: (
            -item[1],
            vector_distances.get(item[0], float("inf")),
            item[0],
        ),
    )
    return [
        (job_id, score, vector_distances.get(job_id, float("inf")))
        for job_id, score in sorted_items
    ]


def _search_hybrid(
    session: Session,
    query: str,
    k: int,
    filtered: bool,
    filters: SearchFilters | None,
) -> list[SearchHit]:
    """Hybrid search combining top-100 keyword and top-100 vector candidates via RRF."""
    filter_sql, filter_params = build_filter_clauses(filters if filtered else None)

    # Top 100 Keyword Candidates
    kw_params: dict[str, Any] = {"query": query, "k": 100}
    if filtered and filter_params:
        kw_params.update(filter_params)

    kw_sql = text(
        f"""
        SELECT
            j.id AS job_id,
            j.title,
            j.url,
            c.name AS company,
            jf.city,
            jf.is_remote,
            COALESCE(jf.employment_type::text, 'unknown') AS employment_type,
            j.posted_at,
            ts_rank_cd(j.tsv, websearch_to_tsquery('english', :query)) AS rank_score,
            (jf.grad_year_min IS NOT NULL OR jf.grad_year_max IS NOT NULL) AS eligibility_stated,
            jf.grad_year_min,
            jf.grad_year_max
        FROM jobs j
        JOIN companies c ON c.id = j.company_id
        LEFT JOIN job_facts jf ON jf.job_id = j.id
        WHERE j.status = 'open'
          AND j.tsv @@ websearch_to_tsquery('english', :query)
        {filter_sql}
        ORDER BY rank_score DESC, j.id ASC
        LIMIT :k
        """
    )
    kw_rows = session.execute(kw_sql, kw_params).fetchall()
    keyword_candidate_ids = [r.job_id for r in kw_rows]

    # Map details
    job_details: dict[int, Any] = {}
    for r in kw_rows:
        job_details[r.job_id] = r

    # Top 100 Vector Candidates
    vec_results = _search_vector(
        session,
        query,
        k=100,
        filter_sql=filter_sql,
        filter_params=filter_params if filtered else None,
    )
    vector_candidate_ids: list[int] = []
    vector_distances: dict[int, float] = {}

    for hit, dist in vec_results:
        vector_candidate_ids.append(hit.job_id)
        vector_distances[hit.job_id] = dist
        if hit.job_id not in job_details:
            job_details[hit.job_id] = hit

    # Reciprocal rank fusion
    fused = compute_rrf_fused_ranks(
        keyword_candidate_ids=keyword_candidate_ids,
        vector_candidate_ids=vector_candidate_ids,
        vector_distances=vector_distances,
        k_constant=60,
    )

    top_k = fused[:k]
    hits: list[SearchHit] = []

    for rank, (job_id, rrf_score, _) in enumerate(top_k, start=1):
        raw = job_details[job_id]
        hits.append(
            SearchHit(
                job_id=job_id,
                title=raw.title,
                company=raw.company,
                city=raw.city,
                is_remote=raw.is_remote,
                employment_type=raw.employment_type,
                posted_at=raw.posted_at,
                score=rrf_score,
                rank=rank,
                eligibility_stated=bool(raw.eligibility_stated),
                grad_year_min=raw.grad_year_min,
                grad_year_max=raw.grad_year_max,
                url=getattr(raw, "url", None),
            )
        )
    return hits
