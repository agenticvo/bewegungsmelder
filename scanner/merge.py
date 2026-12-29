"""One event from many sources: validate, deduplicate, give stable ids, keep history."""
import re
from collections import defaultdict
from datetime import date
from difflib import SequenceMatcher

from .common import slug

FILLER = {"ausstellung", "konzert", "live", "bern", "der", "die", "das", "im", "in", "mit", "und", "w", "the"}
SEVERITY = ("scheduled", "sold_out", "postponed", "cancelled")
# Sources name the same house differently, or name the room.
VENUES = [(re.compile(p), key) for p, key in (
    (r"^vidmar", "vidmarhallen"), (r"^stadttheater(-mansarde|-foyer)?$", "stadttheater"), (r"^tojo", "tojo-theater"),
    (r"turnhalle.*progr|progr.*turnhalle|^bee-flat", "progr-turnhalle"), (r"progr.*aula|aula.*progr", "progr-aula"),
    (r"^(auditorium-hkb|hkb-auditorium|hochschule-der-kuenste)", "hkb-auditorium"),
    (r"^erlacherhof", "erlacherhof"), (r"nydeggkirche", "nydeggkirche"),
    (r"^kulturpunkt", "kulturpunkt"), (r"sonarraum", "sonarraum"),
    (r"^(konservatorium|konsi)", "konservatorium"), (r"^(roessli|sous-?le-?pont)", "roessli-sous-le-pont"),
    (r"^(.+)-grosser-saal$", r"\1"),
)]
MAX_GAP = 90  # minutes; venues list doors, agendas list the start


def valid(e):
    try:
        date.fromisoformat(e["date"])
    except (KeyError, TypeError, ValueError):
        return False
    return bool(e.get("title") and e.get("venue") and str(e.get("url", "")).startswith(("https://", "http://")))


def venue_key(e):
    key = "-".join(w for w in slug(e["venue"]).split("-") if w != "bern")
    for pattern, name in VENUES:
        key = pattern.sub(name, key) if name.startswith("\\") else name if pattern.search(key) else key
    return key


def words(title):
    all_words = set(slug(title, 200).split("-"))
    return (all_words - FILLER) or all_words


def similar(a, b):
    x, y = words(a["title"]), words(b["title"])
    if x <= y or y <= x:
        return True
    p, q = (slug(t["title"], 200).replace("-", "") for t in (a, b))
    if p == q:
        return True
    # Rachmaninow / Rachmaninov: nearly the same letters at the same minute, but never "Teil 1" / "Teil 2"
    return (a["time"] is not None and a["time"] == b["time"] and re.findall(r"\d+", p) == re.findall(r"\d+", q)
            and SequenceMatcher(None, p, q).ratio() >= 0.93)


def minutes(t):
    return int(t[:2]) * 60 + int(t[3:])


def same(a, b):
    """The same happening, told by two entries?"""
    if a["date_end"] != b["date_end"] or venue_key(a) != venue_key(b):
        return False
    if a["date"] != b["date"]:  # two sources may disagree about the first day of an exhibition, not about the last
        return bool(a["date_end"]) and a["source"] != b["source"] and words(a["title"]) == words(b["title"])
    gap = abs(minutes(a["time"]) - minutes(b["time"])) if a["time"] and b["time"] else 0
    x, y = words(a["title"]), words(b["title"])
    if a["source"] == b["source"]:  # two shows on one day are two events
        exact = a["time"] is not None and a["time"] == b["time"] and not a["date_end"]
        # entered twice, once with more words: same minute, same room, at least three words in common
        return gap == 0 and (x == y or (exact and len(x & y) >= 3 and (x <= y or y <= x)))
    numbers = [re.findall(r"\d+", e["title"]) for e in (a, b)]
    if a["time"] and b["time"] and gap <= 30 and len(x & y) >= 3 and numbers[0] == numbers[1]:
        return True  # worded differently, but never "Teil 1" and "Teil 2"
    return gap <= MAX_GAP and similar(a, b)


def listed_daily(run, events):
    """An agenda lists "7 to 10 January" where the venue lists every single day."""
    return [o for o in events if not o["date_end"] and o["source"] != run["source"]
            and run["date"] <= o["date"] <= run["date_end"] and venue_key(o) == venue_key(run) and similar(o, run)]


def open_day(day, events):
    """The venue lists a run, an agenda lists one of its days under the same title."""
    return next((o for o in events if o["date_end"] and not day["date_end"] and o["source"] != day["source"]
                 and o["date"] <= day["date"] <= o["date_end"] and venue_key(o) == venue_key(day)
                 and words(o["title"]) == words(day["title"])), None)


def dedupe(events, priority):
    """`priority`: source ids, most direct first. The most direct entry wins, the others only fill its gaps."""
    out, titles = [], defaultdict(set)
    for e in events:
        titles[e["url"]].add(e["title"])
    for e in sorted(events, key=lambda e: (priority.index(e["source"]), e["date"], e["time"] or "99", e["title"])):
        daily = listed_daily(e, out) if e["date_end"] else []
        if len(daily) > 1:
            for o in daily:
                o["also"] = sorted({*o["also"], e["source"]})
                o["image"] = o.get("image") or e.get("image")
            continue
        twin = next((o for o in out if same(o, e)), None) or open_day(e, out)
        if not twin:
            out.append(e)
            continue
        if e["source"] != twin["source"] and e["source"] not in twin["also"]:
            twin["also"].append(e["source"])
        elif len(e["title"]) > len(twin["title"]) and e["source"] == twin["source"]:
            twin["title"], twin["url"] = e["title"], e["url"]
        if twin["title"].isupper() and not e["title"].isupper() and words(twin["title"]) == words(e["title"]):
            twin["title"] = e["title"]
        if len(titles[twin["url"]]) > 1 and len(titles[e["url"]]) == 1:  # a page about this event beats a full programme
            twin["url"] = e["url"]
        for field in ("time", "subtitle", "image"):
            twin[field] = twin.get(field) or e.get(field)
        if twin["price"] is None:
            twin["price"], twin["free"] = e["price"], e["free"]
        if twin["category"] == "other":
            twin["category"] = e["category"]
        twin["tags"] = sorted({*twin["tags"], *e["tags"]})
        twin["status"] = max(twin["status"], e["status"], key=SEVERITY.index)
    return out


def share_images(events):
    """A show on several dates: a date without a picture takes the one of another date."""
    known = {(slug(e["title"]), venue_key(e)): e["image"] for e in events if e.get("image")}
    for e in events:
        e["image"] = e.get("image") or known.get((slug(e["title"]), venue_key(e)))


def assign_ids(events):
    """date-venue-title. Only a second show on the same day also carries its time."""
    seen = set()
    for e in sorted(events, key=lambda e: (e["date"], e["time"] or "99", e["title"])):
        base = f"{e['date']}-{slug(e['venue'], 30)}-{slug(e['title'])}"
        eid, n = base, 2
        if eid in seen and e["time"]:
            eid = f"{base}-{e['time'].replace(':', '')}"
        while eid in seen:
            eid, n = f"{base}-{n}", n + 1
        seen.add(eid)
        e["id"] = eid


def merge(results, previous, now, lo, hi, priority):
    """`results`: source id -> list of events, or None if the source failed. -> events"""
    pool = []
    for events in results.values():
        for e in events or []:
            if valid(e):
                e["last_verified"] = now
                pool.append(e)
    # A failed source must not empty the portal. Its known events stay, with their old last_verified.
    for old in previous:
        if old["source"] in results and results[old["source"]] is None and valid(old):
            if (old["date_end"] or old["date"]) >= lo.isoformat() and old["date"] <= hi.isoformat():
                pool.append(dict(old))
    events = dedupe(pool, priority)
    share_images(events)
    assign_ids(events)
    known = {o["id"]: o for o in previous}
    for e in events:
        old = known.get(e["id"]) or next((o for o in previous if same(o, e)), None)
        e["first_seen"] = old["first_seen"] if old else now[:10]
    return sorted(events, key=lambda e: (e["date"], e["time"] or "99", e["title"]))
