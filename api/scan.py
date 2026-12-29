"""Daily scan on Vercel (see `schedules` in vercel.json). Reads the last events.json from Blob, scans, writes it back.

Deploys never scan. The address is public, so there is one scan per day at most: nobody can use it to flood the sources.
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vercel import blob  # noqa: E402

from scanner.__main__ import dump, scan  # noqa: E402

PATH = "events.json"
HOUR = 4  # UTC, the hour in vercel.json


def due(scanned_at, now):
    """True if the last scan is from before the latest scheduled time."""
    slot = now.replace(hour=HOUR, minute=0, second=0, microsecond=0)
    return datetime.fromisoformat(scanned_at) < (slot if slot <= now else slot - timedelta(days=1))


async def load():
    """-> last events.json, or None before the first scan. Any other error stops the run, so good data is never lost."""
    try:
        return json.loads((await blob.get_blob(PATH, access="public")).body)
    except blob.BlobNotFoundError:
        return None


async def run():
    """-> (HTTP status, message)"""
    last = await load()
    if last and not due(last["scanned_at"], datetime.now(timezone.utc)):
        return 200, f"nothing to do, scanned at {last['scanned_at']}"
    out, lines = scan(lambda: last["events"] if last else [])
    print("\n".join(lines))
    if out is None:
        return 502, "no source readable, old data kept"
    await blob.put_blob(PATH, dump(out).encode("utf-8"), access="public", content_type="application/json",
                        allow_overwrite=True, cache_control_max_age=60)
    return 200, f"{len(out['events'])} events, scanned at {out['scanned_at']}"


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            token = self.headers.get("x-vercel-oidc-token")
            if token:  # Vercel hands functions their Blob access per request, the SDK reads it from here
                os.environ["VERCEL_OIDC_TOKEN"] = token
            status, message = asyncio.run(run())
        except Exception as ex:
            print(f"scan failed: {ex!r}", file=sys.stderr)
            status, message = 500, "scan failed, old data kept"
        print(message)
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write((message + "\n").encode("utf-8"))
