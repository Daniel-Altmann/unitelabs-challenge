# Workcell Studio für sim-7

Entpacke das Projekt und öffne **Workcell-Studio.cmd** für die vollständige Windows-App. Das Konsolenfenster zeigt die lokale Adresse und bleibt während der Nutzung geöffnet. Für den lokalen Server genügt Python ab Version 3.12. Unter macOS oder Linux startet `python3 webapp/server.py 8743 --open` denselben Server.

**Workcell-Vorschau.html** öffnet den automatischen 3D-Plattenlauf als einzelne Datei, auch ohne Python, Zugangsdaten oder Netzwerk. Du kannst deutsche und englische Arbeitsanweisungen im unterstützten Ablauf ändern und erneut simulieren. Der Wash Check und die Anbindung an die Event-Plattform stehen in der Serverversion zur Verfügung.

## Automatischer Plattenlauf

Gib eine Arbeitsanweisung und den erwarteten Probenbarcode ein. Du kannst das vorbelegte Beispiel, das veröffentlichte Level-4-Protokoll oder eine unterstützte eigene Formulierung verwenden, etwa:

> Bitte schüttle die Platte P1 auf dem BioShake bei 620 U/min für 1,5 Minuten. Danach zentrifugiere P1 zusammen mit dem Gegengewicht CW 45 Sekunden lang bei 1250 rpm. Miss die Absorbanz aller 96 Wells bei 492 nm und lege P1 auf OUT-1 und CW auf OUT-2 ab.

1. **Experiment vorbereiten** übersetzt den Text in Parameter und prüft den vollständigen Ablauf. Bei unklaren, widersprüchlichen oder zusätzlichen Anweisungen erscheint eine Rückmeldung.
2. Im **Arbeitsplan** stehen Reihenfolge, Geräte und Parameter. Spiele den Plan ab oder gehe ihn Schritt für Schritt durch. Probe und Gegengewicht bewegen sich zwischen Ablage, PF400, BioShake, Access2, VSpin und Reader. Die simulierten Zeiten sind für die Wiedergabe verkürzt.
3. Mit Ziehen drehst du die Kamera, mit dem Mausrad zoomst du. Über **Draufsicht**, die Stationsauswahl und **Bild speichern** kannst du das Modell untersuchen und die aktuelle Perspektive exportieren.
4. **Daten aus sim-7 lesen** ruft die registrierten Teamgeräte und die Teach-Points des PF400 ab. Die Gehäuse sind schematisch modelliert. Ohne Verbindung nutzt die Ansicht die Positionen des Gerätehandbuchs.
5. Nach der Prüfung aller Schritte kannst du **Auf sim-7 starten** wählen. Der Server verwendet die gespeicherten Werte und den Barcode dieses Plans. Der Laufmonitor zeigt den Plattformstatus, erforderliche Bedienereingaben und nach Abschluss den gemeldeten Plattenverlauf und die Messwerte.

## Wash Check

Über **Wash Check** öffnest du den manuellen Level-1-Ablauf mit BioShake und Infinite 200 Pro. Du kannst die Operator-Schritte üben, die synthetischen Well-Werte ansehen und den vorbereiteten Plan an sim-7 übergeben. Die optionale Freitextübersetzung sendet die eingegebene Arbeitsanweisung an OpenAI, wenn sie ausgewählt ist und ein API-Schlüssel hinterlegt wurde.

## Anbindung der Event-Workcell

Beim ersten Serverstart wird eine fehlende Projekt-`.env` aus der Vorlage für `team-reagent` und `sim-7` angelegt. Für den Event-Betrieb braucht der Rechner Netzwerkzugang zur Event-Plattform, `uv`, das UniteLabs-SDK aus der Projektkonfiguration und gültige Event-Zugangsdaten. Das Öffnen und Vorbereiten der Simulation geschieht lokal. Ein ausdrücklich gestarteter Lauf wird auf der simulierten Event-Workcell ausgeführt.

## Entwicklung

- `python -m unittest discover -s webapp/tests -v` prüft die WebApp, den Planer und die Übergabe mit lokalen Testdaten. Für den Vergleich des Browserplaners mit dem Python-Planer wird Node.js verwendet.
- `python webapp/export_preview.py` erzeugt die Offline-Datei erneut aus der aktuellen Oberfläche und dem Level-4-Modell.
