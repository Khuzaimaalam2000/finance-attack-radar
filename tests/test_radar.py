"""Offline tests on recorded-shape Radar responses (no API token needed)."""
import json
import math
from pathlib import Path

from radar import collect, store
from radar.analysis import change_24h, spikes
from radar.build import build, derive

FIX = Path(__file__).parent / "fixtures" / "raw.json"


def test_parsers_handle_radar_shapes():
    snap = collect.parse(json.loads(FIX.read_text()))
    assert snap["l7_top_target"][0] == {"code": "US", "name": "United States", "share": 28.5}
    assert snap["l7_top_origin"][1]["code"] == "ID"
    assert snap["l7_industry"][0] == {"name": "Computer Software", "share": 24.07}
    assert snap["l7_vertical_7d"]["groups"]["Finance"][3] == 6.2
    assert len(snap["l7_series"]["values"]) == 167          # newest (still-counting) hour dropped
    assert "l3_top_origin" in snap["errors"]          # a failed endpoint is recorded, not fatal


def test_finance_share_and_rank_use_radar_labels():
    rows = [{"name": "other", "share": 14.0}, {"name": "Computer Software", "share": 24.1},
            {"name": "Financial Services", "share": 2.4}, {"name": "Cryptocurrency", "share": 2.3}]
    share, names = collect.finance_share(rows)
    assert share == 2.4 and names == ["Financial Services"]        # crypto is not counted as finance
    assert collect.finance_rank(rows) == 2                          # Radar's "other" bucket isn't a rank


def test_spikes_ignore_normal_daily_cycle_and_catch_a_burst():
    ts = [f"t{i}" for i in range(168)]
    calm = [0.5 + 0.2 * math.sin(i / 24 * 2 * math.pi) for i in range(168)]
    assert spikes(ts, calm) == []
    burst = calm[:]; burst[160] = 3.0
    found = spikes(ts, burst)
    assert [s["ts"] for s in found] == ["t160"] and found[0]["ratio"] > 5


def test_change_24h():
    assert change_24h([1.0] * 24 + [1.5] * 24) == 50.0
    assert change_24h([1.0] * 10) is None


def test_history_movers_and_dashboard_data(tmp_path):
    snap = collect.parse(json.loads(FIX.read_text()))
    con = store.connect(tmp_path / "h.db")
    old = dict(snap, taken_at="2026-12-10T06:00:00+00:00",
               l7_top_target=[{"code": "US", "name": "United States", "share": 20.0},
                              {"code": "SG", "name": "Singapore", "share": 15.0}])
    store.save(con, old, derive(old))
    snap["taken_at"] = "2026-12-20T06:00:00+00:00"
    store.save(con, snap, derive(snap))
    data = json.loads(build(con, snap, tmp_path / "data.json").read_text())
    movers = {m["code"]: m for m in data["movers"]["l7_target"]}
    assert movers["US"]["delta"] == 8.5 and movers["SG"]["delta"] == -5.9
    assert data["finance"]["vertical"]["share_24h"] == 5.57 and data["finance"]["vertical"]["rank"] == 3
    assert data["finance"]["industry"]["share_24h"] == 2.4 and data["finance"]["industry"]["rank"] == 5
    assert data["finance"]["vertical"]["daily"][-1]["day"] == "2026-12-19"   # snapshot day (partial) excluded
    assert all(r["name"] != "other" for r in data["industries"])
    assert data["history"]["snapshots"] == 2 and len(data["spike_log"]) == 1
