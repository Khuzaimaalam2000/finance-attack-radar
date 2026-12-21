"""Command line entry point.

    python -m radar probe      # call every endpoint once, save raw responses to data/samples/, print a summary
    python -m radar collect    # fetch, store history, rebuild docs/data.json
    python -m radar build      # rebuild docs/data.json from the last snapshot and stored history
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from radar import collect, store
from radar.build import build, derive

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    try:  # python.org builds on macOS ship without root certificates
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    except ImportError:
        pass


def describe(value, depth=0) -> str:
    if isinstance(value, dict):
        keys = list(value)[:8]
        return "{" + ", ".join(f"{k}: {describe(value[k], depth + 1)}" for k in keys) + (", ..." if len(value) > 8 else "") + "}" if depth < 2 else f"dict({len(value)})"
    if isinstance(value, list):
        return f"list[{len(value)}]" + (f" of {describe(value[0], depth + 1)}" if value and depth < 2 else "")
    return type(value).__name__


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="radar", description="Finance Attack Radar")
    p.add_argument("command", choices=["probe", "collect", "build"])
    p.add_argument("--raw", type=Path, help=argparse.SUPPRESS)  # use saved raw responses (tests)
    args = p.parse_args(argv)
    load_env()
    out = ROOT / "docs" / "data.json"

    if args.command == "probe":
        raw = collect.fetch_raw()
        (DATA / "samples").mkdir(parents=True, exist_ok=True)
        for name, result in raw.items():
            (DATA / "samples" / f"{name}.json").write_text(json.dumps(result, indent=1)[:200_000])
            status = "ERROR " + result["_error"][:120] if "_error" in result else describe(result)
            print(f"{name:<16} {status}")
        snap = collect.parse(raw)
        ok = [k for k in collect.ENDPOINTS if k in snap]
        print(f"\nParsed {len(ok)}/{len(collect.ENDPOINTS)} endpoints. Samples saved in data/samples/.")
        for k, v in snap["errors"].items():
            print(f"  ! {k}: {v[:160]}")
        return 1 if snap["errors"] else 0

    if args.command == "collect":
        raw = json.loads(args.raw.read_text()) if args.raw else collect.fetch_raw()
        snap = collect.parse(raw)
        if len(snap["errors"]) == len(collect.ENDPOINTS):
            print("Every endpoint failed:", next(iter(snap["errors"].values())))
            return 1
        con = store.connect(DATA / "history.db")
        store.save(con, snap, derive(snap))
        (DATA / "latest.json").write_text(json.dumps(snap))
        build(con, snap, out)
        vert, ind = snap.get("l7_vertical"), snap.get("l7_industry")
        print(f"Snapshot {snap['taken_at']}: {len(collect.ENDPOINTS) - len(snap['errors'])}/{len(collect.ENDPOINTS)} endpoints ok")
        if vert:
            print(f"  Finance vertical: {collect.finance_share(vert)[0]}% of web attacks (#{collect.finance_rank(vert)})")
        if ind:
            print(f"  Financial Services industry: {collect.finance_share(ind)[0]}% (#{collect.finance_rank(ind)})")
        for k, v in snap["errors"].items():
            print(f"  ! {k}: {v[:160]}")
        print(f"Dashboard data: {out}")
        return 0

    snap = json.loads((DATA / "latest.json").read_text())
    build(store.connect(DATA / "history.db"), snap, out)
    print(f"Dashboard data: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
