import math
from collections.abc import Sequence
from typing import Any


def recall_at_k(
    actual_relevant_ids: Sequence[Any] | set[Any],
    retrieved_ids: Sequence[Any],
    k: int = 10,
) -> float:
    """Computes Recall@k: fraction of actual relevant items retrieved in top k."""
    rel_set = set(actual_relevant_ids)
    if not rel_set or k <= 0:
        return 0.0
    top_k = retrieved_ids[:k]
    hits = set(top_k) & rel_set
    return len(hits) / len(rel_set)


def mrr(
    relevant_ids: Sequence[Any] | set[Any],
    retrieved_ids: Sequence[Any],
    k: int | None = None,
) -> float:
    """Computes Mean Reciprocal Rank (MRR): reciprocal rank of first relevant item."""
    rel_set = set(relevant_ids)
    if not rel_set:
        return 0.0
    search_list = retrieved_ids[:k] if k is not None else retrieved_ids
    for rank, item in enumerate(search_list, start=1):
        if item in rel_set:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(
    grades: Sequence[int],
    ideal_grades: Sequence[int] | None = None,
    k: int = 10,
) -> float:
    """Computes Normalized Discounted Cumulative Gain (nDCG@k):

    Gain = 2^g - 1, discount = log2(rank + 1).
    Rank is 1-indexed.
    """
    if not grades or k <= 0:
        return 0.0
    eval_grades = list(grades[:k])
    dcg = sum((2**g - 1) / math.log2(i + 1) for i, g in enumerate(eval_grades, start=1))

    if ideal_grades is not None:
        idcg_grades = list(ideal_grades[:k])
    else:
        idcg_grades = sorted(grades, reverse=True)[:k]

    idcg = sum((2**g - 1) / math.log2(i + 1) for i, g in enumerate(idcg_grades, start=1))
    if idcg == 0.0:
        return 0.0
    return float(dcg / idcg)


def violation_at_k(
    violating_flags: Sequence[bool],
    k: int = 10,
) -> float:
    """Computes Violation@k: fraction of top k hits violating constraint."""
    if not violating_flags or k <= 0:
        return 0.0
    top_k = violating_flags[:k]
    return sum(1 for v in top_k if v) / len(top_k)


def accuracy(
    y_true: Sequence[Any],
    y_pred: Sequence[Any],
) -> float:
    """Computes accuracy: proportion of exact matches."""
    if not y_true or len(y_true) != len(y_pred):
        return 0.0
    return sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == yp) / len(y_true)


def cohen_kappa(
    rater1: Sequence[Any],
    rater2: Sequence[Any],
) -> float:
    """Computes Cohen's Kappa inter-rater agreement:

    kappa = (p_o - p_e) / (1 - p_e).
    """
    if not rater1 or len(rater1) != len(rater2):
        return 0.0
    n = len(rater1)
    p_o = sum(1 for a, b in zip(rater1, rater2, strict=True) if a == b) / n

    categories = set(rater1) | set(rater2)
    p_e = 0.0
    for cat in categories:
        p1 = sum(1 for a in rater1 if a == cat) / n
        p2 = sum(1 for b in rater2 if b == cat) / n
        p_e += p1 * p2

    if p_e >= 1.0:
        return 1.0 if p_o >= 1.0 else 0.0
    return (p_o - p_e) / (1.0 - p_e)


def percentile(
    values: Sequence[float | int],
    p: float,
) -> float:
    """Computes the p-th percentile using linear interpolation."""
    if not values:
        return 0.0
    if p <= 0:
        return float(min(values))
    if p >= 100:
        return float(max(values))
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    rank = (p / 100.0) * (n - 1)
    lower_idx = int(math.floor(rank))
    upper_idx = int(math.ceil(rank))
    if lower_idx == upper_idx:
        return float(sorted_vals[lower_idx])
    weight = rank - lower_idx
    return float(sorted_vals[lower_idx] * (1.0 - weight) + sorted_vals[upper_idx] * weight)


def wilson_ci(
    successes: int,
    total: int,
    z: float = 1.96,
) -> tuple[float, float]:
    """Computes the Wilson score confidence interval (lower, upper) for a binomial proportion."""
    if total <= 0:
        return 0.0, 0.0
    p_hat = max(0.0, min(1.0, successes / total))
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p_hat + z2 / (2.0 * total)) / denom
    half_width = (
        z * math.sqrt((p_hat * (1.0 - p_hat)) / total + z2 / (4.0 * total * total))
    ) / denom
    return max(0.0, center - half_width), min(1.0, center + half_width)
