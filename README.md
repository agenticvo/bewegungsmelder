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

**Deploy:** Jeder Push auf `main` geht auf Vercel. Der Build ([vercel.json](vercel.json)) führt den Scanner aus und legt die Events neben
das Portal, sie kommen nie ins Repo. Bis die Nutzungsrechte der Quellen geklärt sind, bleibt die Seite auf `noindex`.
