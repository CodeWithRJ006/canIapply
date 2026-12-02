# CanIApply

Paste a job posting and a resume to get a structured eligibility verdict, verified skill evidence, and fit backed by exact source quotes — plus open jobs from a live index of public Greenhouse and Lever postings.

[![CI](https://github.com/CodeWithRJ006/canIapply/actions/workflows/ci.yml/badge.svg)](https://github.com/CodeWithRJ006/canIapply/actions/workflows/ci.yml)

---

## 1. Live Demo

- **Live Application**: [https://caniapply.vercel.app](https://caniapply.vercel.app)
- **Evaluation Dashboard**: [https://caniapply.vercel.app/evals](https://caniapply.vercel.app/evals)

> **Note on Free-Tier Hosting**: The backend API is hosted on Render's free tier. If the instance has been idle for 15 minutes, the initial request may take up to 60 seconds to complete a cold-start boot. Subsequent requests respond in sub-second latency.

---

## 2. The Finding

> **In benchmark evaluations on live Greenhouse and Lever postings, semantic vector search produces a 83.3% to 97.2% constraint violation rate at rank 10 ($n = 6$ evaluated jobs across 869 live postings, $n_{\text{verified}} = 165$ independently verified ground-truth labels) by conflating tech stack relevance with geographic and eligibility bounds, whereas hybrid retrieval with SQL WHERE-clause filtering achieves a 0.0% violation rate ([see live benchmarks on `/evals`](https://caniapply.vercel.app/evals)).**

Standard vector embedding search ranks documents by semantic similarity. When a candidate in Bengaluru searches for a "Python Backend Engineer" role, pure vector search frequently fills the top 10 results with high-relevance roles located in San Francisco, London, or New York because tech stack keywords dominate vector space. CanIApply proves that hard eligibility conditions (city, remote, graduation year, degree, and employment type) must be enforced deterministically in SQL, not delegated to probabilistic embeddings or prompt instructions.

---

## 3. How It Works

```mermaid
flowchart TD
    subgraph IngestPipeline["1. Ingestion & Pre-computation"]
        GH["Greenhouse Boards API"] --> IngestEngine["app.ingest (Engine)"]
        LV["Lever Postings API"] --> IngestEngine
        IngestEngine --> HTMLClean["Selectolax HTML Parsing"]
        HTMLClean --> DB_Jobs[("PostgreSQL 16: jobs")]
        DB_Jobs --> Extractor["app.extract: extract.v1"]
        Extractor --> DB_Facts[("job_facts: facts + quotes")]
        DB_Jobs --> Embedder["FastEmbed: bge-small-en-v1.5"]
        Embedder --> DB_Vectors[("job_embeddings: HNSW 384d")]
    end

    subgraph RetrievalEngine["2. Hybrid Retrieval Engine"]
        UserSearch["Search Query + SQL Constraints"] --> FTS["PostgreSQL Full-Text Search (ts_rank_cd)"]
        UserSearch --> VectorSearch["pgvector Cosine Distance (HNSW 0.8+)"]
        FTS --> RRF["Reciprocal Rank Fusion (k=60)"]
        VectorSearch --> RRF
        RRF --> HardSQL["Hard SQL WHERE Filters (City, Remote, Degree)"]
        HardSQL --> RankedHits["Ranked Job Hits"]
    end

    subgraph FitEngine["3. Verification & Fit Decision Engine"]
        CandidateResume["Candidate Resume"] --> DelimitData["Delimited Untrusted Data"]
        JobPosting["Job Posting"] --> DelimitData
        DelimitData --> LLMProfile["app.fit: CandidateProfile (cache=False)"]
        DelimitData --> LLMReqs["app.fit: PostingRequirements (cache=True)"]
        LLMProfile --> EvidenceVerifier["app.evidence: Substring Verifier"]
        LLMReqs --> EvidenceVerifier
        EvidenceVerifier --> RuleEngine["Code Decision Engine (Deterministic Rules)"]
        RuleEngine --> UIResult["Verdict (ELIGIBLE / NOT_ELIGIBLE / UNCLEAR) + Highlight Offsets"]
    end
```

---

## 4. Evaluation Methodology and Limitations

Full documentation and mathematical formulations are provided in [evals/METHODOLOGY.md](evals/METHODOLOGY.md).

- **Independent Ground Truth (Rule 20)**:
  Ground-truth labels for location and remote constraints are strictly decoupled from LLM-extracted `job_facts`. Ground truth resolution follows an independent priority cascade:
  $$\text{Hand Label} \longrightarrow \text{Deterministic String Heuristic} \longrightarrow \text{UNVERIFIABLE}$$
  Unverifiable hits are excluded from evaluation denominators, and the share of hand labels vs. parser is disclosed on `/evals`.
- **Deterministic Metrics**:
  All metrics ($\text{nDCG@k}$, $\text{MRR}$, $\text{Recall@k}$, $\text{Violation@k}$, Cohen's $\kappa$) are implemented as pure, side-effect-free functions tested against hand-computed benchmark matrices.
- **Evaluation Suites**:
  1. `constraint_flip`: Measures constraint enforcement by comparing retrieval on matching constraints vs. intentionally inverted constraints.
  2. `extraction`: Audits LLM fact extraction accuracy against hand-labeled ground-truth control records.
  3. `relevance`: Evaluates ranking quality across keyword, vector, hybrid, and hybrid-filtered search modes with LLM-as-a-judge graded relevance ($g \in \{0, 1, 2\}$) and judge-human agreement metrics.
  4. `fit`: Evaluates end-to-end fit checks, quote verification validity rate, and resilience against adversarial prompt injection attempts.
- **Limitations**:
  Current evaluation runs are constrained by the size of the human-verified control set ($n = 165$ verified labels across 869 live postings). Extraction precision relies on the clarity of public job posting descriptions.

---

## 5. Run Locally

### Prerequisites
- Docker & Docker Compose
- Python 3.12 & [uv](https://github.com/astral-sh/uv)
- Node.js 20+ & npm

### Quick Start (Local Demo with Fake LLM)
To spin up the database and seed it with 60 open jobs, extracted facts, dense embeddings, and evaluation runs without requiring any external API keys:
```bash
make up seed
```
Then launch the development servers:
- **Backend API**:
  ```bash
  cd backend && uv run uvicorn app.main:app --reload --port 8000
  ```
- **Frontend Web**:
  ```bash
  cd frontend && npm run dev
  ```
- Access the web interface at `http://localhost:5173`.

### End-to-End Testing
To run the automated Playwright E2E and accessibility test suite:
```bash
make e2e
```

### Manual Setup & Ingestion

1. **Clone the repository**:
   ```bash
   git clone https://github.com/CodeWithRJ006/canIapply.git
   cd canIapply
   ```

2. **Start the Database (Postgres 16 + pgvector)**:
   ```bash
   make up
   ```

3. **Run Database Migrations**:
   ```bash
   make migrate
   ```

4. **Ingest, Extract & Embed Sample Data**:
   ```bash
   make ingest   # Fetches public jobs from config/companies.yaml
   make extract  # Extracts structured eligibility facts
   make embed    # Generates dense vectors (bge-small-en-v1.5)
   ```

5. **Start Development Servers**:
   - Backend API:
     ```bash
     cd backend && uv run uvicorn app.main:app --reload --port 8000
     ```
   - Frontend Web:
     ```bash
     cd frontend && npm run dev
     ```
   - Access the web interface at `http://localhost:5173`.

---

## 6. Tests & Quality Gates

The codebase enforces full typing, strict linting, zero warnings, and automated unit/integration testing across all layers:

| Layer | Framework / Tools | Test Count | Passing |
| :--- | :--- | :--- | :--- |
| **Backend** | pytest, pytest-asyncio, respx, FakeLLM, FakeEmbedder | 98 tests (1 live skipped) | 97 passed |
| **Backend Lint/Types** | ruff, ruff format, mypy --strict (48 source files) | 0 errors | Clean |
| **Frontend** | Vitest, React Testing Library, MSW | 59 tests (8 files) | 59 passed |
| **Frontend Lint/Types**| ESLint, TypeScript strict (`tsc --noEmit`) | 0 errors | Clean |
| **E2E & Accessibility** | Playwright, @axe-core/playwright | 21 tests | 21 passed |
| **Total Test Suite** | Backend + Frontend + E2E | **178 tests (1 live skipped)** | **177 passed** |

Run the complete verification suite locally with a single command:
```bash
make check
```

---

## 7. Privacy Note

Candidate privacy is a non-negotiable core architecture requirement:
- **Client Memory Only**: The candidate's resume text lives exclusively in browser memory during the active session. It is never persisted in `localStorage`, `sessionStorage`, or cookies.
- **Opaque Session Cookie Only**: The `sid` `httpOnly` cookie stores only an opaque UUID (`SameSite=Lax`) to associate saved jobs and preferences; it contains zero resume or personal data.
- **No LLM Caching for Resumes**: Every LLM call containing resume text is executed with `cache=False`. Resume text never enters the `llm_cache` table.
- **Cryptographic Digests Only**: The backend database never stores raw resume text, parsed candidate facts, or extracted candidate quotes. Only an immutable SHA-256 digest is stored in `sessions` and `fit_checks` for verification integrity.
- **Provider Transparency**: The application transparently notifies users that resume text is transmitted to the configured LLM provider (Google Gemini) for analysis.

---

## 8. Design Decisions

Key architectural decisions and empirical trade-offs are documented in [docs/DECISIONS.md](docs/DECISIONS.md):
- [DECISION-001: HNSW Filtering Strategy and pgvector 0.8+ Iterative Scans](docs/DECISIONS.md#decision-001-hnsw-filtering-strategy-and-pgvector-08-iterative-scans)
- [DECISION-002: Reciprocal Rank Fusion (RRF) with $k=60$ for Hybrid Retrieval](docs/DECISIONS.md#decision-002-reciprocal-rank-fusion-rrf-with-k60-for-hybrid-retrieval)
- [DECISION-003: Hard SQL Filters vs. Embedding-Only Prompts](docs/DECISIONS.md#decision-003-hard-sql-filters-vs-embedding-only-prompts)
- [DECISION-004: In-Code Evidence Verification and Exact Substring Offsets](docs/DECISIONS.md#decision-004-in-code-evidence-verification-and-exact-substring-offsets)
- [DECISION-005: Why No Fit Percentage (Code-Computed Counts vs. LLM Scores)](docs/DECISIONS.md#decision-005-why-no-fit-percentage-code-computed-counts-vs-llm-scores)
- [DECISION-006: LLM Cache Policy (Cacheable Postings vs. Privacy-First Resumes)](docs/DECISIONS.md#decision-006-llm-cache-policy-cacheable-postings-vs-privacy-first-resumes)
- [DECISION-007: Prompt-Injection Stance (Untrusted Delimiters & Invariant Decisions)](docs/DECISIONS.md#decision-007-prompt-injection-stance-untrusted-data-delimiters--invariant-decisions)

For deployment instructions, refer to [docs/DEPLOY.md](docs/DEPLOY.md).

---

## 9. What I'd Do Next

1. **Client-Side PDF & DOCX Extraction**:
   Integrate local WASM-based document parsing (e.g., PDF.js) directly in the browser so resume files can be uploaded without sending binary files to the backend server.
2. **Salary & Compensation Range Normalization**:
   Build an automated parser to extract and normalize raw stipend and compensation strings across currencies and payment frequencies (hourly, monthly, annual) into queryable database fields.
3. **Active-Learning Evaluation Expansion**:
   Implement a lightweight user review interface allowing verified domain reviewers to expand hand-labeled ground-truth datasets directly from ambiguous edge cases discovered in production.

---

## 10. Project Status, Limitations & License

- **Works:** FastAPI backend with hybrid FTS + pgvector retrieval, deterministic rule-based fit engine, substring evidence verification, React/TypeScript frontend (59 Vitest tests), and offline unit/eval suite (`FakeLLM` + `FakeEmbedder`).
- **Known Limitations:** Live LLM calls require a `GEMINI_API_KEY`; full integration tests require PostgreSQL 16 with `pgvector`; PDF/DOCX resume uploads are not yet parsed client-side.
- **License:** [MIT](LICENSE)

---

*Built with AI coding assistance (Google Antigravity); design and verification by me.*
