"""More houses whose programme is plain HTML. Checked 2026-12-29."""
import json
import re
from datetime import date, datetime, timedelta

from .common import SourceError, clean, event, fetch, price_text
from .pages import Reitschule

MONTHS = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember")


def quick(url):
    """For sources that need many pages, so that a hanging server cannot use up the time of the whole scan"""
    return fetch(url, timeout=15)


def ajax(url):
    """Some pages only hand out more entries to a request that says it comes from their own script."""
    return fetch(url, timeout=15, headers={"X-Requested-With": "XMLHttpRequest"})


def flat(page):
    return re.sub(r"\s+", " ", page)


def first(pattern, text):
    m = re.search(pattern, text)
    return m[1] if m else None


def dates(text):
    """Every dd.mm.yyyy or d.m.yy in the text"""
    return [date(int(y) + (2000 if len(y) == 2 else 0), int(m), int(d))
            for d, m, y in re.findall(r"\b(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4}|\d\d)\b", text)]


def clock(text):
    """The first time in "14 - 16 Uhr", "17–18:45 Uhr" or "15.00 - 19.00" """
    m = re.match(r"\D*?(\d{1,2})(?:[.:](\d\d))?(?!\d)", text or "")
    return f"{int(m[1]):02}:{m[2] or '00'}" if m and int(m[1]) < 24 else None


def entrance(text):
    """Free text -> (price, free)"""
    low = clean(text).lower()
    if "kollekte" in low:
        return "Kollekte", False
    values = [float(n) for n in re.findall(r"\d+(?:\.\d\d)?", low.split("(")[0])]
    if not values and re.search(r"\bfrei\b|kostenlos|gratis", low):
        return "Gratis", True
    return price_text(values)


def in_window(start, end, lo, hi):
    return start <= hi and (end or start) >= lo


def summary(events, bad, last, hi):
    notes = [f"{bad} Einträge unlesbar"] if bad else []
    if last is None or last <= hi:
        notes.append(f"Programm reicht nur bis {last}")
    return events, bool(notes), "; ".join(notes)


class Dampfzentrale:
    ID, NAME = "dampfzentrale", "Dampfzentrale"
    URL = "https://www.dampfzentrale.ch/"
    CATS = {"listening": "music", "das gespräch": "talk"}

    @classmethod
    def parse(cls, page, lo, hi):
        items = re.split(r'<div class="[^"]*\bevent-entry\b', flat(page))[1:]
        if not items:
            raise SourceError("no programme entries in the page")
        out, bad, last = [], 0, None
        for item in items:
            title, link = first(r"<h2[^>]*>(.*?)</h2>", item), first(r'<a href="(https://[^"]+/event/[^"]+)"', item)
            day = dates(first(r'<div class="event-meta(.*?)(?:<time>|</a>)', item) or "")
            if not (title and link and day):
                bad += 1
                continue
            last = max(last, day[0]) if last else day[0]
            if not lo <= day[0] <= hi:
                continue
            tag = clean(first(r'<span class="tag[^>]*>(.*?)</span>', item)).lower()
            banner = clean(first(r'class="banner [^>]*>(.*?)</div>', item)).lower()
            out.append(event(
                title=title, subtitle=first(r"<h3[^>]*>(.*?)</h3>", item), date=day[0],
                time=clock(first(r"<time>(.*?)</time>", item)), venue="Dampfzentrale", url=link, source=cls.ID,
                category=cls.CATS.get(tag, "other"), tags=[tag] if tag else [],
                image=first(r"background-image: url\(([^)]+)\)", item)
                or first(r'<img class="[^"]*w-100[^"]*" src="([^"]+)"', item),
                status="cancelled" if "abgesagt" in banner else "postponed" if "verschoben" in banner else
                "sold_out" if "ausverkauft" in banner else "scheduled"))
        return summary(out, bad, last, hi)

    @classmethod
    def scan(cls, lo, hi):
        return cls.parse(fetch(cls.URL), lo, hi)


class CafeKairo:
    ID, NAME = "kairo", "Café Kairo"
    URL = "https://www.cafe-kairo.ch/programm"
    CATS = {"konzert": "music", "show": "stage", "lesung": "talk", "theater": "stage", "film": "film"}

    @classmethod
    def parse(cls, page, lo, hi):
        items = re.findall(r'<article class="content_block line" id="kultur_\d+">(.*?)</article>', flat(page))
        if not items:
            raise SourceError("no programme entries in the page")
        out, bad, last = [], 0, None
        for item in items:
            # The machine-readable time claims a Californian time zone, but means local time.
            when = re.search(r'<time datetime="(\d{4}-\d\d-\d\d)T(\d\d:\d\d)', item)
            title, link = first(r"<h2[^>]*>(.*?)</h2>", item), first(r'<a href="([^"]+)">Permalink', item)
            if not (when and title and link):
                bad += 1
                continue
            day = date.fromisoformat(when[1])
            last = max(last, day) if last else day
            if not lo <= day <= hi:
                continue
            kind = clean(first(r'<p class="uppercase">(.*?)</p>', item)).lower()
            head = clean(first(r"</h2> ?<p>(.*?)</p>", item))
            cost = first(r"<p>((?:ab )?\d+(?: oder \d+)* Franken)</p>", item)
            price, free = entrance(cost) if cost else (None, None)
            out.append(event(
                title=title, subtitle=head if len(head) <= 80 and not re.search(r"[!?]", head) else None, date=day,
                time=clock(first(r"Start (\d\d[.:]\d\d)", item)) or when[2], venue="Café Kairo", url=link,
                source=cls.ID, category=cls.CATS.get(kind, "other"), tags=[kind] if kind in cls.CATS else [],
                price=price, free=free, image=first(r'<img src="([^"]+/kultur/[^"]+)"', item)))
        return summary(out, bad, last, hi)

    @classmethod
    def scan(cls, lo, hi):
        return cls.parse(fetch(cls.URL), lo, hi)


class Bernexpo:
    ID, NAME = "bernexpo", "Bernexpo"
    URL = "https://bernexpo.ch/de/kalender"
    CATS = {"konzert": "music", "show": "stage"}

    @classmethod
    def parse(cls, page, lo, hi):
        items = re.split(r'data-controller="agenda-card"', flat(page))[1:]
        if not items:
            raise SourceError("no calendar entries in the page")
        out, bad, last = [], 0, None
        for item in items:
            title, days = first(r"<h3[^>]*>(.*?)</h3>", item), dates(first(r">Datum</p>(.*?)</div>", item) or "")
            place = clean(first(r">Ort</p>(.*?)</div>", item))
            if not (title and days and place):
                bad += 1
                continue
            start, end = days[0], days[-1] if len(days) > 1 else None
            last = max(last, start) if last else start
            # They also list their fairs in other cities.
            if not in_window(start, end, lo, hi) or not re.search(r"bernexpo|festhalle", place, re.I):
                continue
            kind = clean(first(r'w-fit">(.*?)</div>', item)).lower()
            link = first(r'data-track-text="Mehr infos"[^>]*href="(https://[^"]+)"', item)
            out.append(event(
                title=title, date=start, date_end=end, venue="Festhalle" if "festhalle" in place.lower() else "Bernexpo",
                url=link if link and not link.endswith("/eventinformationen") else cls.URL, source=cls.ID,
                category=cls.CATS.get(kind, "other"), tags=[kind] if kind and kind != "event" else [],
                image=first(r'<img [^>]*src="([^"]+)"', item)))
        return summary(out, bad, last, hi)

    @classmethod
    def scan(cls, lo, hi):
        return cls.parse(fetch(cls.URL), lo, hi)


class KinoRex:
    """One entry per film, with all its show times. The programme is published about one week ahead."""
    ID, NAME = "rex", "Kino Rex"
    URL = "https://www.rexbern.ch/programm"

    @classmethod
    def parse(cls, page, lo, hi):
        items = re.split(r"<rex-programme-item\b", flat(page))[1:]
        if not items:
            raise SourceError("no films in the page")
        out, bad, last = [], 0, None
        for item in items:
            title, link = first(r"<h4[^>]*>(.*?)</h4>", item), first(r'href="(/[a-z]+/[^"]+)"', item)
            shows = {datetime.strptime(s, "%b %d %Y %H:%M") for s in
                     re.findall(r'datetime="[A-Z][a-z]{2} ([A-Z][a-z]{2} \d\d \d{4} \d\d:\d\d)', item)}
            if not (title and link and shows):
                bad += 1
                continue
            last = max([last, max(shows).date()]) if last else max(shows).date()
            about = clean(first(r'<h5[^>]*programme-item-subtitle[^>]*>(.*?)</h5>', item)).replace("\u200b", "")
            for show in sorted(shows):
                if lo <= show.date() <= hi:
                    out.append(event(
                        title=title, subtitle=about, date=show.date(), time=show.strftime("%H:%M"), venue="Kino REX",
                        url="https://www.rexbern.ch" + link, source=cls.ID, category="film",
                        image=first(r'<img [^>]*src="([^"]+)"', item)))
        return summary(out, bad, last, hi)

    @classmethod
    def scan(cls, lo, hi):
        return cls.parse(fetch(cls.URL), lo, hi)


class Progr:
    """The agenda loads two weeks at a time. An exhibition is repeated on every open day."""
    ID, NAME = "progr", "Progr"
    URL = "https://www.progr.ch/de/agenda/"
    MAX_PAGES = 6
    CATS = {"konzert": "music", "musik": "music", "dj": "club", "party": "club", "film": "film", "theater": "stage",
            "tanz": "stage", "performance": "stage", "ausstellung": "art", "vernissage": "art", "bildende kunst": "art",
            "lesung": "talk", "podium": "talk", "diskussion": "talk", "künstlergespräch": "talk", "vortrag": "talk"}
    RANGE = re.compile(r"(\d\d)\.\s?(?:(\d\d)\.\s?)?(\d{4})?\s?–\s?(\d\d)\.(\d\d)\.(\d{4})")

    @classmethod
    def period(cls, text):
        """"06. – 30.01.2027" -> (first day, last day)"""
        m = cls.RANGE.search(text)
        if not m:
            return None
        end = date(int(m[6]), int(m[5]), int(m[4]))
        start = date(int(m[3] or m[6]), int(m[2] or m[5]), int(m[1]))
        return (start.replace(year=start.year - 1) if start > end else start), end

    @classmethod
    def parse(cls, html, lo, hi):
        """-> (events, unreadable entries). Runs still appear once per day, see `join`."""
        out, bad = [], 0
        for item in re.findall(r'<article class="event\b.*?</article>', flat(html)):
            day, path = first(r'data-g-date="([\d-]{10})"', item), first(r'data-g-path="([^"]+)"', item)
            title = re.sub(r'<span class="invisible.*?</span>', "", first(r"<h2[^>]*>(.*?)</h2>", item) or "")
            if not (day and path and clean(title)):
                bad += 1
                continue
            day = date.fromisoformat(day)
            if not lo <= day <= hi:
                continue
            details = first(r'<p class="txtdetails">(.*?)</p>', item) or ""
            lines = [clean(x) for x in details.split("<br/>")]
            place = clean(first(r'class="venues">(.*?)</span>', item)) or lines[0] or "PROGR"
            tags = [t.strip() for t in clean(first(r'class="categories">(.*?)</span>', item)).lower().split(",")]
            tags = [t for t in tags if t and t != "sonstiges"]
            hours = next((x for x in lines if re.match(r"\d.*\bUhr", x)), None)
            cost = first(r"Eintritt: </span>(.*?)(?:<|$)", details)
            price, free = entrance(cost) if cost else (None, None)
            run = cls.period(clean(details)) if "ausstellung" in tags else None
            picture = (first(r'(/files/resize\(800x\d+\)/[^" ,]+) 800w', item)
                       or first(r'<img src="(/files/[^"]+)"', item))
            out.append(event(
                title=title, date=run[0] if run else day, date_end=run[1] if run else None, days=[day.isoformat()] if run
                else None, time=clock(hours), venue=place, url=cls.URL + path, source=cls.ID, tags=tags,
                category=next((cls.CATS[t] for t in tags if t in cls.CATS), "other"), price=price, free=free,
                image="https://www.progr.ch" + picture if picture else None,
                status="sold_out" if "status soldout" in item else
                "cancelled" if re.search(r'class="status[^>]*>\s*<span>Abgesagt', item) else "scheduled"))
        return out, bad

    @staticmethod
    def join(events):
        """The daily entries of one exhibition, also with other hours -> one event with its open days"""
        out, runs = [], {}
        for e in events:
            key = (e["title"], e["venue"])
            known = runs.get(key) if e["date_end"] else None
            if known:
                known["days"] = sorted({*known["days"], *e["days"]})
                known["date"], known["date_end"] = min(known["date"], e["date"]), max(known["date_end"], e["date_end"])
                known["time"] = known["time"] if known["time"] == e["time"] else None
                continue
            if e["date_end"]:
                runs[key] = e
            out.append(e)
        return out

    @classmethod
    def scan(cls, lo, hi, get=quick, more_days=ajax):
        page = get(cls.URL)
        if 'id="agendalist"' not in page:
            raise SourceError("no agenda in the page")
        events, bad = cls.parse(page, lo, hi)
        offset = first(r'data-g-offset="(\d+)"', page)
        for _ in range(cls.MAX_PAGES):
            if not offset or datetime.fromtimestamp(int(offset)).date() > hi:
                break
            try:
                more = json.loads(more_days(f"{cls.URL}?method=getData&offset={offset}&daycount=14"))
                found, unreadable = cls.parse(more["data"], lo, hi)
            except (SourceError, ValueError, KeyError, TypeError):  # keep the days that were readable
                return cls.join(events), True, f"spätere Tage fehlen ab {datetime.fromtimestamp(int(offset)).date()}"
            events, bad = events + found, bad + unreadable
            offset = str(more.get("offset") or "") if str(more.get("hasmore")) == "1" else ""
        return cls.join(events), bad > 0, f"{bad} Einträge unlesbar" if bad else ""


class Generationenhaus:
    """The list has dates without a year; time, price and longer periods are only on the page of each entry."""
    ID, NAME = "begh", "Berner Generationenhaus"
    URL = "https://www.begh.ch/veranstaltungen"
    MAX_PAGES = 4

    @classmethod
    def tiles(cls, page, lo):
        """-> [(day, or None for a period; title; link; picture)], unreadable entries"""
        out, bad = [], 0
        for item in re.split(r'<div class="teaser-tile">', flat(page))[1:]:
            when, title = clean(first(r'class="pretitle[^>]*>(.*?)</div>', item)), first(r"<h2[^>]*>(.*?)</h2>", item)
            link = first(r'href="(/[^"]+)"', item)
            m = re.fullmatch(r"(\d\d?)\. (\w+), (\w+)", when)
            day = Reitschule.day(m[3][:2], int(m[1]), MONTHS.index(m[2]) + 1, lo) if m and m[2] in MONTHS else None
            if not (title and link) or not (day or " - " in when):
                bad += 1
                continue
            picture = (first(r'(/sites/default/files/styles/3_5_md/[^" ,]+)', item)
                       or first(r'<img [^>]*src="(/[^"]+)"', item))
            out.append((day, title, link, picture))
        return out, bad

    @staticmethod
    def details(page):
        """-> (dates, time, price, free)"""
        page = flat(page)

        def box(name):
            return clean(first(rf">\s*{name}\s*</div>(?:\s*</div>)?\s*<div class=\"lead-text[^>]*>(.*?)</div>", page))
        text = clean(page).lower()
        price, free = (None, None)
        if re.search(r"kostenlos|eintritt (?:ist )?frei\b", text):
            price, free = ("Kollekte", False) if "kollekte" in text else ("Gratis", True)
        return dates(box("Datum")), clock(box("Uhrzeit")), price, free

    @classmethod
    def scan(cls, lo, hi, get=quick):
        found, bad, last = {}, 0, None
        for n in range(cls.MAX_PAGES):
            page = get(cls.URL + (f"?page={n}" if n else ""))
            tiles, unreadable = cls.tiles(page, lo)
            if not tiles and not n:
                raise SourceError("no entries in the page")
            bad += unreadable
            found.update({link: (day, title, picture) for day, title, link, picture in tiles})
            last = max([d for d, *_ in found.values() if d], default=None)
            if (last and last > hi) or f"?page={n + 1}" not in page:
                break
        out, failed = [], 0
        for link, (day, title, picture) in found.items():
            if day and not lo <= day <= hi:
                continue
            end, time, price, free = None, None, None, None
            try:
                if failed >= 3:
                    raise SourceError("too many pages failed")
                days, time, price, free = cls.details(get("https://www.begh.ch" + link))
                if not day:
                    day, end = days[0], days[-1]
            except (SourceError, IndexError, ValueError):
                bad += 1
                failed += 1
                if not day:
                    continue
            if in_window(day, end, lo, hi):
                out.append(event(
                    title=title, date=day, date_end=end if end != day else None, time=time, venue=cls.NAME,
                    url="https://www.begh.ch" + link, source=cls.ID, price=price, free=free,
                    image="https://www.begh.ch" + picture if picture else None,
                    status="cancelled" if re.search(r"abgesagt|fällt aus", clean(title).lower()) else "scheduled"))
        return summary(out, bad, last, hi)
