"""Shared helpers: fetching, cleaning, and the one event shape every source produces (see SPEC.md)."""
import html
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

UA = "Mozilla/5.0 (compatible; bewegungsmelder/2.0)"
MAX_BYTES = 40_000_000
CATEGORIES = ("music", "club", "film", "stage", "art", "talk", "other")


class SourceError(Exception):
    """The source is unreachable or no longer looks the way its parser expects."""


def fetch(url, timeout=60, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise SourceError(f"{url}: response too large")
            return body.decode("utf-8", "replace")
        except urllib.error.HTTPError as ex:
            if attempt == 2 or ex.code < 500:
                raise SourceError(f"{url}: HTTP {ex.code}") from ex
        except OSError as ex:
            if attempt == 2:
                raise SourceError(f"{url}: {ex}") from ex


def clean(s):
    """HTML or plain text -> one line of plain text."""
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def slug(s, n=60):
    s = clean(s).lower()
    for group, to in (("äàâá", "a"), ("éèêë", "e"), ("ïîí", "i"), ("öôó", "o"), ("üùûú", "u"), ("ç", "c")):
        for ch in group:
            s = s.replace(ch, to + ("e" if ch in "äöü" else ""))
    s = re.sub(r"[^a-z0-9]+", "-", s.replace("ß", "ss")).strip("-")
    return s[:n].strip("-")


def parse_dt(s):
    """ISO string -> (date, 'HH:MM' or None). A bare date has no time."""
    d = datetime.fromisoformat(s)
    return d.date(), (d.strftime("%H:%M") if "T" in s else None)


def price_text(values):
    """-> (text or None, free: True/False, or None when unknown)"""
    if not values:
        return None, None
    lo, hi = min(values), max(values)
    if hi == 0:
        return "Gratis", True

    def fmt(v):
        return f"{v:g}" if v == int(v) else f"{v:.2f}"
    return (f"CHF {fmt(lo)}" if lo == hi else f"CHF {fmt(lo)}–{fmt(hi)}"), False


def picture_url(s):
    """Only https, and with special characters encoded"""
    s = html.unescape(s or "")
    return urllib.parse.quote(s, safe=":/?&=%+,;@()~") if s.startswith("https://") else None


def event(*, title, date, venue, url, source, time=None, date_end=None, days=None, subtitle=None, city="Bern",
          category="other", tags=(), price=None, free=None, status="scheduled", image=None):
    """Unknown stays None. `date_end` and `days` are only set for runs such as exhibitions.

    `image` is only an address at the source. The picture itself is never copied."""
    return {
        "id": None, "title": clean(title), "subtitle": clean(subtitle) or None,
        "date": date.isoformat(), "time": time,
        "date_end": date_end.isoformat() if date_end else None, "days": sorted(days) if days else None,
        "venue": clean(venue), "city": clean(city) or "Bern",
        "category": category if category in CATEGORIES else "other", "tags": sorted(set(tags)),
        "price": price, "free": free, "status": status,
        "url": url, "image": picture_url(image),
        "source": source, "also": [], "first_seen": None, "last_verified": None,
    }
