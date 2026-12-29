import copy
import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from scanner import __main__ as cli
from scanner import bka
from scanner.common import SourceError, event, price_text, slug
from scanner.jsonld import Gaskessel, VereinAmSee
from scanner.merge import merge
from scanner.pages import BuehnenBern, Reitschule

LO, HI = date(2027, 1, 4), date(2027, 1, 24)
PRIO = ["gaskessel", "vereinamsee", "buehnenbern", "reitschule", "bka"]


def ev(title="Nacht", day="2027-01-08", source="bka", venue="Gaskessel", **kw):
    return event(title=title, date=date.fromisoformat(day), venue=venue, url="https://x.test/a", source=source, **kw)


def run(results, previous=(), now="2027-01-04T06:00:00+01:00"):
    return merge(results, list(previous), now, LO, HI, PRIO)


def row(i=1, start="2027-01-08T20:00:00+01:00", end="2027-01-08T22:00:00+01:00", **kw):
    return {"id": i, "slug": f"e-{i}", "name": f"Event {i}", "event_status": "confirmed",
            "place": {"name": "Halle", "city": "Bern"}, "categories": [{"label": {"de": "Musik"}}], "print_category": None,
            "date_from": start, "date_to": end, "rates": [], "audience": None, "mainevent_id": None,
            "recurrence": "none", "next_date": None, "next_filtered_date": None, **kw}


def bka_parse(*rows, tail=True):
    rows = list(rows) + ([row(999, "2027-01-26T20:00:00+01:00", "2027-01-26T21:00:00+01:00")] if tail else [])
    return bka.parse(json.dumps({"data": [{"events": rows}]}), LO, HI)


class Helpers(unittest.TestCase):
    def test_price_unknown_is_not_free(self):
        self.assertEqual(price_text([]), (None, None))
        self.assertEqual(price_text([0]), ("Gratis", True))
        self.assertEqual(price_text([0, 12.5]), ("CHF 0–12.50", False))

    def test_slug(self):
        self.assertEqual(slug("Käfigturm &amp; Bühne – Été"), "kaefigturm-buehne-ete")


class Bka(unittest.TestCase):
    def test_single(self):
        events, partial, _ = bka_parse(row())
        self.assertFalse(partial)
        self.assertEqual((events[0]["date"], events[0]["time"], events[0]["category"], events[0]["free"]),
                         ("2027-01-08", "20:00", "music", None))

    def test_title_padding(self):
        org = {"name": "Bühnen X"}
        rows = [row(1, name="FAUST -Bühnen X", organization=org), row(2, name="Kopie von Politkino", organization=org),
                row(3, name="Tag der offenen Tür bei Bühnen X", organization=org)]
        self.assertEqual([e["title"] for e in bka_parse(*rows)[0]], ["FAUST", "Politkino", "Tag der offenen Tür bei Bühnen X"])

    def test_midnight_means_unknown_time(self):
        self.assertIsNone(bka_parse(row(start="2027-01-08T00:00:00+01:00"))[0][0]["time"])

    def test_cancelled_is_kept_and_marked(self):
        self.assertEqual(bka_parse(row(event_status="canceled"))[0][0]["status"], "cancelled")

    def test_unknown_status_is_not_published(self):
        events, _, note = bka_parse(row(event_status="weird"))
        self.assertEqual(events, [])
        self.assertIn("weird", note)

    def test_area_goes_by_city(self):
        rows = [row(i, place={"name": "X", "city": c}) for i, c in enumerate(["Bern", "Bremgarten b. Bern", "Fribourg"])]
        self.assertEqual({e["city"] for e in bka_parse(*rows)[0]}, {"Bern", "Bremgarten b. Bern"})

    def test_run_collects_open_days_and_merges_opening_hours(self):
        kw = dict(name="Schau", recurrence="week", end="2027-05-01T17:00:00+02:00")
        rows = [row(1, "2026-10-01T10:00:00+02:00", next_date="2027-01-05T10:00:00+01:00", **kw),
                row(1, "2026-10-01T10:00:00+02:00", next_date="2027-01-06T10:00:00+01:00", **kw),
                row(2, "2026-10-01T14:00:00+02:00", next_date="2027-01-09T14:00:00+01:00", **kw)]
        (e,), _, _ = bka_parse(*rows)
        self.assertEqual(e["days"], ["2027-01-05", "2027-01-06", "2027-01-09"])
        self.assertEqual((e["date"], e["date_end"], e["time"]), ("2026-10-01", "2027-05-01", None))

    def test_run_closed_during_window_is_left_out(self):
        self.assertEqual(bka_parse(row(1, "2026-10-01T10:00:00+02:00", "2027-05-01T17:00:00+02:00", recurrence="week",
                                       next_date="2027-02-01T10:00:00+01:00"))[0], [])

    def test_umbrella_entry_is_replaced_by_its_dates(self):
        events, _, _ = bka_parse(row(1, end="2027-01-20T22:00:00+01:00"), row(2, mainevent_id=1))
        self.assertEqual([e["title"] for e in events], ["Event 2"])

    def test_short_list_is_partial(self):
        self.assertTrue(bka_parse(row(), tail=False)[1])

    def test_garbage_is_an_error(self):
        for text in ("<html>", "{}", '{"data": []}'):
            with self.assertRaises(SourceError):
                bka.parse(text, LO, HI)

    def test_picture(self):
        big, small = "https://x.test/a.jpg", "https://x.test/a.webp"
        def got(**kw):
            return bka_parse(row(**kw))[0][0]["image"]
        self.assertEqual(got(images=[{"url": big, "url_webp_size_1024_q_65": small}]), small)
        self.assertEqual(got(images=[{"url": big}]), big)
        self.assertIsNone(got(images=[]))
        self.assertIsNone(got(images=[{"url": "javascript:alert(1)"}]))


def ld(**kw):
    return f'<script type="application/ld+json">{json.dumps({"@type": "Event", **kw})}</script>'


class JsonLd(unittest.TestCase):
    PAGE = ('<article><a data-url="/programm/a/"><h2 class="eventname">Titel</h2><div class="subtitle">Wer &amp; Was</div>'
            '<div class="eventgenre"><span>Rap, Techno </span></div></a><div class="tcell">Doors</div><div class="tcell">22:00'
            '</div><div class="tcell">Vorverkauf</div><div class="tcell">25.-</div><div class="tcell">Abendkasse</div>'
            '<div class="tcell">30.-</div><div class="tcell">Soli Ticket</div><div class="tcell">90.-</div></article>')

    def gk(self, **kw):
        base = dict(name="Titel – Wer", url="https://gaskessel.ch/programm/a/", startDate="2027-01-08T22:00:00+01:00")
        return Gaskessel.parse(self.PAGE + ld(**{**base, **kw}), LO, HI)

    def test_gaskessel(self):
        (e,), partial, _ = self.gk()
        self.assertFalse(partial)
        self.assertEqual((e["title"], e["subtitle"], e["price"], e["category"], e["tags"]),
                         ("Titel", "Wer & Was", "CHF 25–30", "club", ["rap", "techno"]))

    def test_gaskessel_poster(self):
        self.assertIsNone(self.gk()[0][0]["image"])
        page = self.PAGE.replace("</article>", '<img alt="" class="posterblock" src="/media/poster/a.jpg"/></article>')
        with mock.patch.object(self, "PAGE", page):
            self.assertEqual(self.gk()[0][0]["image"], "https://gaskessel.ch/media/poster/a.jpg")

    def test_cancelled(self):
        self.assertEqual(self.gk(eventStatus="https://schema.org/EventCancelled")[0][0]["status"], "cancelled")

    def test_unreadable_entry_makes_the_source_partial(self):
        events, partial, _ = self.gk(startDate="bald")
        self.assertEqual((events, partial), ([], True))

    def test_page_without_events_is_an_error(self):
        with self.assertRaises(SourceError):
            Gaskessel.parse("<html></html>", LO, HI)

    def test_verein_am_see_default_place(self):
        page = ld(name="Ausstellung: X", startDate="2027-01-08T18:00:00+01:00", location={"name": ""},
                  offers={"url": "https://www.vereinamsee.ch/x/"})
        e = VereinAmSee.parse(page, page, LO, HI)[0][0]
        self.assertEqual((e["venue"], e["category"], e["price"]), ("Werkhof Egelsee", "art", None))


    def test_verein_am_see_reads_both_lists(self):
        def entry(name, day):
            return ld(name=name, startDate=f"{day}T18:00:00+01:00", offers={"url": "https://www.vereinamsee.ch/x/"})
        weekly = entry("Boxen", "2027-01-08") + entry("Fest", "2027-01-09")
        special = entry("Fest", "2027-01-09") + entry("Schau", "2027-01-20")
        events, partial, note = VereinAmSee.parse(weekly, special, LO, HI)
        self.assertEqual([e["title"] for e in events], ["Boxen", "Fest", "Schau"])
        self.assertTrue(partial)
        self.assertIn("2027-01-09", note)
        self.assertFalse(VereinAmSee.parse(weekly + entry("Boxen", "2027-02-01"), "", LO, HI)[1])


def bb_item(day="08.01.2027", place="Vidmar 1", ticket="", cost="CHF 30 - 49", info=""):
    return (f'<div class="cp-calendar-item"><div class="h3 weekday">Fr</div><div class="h3 date"> {day} </div>'
            f'<div class="h3 time"> 19:30 </div><div class="font-size-small location"><a href="/x/">{place}</a></div>'
            f'<div class="division">Schauspiel</div><div class="h3 play-name">Stück</div>'
            f'<a href="/spielplan/programm/stueck/" class="link-box"></a><div class="font-size-small info-text">{info}</div>'
            f'{ticket}<div class="prize font-size-small"> {cost} </div></div>')


class Pages(unittest.TestCase):
    def test_buehnen_bern(self):
        page = (bb_item() + bb_item(ticket='<p class="sold-out">Ausverkauft</p>', cost="")
                + bb_item(cost="Eintritt frei", info="Vorstellung abgesagt") + bb_item("01.02.2027"))
        (a, b, c), bad, last = BuehnenBern.parse(page, LO, HI)
        self.assertEqual((a["date"], a["time"], a["venue"], a["price"], a["status"]),
                         ("2027-01-08", "19:30", "Vidmar 1", "CHF 30–49", "scheduled"))
        self.assertEqual((b["status"], b["price"]), ("sold_out", None))
        self.assertEqual((c["status"], c["free"]), ("cancelled", True))
        self.assertEqual((bad, last), (0, date(2027, 2, 1)))

    def test_buehnen_bern_follows_pages_until_the_window_is_covered(self):
        nxt = "<a href='/spielplan/programm/page{}'>"
        pages = {BuehnenBern.URL: bb_item() + nxt.format(2), BuehnenBern.URL + "page2": bb_item("01.02.2027") + nxt.format(3)}
        events, partial, _ = BuehnenBern.scan(LO, HI, pages.__getitem__)
        self.assertEqual((len(events), partial), (1, False))
        self.assertTrue(BuehnenBern.scan(LO, HI, lambda _: bb_item())[1])

    def rs(self, when, title, room="Dachstock"):
        page = (f'<tr class="prow "><td class="date">{when}</td><td class="room"><a href="#">{room}</a></td>'
                f'<td class="title">{title}</td></tr>')
        return Reitschule.parse(page, LO, HI)

    def test_reitschule_year_from_weekday(self):
        self.assertEqual(self.rs("Fr. 08.01. 20:00", "X")[0][0]["date"], "2027-01-08")
        events, partial, note = self.rs("Mo. 08.01. 20:00", "X")
        self.assertEqual((events, partial), ([], True))
        self.assertIn("unlesbar", note)

    def test_reitschule_pointer_row_is_ignored(self):
        self.assertEqual(self.rs("Sa. 01.01. 00:00", "... für Infos klicke links")[0::2], ([], "Programm reicht nur bis None"))

    def test_reitschule_titles(self):
        for raw, want in (("OFFENE BÜHNE und KARAOKE - Alles ist möglich! Komm!", ("OFFENE BÜHNE und KARAOKE", None)),
                          ("PROJEKT 210: «LODGE» Entrückte Charaktere.", ("PROJEKT 210: «LODGE»", None)),
                          ("ROLLSCHUH-DISKO (bis 17:30h)", ("ROLLSCHUH-DISKO", None)),
                          ("Bar present: FEST – dj a, dj b\n// Soliparty", ("Bar present: FEST", "dj a, dj b // Soliparty"))):
            self.assertEqual(Reitschule.split(raw), want)

    def test_reitschule_two_names_for_one_bar(self):
        a, b = (self.rs("Fr. 08.01. 23:00", "FEST", room)[0][0] for room in ("R&ouml;ssli", "SousLePont"))
        self.assertEqual(len(run({"reitschule": [a, b]})), 1)

    def test_changed_layout_is_an_error(self):
        for source in (BuehnenBern, Reitschule):
            with self.assertRaises(SourceError):
                source.parse("<html></html>", LO, HI)


class Merge(unittest.TestCase):
    def test_house_and_room_are_the_same_place(self):
        for mine, theirs in (("Vidmar 1", "VIDMARHALLEN"), ("Stadttheater Mansarde", "Stadttheater Bern"),
                             ("Casino Bern Grosser Saal", "Casino Bern"), ("Tojo Theater", "Tojo Theater Reitschule Bern"),
                             ("Konsibern", "Konservatorium Bern - Grosser Saal")):
            got = run({"buehnenbern": [ev(source="buehnenbern", venue=mine)], "bka": [ev(venue=theirs)]})
            self.assertEqual(len(got), 1, mine)
        self.assertEqual(len(run({"bka": [ev(venue="Stadttheater Bern"), ev(venue="Stadttheater Biel")]})), 2)

    def test_picture_comes_from_the_agenda_and_other_dates(self):
        pic = "https://x.test/a.webp"
        got = run({"buehnenbern": [ev(source="buehnenbern"), ev(day="2027-01-10", source="buehnenbern"),
                                   ev("Anderes", source="buehnenbern")], "bka": [ev(image=pic)]})
        self.assertEqual({(e["title"], e["date"]): e["image"] for e in got},
                         {("Nacht", "2027-01-08"): pic, ("Nacht", "2027-01-10"): pic, ("Anderes", "2027-01-08"): None})

    def test_old_events_without_the_picture_field(self):
        old = run({"bka": [ev()]})
        del old[0]["image"]
        self.assertIsNone(run({"bka": None}, old)[0]["image"])

    def test_spelling_variants(self):
        def count(a, b):
            return len(run({"buehnenbern": [ev(a, source="buehnenbern", time="17:00")], "bka": [ev(b, time="17:00")]}))
        self.assertEqual(count("Neujahr: Rachmaninow bittet zum Tanz", "NEUJAHR: RACHMANINOV BITTET ZUM TANZ"), 1)
        self.assertEqual(count("Die lange Geschichte, Teil 1", "Die lange Geschichte, Teil 2"), 2)

    def test_run_gives_way_to_the_venues_single_days(self):
        days = [ev("NO WEF", f"2027-01-0{d}", "reitschule", "Tojo Theater") for d in (7, 8, 9)]
        agenda = ev("NO WEF Quartier", "2027-01-07", venue="Tojo Theater", date_end=date(2027, 1, 9))
        got = run({"reitschule": days, "bka": [agenda]})
        self.assertEqual([(e["date_end"], e["also"]) for e in got], [(None, ["bka"])] * 3)

    def test_agenda_supplies_detail_link_and_normal_case(self):
        mine = [ev("ROLLSCHUH DISKO", source="reitschule"), ev("ANDERES", source="reitschule")]
        for e in mine:
            e["url"] = "https://r.test/programm"
        got = next(e for e in run({"reitschule": mine, "bka": [ev("Rollschuh Disko")]}) if e["also"])
        self.assertEqual((got["title"], got["url"]), ("Rollschuh Disko", "https://x.test/a"))

    def test_entry_made_twice_with_more_words(self):
        (e,) = run({"bka": [ev("Was hesch vo A bis Z", time="20:00"), ev("Muster: Was hesch vo A bis Z", time="20:00")]})
        self.assertEqual(e["title"], "Muster: Was hesch vo A bis Z")
        self.assertEqual(len(run({"bka": [ev("Quiz", time="20:00"), ev("Quiz Finale", time="20:00")]})), 2)

    def test_venue_beats_agenda_and_gaps_are_filled(self):
        (e,) = run({"bka": [ev("Die Nacht live", time="21:00", price="CHF 20", free=False)],
                    "gaskessel": [ev("Nacht", source="gaskessel", time="20:00")]})
        self.assertEqual((e["source"], e["also"], e["time"], e["price"]), ("gaskessel", ["bka"], "20:00", "CHF 20"))

    def test_two_shows_on_one_day_stay_apart(self):
        a = run({"bka": [ev(time="15:00"), ev(time="20:00")]})
        self.assertEqual([e["id"] for e in a], ["2027-01-08-gaskessel-nacht", "2027-01-08-gaskessel-nacht-2000"])

    def test_different_events_stay_apart(self):
        for other in (ev("Tag"), ev(day="2027-01-09"), ev(venue="Halle"), ev(time="10:00")):
            mine = ev(source="gaskessel", time="20:00")
            self.assertEqual(len(run({"bka": [other], "gaskessel": [mine]})), 2, other)

    def test_cancellation_from_any_source_counts(self):
        (e,) = run({"bka": [ev(status="cancelled")], "gaskessel": [ev(source="gaskessel")]})
        self.assertEqual(e["status"], "cancelled")

    def test_first_seen_survives(self):
        old = run({"bka": [ev()]})
        (e,) = run({"bka": [ev()]}, old, "2027-01-06T06:00:00+01:00")
        self.assertEqual((e["first_seen"], e["last_verified"][:10]), ("2027-01-04", "2027-01-06"))

    def test_failed_source_keeps_old_events_with_old_stamp(self):
        old = run({"gaskessel": [ev(source="gaskessel")], "bka": []})
        (e,) = run({"gaskessel": None, "bka": []}, copy.deepcopy(old), "2027-01-06T06:00:00+01:00")
        self.assertEqual(e["last_verified"][:10], "2027-01-04")

    def test_event_gone_from_a_working_source_disappears(self):
        self.assertEqual(run({"bka": []}, run({"bka": [ev()]})), [])

    def test_invalid_entries_are_dropped(self):
        bad = ev()
        bad["url"] = "javascript:alert(1)"
        self.assertEqual(run({"bka": [bad, ev(title="")]}), [])


class Cli(unittest.TestCase):
    def test_total_failure_keeps_the_old_file(self):
        def broken(_lo, _hi):
            raise SourceError("down")
        source = mock.Mock(ID="bka", NAME="n", URL="u", scan=broken)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cli, "SOURCES", [source]), \
                mock.patch("builtins.print"):
            out = Path(d) / "events.json"
            out.write_text("old", encoding="utf-8")
            self.assertEqual(cli.main(["--out", str(out)]), 1)
            self.assertEqual(out.read_text(encoding="utf-8"), "old")


class Due(unittest.TestCase):
    def check(self, scanned_at, now):
        return cli.due(scanned_at, datetime.fromisoformat(now + "+00:00"))

    def test_scheduled_run_scans_even_after_an_afternoon_scan(self):
        self.assertTrue(self.check("2026-12-29T14:38:39+01:00", "2026-12-30T04:00:00"))

    def test_only_one_scan_per_day(self):
        self.assertFalse(self.check("2026-12-30T05:00:01+01:00", "2026-12-30T04:01:00"))
        self.assertFalse(self.check("2026-12-30T05:00:01+01:00", "2026-12-31T03:59:59"))
        self.assertTrue(self.check("2026-12-30T05:00:01+01:00", "2026-12-31T04:00:00"))

    def test_new_source_allows_one_more_scan(self):
        now = datetime.fromisoformat("2026-12-30T10:00:00+00:00")
        last = {"scanned_at": "2026-12-30T05:00:01+01:00", "sources": [{"id": s.ID} for s in cli.SOURCES]}
        self.assertFalse(cli.needed(last, now))
        self.assertTrue(cli.needed({**last, "sources": last["sources"][1:]}, now))
        self.assertTrue(cli.needed(None, now))


if __name__ == "__main__":
    unittest.main()
