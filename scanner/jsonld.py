"""Venues that publish schema.org events (JSON-LD) in their programme page."""
import json
import re

from .common import SourceError, clean, event, fetch, parse_dt, price_text

BLOCK = re.compile(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", re.I | re.S)
STATUS = {"EventScheduled": "scheduled", "EventRescheduled": "scheduled", "EventMovedOnline": "scheduled",
          "EventCancelled": "cancelled", "EventPostponed": "postponed"}


def blocks(page):
    """-> (event objects, number of unreadable blocks)"""
    found, bad = [], 0
    for raw in BLOCK.findall(page):
        try:
            data = json.loads(raw, strict=False)
        except ValueError:
            bad += 1
            continue
        for x in data if isinstance(data, list) else [data]:
            for y in (x.get("@graph") or [x]) if isinstance(x, dict) else []:
                kind = y.get("@type") if isinstance(y, dict) else None
                if any(str(k).endswith("Event") for k in (kind if isinstance(kind, list) else [kind])):
                    found.append(y)
    return found, bad


def status(x):
    s = STATUS.get(str(x.get("eventStatus") or "EventScheduled").rsplit("/", 1)[-1], "scheduled")
    offers = x.get("offers") or {}
    offers = offers if isinstance(offers, list) else [offers]
    if s == "scheduled" and offers and all(str(o.get("availability", "")).endswith("SoldOut") for o in offers):
        return "sold_out"
    return s


def read(page, build, lo, hi):
    found, bad = blocks(page)
    if not found:
        raise SourceError("no schema.org events in the page")
    out = []
    for x in found:
        try:
            day, time = parse_dt(x["startDate"])
            if lo <= day <= hi:
                out.append(build(x, day, time))
        except (KeyError, TypeError, ValueError):
            bad += 1
    return out, bad > 0, f"{bad} Einträge unlesbar" if bad else ""


class Gaskessel:
    ID, NAME = "gaskessel", "Gaskessel"
    URL = "https://gaskessel.ch/programm/"
    NOT_ENTRY = re.compile(r"soli|tisch|essen", re.I)  # voluntary extra, or price of a table or a meal
    CLUB = re.compile(r"techno|house|trance|disco|drum|\bdnb\b|openformat|electro|bass", re.I)

    @classmethod
    def details(cls, page):
        """url path -> title, line-up, genres and prices, which the JSON-LD lacks or mixes together"""
        out = {}
        for art in re.findall(r"<article\b.*?</article>", page, re.S):
            path = re.search(r'data-url="([^"]+)"', art)
            title = re.search(r'class="eventname">(.*?)</h2>', art, re.S)
            if not path or not title:
                continue
            sub = re.search(r'class="subtitle">(.*?)</div>', art, re.S)
            genre = re.search(r'class="eventgenre">(.*?)</div>', art, re.S)
            poster = re.search(r'<img[^>]*class="posterblock"[^>]*src="(/[^"]+)"', art)
            prices = []
            for name, value in re.findall(r'class="tcell">(.*?)</div>\s*<div class="tcell">(.*?)</div>', art, re.S):
                m = re.fullmatch(r"(\d+)(?:\.(\d\d)|\.[-–])", clean(value))
                if m and not cls.NOT_ENTRY.search(clean(name)):
                    prices.append(float(f"{m[1]}.{m[2] or 0}"))
            genres = [g.strip().lower() for g in clean(genre[1]).split(",")] if genre else []
            head = clean(" ".join([title[1], sub[1] if sub else ""])).lower()
            out[path[1]] = {
                "title": title[1], "subtitle": sub[1] if sub else None, "tags": [g for g in genres if g],
                "prices": prices, "sold_out": "ausverkauft" in head or "sold out" in head,
                "image": "https://gaskessel.ch" + poster[1] if poster else None,
            }
        return out

    @classmethod
    def parse(cls, page, lo, hi):
        details = cls.details(page)

        def build(x, day, time):
            d = details.get(x["url"].replace("https://gaskessel.ch", ""), {})
            tags = d.get("tags", [])
            price, free = price_text(d.get("prices"))
            category = "club" if cls.CLUB.search(" ".join(tags)) else "music" if tags else "other"
            st = status(x)
            return event(title=d.get("title") or x["name"], subtitle=d.get("subtitle"), date=day, time=time,
                         venue="Gaskessel", url=x["url"], source=cls.ID, category=category, tags=tags, price=price,
                         free=free, status="sold_out" if st == "scheduled" and d.get("sold_out") else st,
                         image=d.get("image"))
        return read(page, build, lo, hi)

    @classmethod
    def scan(cls, lo, hi):
        return cls.parse(fetch(cls.URL), lo, hi)


class VereinAmSee:
    ID, NAME = "vereinamsee", "Verein am See"
    URL = "https://www.vereinamsee.ch/veranst/alle/"
    SPECIAL = "https://www.vereinamsee.ch/veranst/spezielle/"

    @classmethod
    def parse(cls, page, special, lo, hi):
        """`page` lists everything but only the next 24 dates; `special` leaves out weekly ones and reaches further."""
        def build(x, day, time):
            offers = x.get("offers") or {}
            loc = x.get("location") or {}
            try:
                price, free = price_text([float(offers["price"])])
            except (KeyError, TypeError, ValueError):
                price, free = None, None
            # An entry without a place is at the association's own house.
            return event(title=x["name"], date=day, time=time, venue=clean(loc.get("name")) or "Werkhof Egelsee",
                         url=offers.get("url") or x["url"], source=cls.ID, price=price, free=free, status=status(x),
                         category="art" if "ausstellung" in clean(x["name"]).lower() else "other")
        events, partial, note = read(page, build, lo, hi)
        listed = {(e["title"], e["date"], e["time"]) for e in events}
        if blocks(special)[0]:  # an empty special list is normal
            more, bad, extra = read(special, build, lo, hi)
            events += [e for e in more if (e["title"], e["date"], e["time"]) not in listed]
            partial, note = partial or bad, note or extra
        last = max(str(x.get("startDate"))[:10] for x in blocks(page)[0])
        if last <= hi.isoformat():
            partial, note = True, "; ".join(filter(None, [note, f"regelmässige Termine nur bis {last}"]))
        return events, partial, note

    @classmethod
    def scan(cls, lo, hi):
        return cls.parse(fetch(cls.URL), fetch(cls.SPECIAL), lo, hi)
