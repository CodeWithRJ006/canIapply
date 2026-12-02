import math

import pytest

from app.evals.metrics import (
    accuracy,
    cohen_kappa,
    mrr,
    ndcg_at_k,
    percentile,
    recall_at_k,
    violation_at_k,
    wilson_ci,
)


def test_recall_at_k() -> None:
    actual = {1, 2, 3}
    retrieved = [4, 1, 5, 2, 6]

    # k = 3: top 3 is [4, 1, 5] -> 1 hit out of 3
    assert pytest.approx(recall_at_k(actual, retrieved, k=3), rel=1e-5) == 1.0 / 3.0

    # k = 5: top 5 is [4, 1, 5, 2, 6] -> 2 hits out of 3
    assert pytest.approx(recall_at_k(actual, retrieved, k=5), rel=1e-5) == 2.0 / 3.0

    # k = 10: same as k = 5
    assert pytest.approx(recall_at_k(actual, retrieved, k=10), rel=1e-5) == 2.0 / 3.0

    # Empty cases
    assert recall_at_k(set(), retrieved, k=5) == 0.0
    assert recall_at_k(actual, [], k=5) == 0.0
    assert recall_at_k(actual, retrieved, k=0) == 0.0


def test_mrr() -> None:
    relevant = {3, 7}

    # First relevant item (3) is at rank 3
    assert pytest.approx(mrr(relevant, [1, 2, 3, 4]), rel=1e-5) == 1.0 / 3.0

    # First item is relevant -> 1.0
    assert pytest.approx(mrr(relevant, [7, 1, 2]), rel=1e-5) == 1.0

    # No relevant item found
    assert mrr(relevant, [1, 2, 4, 5]) == 0.0

    # Cutoff k=2 excludes rank 3
    assert mrr(relevant, [1, 2, 3, 4], k=2) == 0.0

    # Empty cases
    assert mrr(set(), [1, 2]) == 0.0
    assert mrr(relevant, []) == 0.0


def test_ndcg_at_k() -> None:
    # Hand-computed:
    # grades = [2, 1, 0]
    # Rank 1: gain = 2^2 - 1 = 3, discount = log2(2) = 1 -> 3.0
    # Rank 2: gain = 2^1 - 1 = 1, discount = log2(3) ≈ 1.5849625 -> 0.63092975
    # Rank 3: gain = 2^0 - 1 = 0 -> 0.0
    # DCG = 3 + 0.63092975 = 3.63092975
    # Since grades is already in ideal order, IDCG = 3.63092975, nDCG = 1.0
    assert pytest.approx(ndcg_at_k([2, 1, 0], k=3), rel=1e-5) == 1.0

    # grades = [1, 2, 0]
    # DCG = (2^1 - 1)/log2(2) + (2^2 - 1)/log2(3) = 1.0 + 3.0/1.5849625 ≈ 2.89278926
    # IDCG = 3.63092975
    # nDCG = 2.89278926 / 3.63092975 ≈ 0.7967075
    expected_ndcg = (1.0 + 3.0 / math.log2(3)) / (3.0 + 1.0 / math.log2(3))
    assert pytest.approx(ndcg_at_k([1, 2, 0], k=3), rel=1e-5) == expected_ndcg

    # Explicit ideal_grades
    assert (
        pytest.approx(ndcg_at_k([1, 2, 0], ideal_grades=[2, 1, 0], k=3), rel=1e-5) == expected_ndcg
    )

    # All zeros -> 0.0
    assert ndcg_at_k([0, 0, 0], k=3) == 0.0
    assert ndcg_at_k([], k=3) == 0.0


def test_violation_at_k() -> None:
    flags = [True, False, True, False]
    assert violation_at_k(flags, k=4) == 0.5
    assert violation_at_k(flags, k=2) == 0.5
    assert violation_at_k(flags, k=1) == 1.0
    assert violation_at_k(flags, k=0) == 0.0
    assert violation_at_k([], k=5) == 0.0


def test_accuracy() -> None:
    y_true = ["Bengaluru", "Hyderabad", "Pune", "Remote"]
    y_pred = ["Bengaluru", "Hyderabad", "Mumbai", "Remote"]
    assert pytest.approx(accuracy(y_true, y_pred), rel=1e-5) == 0.75
    assert accuracy([], []) == 0.0
    assert accuracy([1, 2], [1]) == 0.0


def test_cohen_kappa() -> None:
    # 10 items: 5 ones, 5 zeros for each rater
    # Agreements: 8 out of 10 -> p_o = 0.8
    # p_e = 0.5 * 0.5 + 0.5 * 0.5 = 0.5
    # kappa = (0.8 - 0.5) / (1 - 0.5) = 0.6
    rater1 = [1, 1, 0, 0, 1, 1, 0, 0, 1, 0]
    rater2 = [1, 1, 0, 0, 1, 0, 0, 0, 1, 1]
    assert pytest.approx(cohen_kappa(rater1, rater2), rel=1e-5) == 0.6

    # Perfect agreement
    assert cohen_kappa([1, 0, 2], [1, 0, 2]) == 1.0

    # Empty cases
    assert cohen_kappa([], []) == 0.0
    assert cohen_kappa([1], [1, 2]) == 0.0


def test_percentile() -> None:
    values = [10, 20, 30, 40, 50]
    assert percentile(values, 0) == 10.0
    assert percentile(values, 50) == 30.0
    assert percentile(values, 100) == 50.0
    assert percentile([], 50) == 0.0
    # Interpolation test (25th percentile between index 1 and 2)
    # rank = 0.25 * 4 = 1.0 -> index 1 -> 20.0
    assert percentile(values, 25) == 20.0


def test_wilson_ci() -> None:
    assert wilson_ci(0, 0) == (0.0, 0.0)

    low0, high0 = wilson_ci(0, 10, z=1.96)
    assert low0 == 0.0
    assert pytest.approx(high0, abs=1e-4) == 0.2775

    low5, high5 = wilson_ci(5, 10, z=1.96)
    assert pytest.approx(low5, abs=1e-4) == 0.2366
    assert pytest.approx(high5, abs=1e-4) == 0.7634

    low10, high10 = wilson_ci(10, 10, z=1.96)
    assert pytest.approx(low10, abs=1e-4) == 0.7225
    assert high10 == 1.0
