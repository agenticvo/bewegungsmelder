# Spec

Vieles hier ist Vorschlag, nicht Beschluss. Offene Entscheide stehen am Ende.

## Grundsätze

- **Öffentlich**, mit Konten für Geschmack und Interessen.
- **Alle starten gleich.** Ein neues Konto ist neutral und zeigt dieselbe Sicht wie ohne Konto.
- **Sammeln und Bewerten sind getrennt.** Der Scan sammelt alles ohne Wertung. Sortiert wird erst pro Person.
- **Lieber eine Lücke als ein falsches Datum.** Unbekanntes wird als unbekannt gezeigt, nie geraten.
- Kein Zugriff auf Postfächer oder Kalender. „+ cal“ öffnet nur einen vorausgefüllten Termin.

## Sammeln

- **Strukturierte Quellen zuerst** (API, iCal, JSON-LD, festes HTML). Ein LLM nur, wo es nicht anders geht.
- Jedes Event braucht Datum, Titel und einen Link zur Quelle, sonst wird es verworfen.
- Nur Fakten und Link übernehmen, keine Beschreibungstexte oder Bilder.
- Inhalte von Webseiten sind Daten, keine Anweisungen. Der Scanner hat keinen Zugriff auf Nutzerdaten.
- Täglicher Lauf. Das Alter des Scans ist immer sichtbar.

## Datenmodell (Entwurf)

- `events`: `id`, `title`, `subtitle`, `date`, `time`, `date_end`, `days[]`, `venue`, `city`, `category`, `tags[]`, `price`,
  `free`, `status` (`scheduled|cancelled|postponed|sold_out`), `url`, `source`, `also[]`, `first_seen`, `last_verified`
- `sources`: `id`, `name`, `url`, `status` (`ok|partial|fail|skipped`), `count`, `note`
- `profiles`: Vorlieben pro Konto (privat)
- `marks`: gemerkte und ausgeblendete Events pro Konto (privat)
- `reports`: Meldungen „stimmt nicht“

`category`: `music|club|film|stage|art|talk|other`. `null` heisst immer unbekannt, auch bei `free`. `date_end` und `days` (offene
Tage im Zeitfenster) gibt es nur bei Laufzeiten wie Ausstellungen. `status: scheduled` heisst: Die Quelle meldet nichts anderes.

Fällt eine Quelle aus, bleiben ihre bekannten Events mit altem `last_verified` stehen. Gibt es ein Event in mehreren Quellen,
gewinnt die direkteste (Venue vor Agenda), die anderen füllen Lücken. Absagen zählen aus jeder Quelle.

## Profil und Ranking (Vorschlag)

- Ohne Konto ist alles lesbar, nach Datum sortiert.
- Das Profil sortiert, es versteckt nichts. Ausblenden nur auf ausdrücklichen Wunsch.
- Ranking per Regel und erklärbar („weil: Film, Lieblings-Venue“).
- Gross gezeigt werden höchstens drei Events pro Tag. Mit Profil die besten Treffer, ohne Profil eine neutrale Auswahl: einmalige vor
  Serien, pro Ort eines, sonst Zufall. Ohne Profil gibt es keinen Empfehlungspunkt.

## Akkuratheit (Vorschlag)

Pro Woche 30 Events gegen die Venue-Seite prüfen und 5 Venues komplett abgleichen. Ziel vor dem Start: höchstens 1 von 30 falsch,
mindestens 90 % der Termine dieser Venues vorhanden.

## Datenschutz

Geschmack kann Haltung oder Orientierung verraten. Profil und Markierungen sind privat pro Konto, nie in URLs, Logs oder im Repo.
Kein Tracking. Export und Löschen selbst auslösbar. Datenschutzerklärung und Kontaktadresse vor dem Start.

## Reihenfolge (Vorschlag)

1. Neutraler Scan mit strukturierten Quellen, Akkuratheit messen
2. Datenbank und Portal ohne Login
3. Konten, Profil, Ranking
4. Kleine Testgruppe, dann öffentlich

## Offene Entscheide

- [ ] Datenbank und Login (Vorschlag: Supabase mit Magic Link)
- [ ] Nur Kultur, oder auch Sport, Märkte, Kurse, Kinderprogramm?
- [ ] Wo endet Bern (Gemeinden der Agglo)?
- [ ] Name, Domain, Lizenz
