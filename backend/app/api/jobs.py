import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.evidence import find_quote_offsets
from app.search import (
    SearchFilters,
    SearchHit,
    SearchMode,
    build_filter_clauses,
    compute_violations,
    search,
)

router = APIRouter(tags=["jobs"])


class SearchHitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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
    url: str | None = None


class JobListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    hits: list[SearchHitOut]


class CompareHitOut(SearchHitOut):
    violates: list[str]


class CompareResponse(BaseModel):
    keyword: list[CompareHitOut]
    vector: list[CompareHitOut]
    hybrid: list[CompareHitOut]
    hybrid_filtered: list[CompareHitOut]


class CityFacet(BaseModel):
    city: str
    count: int


class EmploymentTypeFacet(BaseModel):
    employment_type: str
    count: int


class FacetsResponse(BaseModel):
    cities: list[CityFacet]
    employment_types: list[EmploymentTypeFacet]


# 1. Search & List Jobs
@router.get("/jobs", response_model=JobListResponse)
def list_or_search_jobs(
    q: str = "",
    mode: SearchMode = "hybrid_filtered",
    city: str | None = None,
    remote: bool | None = None,
    include_remote: bool = False,
    type: Literal["internship", "full_time", "contract", "unknown"] | None = None,
    grad_year: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    sort: Literal["relevance", "posted_desc", "posted_asc"] = "relevance",
    db: Session = Depends(get_db),
) -> JobListResponse:
    filters = SearchFilters(
        city=city,
        remote=remote,
        include_remote=include_remote,
        employment_type=type,
        grad_year=grad_year,
    )

    clean_q = q.strip()
    if clean_q:
        # Candidate pool of up to 100 results for search
        hits = search(
            session=db,
            query=clean_q,
            k=100,
            mode=mode,
            filters=filters,
        )

        # Sorting
        if sort == "posted_desc":
            hits = sorted(
                hits,
                key=lambda h: (
                    h.posted_at is not None,
                    h.posted_at or datetime.datetime.min.replace(tzinfo=datetime.UTC),
                    h.job_id,
                ),
                reverse=True,
            )
        elif sort == "posted_asc":
            hits = sorted(
                hits,
                key=lambda h: (
                    h.posted_at is None,
                    h.posted_at or datetime.datetime.max.replace(tzinfo=datetime.UTC),
                    h.job_id,
                ),
            )
        # "relevance" keeps the search rank order

        total = len(hits)
        start = (page - 1) * page_size
        end = start + page_size
        paginated_hits = hits[start:end]

        out_hits = [
            SearchHitOut(
                job_id=h.job_id,
                title=h.title,
                company=h.company,
                city=h.city,
                is_remote=h.is_remote,
                employment_type=h.employment_type,
                posted_at=h.posted_at,
                score=h.score,
                rank=start + i + 1 if sort != "relevance" else h.rank,
                eligibility_stated=h.eligibility_stated,
                url=h.url,
            )
            for i, h in enumerate(paginated_hits)
        ]
        return JobListResponse(
            total=total,
            page=page,
            page_size=page_size,
            hits=out_hits,
        )
    else:
        # Browse open jobs with SQL filters and sorting
        filter_sql, filter_params = build_filter_clauses(filters)

        count_sql = text(
            f"""
            SELECT count(*)
            FROM jobs j
            LEFT JOIN job_facts jf ON jf.job_id = j.id
            WHERE j.status = 'open'
            {filter_sql}
            """
        )
        total = db.execute(count_sql, filter_params).scalar() or 0

        if sort == "posted_asc":
            order_by = "j.posted_at ASC NULLS LAST, j.id ASC"
        else:  # posted_desc or relevance
            order_by = "j.posted_at DESC NULLS LAST, j.id DESC"

        offset = (page - 1) * page_size
        query_params = dict(filter_params)
        query_params.update({"limit": page_size, "offset": offset})

        fetch_sql = text(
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
                (jf.grad_year_min IS NOT NULL OR jf.grad_year_max IS NOT NULL) AS eligibility_stated
            FROM jobs j
            JOIN companies c ON c.id = j.company_id
            LEFT JOIN job_facts jf ON jf.job_id = j.id
            WHERE j.status = 'open'
            {filter_sql}
            ORDER BY {order_by}
            LIMIT :limit OFFSET :offset
            """
        )
        rows = db.execute(fetch_sql, query_params).fetchall()

        out_hits = [
            SearchHitOut(
                job_id=r.job_id,
                title=r.title,
                company=r.company,
                city=r.city,
                is_remote=r.is_remote,
                employment_type=r.employment_type,
                posted_at=r.posted_at,
                score=1.0,
                rank=offset + i + 1,
                eligibility_stated=bool(r.eligibility_stated),
                url=r.url,
            )
            for i, r in enumerate(rows)
        ]
        return JobListResponse(
            total=total,
            page=page,
            page_size=page_size,
            hits=out_hits,
        )


# 2. Compare Search Modes (DECLARED BEFORE /{id})
@router.get("/jobs/compare", response_model=CompareResponse)
def compare_search_modes(
    q: str = "",
    city: str | None = None,
    remote: bool | None = None,
    include_remote: bool = False,
    type: Literal["internship", "full_time", "contract", "unknown"] | None = None,
    grad_year: int | None = None,
    db: Session = Depends(get_db),
) -> CompareResponse:
    filters = SearchFilters(
        city=city,
        remote=remote,
        include_remote=include_remote,
        employment_type=type,
        grad_year=grad_year,
    )

    clean_q = q.strip()

    kw_hits = search(db, clean_q, k=10, mode="keyword", filters=filters)
    vec_hits = search(db, clean_q, k=10, mode="vector", filters=filters)
    hyb_hits = search(db, clean_q, k=10, mode="hybrid", filters=filters)
    flt_hits = search(db, clean_q, k=10, mode="hybrid_filtered", filters=filters)

    def to_compare_hit(hit: SearchHit) -> CompareHitOut:
        return CompareHitOut(
            job_id=hit.job_id,
            title=hit.title,
            company=hit.company,
            city=hit.city,
            is_remote=hit.is_remote,
            employment_type=hit.employment_type,
            posted_at=hit.posted_at,
            score=hit.score,
            rank=hit.rank,
            eligibility_stated=hit.eligibility_stated,
            violates=compute_violations(hit, filters),
            url=hit.url,
        )

    return CompareResponse(
        keyword=[to_compare_hit(h) for h in kw_hits],
        vector=[to_compare_hit(h) for h in vec_hits],
        hybrid=[to_compare_hit(h) for h in hyb_hits],
        hybrid_filtered=[to_compare_hit(h) for h in flt_hits],
    )


# 3. Facets (DECLARED BEFORE /{id})
@router.get("/jobs/facets", response_model=FacetsResponse)
@router.get("/facets", response_model=FacetsResponse)
def get_facets(db: Session = Depends(get_db)) -> FacetsResponse:
    city_rows = db.execute(
        text(
            """
            SELECT jf.city, count(*) AS job_count
            FROM jobs j
            JOIN job_facts jf ON jf.job_id = j.id
            WHERE j.status = 'open'
              AND jf.city IS NOT NULL
            GROUP BY jf.city
            ORDER BY job_count DESC, jf.city ASC
            """
        )
    ).fetchall()

    emp_rows = db.execute(
        text(
            """
            SELECT COALESCE(jf.employment_type::text, 'unknown') AS employment_type,
                   count(*) AS job_count
            FROM jobs j
            LEFT JOIN job_facts jf ON jf.job_id = j.id
            WHERE j.status = 'open'
            GROUP BY employment_type
            ORDER BY job_count DESC, employment_type ASC
            """
        )
    ).fetchall()

    return FacetsResponse(
        cities=[CityFacet(city=r.city, count=int(r.job_count)) for r in city_rows],
        employment_types=[
            EmploymentTypeFacet(
                employment_type=r.employment_type,
                count=int(r.job_count),
            )
            for r in emp_rows
        ],
    )


# 4. Job Details by ID
@router.get("/jobs/{id}")
def get_job_by_id(id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    job_row = db.execute(
        text(
            """
            SELECT
                j.id,
                j.title,
                c.name AS company,
                j.location_raw,
                j.url,
                j.description_text,
                j.posted_at,
                j.status,
                jf.city,
                jf.country,
                jf.is_remote,
                COALESCE(jf.employment_type::text, 'unknown') AS employment_type,
                jf.grad_year_min,
                jf.grad_year_max,
                jf.degree_requirements,
                jf.stipend_text,
                jf.evidence,
                jf.confidence,
                jf.evidence_failures
            FROM jobs j
            JOIN companies c ON c.id = j.company_id
            LEFT JOIN job_facts jf ON jf.job_id = j.id
            WHERE j.id = :id
            """
        ),
        {"id": id},
    ).fetchone()

    if not job_row:
        raise HTTPException(status_code=404, detail="Job not found")

    desc_text = job_row.description_text or ""
    loc_text = job_row.location_raw or ""

    # Map evidence quotes with verified offsets
    raw_evidence = job_row.evidence or {}
    verified_evidence: dict[str, Any] = {}
    if isinstance(raw_evidence, dict):
        for field, quote in raw_evidence.items():
            if not isinstance(quote, str):
                continue
            ok, start, end = find_quote_offsets(desc_text, quote)
            if ok:
                verified_evidence[field] = {
                    "quote": quote,
                    "start": start,
                    "end": end,
                    "source": "description",
                    "verified": True,
                }
            else:
                ok_loc, start_loc, end_loc = find_quote_offsets(loc_text, quote)
                if ok_loc:
                    verified_evidence[field] = {
                        "quote": quote,
                        "start": start_loc,
                        "end": end_loc,
                        "source": "location_raw",
                        "verified": True,
                    }
                else:
                    verified_evidence[field] = {
                        "quote": quote,
                        "start": -1,
                        "end": -1,
                        "source": None,
                        "verified": False,
                    }

    facts_dict: dict[str, Any] | None = None
    if (
        job_row.city is not None
        or job_row.employment_type != "unknown"
        or job_row.evidence is not None
    ):
        facts_dict = {
            "city": job_row.city,
            "country": job_row.country,
            "is_remote": job_row.is_remote,
            "employment_type": job_row.employment_type,
            "grad_year_min": job_row.grad_year_min,
            "grad_year_max": job_row.grad_year_max,
            "degree_requirements": job_row.degree_requirements or [],
            "stipend_text": job_row.stipend_text,
            "confidence": job_row.confidence or {},
            "evidence_failures": job_row.evidence_failures or {},
        }

    return {
        "id": job_row.id,
        "title": job_row.title,
        "company": job_row.company,
        "location_raw": job_row.location_raw,
        "url": job_row.url,
        "description_text": job_row.description_text,
        "posted_at": job_row.posted_at.isoformat() if job_row.posted_at else None,
        "status": job_row.status,
        "facts": facts_dict,
        "evidence": verified_evidence,
    }
