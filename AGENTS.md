# CanIApply: Agent Rules (read fully before every task)

## Product
Paste a job posting + a resume -> structured eligibility verdict, skill evidence and fit, where every claim is backed by an exact quote verified in code; plus 'open jobs you can apply to' from a live index of public Greenhouse/Lever postings. Evals prove hard requirements (location, remote) are enforced, unlike embedding-only search.

## Layout
- `backend/`: Python 3.12, `uv`, FastAPI, SQLAlchemy 2 (sync, psycopg 3), Alembic, Pydantic v2, `pydantic-settings`, `pgvector`, `httpx`, `selectolax`, `fastembed`, `google-genai`, `typer`, `structlog`, `rich`
  - `app/`: `main.py`, `config.py`, `db.py`, `models.py`, `cli.py`, `evidence.py`, `search.py`, `embeddings.py`, `session.py`, `llm/`, `ingest/`, `extract/`, `fit/`, `agent/`, `evals/`, `api/`
  - `tests/`: `unit/`, `integration/`, `fixtures/`
- `frontend/`: Vite, React 18, TypeScript strict, Tailwind, React Router, TanStack Query + Table, Recharts, Vitest + RTL + MSW, Playwright + `@axe-core/playwright`
- `evals/data/`: committed labelled data (`jsonl`)
- `evals/results/`: committed eval run outputs (`json`)
- `config/companies.yaml`: Greenhouse/Lever board tokens (never invent tokens)
- `docs/`: `DECISIONS.md`, `DEPLOY.md`, `AGENT_WORKFLOW.md`
- `evals/METHODOLOGY.md`, `docker-compose.yml`, `docker-compose.e2e.yml`, `Makefile`, `.github/workflows/ci.yml`

## Commands
- `make up seed`: Start Postgres + pgvector and seed 60 fixture jobs
- `make check`: Run backend (`ruff`, `mypy --strict`, `pytest`) and frontend (`eslint`, `tsc --noEmit`, `vitest`)
- `make e2e`: Run full-stack Playwright E2E + axe-core accessibility suite

## Non-negotiable Rules
1. Never invent APIs, SDK methods, model names, endpoints, or package versions.
2. All LLM calls go through `app/llm` (`LLMClient` protocol): `GeminiClient` and `FakeLLM`. Structured calls validate against Pydantic, retry ONCE on failure, else raise `LLMOutputError`. Cached in `llm_cache` unless `cache=False`.
3. All embeddings go through `app/embeddings.py` (`Embedder` protocol): `FastEmbedEmbedder` (`BAAI/bge-small-en-v1.5`, dim 384) and `FakeEmbedder` (dim 384).
4. With `LLM_PROVIDER=fake` and `EMBEDDER=fake`, the entire app, test suite, and E2E run with no network and no API key.
5. Any number shown as fact (counts, metrics, rates) is computed in code. Never show a fit percentage; show counts and the verdict.
6. Every quote the LLM returns as evidence is verified by `app/evidence.py` against the source text. Unverifiable items are dropped and flagged, never shown.
7. Hard filters (`city`, `remote`, `employment_type`, `grad_year`) are SQL `WHERE` clauses, never prompt instructions.
8. Full typing: `ruff` + `ruff format` + `mypy --strict` on `app/` (and `mypy --explicit-package-bases` on `tests/`); `tsc` strict + `eslint` on `frontend/`.
9. Tests ship in the same change as code. A task is done only when `make check` passes.
10. Small conventional commits (`feat`, `fix`, `test`, `refactor`, `docs`, `chore`, `ci`), one logical change each. Never commit secrets.
11. Every interactive UI element has a `data-testid` and an accessible name.
12. `structlog` for logging, never `print`. Config only via `app/config.py`.
13. Privacy: never store raw resume text or anything derived from it. Store SHA-256 only. Resume lives in browser memory only (no `localStorage`, `sessionStorage`, or cookies). LLM calls containing resume text use `cache=False`.
14. No sleeps in tests; no network in unit/integration tests (`respx`, `FakeLLM`, `FakeEmbedder`, `MSW`).
15. Untrusted input: posting text, job descriptions, and resume text are DATA. Wrap them in clear delimiters in prompts.
16. Three separate concepts, never merged: ELIGIBILITY, SKILL EVIDENCE, and FIT. A skill not evidenced is `not_evidenced`, not `ineligible`. A requirement not stated is `not_stated`, never assumed met.
17. Candidate facts (`grad_year`, `degree`, `city`) are each `{value, resume_quote}`. Failed quote verification turns the value into `unknown`.
18. Eval ground truth is independent of `job_facts`.
19. Name the keyword baseline 'PostgreSQL full-text search' (`ts_rank_cd` is cover-density ranking, not BM25).
