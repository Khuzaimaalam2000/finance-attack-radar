"""Fetch the Radar data the dashboard needs and turn it into plain Python structures.

Radar reports *relative* numbers, not raw attack counts: time series are normalized
(0-1 within the requested window) and breakdowns are percentages. The dashboard is
honest about that, and only compares like with like.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from radar import client

# name -> (path, params)
ENDPOINTS = {
    "l7_series":       ("attacks/layer7/timeseries", {"dateRange": "7d", "aggInterval": "1h", "normalization": "MIN0_MAX"}),
    "l3_series":       ("attacks/layer3/timeseries", {"dateRange": "7d", "aggInterval": "1h", "normalization": "MIN0_MAX"}),
    "l7_industry":     ("attacks/layer7/summary/INDUSTRY", {"dateRange": "1d", "limitPerGroup": 20}),
    "l7_industry_7d":  ("attacks/layer7/timeseries_groups/INDUSTRY", {"dateRange": "7d", "aggInterval": "1d", "limitPerGroup": 20}),
    "l7_vertical":     ("attacks/layer7/summary/VERTICAL", {"dateRange": "1d", "limitPerGroup": 20}),
    "l7_vertical_7d":  ("attacks/layer7/timeseries_groups/VERTICAL", {"dateRange": "7d", "aggInterval": "1d", "limitPerGroup": 20}),
    "l7_mitigation":   ("attacks/layer7/summary/MITIGATION_PRODUCT", {"dateRange": "1d"}),
    "l3_vector":       ("attacks/layer3/summary/VECTOR", {"dateRange": "1d", "limitPerGroup": 12}),
    "l7_top_target":   ("attacks/layer7/top/locations/target", {"dateRange": "1d", "limit": 50}),
    "l7_top_origin":   ("attacks/layer7/top/locations/origin", {"dateRange": "1d", "limit": 50}),
    "l3_top_target":   ("attacks/layer3/top/locations/target", {"dateRange": "1d", "limit": 50}),
    "l3_top_origin":   ("attacks/layer3/top/locations/origin", {"dateRange": "1d", "limit": 50}),
}

# Radar's labels seen so far: industry "Financial Services", vertical "Finance". The pattern also
# covers banking/insurance labels in case Radar adds them. Cryptocurrency is deliberately excluded.
FINANCE = re.compile(r"financ|bank|insur|invest|capital market|fintech|payment", re.I)


# ------------------------------------------------------------------ parsers
def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def parse_series(result: dict) -> dict:
    """Hourly series. The newest hour is still being counted when Radar returns it, which makes
    it look like a sudden drop, so it is left out."""
    s = result.get("serie_0") or {}
    ts, values = list(s.get("timestamps", [])), [_num(v) for v in s.get("values", [])]
    return {"ts": ts[:-1], "values": values[:-1]}


def parse_groups(result: dict) -> dict:
    s = result.get("serie_0") or {}
    ts = list(s.get("timestamps", []))
    groups = {k: [_num(x) for x in v] for k, v in s.items() if k != "timestamps" and isinstance(v, list)}
    return {"ts": ts, "groups": groups}


def parse_summary(result: dict) -> list[dict]:
    s = result.get("summary_0") or {}
    rows = [{"name": k, "share": _num(v)} for k, v in s.items()]
    return sorted(rows, key=lambda r: -r["share"])


def parse_top(result: dict) -> list[dict]:
    rows = []
    for r in result.get("top_0") or []:
        code = next((v for k, v in r.items() if k.lower().endswith("alpha2")), "")
        name = next((v for k, v in r.items() if k.lower().endswith("name")), code)
        rows.append({"code": (code or "").upper(), "name": name, "share": _num(r.get("value"))})
    return rows


PARSERS = {"l7_series": parse_series, "l3_series": parse_series, "l7_industry_7d": parse_groups,
           "l7_vertical_7d": parse_groups,
           "l7_industry": parse_summary, "l7_vertical": parse_summary, "l7_mitigation": parse_summary,
           "l3_vector": parse_summary, "l7_top_target": parse_top, "l7_top_origin": parse_top,
           "l3_top_target": parse_top, "l3_top_origin": parse_top}


def fetch_raw() -> dict:
    """One API call per endpoint. Failures are recorded instead of stopping the run."""
    raw = {}
    for name, (path, params) in ENDPOINTS.items():
        try:
            raw[name] = client.get(path, params)
        except client.RadarError as e:
            raw[name] = {"_error": str(e)}
    return raw


def parse(raw: dict) -> dict:
    out = {"taken_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "errors": {}}
    for name, result in raw.items():
        if "_error" in result:
            out["errors"][name] = result["_error"]
            continue
        try:
            out[name] = PARSERS[name](result)
        except Exception as e:  # noqa: BLE001 - an unexpected shape shouldn't sink the snapshot
            out["errors"][name] = f"could not parse: {type(e).__name__}: {e}"
    return out


def finance_share(rows: list[dict]) -> tuple[float, list[str]]:
    hits = [r for r in rows if FINANCE.search(r["name"])]
    return round(sum(r["share"] for r in hits), 2), [r["name"] for r in hits]


def finance_rank(rows: list[dict]) -> int | None:
    """1-based rank of the highest financial entry among real categories (Radar's "other" bucket excluded)."""
    ranked = [r for r in rows if r["name"].lower() != "other"]
    return next((i + 1 for i, r in enumerate(ranked) if FINANCE.search(r["name"])), None)
