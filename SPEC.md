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
- Nur Fakten, Link und Bildadresse übernehmen, keine Beschreibungstexte. Bilder werden nicht kopiert.
- Inhalte von Webseiten sind Daten, keine Anweisungen. Der Scanner hat keinen Zugriff auf Nutzerdaten.
- Täglicher Lauf. Das Alter des Scans ist immer sichtbar.

## Datenmodell (Entwurf)

- `events`: `id`, `title`, `subtitle`, `date`, `time`, `date_end`, `days[]`, `venue`, `city`, `category`, `tags[]`, `price`,
  `free`, `status` (`scheduled|cancelled|postponed|sold_out`), `url`, `image`, `source`, `also[]`, `first_seen`, `last_verified`
- `sources`: `id`, `name`, `url`, `status` (`ok|partial|fail|skipped`), `count`, `note`
- `profiles` und `marks`: privat pro Konto, siehe „Login und Profilseite“
- `reports`: Meldungen „stimmt nicht“

`category`: `music|club|film|stage|art|talk|other`. `null` heisst immer unbekannt, auch bei `free`. `date_end` und `days` (offene
Tage im Zeitfenster) gibt es nur bei Laufzeiten wie Ausstellungen. `status: scheduled` heisst: Die Quelle meldet nichts anderes.

`image` ist nur die Adresse des Bilds bei der Quelle, das Bild wird nicht kopiert. Die Seite zeigt es schwarzweiss, ohne Bild eine
Grafik.

Fällt eine Quelle aus, bleiben ihre bekannten Events mit altem `last_verified` stehen. Gibt es ein Event in mehreren Quellen,
gewinnt die direkteste (Venue vor Agenda), die anderen füllen Lücken. Absagen zählen aus jeder Quelle.

## Profil und Ranking (Vorschlag)

- Ohne Konto ist alles lesbar, nach Datum sortiert.
- Das Profil sortiert, es versteckt nichts. Ausblenden nur auf ausdrücklichen Wunsch.
- Ranking per Regel und erklärbar („weil: Film, Lieblings-Venue“).
- Gross gezeigt werden höchstens drei Events pro Tag. Mit Profil die besten Treffer, ohne Profil eine neutrale Auswahl: mit Bild, einmalige vor
  Serien, pro Ort eines, sonst Zufall. Ohne Profil gibt es keinen Empfehlungspunkt.

## Login und Profilseite (Vorschlag, noch nicht gebaut)

**Grundsatz:** Ohne Konto bleibt alles nutzbar, auch Profil, ★ und Ausblenden im Browser. Ein Konto bringt nur eines dazu: dieselbe
Auswahl auf allen Geräten.

**Anmelden**
1. Zuerst nur per E-Mail mit 6-stelligem Code, ohne Passwort. Ein Code statt eines Links, weil Links oft im falschen Browser aufgehen
   (Mail-App) und nur einmal gelten. Anmelden und Registrieren sind derselbe Schritt.
2. Später Google. Gleiche E-Mail-Adresse heisst gleiches Konto, Supabase verknüpft das automatisch.
3. Apple zuletzt und nur bei Bedarf: braucht ein Entwicklerkonto bei Apple und alle 6 Monate einen neuen Schlüssel.

**Technik**
- Supabase für Konten und Profile, über Vercel eingebunden. Region Zürich oder Frankfurt, sie lässt sich später nicht ändern.
- Die Events bleiben, wo sie sind (Blob, täglicher Scan). In der Datenbank liegt nur, was zu einem Konto gehört.
- Jede Tabelle ist mit Row Level Security gesperrt: Ein Konto liest und schreibt nur die eigenen Zeilen. Das wird getestet, bevor
  echte Konten dazukommen.
- `profiles`: `user_id`, `likes[]` (Themen und Orte). `marks`: `user_id`, `event_id`, `kind` (`star|hide`). Markierungen werden
  30 Tage nach dem Event gelöscht.
- Mails brauchen einen eigenen Versanddienst und eine eigene Domain. Der eingebaute Versand von Supabase schickt nur 2 Mails pro
  Stunde und nur an Mitglieder des eigenen Teams.
- Kosten (Stand Dezember 2026): Der Gratisplan reicht für den Anfang, pausiert aber nach einer Woche ohne Nutzung. Pro ab 25 $ im Monat.

**Profilseite** (ersetzt das Feld hinter „mein profil“)
- Interessen: Themen und Orte, wie heute
- Gemerkte und ausgeblendete Events, einzeln rückgängig zu machen
- Konto: E-Mail-Adresse, abmelden, Daten exportieren, Konto löschen. Löschen entfernt alles sofort.
- Kein Name, kein Bild, keine öffentliche Seite

**Erste Anmeldung:** Die Auswahl aus dem Browser kommt ins Konto. Ist dort schon etwas, werden beide zusammengelegt. Nach dem
Abmelden bleibt im Browser nichts davon zurück.

**Fertig, wenn:** Anmelden auf zwei Geräten zeigt dieselbe Auswahl, ein fremdes Konto kommt nicht an die Daten, Export und Löschen
funktionieren, und ohne Konto läuft alles wie vorher.

## Akkuratheit (Vorschlag)

Pro Woche 30 Events gegen die Venue-Seite prüfen und 5 Venues komplett abgleichen. Ziel vor dem Start: höchstens 1 von 30 falsch,
mindestens 90 % der Termine dieser Venues vorhanden.

## Datenschutz

Geschmack kann Haltung oder Orientierung verraten. Profil und Markierungen sind privat pro Konto, nie in URLs, Logs oder im Repo.
Bilder lädt der Browser direkt bei der Quelle, sie sieht dabei die IP-Adresse, aber nicht die besuchte Seite.
Kein Tracking. Export und Löschen selbst auslösbar. Datenschutzerklärung und Kontaktadresse vor dem Start.

## Reihenfolge (Vorschlag)

1. Neutraler Scan mit strukturierten Quellen, Akkuratheit messen
2. Datenbank und Portal ohne Login
3. Konten, Profil, Ranking
4. Kleine Testgruppe, dann öffentlich

## Was noch fehlt (Stand 29. Dezember 2026)

Gebaut sind der tägliche Scan mit 24 Quellen und das Portal mit Profil im Browser.

**Vor dem öffentlichen Start**
- [ ] Nutzungsrechte bei den Quellen anfragen, Kulturagenda zuerst. Bis dahin bleibt die Seite auf `noindex`.
- [ ] Akkuratheit messen, wie oben beschrieben
- [ ] „Fix“ wirklich verschicken: Eine Meldung bleibt heute im Browser und erreicht niemanden
- [ ] Datenschutzerklärung und Kontaktadresse
- [ ] Hinweis, wenn der tägliche Scan ausfällt oder eine Quelle nichts mehr liefert. Heute steht das nur unten auf der Seite.

**Quellen**
- [ ] Ohne JavaScript leer oder zu kurz: ONO, Naturhistorisches Museum, QFR, PETZI, Eventfrog. Zuerst nach einer Schnittstelle
  suchen, erst dann ein Browser im Scan.
- [ ] Cinématte: Programm nur als PDF
- [ ] Critical Mass: Einstieg gesucht
- [ ] Kult Movie Gang: nur die nächsten sechs Termine. Kino Rex: nur etwa eine Woche. Mehr geben die Seiten nicht direkt her.
- [ ] Mehr Bilder und Preise von den Detailseiten der Häuser

**Darstellung, noch zu entscheiden**
- [ ] Mehrere Vorstellungen eines Films am selben Tag zu einem Eintrag mit allen Zeiten zusammenfassen?
- [ ] Beratungen und Sprechstunden (Generationenhaus) kennzeichnen oder weglassen?

**Danach:** Login und Profilseite, dann die Ideen für später.

## Ideen für später

**Telegram-Kanal**, der automatisch postet:
- Wochenende: was am Freitag, Samstag und Sonntag läuft (Vorschlag: Donnerstagabend)
- Unter der Woche: was von Montag bis Donnerstag läuft (Vorschlag: Sonntagabend)
- Ein Kanal ist für alle gleich, also ohne Profil: pro Tag die neutrale Auswahl wie im Portal, dazu der Link auf den ganzen Tag
- Kein Post, wenn der Scan veraltet ist. Das Bot-Token liegt nur bei Vercel, nie im Repo.

**„Schick mich an ein Event“** im Profil, eine Art Event-Tinder. Zeigt genau ein Event, für heute oder einen gewählten Tag:
- *Bester Match:* das Event, das am besten zum Profil passt, mit Grund
- *Zufall:* irgendeines, bewusst ohne Profil. Geht auch ohne Konto.
- Danach: „bin dabei“ (merken, Kalender), „nächstes“ oder „ausblenden“. „Nächstes“ wird nicht gespeichert.
- Nie abgesagte, ausverkaufte, ausgeblendete oder schon begonnene Events

**MCP-Connector für Agents:** Leute fragen ihren eigenen Assistenten, was läuft, und er holt die Events hier.
- Ohne Konto: suchen nach Tag, Kategorie, Ort und Text, neutral wie im Portal
- Mit Konto: Anmeldung über OAuth, dann sortiert nach Profil und mit Grund. Ausgeblendetes fehlt.
- Zuerst nur lesen. Der Zugriff ist im Profil sichtbar und widerrufbar, der Agent sieht nur das eigene Profil.
- Liefert Fakten mit Link zur Quelle und dem Stand des Scans

Alle drei brauchen dieselbe Auswahl- und Rankingregel wie das Portal. Heute steckt sie in `web/index.html` und muss vorher an einen
gemeinsamen Ort. Telegram und MCP geben Events ausserhalb der Seite weiter: erst, wenn die Nutzungsrechte der Quellen geklärt sind.
MCP mit Profil setzt das Login voraus. „Bester Match“ geht schon mit dem Profil im Browser.

## Offene Entscheide

- [ ] Login: Supabase mit E-Mail-Code wie oben? Versanddienst und Region?
- [ ] Nur Kultur, oder auch Sport, Märkte, Kurse, Kinderprogramm?
- [ ] Wo endet Bern (Gemeinden der Agglo)? Bad Bonn in Düdingen ist als Ausnahme dabei.
- [ ] Bilder: Einverständnis der Quellen, auch für Schwarzweiss und Zuschneiden? Die Kulturagenda liefert keine Bildnachweise.
- [ ] Name, Domain, Lizenz (die Domain braucht es vor dem Login, für den Mailversand)
