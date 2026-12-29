"""Berner Kulturagenda, read from the JSON its own website loads.

What the API does (checked 2026-12-29):
- It returns one row per occurrence. A run such as an exhibition repeats with a different `next_date` for each open day.
- `limit` counts rows, not events, and above about 2000 it silently falls back to 50. The list ends about four weeks ahead.
- Different opening hours of one exhibition are separate entries with the same name and place.
"""
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta

from .common import SourceError, clean, event, fetch, parse_dt, price_text

ID, NAME = "bka", "Berner Kulturagenda"
URL = "https://www.bka.ch/agenda"
API = "https://www.bka.ch/api/events?limit=2000"

# Proposal, still open in SPEC.md: Bern plus neighbouring municipalities. Compared by city, because the
# source's own regions put Fribourg into "Region Bern" and places in Bern into "Restlicher Kanton".
AREA = {
    "bern", "köniz", "liebefeld", "wabern", "niederwangen", "schliern", "ostermundigen", "ittigen", "worblaufen",
    "muri bei bern", "gümligen", "zollikofen", "bremgarten bei bern", "bolligen", "münchenbuchsee", "wohlen bei bern",
    "hinterkappelen", "kehrsatz", "belp", "worb", "stettlen", "vechigen", "boll", "moosseedorf", "urtenen-schönbühl",
    "frauenkappelen", "allmendingen",
}
CATS = {
    "Musik": "music", "Pop/Rock": "music", "Jazz/Blues": "music", "Klassik": "music", "Experimental": "music",
    "Oper": "music", "Clubbing": "club", "Film": "film", "Theater": "stage", "Bühne": "stage", "Kleintheater": "stage",
    "Tanz": "stage", "Performance": "stage", "Artistik": "stage", "Kunst": "art", "Ausstellungen & Kulturerbe": "art",
    "Im Gespräch": "talk", "Begegnungen": "talk", "Literatur": "talk", "Spoken Word": "talk",
}
AUDIENCE_TAGS = {"Für Kinder und Jugendliche": "kinder", "Für Senior:innen": "senior:innen"}
STATUS = {"confirmed": "scheduled", "full": "sold_out", "canceled": "cancelled", "cancelled": "cancelled",
          "postponed": "postponed"}


def label(x):
    lab = (x or {}).get("label")
    return lab.get("de") if isinstance(lab, dict) else None


def in_area(city):
    return clean(city).lower().replace(" b. bern", " bei bern") in AREA


def price(rates):
    values, kollekte = [], False
    for r in rates or []:
        name = label({"label": (r.get("labels") or {}).get("designation")}) or r.get("designation") or ""
        kollekte = kollekte or "kollekte" in name.lower()
        try:
            values.append(float(str(r.get("price")).replace(",", ".")))
        except ValueError:
            pass
    if kollekte and not any(values):
        return "Kollekte", False
    return price_text(values)


def title(e):
    """Some organisers add their own name to the title or leave the "copy of" from duplicating an entry."""
    t = re.sub(r"^Kopie von\s+", "", clean(e["name"]))
    org = clean((e.get("organization") or {}).get("name"))
    return (re.sub(rf"\s*[-–|]\s*{re.escape(org)}$", "", t) if org else t) or t


def image(e):
    """The source offers small versions of every picture. Prefer them to the original upload."""
    first = (e.get("images") or [{}])[0]
    return first.get("url_webp_size_1024_q_65") or first.get("url")


def is_run(e):
    if not e.get("date_to"):
        return False
    return datetime.fromisoformat(e["date_to"]) - datetime.fromisoformat(e["date_from"]) > timedelta(hours=24)


def parse(text, lo, hi):
    try:
        raw = json.loads(text)
        rows = [e for month in raw["data"] for e in month["events"]]
    except (ValueError, KeyError, TypeError) as ex:
        raise SourceError(f"unexpected API answer: {ex!r}") from ex
    if not rows:
        raise SourceError("API returned no events")

    by_id, open_days = {}, defaultdict(set)
    for e in rows:
        by_id[e["id"]] = e
        nxt = e.get("next_filtered_date") or e.get("next_date")
        if nxt:
            open_days[e["id"]].add(nxt[:10])
    with_dates = {e["mainevent_id"] for e in by_id.values() if e.get("mainevent_id")}

    singles, runs, notes, last = [], {}, defaultdict(int), None
    for e in by_id.values():
        try:
            day, time = parse_dt(e["date_from"])
            end = parse_dt(e["date_to"])[0] if e.get("date_to") else day
        except (KeyError, TypeError, ValueError):
            notes["Datum unlesbar"] += 1
            continue
        last = max(last, day) if last else day
        run = is_run(e)
        if run and e["id"] in with_dates:
            continue  # umbrella entry, its single dates are listed separately
        days = {d for d in open_days[e["id"]] if lo.isoformat() <= d <= hi.isoformat()} if run else set()
        if run:
            if end < lo or day > hi or (e.get("recurrence") == "week" and not days):
                continue
        elif not lo <= day <= hi:
            continue
        place = e.get("place") or e.get("place_proposed") or {}
        if not place.get("name"):
            notes["ohne Ort"] += 1
            continue
        if not in_area(place.get("city")):
            notes["ausserhalb Gebiet"] += 1
            continue
        if e.get("event_status") not in STATUS:
            notes[f"Status unbekannt: {e.get('event_status')}"] += 1
            continue
        cats = [c for c in map(label, e.get("categories") or []) if c]
        main = label(e.get("print_category"))
        tags = [c.lower() for c in cats]
        if label(e.get("audience")) in AUDIENCE_TAGS:
            tags.append(AUDIENCE_TAGS[label(e["audience"])])
        text_price, free = price(e.get("rates"))
        ev = event(
            title=title(e), date=day, time=None if time == "00:00" else time,
            date_end=end if run else None, days=days if e.get("recurrence") == "week" else None,
            venue=place["name"], city=place.get("city"), url="https://www.bka.ch/event/" + e["slug"], source=ID,
            category=next((CATS[c] for c in [main, *cats] if c in CATS), "other"), tags=tags,
            price=text_price, free=free, status=STATUS[e["event_status"]], image=image(e))
        if not run:
            singles.append(ev)
            continue
        key = (ev["title"].lower(), ev["venue"].lower(), ev["date"])
        first = runs.setdefault(key, ev)
        if first is not ev:  # same exhibition, other weekdays or hours
            first["days"] = sorted({*(first["days"] or []), *(ev["days"] or [])}) or None
            first["date_end"] = max(first["date_end"], ev["date_end"])
            if first["time"] != ev["time"]:
                first["time"] = None
    # The list is cut by row count, so its last day may be incomplete.
    partial = last is None or last <= hi
    if partial:
        notes[f"API reicht nur bis {last}"] = 1
    return singles + list(runs.values()), partial, "; ".join(f"{k} ({n})" for k, n in notes.items())


def scan(lo, hi):
    return parse(fetch(API), lo, hi)
