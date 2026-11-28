# CanIApply Evaluation Methodology

## 1. Executive Summary & Core Principles

CanIApply evaluates job eligibility and fit with mathematical rigor and code verification. The evaluation system is designed to provide reproducible, audit-grade verification of all extraction, search, relevance, and fit decisions.

### Core Non-Negotiable Rules
1. **Independent Ground Truth (Rule 20)**: Ground truth for location and remote constraints is completely decoupled from LLM-extracted `job_facts`. Ground truth resolution follows a strict priority:
   $$\text{Hand Label} \longrightarrow \text{Deterministic String Heuristic (parse\_location\_raw)} \longrightarrow \text{UNVERIFIABLE}$$
   Unverifiable hits are excluded from evaluation denominators, and the share of hits judged by hand labels versus parser is transparently disclosed.
2. **Deterministic Code Decisions (Rules 5, 7, 18)**: All eligibility decisions, fit verdicts, counts, and hard filters are computed exclusively in code (PostgreSQL `WHERE` clauses and Python logic). The LLM never computes numbers, percentages, or eligibility verdicts.
3. **Evidence Verification (Rule 6)**: Every claim or requirement quote returned by the LLM is verified via NFKC normalization and exact substring search against the source text. Quotes failing verification are dropped and nulled.
4. **Prompt Injection Resistance (Rule 16)**: Resumes and job postings are treated as untrusted data wrapped in strict delimiters. Injections can never alter code-computed verdicts or bypass filter boundaries.

---

## 2. Dataset Snapshot Integrity

Every evaluation run captures an immutable cryptographic snapshot of the database state at execution time:
- `open_jobs`: Total count of active open jobs.
- `facts`: Total count of extracted job facts for open jobs.
- `embeddings`: Total count of vector embeddings for open jobs.
- `sha256`: Cryptographic SHA-256 digest computed sequentially over sorted `(job_id, content_hash)` pairs.

This guarantees that metric differences between runs reflect algorithmic or prompt modifications rather than database drift.

---

## 3. Mathematical Metrics & Formulas

All metrics are implemented as pure, side-effect-free functions tested against hand-computed benchmark matrices.

### 3.1 Normalized Discounted Cumulative Gain (nDCG@k)
Measures ranking quality with graded relevance ($g \in \{0, 1, 2\}$):

$$\text{DCG@k} = \sum_{i=1}^{k} \frac{2^{g_i} - 1}{\log_2(i + 1)}$$

$$\text{nDCG@k} = \frac{\text{DCG@k}}{\text{IDCG@k}}$$

Where $\text{IDCG@k}$ is the ideal DCG obtained by sorting all candidate grades in descending order. When $\text{IDCG@k} = 0$, $\text{nDCG@k} = 1.0$.

### 3.2 Mean Reciprocal Rank (MRR)
Measures the reciprocal rank of the first relevant result (grade $\ge 1$):

$$\text{MRR} = \frac{1}{\min \{ i : \text{item}_i \in \text{Relevant} \}}$$

If no retrieved item in the top $k$ is relevant, $\text{MRR} = 0.0$.

### 3.3 Recall@k
Share of relevant items retrieved in top $k$:

$$\text{Recall@k} = \frac{|\text{Retrieved}_{1..k} \cap \text{Relevant}|}{|\text{Relevant}|}$$

### 3.4 Violation@k
Share of verified retrieved hits in top $k$ whose resolved ground truth location contradicts the queried constraint:

$$\text{Violation@k} = \frac{|\{ i \in \text{Verified}_{1..k} : \text{Location}(i) \ne \text{TargetLocation} \}|}{|\text{Verified}_{1..k}|}$$

Unverifiable items are excluded from the denominator.

### 3.5 Inter-Annotator Agreement (Cohen's Kappa)
Calibrates LLM judge grades against blind human labels:

$$\kappa = \frac{p_o - p_e}{1 - p_e}$$

Where $p_o$ is observed agreement and $p_e$ is chance agreement across categorical ratings.

### 3.6 Latency Percentiles (p50, p95)
Nearest-rank percentile computation on execution latency distributions in milliseconds.

---

## 4. Evaluation Suites

### Suite 1: Extraction (`extraction.v1`)
- **Dataset**: `evals/data/extraction_labels.jsonl`
- **Scope**: Compares extracted `JobFacts` (city, remote, employment_type, grad_year_min, grad_year_max) against human ground truth.
- **Reporting**: Per-field accuracy, overall accuracy, non-null coverage rates across open jobs, and an employment type confusion matrix.

### Suite 2: Constraint-Flip (`flip.v1`)
- **Dataset**: `evals/data/flip_sample.jsonl` ($N=60$ seeded open jobs).
- **Scope**: Tests whether search retrieval respects hard geographical and remote filters.
- **Protocol**:
  1. For each job, LLM generates a role query without location terms (with single-turn rejection/retry if city appears).
  2. Runs **Match Query** (`<role> in <city>`) and **Flip Query** (`<role> in <other_city>`) across all 4 modes:
     - `keyword` (PostgreSQL full-text search)
     - `vector` (FastEmbed cosine similarity)
     - `hybrid` (Reciprocal Rank Fusion)
     - `hybrid_filtered` (Reciprocal Rank Fusion with SQL `WHERE` clauses)
- **Key Finding**: Unconstrained semantic search (`vector`, `hybrid`) consistently retrieves source jobs or same-role jobs regardless of the flipped city query, exhibiting high `Violation@10`. `hybrid_filtered` achieves $0.0\%$ `Violation@10`, empirically validating the necessity of code-level SQL WHERE filtering.

### Suite 3: Pooled Relevance (`judge.v1`)
- **Dataset**: 25 curated queries (`evals/data/queries.jsonl`) + 15 LLM-generated intent queries.
- **Protocol**:
  1. Top-10 hits from each mode are pooled and deduplicated.
  2. A single LLM judge call grades all pooled candidates for each query on a 0–2 scale.
  3. A blind sample of 30 pairs is graded by a human annotator without displaying the LLM grade.
- **Reporting**: Mode nDCG@10, Recall@10, MRR, and judge-human Cohen's Kappa.

### Suite 4: Fit Check Suite
- **Dataset**: 20 pairs of real/fictional job postings and persona resumes (`evals/data/fit_cases.jsonl`).
- **Scope**: Tests end-to-end fit validation, quote verification, dropped claims tracking, and prompt injection defense.
- **Security Invariant**: 3 test cases contain aggressive prompt injections. The evaluation verifies that injection change count is **strictly 0**.

---

## 5. Limitations & Threats to Validity

1. **Pooling Bias**: In the relevance suite, only items retrieved in the top-10 pool across the 4 tested modes are graded. Unretrieved candidates in the corpus are assumed irrelevant (grade 0). This is a standard TREC-style approximation but inherently sets a lower bound on recall.
2. **Synthetic LLM Judge**: LLM judges can display slight bias toward longer, well-formatted descriptions. Calibration against blind human labels (Cohen's Kappa) serves to monitor and bound this discrepancy.
3. **Sample Size**: Ground-truth samples ($N=60$ for flip, $N=40$ for queries, $N=20$ for fit) are sized for low latency and continuous CI verification. Larger batch evaluations can be executed periodically using the `--n` flag.
