"""Statistical helpers (median, MAD, dominant currency) for data validation."""

from collections import Counter


def _median(sorted_vals: list[float]) -> float:
    n = len(sorted_vals)
    mid = n // 2
    if n % 2 == 1:
        return sorted_vals[mid]
    return (sorted_vals[mid - 1] + sorted_vals[mid]) / 2.0


def _compute_median_mad(values: list[float]) -> tuple[float, float, int]:
    """Compute robust (median, MAD, count) for skewed compensation distributions."""
    n = len(values)
    if n == 0:
        return (0.0, 0.0, 0)
    sorted_vals = sorted(values)
    med = _median(sorted_vals)
    if n < 2:
        return (med, 0.0, n)
    abs_devs = sorted(abs(v - med) for v in sorted_vals)
    mad = _median(abs_devs)
    return (med, mad, n)


def _dominant_currency_from_counts(counter: Counter[str]) -> str:
    if not counter or sum(counter.values()) < 2:
        return ""
    most_common = counter.most_common(2)
    if len(most_common) == 2 and most_common[0][1] == most_common[1][1]:
        return ""
    return most_common[0][0]
