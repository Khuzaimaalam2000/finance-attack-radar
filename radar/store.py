"""SQLite history, so the dashboard can show trends beyond Radar's rolling windows."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (taken_at TEXT PRIMARY KEY, errors INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS metrics (taken_at TEXT NOT NULL, key TEXT NOT NULL, value REAL,
                                    PRIMARY KEY (taken_at, key));
CREATE TABLE IF NOT EXISTS industry_daily (day TEXT NOT NULL, industry TEXT NOT NULL, share REAL,
                                           PRIMARY KEY (day, industry));
CREATE TABLE IF NOT EXISTS vertical_daily (day TEXT NOT NULL, vertical TEXT NOT NULL, share REAL,
                                           PRIMARY KEY (day, vertical));
CREATE TABLE IF NOT EXISTS country_daily (day TEXT NOT NULL, layer TEXT NOT NULL, direction TEXT NOT NULL,
                                          code TEXT NOT NULL, name TEXT, share REAL,
                                          PRIMARY KEY (day, layer, direction, code));
CREATE TABLE IF NOT EXISTS spikes (layer TEXT NOT NULL, ts TEXT NOT NULL, value REAL, ratio REAL,
                                   first_seen TEXT NOT NULL, PRIMARY KEY (layer, ts));
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def save(con: sqlite3.Connection, snap: dict, derived: dict) -> None:
    t = snap["taken_at"]
    day = t[:10]
    con.execute("INSERT OR REPLACE INTO snapshots VALUES (?, ?)", (t, len(snap["errors"])))
    for key, value in derived["metrics"].items():
        if value is not None:
            con.execute("INSERT OR REPLACE INTO metrics VALUES (?, ?, ?)", (t, key, value))
    # Radar's own daily shares; re-fetching a day simply refreshes it. Radar's newest bucket is
    # today's partial day, so it is refreshed again by later snapshots.
    for key, table in (("l7_industry_7d", "industry_daily"), ("l7_vertical_7d", "vertical_daily")):
        g = snap.get(key)
        if not g:
            continue
        for i, ts in enumerate(g["ts"]):
            for name, vals in g["groups"].items():
                if i < len(vals):
                    con.execute(f"INSERT OR REPLACE INTO {table} VALUES (?, ?, ?)", (ts[:10], name, vals[i]))
    for layer in ("l7", "l3"):
        for direction in ("target", "origin"):
            rows = snap.get(f"{layer}_top_{direction}") or []
            if rows:  # the latest snapshot of the day wins
                con.execute("DELETE FROM country_daily WHERE day=? AND layer=? AND direction=?", (day, layer, direction))
                con.executemany("INSERT INTO country_daily VALUES (?, ?, ?, ?, ?, ?)",
                                [(day, layer, direction, r["code"], r["name"], r["share"]) for r in rows])
    for layer, events in derived["spikes"].items():
        for e in events:
            con.execute("INSERT OR IGNORE INTO spikes VALUES (?, ?, ?, ?, ?)", (layer, e["ts"], e["value"], e["ratio"], t))
    con.commit()
