"""Venues whose programme is plain HTML without schema.org data."""
import re
from datetime import date, timedelta

from .common import SourceError, clean, event, fetch, price_text


def field(block, cls):
    m = re.search(rf'class="[^"]*(?<![\w-]){cls}(?![\w-])[^"]*"[^>]*>(.*?)</(?:div|p)>', block, re.S)
    return clean(m[1]) if m else ""


class BuehnenBern:
    ID, NAME = "buehnenbern", "Bühnen Bern"
    URL = "https://buehnenbern.ch/spielplan/programm/"
    MAX_PAGES = 12
    CATS = {"schauspiel": "stage", "tanz": "stage", "junges publikum": "stage", "oper": "music", "konzert": "music",
            "berner symphonieorchester": "music", "kammermusik": "music"}

    @classmethod
    def parse(cls, page, lo, hi):
        """-> (events in the window, unreadable entries, last date on the page)"""
        items = re.split(r'<div class="cp-calendar-item[^"]*">', page)[1:]
        if not items:
            raise SourceError("no programme entries in the page")
        out, bad, last = [], 0, None
        for item in items:
            m = re.fullmatch(r"(\d\d)\.(\d\d)\.(\d{4})", field(item, "date"))
            title = field(item, "play-name")
            link = re.search(r'href="(/spielplan/[^"]+)"', item)
            if not m or not title or not link:
                bad += 1
                continue
            day = date(int(m[3]), int(m[2]), int(m[1]))
            last = max(last, day) if last else day
            if not lo <= day <= hi:
                continue
            time = re.fullmatch(r"\d\d:\d\d", field(item, "time"))
            place = field(item, "location") or "Bühnen Bern"
            division = field(item, "division").lower()
            cost = field(item, "prize")
            price, free = price_text([float(n) for n in re.findall(r"\d+(?:\.\d\d)?", cost)])
            if "eintritt frei" in cost.lower():
                price, free = "Gratis", True
            notes = " ".join(clean(x) for x in re.findall(r'info-text">(.*?)</div>', item, re.S)).lower()
            status = ("cancelled" if re.search(r"abgesagt|entfällt|fällt aus", notes) else
                      "postponed" if "verschoben" in notes else
                      "sold_out" if re.search(r'class="sold-out"', item) else "scheduled")
            out.append(event(
                title=title, date=day, time=time[0] if time else None,
                venue="Bühnen Bern (ganzes Haus)" if place == "Ganzes Haus" else place,
                url="https://buehnenbern.ch" + link[1], source=cls.ID, category=cls.CATS.get(division, "other"),
                tags=[division] if division else [], price=price, free=free, status=status))
        return out, bad, last

    @classmethod
    def scan(cls, lo, hi, get=fetch):
        events, bad, last = [], 0, None
        for n in range(1, cls.MAX_PAGES + 1):
            page = get(cls.URL if n == 1 else f"{cls.URL}page{n}")
            more, unreadable, last = cls.parse(page, lo, hi)
            events, bad = events + more, bad + unreadable
            if (last and last > hi) or f"/spielplan/programm/page{n + 1}'" not in page:
                break
        notes = [f"{bad} Einträge unlesbar"] if bad else []
        if last is None or last <= hi:
            notes.append(f"Programm reicht nur bis {last}")
        return events, bool(notes), "; ".join(notes)


class Reitschule:
    """One table for the whole house. Titles are free text, and dates come without a year."""
    ID, NAME = "reitschule", "Reitschule"
    URL = "http://www.reitschule.ch/reitschule/?programm"
    WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
    ROOMS = {"Rössli": "Rössli - Sous le Pont", "SousLePont": "Rössli - Sous le Pont"}  # one bar, two names
    CATS = {"Tojo Theater": "stage", "Kino": "film", "Dachstock": "music", "Rössli": "music", "SousLePont": "music"}
    ROW = re.compile(r'<tr class="prow[^>]*>\s*<td class="date">(.*?)</td>\s*<td class="room">(.*?)</td>\s*'
                     r'<td class="title">(.*?)</td>', re.S)

    @classmethod
    def day(cls, weekday, d, m, lo):
        """The weekday tells the year, and catches typos in the date."""
        for year in (lo.year, lo.year + 1):
            try:
                day = date(year, m, d)
            except ValueError:
                continue
            if day >= lo - timedelta(days=60) and cls.WEEKDAYS[day.weekday()] == weekday:
                return day
        return None

    @staticmethod
    def split(raw):
        """Free text -> (title, line-up or None). Descriptions are left out."""
        text = clean(raw)
        quoted = re.match(r"([^«»]{0,60}«[^»]+»)", text)
        if quoted:
            return quoted[1], None
        head, *rest = re.split(r"\s+[-–]\s+|\s*//\s*", text, maxsplit=1)
        head = re.sub(r"\s*\(bis [^)]*\)$", "", head)
        rest = rest[0].strip() if rest else ""
        return head, rest if rest and len(rest) <= 200 and not re.search(r"[!?]|\.\s", rest) else None

    @classmethod
    def parse(cls, page, lo, hi):
        rows = cls.ROW.findall(page)
        if not rows:
            raise SourceError("no programme table in the page")
        out, bad, last = [], 0, None
        for when, room, raw in rows:
            if clean(raw).startswith("..."):  # a pointer to another website, not an event
                continue
            m = re.fullmatch(r"(\w\w)\.? (\d\d)\.(\d\d)\.(?: (\d\d:\d\d))?", clean(when))
            day = cls.day(m[1], int(m[2]), int(m[3]), lo) if m else None
            title, lineup = cls.split(raw)
            if not day or not title:
                bad += 1
                continue
            last = max(last, day) if last else day
            if not lo <= day <= hi:
                continue
            text, room = clean(raw).lower(), clean(room)
            out.append(event(
                title=title, subtitle=lineup, date=day, time=m[4], venue=cls.ROOMS.get(room, room) or "Reitschule",
                url=cls.URL, source=cls.ID, category=cls.CATS.get(room, "other"), tags=["reitschule"],
                status="cancelled" if re.search(r"abgesagt|fällt aus", text) else
                "postponed" if "verschoben" in text else "sold_out" if "ausverkauft" in text else "scheduled"))
        notes = [f"{bad} Einträge unlesbar"] if bad else []
        if last is None or last <= hi:
            notes.append(f"Programm reicht nur bis {last}")
        return out, bool(notes), "; ".join(notes)

    @classmethod
    def scan(cls, lo, hi):
        return cls.parse(fetch(cls.URL), lo, hi)
