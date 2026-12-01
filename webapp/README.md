# Workcell Studio für sim-7

Entpacke das Projekt und öffne **Workcell-Studio.cmd** für die vollständige Windows-App. Das Konsolenfenster zeigt die lokale Adresse und bleibt während der Nutzung geöffnet. Für den lokalen Server genügt Python ab Version 3.12. Unter macOS oder Linux startet `python3 webapp/server.py 8743 --open` denselben Server.

**Workcell-Vorschau.html** öffnet den automatischen 3D-Plattenlauf als einzelne Datei, auch ohne Python, Zugangsdaten oder Netzwerk. Du kannst deutsche und englische Arbeitsanweisungen im unterstützten Ablauf ändern und erneut simulieren. Der Wash Check und die Anbindung an die Event-Plattform stehen in der Serverversion zur Verfügung.

## Versuchsreihen

Der Starter öffnet **Experimentserie** unter `/series/`. Für die lokale Vorschau genügen Python und das entpackte Projekt. Beim Aktualisieren eines eingerichteten Studios kann das Paket in denselben Projektordner entpackt werden. Die lokale `.env` gehört zur Installation. Vor dem Versionswechsel das alte Serverfenster schließen, sobald kein Lauf mehr aktiv ist.

1. Beschreibe den Level-4-Ablauf oder verwende die Vorlage. Lege für jede Iteration Name und Plattenbarcode fest. Eine abweichende Mischzeit oder eine eigene Arbeitsanweisung gilt jeweils nur für diese Iteration. Eine eingetragene Mischzeit hat Vorrang vor der Zeit im Text.
2. **Serie vorbereiten** prüft jede Variante mit demselben Zwei-Platten-Modell wie der Workcell-Workflow. Wähle eine Iteration und klicke in der Swimlane auf einen Schritt, um Gerät, Übergabe und Parameter zu sehen. **Iteration in 3D ansehen** öffnet den gespeicherten Ablauf samt Barcode und den wirksamen Zeiten dieser Variante. **Simulation starten** spielt die Serie lokal bis zum Endzustand durch. Die Vorschau beschleunigt die Gerätezeiten.
3. Wähle **Workcell sim-7** für den Event-Simulator und prüfe die vorbereiteten Varianten. Vor jeder Übergabe Eingänge und Ausgänge gemäß Anzeige vorbereiten und den Barcode bestätigen. Unter **Lauf im Studio öffnen** erscheinen die vom Plattformlauf angeforderten Bedienereingaben. In der Swimlane steht der zuletzt von der Workcell gemeldete Schritt. Im Laufmonitor erscheinen die Messwerte, sobald die Plattform sie bereitstellt.
4. Eine unklare Übertragung hält die Serie an. **Laufstatus erneut prüfen** fragt denselben Plan ab. Der nächste Auftrag beginnt erst nach bestätigtem Abschluss und erneuter Beladung. Beim Wiederöffnen liest das Studio den gespeicherten Zustand.

## Benchmarks und Geräteprüfung

Öffne in der Experimentserie **Benchmarks**. Der lokale Test führt zwölf Paare in wechselnder Reihenfolge aus. Die Referenz mischt 60 Sekunden, die Vergleichsvariante 90 Sekunden. Beide sehen 60 Sekunden Zentrifugieren vor. Ein Durchlauf besteht aus 18 Aktionen und zehn Übergaben. Die gemessene Zeit umfasst die Arbeit der lokalen Seriensteuerung und SQLite. Gerätezeiten, Bedienereingaben und die Plattformwarteschlange zählen separat. Für einen exportierbaren Rohbericht:

```bash
python webapp/benchmark.py --repetitions 12 --output benchmark-l4.json
```

**sim-7 prüfen** liest das Geräteverzeichnis und die gespeicherten Armpositionen des Teams. Für Level 4 werden vier Connectoren und 28 Punkte benötigt. Die Prüfung bewegt keinen Roboter. Vor einem Workcell-Lauf P1 und CW wie im Protokoll einsetzen, den Barcode bestätigen und die Plattformmeldung im Laufmonitor verfolgen. Bei unklarem Startausgang den vorhandenen Auftrag abgleichen.

Für die Eventwertung den originalen Level-4-Standardlauf verwenden. Die 90-Sekunden-Variante ist ein lokaler Vergleich. Im Studio lässt sich ein gespeicherter Plattformbeleg anhand von Run-ID, Barcode, 96 Wells, nachgerechnetem Mittelwert und Transfers prüfen. Die Veranstalter prüfen zusätzlich die Abgabekriterien und das Zeitlimit. Für den gewerteten Effizienzlauf gelten der frische Checkout und die Aufzeichnung von Lauf-ID, Zeit und Tokens aus [JUDGING.md](../JUDGING.md). Ab 16:15 Uhr am Veranstaltungstag sind die Workcells für die Veranstalter reserviert.

Die [Swimlane](../docs/Versuchsreihe-Swimlane.png) zeigt die 18 Aktionen je Iteration. Der [3D-Aufbau](../docs/Workcell-Sim7-3D.png) zeigt die beteiligten Stationen. Die [lokalen Messberichte](../benchmarks/) dokumentieren Umgebung, Parameter und Einzelergebnisse.

Der [Vergleich mit dem GitHub-Standardbranch](../benchmarks/Branchvergleich.md) enthält die Ergebnisse für Hello World, Wash Check und Lights Out sowie den Befehl für eine Wiederholung.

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
