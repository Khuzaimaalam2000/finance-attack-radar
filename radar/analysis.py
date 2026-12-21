"""Spike detection and simple comparisons on Radar's normalized time series."""
from __future__ import annotations

from statistics import median


def change_24h(values: list[float]) -> float | None:
    """Percent change of the last 24 hourly points versus the 24 before them."""
    if len(values) < 48:
        return None
    last, prev = sum(values[-24:]) / 24, sum(values[-48:-24]) / 24
    return None if prev == 0 else round((last - prev) / prev * 100, 1)


def spikes(ts: list[str], values: list[float], min_ratio: float = 2.0, k: float = 6.0,
           recent_hours: int = 48) -> list[dict]:
    """Flag recent hours far above the typical level of the series.

    Baseline = median of everything before the recent window; spread = median absolute
    deviation (robust to the spikes themselves). An hour is a spike if it is at least
    `min_ratio` times the baseline AND more than `k` MADs above it.
    """
    if len(values) < recent_hours + 24:
        return []
    base = values[:-recent_hours]
    med = median(base)
    mad = median(abs(v - med) for v in base) or 1e-9
    out = []
    for t, v in zip(ts[-recent_hours:], values[-recent_hours:]):
        if med > 0 and v >= min_ratio * med and (v - med) / (1.4826 * mad) >= k:
            out.append({"ts": t, "value": round(v, 4), "ratio": round(v / med, 1)})
    return out
