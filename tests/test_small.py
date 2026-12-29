import json
import unittest
from datetime import date

from scanner import small
from scanner.common import SourceError
from tests.test_scanner import ev, run

LO, HI = date(2027, 1, 4), date(2027, 1, 24)


def pick(result, *fields):
    return [tuple(e[f] for f in fields) for e in result[0]]


class Small(unittest.TestCase):
    def test_changed_pages_are_errors(self):
        for source in small.ALL:
            with self.assertRaises(SourceError, msg=source.ID):
                source.parse("<html></html>", LO, HI)

    def test_nothing_planned_is_no_error(self):
        for source, page in (
                (small.CineLiminal, "<h1>Next Events</h1><div class=\"w-dyn-empty\"></div><h1>last events</h1>"),
                (small.ZooBar, '<section class="section_event"></section>'), (small.FaunaBerna, '{"events":[]}')):
            self.assertEqual(source.parse(page, LO, HI), ([], False, ""), source.ID)

    def test_entry_shown_twice(self):
        page = '<a data-title="A" data-date="09.01.2027" href="https://x.test/a"></a>'
        self.assertEqual(len(small.BadBonn.parse(page * 2, LO, HI)[0]), 1)

    def test_unreadable_entry_is_counted(self):
        page = '<a data-title="A" data-date="09.01.2027" href="https://x.test/a"></a><a data-title="B" data-date=""></a>'
        events, partial, note = small.BadBonn.parse(page, LO, HI)
        self.assertEqual((len(events), partial, note), (1, True, "1 Einträge unlesbar"))

    def test_lichtspiel_times(self):
        def item(name, about="", day="2027-01-10"):
            return {"item": {"@type": "TheaterEvent", "name": name, "director": "Wer", "about": about,
                             "startDate": day + " 20:00:00", "url": "https://x.test/1", "image": {"url": "https://x.test/a.jpg"}}}
        data = {"@type": "ItemList", "itemListElement": [
            item("*LOLA (*15H)", "Text<br>*Türöffnung 15.30h, Film 16h"), item("*POLITKINO (*18.15H)", "*18.15h"),
            item("*SAMIR (*18.15h Kino Rex)"), item("SONNTAG NR. 1", "*Die Bar öffnet um 19h, Filme 20h"),
            item("*KLANGHEIMLICH - KONZERT", "*Bar ab 19.30h, Konzert 20h"), item("SPÄTER", day="2027-02-10")]}
        page = f'<script type="application/ld+json">{json.dumps(data)}</script>'
        self.assertEqual(pick(small.Lichtspiel.parse(page, LO, HI), "title", "time", "venue", "category"), [
            ("LOLA", "16:00", small.Lichtspiel.PLACE, "film"), ("POLITKINO", "18:15", small.Lichtspiel.PLACE, "film"),
            ("SAMIR", "18:15", "Kino REX", "film"), ("SONNTAG NR. 1", "20:00", small.Lichtspiel.PLACE, "film"),
            ("KLANGHEIMLICH - KONZERT", "20:00", small.Lichtspiel.PLACE, "music")])

    def test_museums(self):
        page = ('<li class="content-agendateaser-item x"><h2>Craft Club: Collage Workshop</h2>'
                '<div class="content-agendateaser-description"> Mittwoch, 20. Januar 2027<br /> 18:00–20:30 Uhr <br /> im Café'
                '</div><div>am 4. Februar 2027</div></li>')
        self.assertEqual(pick(small.Kommunikation.parse(page, LO, HI), "title", "date", "time", "tags"),
                         [("Craft Club: Collage Workshop", "2027-01-20", "18:00", ["workshop"])])
        page = "".join(f'<a class="event-card"><div class="event-card__title"> {t} </div></a>' for t in (
            "Warum? <br> Mi, 13.01.27, 17.30–18.30 Uhr", "Sonntag <br> mit Clara<br> So, 24.01.2027, 13, 14 und 15 Uhr",
            "Später <br> Mo, 01. 02. 2027, 19–20.30 Uhr"))
        self.assertEqual(pick(small.Alps.parse(page, LO, HI), "title", "subtitle", "date", "time"),
                         [("Warum?", None, "2027-01-13", "17:30"), ("Sonntag", "mit Clara", "2027-01-24", "13:00")])

    def test_hkb(self):
        def item(kind, title, text):
            return (f'<li class="search-result-item"><a href="https://x.test/a"><ul class="categories"> <li>{kind}</li> </ul>'
                    f'<h2 class="title"> {title} </h2><p class="teaser-text"> {text} </p></a></li>')
        page = "".join((
            item("Konzert", "Playtime: Trafic <span>Neues</span>",
                 "14.01.2027, 18.00–22.00 Uhr &ndash; HKB, Auditorium Ostermundigenstrasse 103, 3006 Bern"),
            item("Oper", "Skizzen", "11.01.2027, 19.30 Uhr &ndash; Volkshaus Biel, Aarbergstrasse 112, 2502 Biel"),
            item("Infoveranstaltung", "CAS", "15.01.2027, 17.00–18.00 Uhr &ndash; online"),
            item("Konzert", "Übersicht Auditionen", "05.10.2026 bis 15.01.2027 &ndash; HKB Musik, Bern &amp; weitere"),
            item("Guest lecture", "Masterclass", "17.01.2027, 11.00–16.30 Uhr bis 18.01.2027, 11.00–16.30 Uhr &ndash; "
                 "HKB, Grosser Konzertsaal, Papiermühlestrasse 13d, 3014 Bern"),
            item("Festival", "Playtime", "11.01.2027 bis 30.01.2027 &ndash; Diverse Orte in Bern und Biel"),
            item("Konzert", "Orgel", "16.01.2027, 9.30–16.30 Uhr &ndash; Nydeggkirche, Nydegghof 2, 3011 Bern / Le Cap, 3011 Bern"),
            item("Konzert", "Zu Besuch", "13.01.2027, 20.00 Uhr &ndash; Kirche Muri b. Bern, Thunstrasse 115, 3074 Muri b. Bern")))
        result = small.Hkb.parse(page, LO, HI)
        self.assertEqual(pick(result, "title", "date", "time", "venue", "date_end"), [
            ("Trafic", "2027-01-14", "18:00", "HKB, Auditorium", None),
            ("Masterclass", "2027-01-17", "11:00", "HKB, Grosser Konzertsaal", None),
            ("Masterclass", "2027-01-18", "11:00", "HKB, Grosser Konzertsaal", None),
            ("Playtime", "2027-01-11", None, "Diverse Orte in Bern und Biel", "2027-01-30"),
            ("Orgel", "2027-01-16", "09:30", "Nydeggkirche", None),
            ("Zu Besuch", "2027-01-13", "20:00", "Kirche Muri", None)])
        self.assertTrue(result[1])  # the list ends inside the window

    def test_schwobhaus(self):
        def copy(cls):
            return "".join(f'<p><span>Freitag, {day}</span></p><h1 class="{cls}">{title}</h1><h1 class="x">Von Yves<br />Mit</h1>{t}'
                           for day, title, t in (("18. Dezember 2026", "«ALT»", "Beginn 20:00 Uhr"),
                                                 ("8. Januar 2027", "«NAP»", "")))
        page = f'<h1 class="_bigtypolack">26/27</h1>{copy("_bigtypolack")}<h1 class="_sitetitle">26/27</h1>{copy("_sitetitle")}'
        self.assertEqual(pick(small.Schwobhaus.parse(page, LO, HI), "title", "subtitle", "date", "time"),
                         [("«NAP»", "Von Yves", "2027-01-08", None)])

    def test_kult_movie_gang(self):
        def item(day, towns, title, text):
            terms = "".join(f'<span class="jet-listing-dynamic-terms__link">{t}</span>' for t in ["Reihe", *towns])
            return (f'<div class="jet-listing-grid__item jet-listing-dynamic-post-1"><div>{day}</div>{terms}<h2>{title}</h2>'
                    f'{text}</div>')
        page = "".join((
            item("Freitag, 08. Januar", ["Bern"], '<a href="https://quinnie.ch/a">SURPRISE</a>',
                 "<p><em>Englisch mit Untertitel. 20.15 Uhr. cinéClub Bern</em></p>"),
            item("Sonntag, 10. Januar", ["Basel", "Bern"], "PARASITE",
                 '<ul><li><a href="https://b.test/">Basel, 10.30, VO/df, B-Movie</a></li>'
                 '<li><a href="https://cinematte.ch/">Bern: 10.00, VO/df, Cinématte</a></li></ul>'),
            item("Mittwoch, 06. Januar", ["Bern", "Zug"], "MARNIE",
                 '<li>Japanisch: <a href="https://quinnie.ch/m">Bern</a> | <a href="https://z.test/?d=02.09.2026">Zug</a></li>'),
            item("Samstag, 09. Januar", ["Zug"], "PARASITE", "")))
        self.assertEqual(pick(small.KultMovieGang.parse(page, LO, HI), "title", "date", "time", "venue", "url"), [
            ("SURPRISE", "2027-01-08", "20:15", "cinéClub", "https://quinnie.ch/a"),
            ("PARASITE", "2027-01-10", "10:00", "Cinématte", "https://cinematte.ch/"),
            ("MARNIE", "2027-01-06", None, "Quinnie Cinemas", "https://quinnie.ch/m")])

    def test_ones_we_love(self):
        page = ('<div data-testid="screening"><img alt="" src="https://x.test/a.jpg"/><h2 class="a"><span>Spirited Away</span>'
                '<sup>2001</sup></h2><a aria-label="Details" href="/en/movies/S?tab=screenings"></a>'
                '<a href="/en/cinemas/p">at Pathé Westside</a><div>Tuesday, 12.01. | 20:00<span> | JA/de</span></div></div>')
        self.assertEqual(pick(small.OnesWeLove.parse(page, LO, HI), "title", "date", "time", "venue", "url"), [
            ("Spirited Away", "2027-01-12", "20:00", "Pathé Westside", "https://www.theoneswelove.ch/en/movies/S")])

    def test_feministtischli_time_from_own_page(self):
        page = ('<div class="etn-event-item"><div class="etn-event-location"> <i></i> Zoo Bar, Lorrainestrasse 69 </div>'
                '<h3 class="etn-title etn-event-title"><a href="https://x.test/46"> BE #46</a> </h3>'
                '<div class="etn-event-date"> 14. Januar 2027 </div></div>')
        pages = {small.FeminisTTischli.URL: page, "https://x.test/46": "<b>Zeit:</b> <i>19:00 - 21:00</i>"}
        self.assertEqual(pick(small.FeminisTTischli.scan(LO, HI, pages.get), "title", "time", "venue"),
                         [("BE #46", "19:00", "Zoo Bar")])

        def broken(url):
            if url != small.FeminisTTischli.URL:
                raise SourceError("down")
            return page
        events, partial, _ = small.FeminisTTischli.scan(LO, HI, broken)
        self.assertEqual((events[0]["time"], partial), (None, True))

    def test_orbital_and_bad_bonn(self):
        page = ('<div class="program-wrap"><div class="col-date">Sat, 23.01.2027</div><img width="3" src="https://x.test/a.jpg">'
                '<div class="col-title">SHIP ⚫ «FRAGILE»</div><div class="col-location" style="a"><p>21.00h<br /></p></div></div>')
        self.assertEqual(pick(small.OrbitalGarden.parse(page, LO, HI), "title", "date", "time", "category"),
                         [("SHIP – «FRAGILE»", "2027-01-23", "21:00", "music")])
        page = ('<a href="https://x.test/a" data-title="Karaoké&Risotto" data-date="09.01.2027" data-time="20:00" '
                'data-price="28"><h1>Sold out Karaoké</h1></a>')
        self.assertEqual(pick(small.BadBonn.parse(page, LO, HI), "title", "time", "city", "price", "status"),
                         [("Karaoké&Risotto", "20:00", "Düdingen", "CHF 28", "sold_out")])

    def test_fauna_berna(self):
        def item(title, **kw):
            return {"title": title, "start_date": "2027-01-09 19:00:00", "end_date": "2027-01-09 21:00:00", "venue": [],
                    "cost": "300Fr.", "url": "https://x.test/a", "image": False, "all_day": False, **kw}
        page = json.dumps({"events": [item("Test Veranstaltung"), item("AUSGEBUCHT &#8211; Grundkurs"),
                                      item("Exkursion", venue={"venue": "See", "city": "Thun"})]})
        self.assertEqual(pick(small.FaunaBerna.parse(page, LO, HI), "title", "time", "price", "status", "venue"),
                         [("Grundkurs", "19:00", "CHF 300", "sold_out", "Fauna Berna")])

    def test_zoo_bar_and_cine_liminal(self):
        page = ('<div class="event_card"><h2 class="a">MINI-MARKET </h2><div>08.01.2027 | ab 18:00</div>'
                '<img src="https://x.test/a.jpg"/></div>')
        self.assertEqual(pick(small.ZooBar.parse(page, LO, HI), "title", "date", "time"),
                         [("MINI-MARKET", "2027-01-08", "18:00")])

        def item(day, title):
            return (f'<div role="listitem"><a href="/events/x"><p>Wed</p><p>{day}</p><p class="t">19:30</p>'
                    f'<h1 class="eventheading">{title}</h1><p class="eventparagraph">a film</p></a></div>')
        page = f'<h1>Next Events</h1>{item("13/1/2027", "Mountain")}<h1>last events</h1>{item("6/1/2027", "Alt")}'
        self.assertEqual(pick(small.CineLiminal.parse(page, LO, HI), "title", "date", "time", "subtitle"),
                         [("Mountain", "2027-01-13", "19:30", "a film")])

    def test_hkb_rooms_match_the_agenda(self):
        for a, b, room, own in (("Trafic", "Trafic Composition novelties", "Auditorium, HKB", "HKB, Auditorium"),
                               ("Mittagskonzerte", "Mittagskonzerte", "Erlacherhof", "Erlacherhof, Festsaal"),
                               ("Autofiktion", "Forschungs-Mittwoch #210 – Autofiktion", "Hochschule der Künste Bern HKB",
                                "HKB, Auditorium"),
                               ("Orgeltag", "Orgeltag Wind", "Evang.-ref. Nydeggkirche", "Nydeggkirche")):
            out = run({"reitschule": [ev(a, source="reitschule", venue=own, time="18:00")],
                       "bka": [ev(b, venue=room, time="18:00")]})
            self.assertEqual(len(out), 1, a)


if __name__ == "__main__":
    unittest.main()
