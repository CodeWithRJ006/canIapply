# Architecture & Engineering Decisions

## DECISION-001: HNSW Filtering Strategy and pgvector 0.8+ Iterative Scans

### Context
When filtering vector searches (e.g. by city, employment type, or remote status), standard Approximate Nearest Neighbor (ANN) HNSW indexes suffer from the "index filtering problem" where applying post-filtering can cause fewer than $k$ results to be returned or degrade recall when filters are selective.

### Investigation
We checked the installed extension version:
```sql
SELECT extversion FROM pg_extension WHERE extname = 'vector';
```
The active version in the `pgvector/pgvector:pg16` container is **0.8.7**.

According to pgvector 0.8.0+ specifications, pgvector introduced iterative index scans to solve filtered vector queries:
- `SET LOCAL hnsw.ef_search = 100;`
- `SET LOCAL hnsw.iterative_scan = strict_order;`

`strict_order` enables iterative index scanning where the HNSW graph continues scanning until $k$ valid candidates satisfying the `WHERE` clauses are discovered or the graph is exhausted, guaranteeing exact top-$k$ return without artificial over-fetching heuristics.

### Decision
For all vector and filtered vector queries:
1. We run within a transaction with `SET LOCAL hnsw.ef_search = 100`.
2. For pgvector $\ge 0.8.0$ (detected as 0.8.7), we enable `SET LOCAL hnsw.iterative_scan = strict_order`.
3. If an older version is encountered, we fallback to over-fetching $10 \times k$ candidates before filtering.
