# bewegungsmelder

Event-Portal für Bern: alles, was öffentlich stattfindet, an einem Ort. Alle sehen denselben Datenbestand. Wer ein Konto hat,
sortiert ihn nach dem eigenen Geschmack.

**Status:** im Aufbau. Der Scanner läuft, das Portal ist eine erste Oberfläche ohne Konten: Profil, ★ und Ausblenden bleiben im Browser.

```
python -m scanner      # liest die Quellen, schreibt data/events.json
python -m unittest     # Tests, ohne Netz
python -m http.server 4621 --bind 127.0.0.1   # Portal: http://localhost:4621/web/
```

Python ab 3.10, keine Pakete nötig.

- [web/](web/): das Portal, eine HTML-Datei ohne Build
- [SPEC.md](SPEC.md): was gebaut wird und warum
- [QUELLEN.md](QUELLEN.md): woher die Events kommen

**Deploy:** Jeder Push auf `main` geht auf Vercel und liefert nur Code aus, er scannt nicht ([vercel.json](vercel.json)). Vorher laufen
die Tests. Schlägt einer fehl, bleibt die alte Version online.

**Täglicher Scan:** Ein Vercel-Schedule ruft um 04:00 UTC (05:00, im Sommer 06:00 in Bern) [api/scan.py](api/scan.py) auf. Die Funktion
schreibt `events.json` in den Blob-Speicher, die Seite liest sie unter `/data/events.json`. Weitere Aufrufe am
selben Tag tun nichts, ausser die Liste der Quellen hat sich geändert: Dann scannt der nächste Aufruf einmal. Die Events kommen nie ins Repo. Bis die Nutzungsrechte der Quellen geklärt sind, bleibt die Seite auf `noindex`.
