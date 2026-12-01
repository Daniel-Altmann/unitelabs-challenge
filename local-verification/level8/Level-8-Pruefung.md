# Level 8 · Stand der Prüfung

**Der offizielle Level-8-Lauf lässt sich aus dieser Abgabe nicht rekonstruieren.** Im Team-Checkout `9bde9cb` enthält `challenges/level-8-unseen.md` die Regeln für den um 15:15 Uhr separat veröffentlichten Auftrag. Der Wortlaut, das geforderte Ergebnisschema, ein Workflow mit dem Anzeigenamen `Level 8`, ein Eintrag mit Lauf-ID und ein Verzeichnis `timed-runs/level-8` fehlen dort. Beim separat geprüften GitHub-Stand `main@feaa05c` waren ebenfalls nur die Regeln und die Entwicklungsprobe vorhanden. Die öffentliche Veranstaltungsseite lieferte zum Prüfzeitpunkt hier keinen lesbaren Auftrag.

## Nachvollzogene Entwicklungsprobe

`weekend-demo/README.md` und `app/README.md` kennzeichnen das enthaltene Beispiel ausdrücklich als Probe. Das Skript hat dessen archivierten Plan mit dem eingereichten Compiler in einem temporären Verzeichnis neu erzeugt und die generierte Coroutine mit den eingecheckten Geräteschritten ausgeführt. Die Geräteantworten, Plattenkennung und Bedienereingaben waren lokal erzeugte Testdaten. Die Ergebnisprüfung umfasste Gerätefolge, Messwellenlänge, alle 96 Wells, Barcode, Mittelwert, die strikte Schwellenüberschreitung und die Rückgabe des Trägers.

| Geprüfter Fall | Beobachtung |
|---|---|
| Alle Werte unter der Schwelle oder genau auf der Schwelle | In beiden Fällen wurden 0 Wells markiert. Die Prüfung bestand. |
| Zwei oder alle 96 Werte über der Schwelle | Der Workflow markierte genau 2 beziehungsweise 96 Wells und meldete die Qualitätsprüfung als nicht bestanden. |
| Beladung abgelehnt oder Antwort ausgeblieben | 0 Geräteschritte. Es erschien kein Ergebnis. |
| Barcode leer, nur Leerzeichen, fehlend oder Antwort ausgeblieben | Das Gerät hatte den Träger ausgefahren. Die Simulation bestätigte, dass keine Messung und keine Ergebnisausgabe folgten. |
| Rückgabe abgelehnt oder Antwort ausgeblieben | Eine simulierte Messung war erfolgt. Der Träger blieb zur Entnahme ausgefahren. Der Workflow veröffentlichte kein abschließendes Ergebnis. |

Alle **12 Prüffälle** erfüllten die jeweilige Erwartung. Ein Formulartimeout wurde direkt als Testereignis ausgelöst. Die reale Wartezeit und das Verhalten einer Bedienperson wurden nicht gemessen. Die Level-8-Ansicht in der WebApp spielt für diese Probe eine Zeitleiste ab und zeigt selbst keine Plattformmessung an.

## Reproduktion

Mit Python 3.12 und Pydantic 2 im Ordner dieses Berichts ausführen.

```sh
python verify_rehearsal.py --checkout <Pfad-zur-Teamabgabe> --output rehearsal-results.json
```

Die JSON-Datei dokumentiert den geprüften Git-Commit, den Hash des archivierten Plans, alle Eingabefälle, die erreichten Geräteschritte und die Ergebnisprüfung. Um den tatsächlichen Level-8-Auftrag zu prüfen, wird der unveränderte Text der Veranstalter benötigt. Für einen belegten Plattformabschluss wären zusätzlich ein abgeschlossener Lauf mit Team-Tag und zugehöriger Ergebniszeile erforderlich. Simulationsergebnisse sind hier ausschließlich unter der Entwicklungsprobe erfasst.
