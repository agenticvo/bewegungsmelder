"""Smaller programmes, each on one page. Checked 2026-12-29."""
import json
import re
from datetime import date

from .bka import in_area
from .common import SourceError, clean, event, price_text
from .houses import MONTHS, clock, dates, entrance, first, flat, in_window, quick, summary
from .pages import Reitschule

ENGLISH = {"monday": "Mo", "tuesday": "Di", "wednesday": "Mi", "thursday": "Do", "friday": "Fr", "saturday": "Sa",
           "sunday": "So"}


def named(text):
    """The first "28. Januar 2027" in the text"""
    m = re.search(rf"(\d\d?)\. ({'|'.join(MONTHS)}) (\d{{4}})", clean(text))
    if not m:
        raise ValueError("no date")
    return date(int(m[3]), MONTHS.index(m[2]) + 1, int(m[1]))


class Listing:
    """`split` cuts the page into entries. `read` turns one into a list of event fields, or raises if it cannot."""
    FAR = True  # False: the page only shows the next few weeks, so say where it ends
    CATEGORY, PLACE = "other", None

    @classmethod
    def empty(cls, page):
        """True if the page itself says that nothing is planned"""
        return False

    @classmethod
    def parse(cls, page, lo, hi):
        items = cls.split(flat(page))
        if not items and not cls.empty(flat(page)):
            raise SourceError("no entries in the page")
        out, seen, bad, last = [], set(), 0, None
        for item in items:
            try:
                rows = cls.read(item, lo)
                if any(not clean(row["title"]) for row in rows):
                    raise ValueError("no title")
            except (AttributeError, IndexError, KeyError, TypeError, ValueError):
                bad += 1
                continue
            for row in rows:
                last = max(last, row["date"]) if last else row["date"]
                if in_window(row["date"], row.get("date_end"), lo, hi):
                    fields = {"url": cls.URL, "venue": cls.PLACE, "category": cls.CATEGORY, "source": cls.ID, **row}
                    key = tuple(fields.get(k) for k in ("title", "date", "time", "venue", "url"))
                    if key not in seen:  # some pages show an entry twice
                        seen.add(key)
                        out.append(event(**fields))
        return summary(out, bad, date.max if cls.FAR else last, hi)

    @classmethod
    def scan(cls, lo, hi, get=quick):
        return cls.parse(get(cls.URL), lo, hi)


class Lichtspiel(Listing):
    """The start time in the data is always 20:00. The real one is in the text or in the title: "FINDET NEMO (*16H)"."""
    ID, NAME = "lichtspiel", "Lichtspiel"
    URL = "https://lichtspiel.ch/de/agenda/aktuelles-programm/"
    PLACE = "Lichtspiel / Kinemathek Bern"
    HOUR = r"(\d\d?(?:[.:]\d\d)?) ?[hH]\b"

    @staticmethod
    def split(page):
        out = []
        for raw in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page):
            try:
                data = json.loads(raw, strict=False)
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "ItemList":
                out += [x.get("item") for x in data.get("itemListElement") or []]
        return out

    @classmethod
    def read(cls, item, lo):
        name, about = clean(item["name"]), clean(item.get("about"))
        extra = first(r"\(([^)]*\d ?[hH]\b[^)]*)\)$", name) or ""
        title = re.sub(r"\([^)]*\d ?[hH]\b[^)]*\)$", "", name).strip("* ")
        hour = first(rf"(?:Filme?|Konzert) {cls.HOUR}", about) or first(cls.HOUR, extra)
        return [dict(
            title=title, subtitle=item.get("director"), date=date.fromisoformat(item["startDate"][:10]),
            time=clock(hour) or item["startDate"][11:16], url=item["url"],
            venue="Kino REX" if "kino rex" in extra.lower() else cls.PLACE,
            category="music" if re.search(r"konzert|swing", title.lower()) else "film",
            image=(item.get("image") or {}).get("url"))]


class Kommunikation(Listing):
    ID, NAME = "mfk", "Museum für Kommunikation"
    URL = "https://www.mfk.ch/besuchen/news-events/agenda"
    PLACE = NAME

    @staticmethod
    def split(page):
        return page.split('<li class="content-agendateaser-item')[1:]

    @staticmethod
    def read(item, lo):
        title = clean(first(r"<h2>(.*?)</h2>", item))
        when = first(r'teaser-description">(.*?)</div>', item)
        return [dict(title=title, date=named(when), time=clock(first(r"\d{4}\s*(?:<br ?/?>)?(.*)", when)),
                     tags=["workshop"] if "workshop" in title.lower() else [])]


class Alps(Listing):
    ID, NAME = "alps", "ALPS Alpines Museum"
    URL = "https://www.alps.museum/"
    PLACE = "ALPS Alpines Museum der Schweiz"

    @staticmethod
    def split(page):
        return page.split('class="event-card"')[1:]

    @staticmethod
    def read(item, lo):
        lines = [clean(x) for x in re.split(r"<br ?/?>", first(r'class="event-card__title">(.*?)</div>', item))]
        # "Mi, 13.01.27, 17.30–18.30 Uhr"
        when = re.search(r"\d\d?\. ?\d\d?\. ?\d{2,4}\b(.*)", lines[-1])
        return [dict(title=lines[0], subtitle=" ".join(lines[1:-1]), date=dates(when[0])[0], time=clock(when[1]))]


class Hkb(Listing):
    """School of arts: concerts in many places, some of them in Biel or online."""
    ID, NAME = "hkb", "Hochschule der Künste"
    URL = "https://www.hkb.bfh.ch/de/aktuell/veranstaltungen/"
    FAR = False
    CATS = {"konzert": "music", "festival": "music", "oper": "music", "theater": "stage", "performance": "stage",
            "ausstellung": "art", "lesung": "talk", "symposium": "talk", "vortrag": "talk", "podium": "talk",
            "tagung": "talk", "veranstaltungsreihe": "talk", "guest lecture": "talk"}

    @staticmethod
    def split(page):
        return page.split('<li class="search-result-item">')[1:]

    @staticmethod
    def place(text):
        """"HKB, Auditorium, Fellerstrasse 11, 3027 Bern" -> ("HKB, Auditorium", "Bern")"""
        text = text.replace(" b. Bern,", ",")
        town = re.search(r"\b\d{4} ([^,/]+)", text)
        parts = [re.sub(r"\s*\S*(?:strasse|gasse|platz|weg|hof)\s+\d.*$", "", p).strip()
                 for p in text.split(" / ")[0].split(",")]
        return ", ".join(p for p in parts if p and not re.search(r"\d", p)), town[1].strip() if town else "Bern"

    @classmethod
    def read(cls, item, lo):
        head = first(r'<h2 class="title">(.*?)</h2>', item)
        when, where = re.split(r"\s+[–-]\s+", clean(first(r'class="teaser-text">(.*?)</p>', item)), maxsplit=1)
        kind = clean(first(r'class="categories">(.*?)</ul>', item)).lower()
        title = clean(head.split("<span>")[0])
        days, hours = dates(when), re.findall(r"\d{4}, (\d\d?\.\d\d)", when)
        venue, city = cls.place(where)
        if not days:
            raise ValueError("no date")
        if where.lower().startswith("online") or not in_area(city) or title.startswith("Übersicht"):
            return []
        series = title.startswith("Playtime: ")  # their festival
        row = dict(title=title.removeprefix("Playtime: "), subtitle=first(r"<span>(.*?)</span>", head), venue=venue,
                   city=city, url=first(r'href="(https://[^"]+)"', item), category=cls.CATS.get(kind, "other"),
                   tags=[t for t in (kind, "playtime" if series else "") if t])
        if len(hours) == len(days):  # every day has its own hours
            return [dict(row, date=d, time=clock(h)) for d, h in zip(days, hours)]
        return [dict(row, date=days[0], date_end=days[-1] if len(days) > 1 else None,
                     time=clock(hours[0]) if hours and len(days) == 1 else None)]


class Schwobhaus(Listing):
    ID, NAME = "schwobhaus", "Schwobhaus"
    URL = "https://schwobhaus.ch/kalender/"
    PLACE = NAME

    @staticmethod
    def split(page):
        # The page holds a second, hidden copy for phones, without this class for the titles.
        return [x for x in re.split(r"(?=>(?:Mon|Diens|Donners|Frei|Sams|Sonn)tag, \d|>Mittwoch, \d)", page)[1:]
                if "_bigtypolack" in x]

    @staticmethod
    def read(item, lo):
        title, rest = re.search(r'class="_bigtypolack"[^>]*>(.*?)</h1>(.*)', item).groups()
        return [dict(title=title, subtitle=first(r"<h1[^>]*>(Von .*?)(?:<br|</h1>)", rest), date=named(item[:200]),
                     time=clock(first(r"Beginn (\d\d?[:.]\d\d)", rest)))]


class KultMovieGang(Listing):
    """Film evenings in many towns. Time and cinema are only in the text, in changing order."""
    ID, NAME = "kultmovie", "Kult Movie Gang"
    URL = "https://kultmoviegang.ch/"
    CATEGORY, FAR = "film", False

    HOUR = r"(?<![\d.])(\d\d?\.\d\d)(?![\d.])"  # never the start of a date

    @staticmethod
    def split(page):
        return page.split('class="jet-listing-grid__item jet-listing-dynamic-post')[1:]

    @classmethod
    def read(cls, item, lo):
        m = re.search(r">\s*(\w+), (\d\d)\. (\w+)\s*<", item)
        day = Reitschule.day(m[1][:2], int(m[2]), MONTHS.index(m[3]) + 1, lo)
        if not day:
            raise ValueError("no date")
        terms = [clean(t) for t in re.findall(r'dynamic-terms__link">(.*?)<', item)]
        if "Bern" not in terms:
            return []
        head = first(r"<h2[^>]*>(.*?)</h2>", item)
        lines = re.findall(r"<(?:li|em)\b[^>]*>((?:(?!<li|</li|</em).)*)", item)
        line = next((x for x in lines if re.search(r"\bBern\b", x) and re.search(cls.HOUR, x)), "")
        # "Englisch mit deutschen Untertiteln. CinéMovie Bern. 20.15 Uhr" or "Bern: 10.00, VO/df, Cinématte"
        hall = next((re.sub(r"\s*\bBern\b", "", p).strip() for p in re.split(r"\. |, ", clean(line))
                     if re.search(r"cin[eé]|kino", p, re.I)), None)
        link = first(r'href="(https://[^"]+)"', head) or first(r'href="(https://[^"]+)"[^>]*>Bern\b', item) or cls.URL
        return [dict(title=head, subtitle=terms[0], date=day, time=clock(first(cls.HOUR, line)), url=link,
                     venue=hall or ("Quinnie Cinemas" if "quinnie.ch" in link else "Kino in Bern"))]


class OnesWeLove(Listing):
    """Cinema on demand, shown in several cinemas"""
    ID, NAME = "oneswelove", "The Ones We Love"
    URL = "https://www.theoneswelove.ch/en/Bern"
    CATEGORY = "film"

    @staticmethod
    def split(page):
        return page.split('data-testid="screening"')[1:]

    @staticmethod
    def read(item, lo):
        m = re.search(r">(\w+), (\d\d)\.(\d\d)\. \| (\d\d:\d\d)", item)
        day = Reitschule.day(ENGLISH[m[1].lower()], int(m[2]), int(m[3]), lo)
        if not day:
            raise ValueError("no date")
        path = first(r'aria-label="Details" href="(/[^"?]+)', item)
        return [dict(title=first(r"<h2[^>]*><span[^>]*>(.*?)</span>", item), date=day, time=m[4],
                     venue=first(r">at ([^<]+)</a>", item), url="https://www.theoneswelove.ch" + path,
                     image=first(r'<img [^>]*src="([^"]+)"', item))]


class FeminisTTischli(Listing):
    ID, NAME = "feministtischli", "feminisTTischli"
    URL = "https://feministen.ch/events/bern/"

    @staticmethod
    def split(page):
        return page.split('<div class="etn-event-item">')[1:]

    @staticmethod
    def read(item, lo):
        title = re.search(r'etn-event-title"><a href="([^"]+)">(.*?)</a>', item)
        return [dict(title=title[2], date=named(first(r'etn-event-date">(.*?)</div>', item)), url=title[1],
                     venue=clean(first(r'etn-event-location">(.*?)</div>', item)).split(",")[0] or "feminisTTischli")]

    @classmethod
    def scan(cls, lo, hi, get=quick):
        """The time is only on the page of each entry."""
        events, partial, note = super().scan(lo, hi, get)
        for e in events:
            try:
                e["time"] = clock(first(r"Zeit: (\d\d:\d\d)", clean(get(e["url"]))))
            except SourceError:
                partial, note = True, "Uhrzeit fehlt teilweise"
        return events, partial, note


class OrbitalGarden(Listing):
    ID, NAME = "orbital", "Orbital Garden"
    URL = "https://orbitalgarden.com/program/"
    CATEGORY, PLACE = "music", NAME

    @staticmethod
    def split(page):
        return page.split('<div class="program-wrap">')[1:]

    @staticmethod
    def read(item, lo):
        title = re.sub(r"\s*⚫\s*", " – ", clean(first(r'class="col-title">(.*?)</div>', item)))
        return [dict(title=title, date=dates(first(r'class="col-date">(.*?)</div>', item))[0],
                     time=clock(first(r'class="col-location"[^>]*>\s*<p>(\d\d?[.:]\d\d)', item)),
                     image=first(r'<img [^>]*src="([^"]+)"', item))]


class FaunaBerna(Listing):
    """Has an interface of its own, so nothing is read from the page."""
    ID, NAME = "faunaberna", "Fauna Berna"
    URL = "https://faunaberna.ch/events/"
    API = "https://faunaberna.ch/wp-json/tribe/events/v1/events?per_page=50"

    @staticmethod
    def empty(page):
        return '"events":[]' in page

    @staticmethod
    def split(page):
        try:
            return json.loads(page)["events"]
        except (KeyError, TypeError, ValueError) as ex:
            raise SourceError(f"unexpected answer: {ex!r}") from ex

    @classmethod
    def read(cls, item, lo):
        title = clean(item["title"])
        place = item["venue"] if isinstance(item.get("venue"), dict) else {}
        city = place.get("city") or "Bern"
        if re.match(r"test\b", title, re.I) or not in_area(city):  # they left a trial entry online
            return []
        start, end = (date.fromisoformat(item[k][:10]) for k in ("start_date", "end_date"))
        full = re.match(r"ausgebucht\W+", title, re.I)
        price, free = entrance(item.get("cost"))
        return [dict(title=title[full.end():] if full else title, date=start, date_end=end if end > start else None,
                     time=None if item.get("all_day") else item["start_date"][11:16], city=city, price=price, free=free,
                     venue=place.get("venue") or cls.NAME, url=item["url"], status="sold_out" if full else "scheduled",
                     image=(item.get("image") or {}).get("url"))]

    @classmethod
    def scan(cls, lo, hi, get=quick):
        return cls.parse(get(cls.API), lo, hi)


class BadBonn(Listing):
    """In Düdingen, outside the area, but wanted all the same"""
    ID, NAME = "badbonn", "Bad Bonn"
    URL = "https://club.badbonn.ch/"
    CATEGORY, PLACE = "music", NAME

    @staticmethod
    def split(page):
        return re.findall(r"<a [^>]*data-title=.*?</a>", page)

    @staticmethod
    def read(item, lo):
        value = first(r'data-price="(\d+(?:\.\d+)?)"', item)
        price, free = price_text([float(value)] if value else [])
        return [dict(title=first(r'data-title="([^"]*)"', item), date=dates(first(r'data-date="([^"]*)"', item))[0],
                     time=clock(first(r'data-time="([^"]*)"', item)), city="Düdingen", price=price, free=free,
                     url=first(r'href="(https://[^"]+)"', item),
                     status="sold_out" if "sold out" in clean(item).lower() else "scheduled")]


class ZooBar(Listing):
    ID, NAME = "zoobar", "Zoo Bar"
    URL = "https://www.zoobar.ch/"
    PLACE = NAME

    @staticmethod
    def empty(page):
        return 'class="section_event"' in page

    @staticmethod
    def split(page):
        return page.split('class="event_card"')[1:]

    @staticmethod
    def read(item, lo):
        when = re.search(r">(\d\d\.\d\d\.\d{4}) \|([^<]*)<", item)
        return [dict(title=first(r"<h2[^>]*>(.*?)</h2>", item), date=dates(when[1])[0], time=clock(when[2]),
                     image=first(r'<img src="([^"]+)"', item))]


class CineLiminal(Listing):
    ID, NAME = "cineliminal", "Ciné Liminal"
    URL = "https://www.cineliminal.ch/events"
    CATEGORY, PLACE = "film", NAME
    NEXT = r">Next Events</h1>(.*?)>last events</h1>"

    @classmethod
    def empty(cls, page):
        return "w-dyn-empty" in (first(cls.NEXT, page) or "")

    @classmethod
    def split(cls, page):
        return (first(cls.NEXT, page) or "").split('role="listitem"')[1:]

    @staticmethod
    def read(item, lo):
        d, m, y = re.search(r">(\d\d?)/(\d\d?)/(\d{4})<", item).groups()
        return [dict(title=first(r'class="eventheading">(.*?)</h1>', item), date=date(int(y), int(m), int(d)),
                     subtitle=first(r'class="eventparagraph">(.*?)</p>', item),
                     time=clock(first(r">(\d\d?:\d\d)<", item)), image=first(r'<img [^>]*src="([^"]+)"', item),
                     url="https://www.cineliminal.ch" + first(r'href="(/events/[^"]+)"', item))]


ALL = [Lichtspiel, Kommunikation, Alps, Hkb, Schwobhaus, OnesWeLove, KultMovieGang, FeminisTTischli, OrbitalGarden,
       FaunaBerna, BadBonn, ZooBar, CineLiminal]
