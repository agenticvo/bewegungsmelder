"""python -m scanner [--days 21] [--out data/events.json]

Exit 0: file written, individual sources may still have failed (see `sources`). Exit 1: nothing written, old file kept.
"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import bka
from .jsonld import Gaskessel, VereinAmSee
from .merge import merge
from .pages import BuehnenBern, Reitschule

SOURCES = [Gaskessel, VereinAmSee, BuehnenBern, Reitschule, bka]  # most direct first: a venue beats an agenda


def local_now():
    try:
        return datetime.now(ZoneInfo("Europe/Zurich"))
    except ZoneInfoNotFoundError:  # Windows has no time zone database: use the computer's own zone
        return datetime.now(timezone.utc).astimezone()


def run_source(source, lo, hi):
    info = {"id": source.ID, "name": source.NAME, "url": source.URL}
    try:
        events, partial, note = source.scan(lo, hi)
        return events, {**info, "status": "partial" if partial else "ok", "count": len(events), "note": note}
    except Exception as ex:  # one broken source must not stop the others
        return None, {**info, "status": "fail", "count": 0, "note": f"{type(ex).__name__}: {ex}"[:300]}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="scanner")
    ap.add_argument("--days", type=int, default=21)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "data" / "events.json")
    args = ap.parse_args(argv)
    now = local_now()
    lo, hi = now.date(), now.date() + timedelta(days=args.days - 1)

    with ThreadPoolExecutor() as pool:
        done = list(pool.map(lambda s: run_source(s, lo, hi), SOURCES))
    for _, info in done:
        print(f"{info['status']:8}{info['id']:14}{info['count']:4}  {info['note']}")
    if all(events is None for events, _ in done):
        print("FAILED: no source readable, old file kept", file=sys.stderr)
        return 1

    previous = json.loads(args.out.read_text(encoding="utf-8"))["events"] if args.out.exists() else []
    stamp = now.isoformat(timespec="seconds")
    events = merge({info["id"]: ev for ev, info in done}, previous, stamp, lo, hi, [s.ID for s in SOURCES])
    out = {"scanned_at": stamp, "window": {"from": lo.isoformat(), "to": hi.isoformat()},
           "sources": [info for _, info in done], "events": events}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, args.out)
    print(f"{len(events)} events, {lo} to {hi} -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
