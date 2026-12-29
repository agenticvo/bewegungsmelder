import json
import unittest
from datetime import date

from scanner.common import SourceError
from scanner.houses import Bernexpo, CafeKairo, Dampfzentrale, Generationenhaus, KinoRex, Progr, clock, entrance
from tests.test_scanner import ev, run

LO, HI = date(2027, 1, 4), date(2027, 1, 24)


class Text(unittest.TestCase):
    def test_clock(self):
        for text, want in (("14 - 16 Uhr", "14:00"), ("17–18:45 Uhr", "17:00"), ("15.00 - 19.00", "15:00"),
                           ("20:30 Uhr (Türöffnung: 19:30 Uhr)", "20:30"), ("nach Absprache", None), (None, None)):
            self.assertEqual(clock(text), want, text)

    def test_entrance(self):
        for text, want in (("Frei (Eintritt frei)", ("Gratis", True)), ("Frei (Eintritt frei / Kollekte)", ("Kollekte", False)),
                           ("33.– / 38.– / 43.–", ("CHF 33–43", False)), ("CHF 15.- (Mitglieder 10.-)", ("CHF 15", False)),
                           ("nach Ansage", (None, None))):
            self.assertEqual(entrance(text), want, text)


class Houses(unittest.TestCase):
    def test_empty_pages_are_errors(self):
        for source in (Dampfzentrale, CafeKairo, Bernexpo, KinoRex):
            with self.assertRaises(SourceError):
                source.parse("<html></html>", LO, HI)
        for source in (Progr, Generationenhaus):
            with self.assertRaises(SourceError):
                source.scan(LO, HI, lambda url: "<html></html>")

    def test_dampfzentrale(self):
        def entry(day, cls="", banner=""):
            return (f'<div class="container-15 event-entry {cls}" >{banner}<a href="https://www.dampfzentrale.ch/event/x/">'
                    '<img class="d-none-sm w-100" src="https://www.dampfzentrale.ch/a_©B.jpg"><span class="tag mb-1">Listening'
                    '</span><h2 class="text-l">lazy club</h2><div class="event-meta text-m row"><div>SO</div>'
                    f'<div>{day}</div><div><time>15:00</time></div></div></a></div>')
        page = entry("17.1.27") + entry("22.1.27", "abgesagt", '<div class="banner cancelled">Abgesagt</div>') + entry("5.2.27")
        events, partial, _ = Dampfzentrale.parse(page, LO, HI)
        self.assertEqual([(e["date"], e["time"], e["status"], e["category"]) for e in events],
                         [("2027-01-17", "15:00", "scheduled", "music"), ("2027-01-22", "15:00", "cancelled", "music")])
        self.assertEqual(events[0]["image"], "https://www.dampfzentrale.ch/a_%C2%A9B.jpg")
        self.assertFalse(partial)

    def test_kairo_uses_the_start_not_the_doors(self):
        page = ('<article class="content_block line" id="kultur_1"><time datetime="2027-01-21T20:30:00-08:00">Do.</time>'
                'Tür 20:30, Start 21:00<h2 class="h1">Mary</h2> <p>Berlin – Pop</p> <p class="uppercase">Konzert</p>'
                '<p>15 oder 20 oder 25 Franken</p><a href="https://www.cafe-kairo.ch/kultur/mary">Permalink</a></article>')
        (e,), *_ = CafeKairo.parse(page, LO, HI)
        self.assertEqual((e["date"], e["time"], e["price"], e["subtitle"], e["category"]),
                         ("2027-01-21", "21:00", "CHF 15–25", "Berlin – Pop", "music"))

    def test_bernexpo_leaves_out_other_cities(self):
        def card(title, when, place):
            return (f'<div data-controller="agenda-card"><div class="x w-fit">Messe</div><h3 class="t">{title}</h3><div>'
                    f'<p>Datum</p> <p>{when}</p></div><div><p>Ort</p> <p>{place}</p></div></div>')
        page = card("A", "20.01.2027 - 23.01.2027", "BERNEXPO-Areal") + card("B", "20.01.2027", "Messe Zürich")
        (e,), *_ = Bernexpo.parse(page, LO, HI)
        self.assertEqual((e["title"], e["date"], e["date_end"], e["venue"]), ("A", "2027-01-20", "2027-01-23", "Bernexpo"))

    def test_rex_lists_every_show_once(self):
        show = '<time datetime="Tue Jan 05 2027 {} GMT+0100 (CET)">x</time>'
        page = ('<rex-programme-item><a href="/filme/v"><h4 class="t">V</h4></a>' + show.format("13:45:00") * 2
                + show.format("18:15:00") + "</rex-programme-item>")
        events, partial, note = KinoRex.parse(page, LO, HI)
        self.assertEqual([e["time"] for e in events], ["13:45", "18:15"])
        self.assertTrue(partial)
        self.assertIn("2027-01-05", note)

    def test_progr_joins_exhibitions_and_loads_later_days(self):
        def entry(day, path, title, cats, details):
            return (f'<article class="event x" data-g-date="{day}" data-g-path="{path}"><h2><span class="invisible">Di.</span>'
                    f'<span>{title}</span></h2><span class="venues">PROGR Aula</span><span class="categories">{cats}</span>'
                    f'<p class="txtdetails">{details}</p></article>')
        show = "Stadtgalerie<br/>14–18 Uhr<br/>06. – 30.01.2027"
        one = ('<div id="agendalist" data-g-offset="1799708400">' + entry("2027-01-08", "s/", "Schau", "Ausstellung", show)
               + entry("2027-01-08", "t/", "Tanz", "Tanz", 'PROGR Aula<br/>20–23 Uhr<br/><span>Eintritt: </span>Frei'))
        two = json.dumps({"offset": "1800918000", "hasmore": "1",
                          "data": entry("2027-01-22", "s/", "Schau", "Ausstellung", show)})
        events, partial, _ = Progr.scan(LO, HI, lambda url: one, lambda url: two)
        self.assertFalse(partial)
        self.assertEqual([(e["title"], e["date"], e["date_end"], e["days"], e["time"]) for e in events],
                         [("Schau", "2027-01-06", "2027-01-30", ["2027-01-08", "2027-01-22"], "14:00"),
                          ("Tanz", "2027-01-08", None, None, "20:00")])
        events, partial, note = Progr.scan(LO, HI, lambda url: one, lambda url: "<!DOCTYPE html>")
        self.assertEqual((len(events), partial), (2, True))  # the first days stay when later ones cannot be read
        self.assertIn("spätere Tage fehlen", note)
        self.assertEqual(Progr.period("21.12.2026 – 21.03.2027"), (date(2026, 12, 21), date(2027, 3, 21)))

    def test_generationenhaus_reads_time_and_period_from_the_entry(self):
        def tile(when, link):
            return (f'<div class="teaser-tile"><a href="/programm/{link}"></a><div class="pretitle body-text"> {when} </div>'
                    f'<h2 class="title">{link}</h2></div>')

        def entry(when):
            return (f'<div class="b">Datum</div> <div class="lead-text m">{when}</div> <div class="b"> <div>Uhrzeit</div> </div>'
                    ' <div class="lead-text m"> <div>14 - 16 Uhr</div> </div><p>Der Eintritt ist frei.</p>')
        pages = {"veranstaltungen": tile("05. Januar, Dienstag", "chor") + tile("17. Dezember - 10. Januar", "schau")
                 + tile("01. - 24. Dezember", "vorbei") + tile("26. Januar, Dienstag", "später"),
                 "chor": entry("05.01.2027"), "schau": entry("17.12.2026 - 10.01.2027"),
                 "vorbei": entry("01.12.2026 - 24.12.2026")}
        events, partial, _ = Generationenhaus.scan(LO, HI, lambda url: pages[url.rsplit("/", 1)[1]])
        self.assertFalse(partial)
        self.assertEqual([(e["title"], e["date"], e["date_end"], e["time"], e["price"]) for e in events],
                         [("chor", "2027-01-05", None, "14:00", "Gratis"),
                          ("schau", "2026-12-17", "2027-01-10", "14:00", "Gratis")])

    def test_other_wording_and_other_first_day(self):
        def count(a, b, **kw):
            return len(run({"buehnenbern": [ev(a, source="buehnenbern", **kw)], "bka": [ev(b, **{**kw, "day": "2027-01-08"})]}))
        self.assertEqual(count("OSOMO – Horizontal Concert – Liegekonzert zum Tag", "OSOMO Horizontal Concert, Liegekonzert früh",
                               time="11:00"), 1)
        end = date(2027, 1, 30)
        self.assertEqual(count("Cantonale 26", "Cantonale 26", day="2027-01-06", date_end=end), 1)
        self.assertEqual(count("Cantonale 26", "Führung Cantonale 26", day="2027-01-06", date_end=end), 2)

    def test_a_number_in_only_one_title_does_not_matter(self):
        got = run({"buehnenbern": [ev("Grosses Konzert mit Orchester", source="buehnenbern", time="19:30")],
                   "bka": [ev("5. Grosses Konzert mit Orchester", time="19:30")]})
        self.assertEqual(len(got), 1)

    def test_single_day_of_an_exhibition(self):
        show = ev("Schau X", source="buehnenbern", date_end=date(2027, 1, 30))
        for title, want in (("Ausstellung: Schau X", 1), ("Führung: Schau X", 2)):
            self.assertEqual(len(run({"buehnenbern": [show], "bka": [ev(title, day="2027-01-10")]})), want, title)

    def test_generationenhaus_keeps_events_when_their_pages_fail(self):
        asked = []

        def get(url):
            asked.append(url)
            if not url.endswith("veranstaltungen"):
                raise SourceError("down")
            return "".join(f'<div class="teaser-tile"><a href="/programm/{n}"></a><div class="pretitle"> 05. Januar, Dienstag </div>'
                           f"<h2>{n}</h2></div>" for n in range(6))
        events, partial, _ = Generationenhaus.scan(LO, HI, get)
        self.assertEqual((len(events), partial, len(asked)), (6, True, 4))

    def test_rooms_at_progr_have_two_names(self):
        for theirs in ("Turnhalle im PROGR", "bee-flat im PROGR"):
            got = run({"buehnenbern": [ev(source="buehnenbern", venue="PROGR Turnhalle")], "bka": [ev(venue=theirs)]})
            self.assertEqual(len(got), 1, theirs)


if __name__ == "__main__":
    unittest.main()
