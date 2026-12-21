"""Turn the latest snapshot plus stored history into docs/data.json for the dashboard."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from radar.analysis import change_24h, spikes
from radar.collect import FINANCE, finance_rank, finance_share


def derive(snap: dict) -> dict:
    metrics, events = {}, {}
    for layer in ("l7", "l3"):
        s = snap.get(f"{layer}_series")
        if s:
            metrics[f"{layer}_change_24h"] = change_24h(s["values"])
            events[layer] = spikes(s["ts"], s["values"])
    if snap.get("l7_industry"):
        metrics["finance_industry_share_24h"], _ = finance_share(snap["l7_industry"])
    if snap.get("l7_vertical"):
        metrics["finance_vertical_share_24h"], _ = finance_share(snap["l7_vertical"])
    return {"metrics": metrics, "spikes": events}


def movers(con: sqlite3.Connection, layer: str, direction: str, today: str, days: int = 7) -> list[dict]:
    """Countries whose share of attacks changed most versus the stored snapshot `days` earlier."""
    past_day = con.execute("SELECT MAX(day) FROM country_daily WHERE layer=? AND direction=? AND day<=?",
                           (layer, direction, (date.fromisoformat(today) - timedelta(days=days)).isoformat())).fetchone()[0]
    if not past_day:
        return []
    now = {r["code"]: r for r in con.execute(
        "SELECT * FROM country_daily WHERE day=? AND layer=? AND direction=?", (today, layer, direction))}
    then = {r["code"]: r["share"] for r in con.execute(
        "SELECT code, share FROM country_daily WHERE day=? AND layer=? AND direction=?", (past_day, layer, direction))}
    out = [{"code": c, "name": r["name"], "share": r["share"], "before": then.get(c, 0.0),
            "delta": round(r["share"] - then.get(c, 0.0), 2), "since": past_day} for c, r in now.items()]
    return sorted(out, key=lambda r: -abs(r["delta"]))[:8]


def build(con: sqlite3.Connection, snap: dict, out: Path) -> Path:
    d = derive(snap)
    today = snap["taken_at"][:10]
    ind_share, ind_names = finance_share(snap.get("l7_industry") or [])
    vert_share, vert_names = finance_share(snap.get("l7_vertical") or [])

    def daily(table: str, column: str) -> list[dict]:
        out = {}
        # today's bucket only covers part of the day (UTC), so the trend stops at yesterday
        for r in con.execute(f"SELECT day, {column} AS name, share FROM {table} WHERE day < ? ORDER BY day", (today,)):
            if FINANCE.search(r["name"]):
                out[r["day"]] = round(out.get(r["day"], 0) + r["share"], 2)
        return [{"day": k, "share": v} for k, v in sorted(out.items())]

    vert_daily = daily("vertical_daily", "vertical")
    spike_log = [dict(r) for r in con.execute("SELECT * FROM spikes ORDER BY ts DESC LIMIT 50")]
    first = con.execute("SELECT MIN(taken_at), COUNT(*) FROM snapshots").fetchone()

    data = {
        "generated_at": snap["taken_at"],
        "history": {"since": first[0], "snapshots": first[1], "days_of_finance_data": len(vert_daily)},
        "errors": snap["errors"],
        "series": {k: snap.get(f"{k}_series") for k in ("l7", "l3")},
        "change_24h": {k: d["metrics"].get(f"{k}_change_24h") for k in ("l7", "l3")},
        "spikes_recent": d["spikes"],
        "spike_log": spike_log,
        "finance": {
            "vertical": {"share_24h": vert_share, "names": vert_names, "rank": finance_rank(snap.get("l7_vertical") or []),
                         "of": sum(r["name"].lower() != "other" for r in snap.get("l7_vertical") or []),
                         "daily": vert_daily},
            "industry": {"share_24h": ind_share, "names": ind_names, "rank": finance_rank(snap.get("l7_industry") or []),
                         "of": sum(r["name"].lower() != "other" for r in snap.get("l7_industry") or []),
                         "daily": daily("industry_daily", "industry")},
        },
        "industries": [r for r in snap.get("l7_industry") or [] if r["name"].lower() != "other"][:12],
        "verticals": [r for r in snap.get("l7_vertical") or [] if r["name"].lower() != "other"][:12],
        "mitigation": snap.get("l7_mitigation") or [],
        "l3_vectors": [r for r in snap.get("l3_vector") or [] if r["name"].lower() != "other"][:10],
        "top": {k: snap.get(k) or [] for k in ("l7_top_target", "l7_top_origin", "l3_top_target", "l3_top_origin")},
        "movers": {k: movers(con, *k.split("_"), today) for k in ("l7_target", "l7_origin", "l3_target", "l3_origin")},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":")))
    return out
