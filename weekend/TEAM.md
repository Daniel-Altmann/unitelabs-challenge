# Next Experiment Hackathon · UniteLabs Challenge

## Projektkontext

Baue einen KI-Agenten, der ein für Menschen geschriebenes Laborprotokoll in einen ausführbaren Python-Workflow mit dem UniteLabs SDK übersetzt. Der Agent ergänzt gerätespezifische Schritte anhand der Dokumentation, deployt den Workflow auf die Eventplattform und führt ihn mit den simulierten Geräten des Teams aus. Er verarbeitet bei Bedarf Eingaben der Bedienperson und protokolliert das berechnete Ergebnis. UniteLabs führt nach dem Event Workflows, die die Eingangskriterien des Benchmarks erfüllen, auf echten Geräten aus.

- [Offizielles UniteLabs-Challenge-Briefing](https://unitelabs.notion.site/Next-Experiment-Hackathon-UniteLabs-Challenge-42703b686b5f80939f7fed4f16bb6c06)
- [Offizielles Starter-Repository](https://gitlab.com/unitelabs/events/next-experiment-hackathon-2026)
- [Eventplattform für API und Laufübersicht](https://e3f8769a-5fbc-4064-a262-cc61aa974a11.academic.unitelabs.io/)
- [UniteLabs-Dokumentation](https://docs.unitelabs.io/) und [Dokumentations-MCP](https://docs.unitelabs.io/mcp)
- [Öffentliche Hackathon-Beschreibung](https://luma.com/9vzwm9do)

## Starter-Repository und Eventregeln

Der lokale Arbeitsstand enthält bisher diese `AGENTS.md` und eine `.gitignore`. Verwende für die Implementierung das offizielle Starter-Repository als Grundlage und erhalte den Tag `event-v1`. Füge diese Projekthinweise bei der Übernahme als eigene Abschnitte nach `Event Notes` in die offizielle `AGENTS.md` ein. Lies zuerst `README.md`, `CHALLENGE.md`, das konkrete Protokoll in `challenges/`, `DEVICES.md` und `JUDGING.md`. [Offizielle Workflow-Regeln](https://gitlab.com/unitelabs/events/next-experiment-hackathon-2026/-/blob/main/AGENTS.md), [Setup im Starter-Repository](https://gitlab.com/unitelabs/events/next-experiment-hackathon-2026/-/blob/main/README.md)

- Übernimm `TEAM_NAME` und `DEVICE_SET` aus der Teamliste. Lege `.env` aus `.env.example` an und ergänze die Zugangsdaten lokal. Halte `.env` und Zugangsdaten aus Git, Logs und der Abgabe heraus. [Teamliste](https://docs.google.com/spreadsheets/d/1diCIDDOr4J_PBx3q4pxpMSHXI6ThdiEEYdpvMNOAw5A/edit)
- Verwende ausschließlich das zugewiesene Geräteset. Leite Gerätenamen aus `DEVICE_SET` ab und rufe in jeder verbindenden Funktion in `_helpers.py` zuerst `shared.devices.check_device(device)` auf. Verwende die zurückgegebene Service-ID für die Verbindung. Andere Teams verwalten ihre Workflows, Geräte und Teachpoints selbst.
- Deploye ausschließlich über `scripts/deploy.py` mit gesetztem `TEAM_NAME`. Das Skript setzt das Team-Tag `team:<TEAM_NAME>`. Deploye gewertete Level ohne `--channel`.
- Erhalte `scripts/deploy.py`, `shared/src/shared/devices.py` sowie die offiziellen Abschnitte `Event Rules (The Next Experiment Hackathon)` und `Protected Files (Scoring)` bytegenau. Prüfe SDK-Schnittstellen in der UniteLabs-Dokumentation und bei Abweichungen im installierten SDK.

## Benchmark-Level

| Level | Aufgabe | Schwerpunkt |
| --- | --- | --- |
| 1 | Wash check | Ein vollständiger Lauf mit Schüttler, Reader und Ergebnis |
| 2 | Spin down | Zentrifugenregeln, Verriegelungen und Eingaben der Bedienperson |
| 3 | Standard curve | Plattenbelegung, Vergleich zweier Messungen und Quantifizierung |
| 4 | Lights out | Plattentransport per Roboterarm und Nachverfolgung der Positionen |
| 5 | Manual read | Bedienformulare, Verzweigungen und Aufräumen |
| 6 | Kinetic read | Fünf zeitgesteuerte Messungen an einer Platte und parallele Gerätephasen |
| 7 | Five plates | Ablaufplanung für fünf Platten und Gesamtlaufzeit |
| 8 | Unseen | Neuer Freitextauftrag ab 15:15 Uhr, abgeschlossener Lauf bis 16:00 Uhr |

Die vollständigen Protokolle bestimmen Eingaben, Geräteschritte und Ergebnisschema. Die acht Level bilden den optionalen Benchmark. Eine eigene Challenge auf derselben Plattform kann ebenfalls in den Jury-Pitch und mit einer kurzen README in die Abgabe. [Levelübersicht](https://gitlab.com/unitelabs/events/next-experiment-hackathon-2026/-/blob/main/CHALLENGE.md)

## Arbeitsweise für Codex

- Prüfe die vorhandenen Protokolle, Beispiele und Schnittstellen. Zeige für die erste reproduzierbare Demo den vollständigen Weg eines Protokolls von der Eingabe bis zum Ergebnis eines abgeschlossenen Simulatorlaufs.
- Lege jeden Level-Workflow nach dem Starter-Muster in `wNN-<name>/` an und setze `display_name = "Level N"` in `[tool.unitelabs.workflow]`. Die Skripte erwarten den Slug aus `[project].name`.
- Nutze `@workflow` für die Orchestrierung, `@phase` für zusammengehörige Schritte mit stabilem Abschluss und `@step` für einzelne Geräteaktionen. Kapsle SDK-Aufrufe in `_helpers.py`. Nutze `operator_confirm()` und `ask_operator()` innerhalb einer Phase. Verarbeite die tatsächlichen Antworten, etwa den Barcode des Laufs.
- Prüfe anhand von `DEVICES.md` die Ausgangszustände, Verriegelungen, Teachpoints und nötigen Aufräumschritte. Protokolliere Geräteaktionen, Bedienereingaben und Fehler so, dass der Lauf nachvollziehbar bleibt. Kennzeichne simulierte Ergebnisse in der Demo.
- Berechne das Ergebnis aus den Daten des aktuellen Laufs und logge es in genau einer Zeile mit dem Präfix `RESULT ` gefolgt vom JSON laut Abschnitt „Result“ des jeweiligen Protokolls.

### Einstiegspunkte im Starter-Repository

| Aufgabe | Befehl |
| --- | --- |
| Beispiel installieren | `uv sync --directory w01-hello-world` |
| Beispiel lokal starten | `uv run --directory w01-hello-world workflow` |
| Workflow lokal gegen das Simulator-Geräteset ausführen | `uv run --env-file "$PWD/.env" --directory <workflow> workflow` |
| Repo und Abgabe prüfen | `uv run scripts/check.py` |
| Workflow deployen | `uv run scripts/deploy.py <slug>` |
| Plattformlauf starten und verfolgen | `uv run scripts/run.py start <slug> --follow` |
| Nach Bedienereingabe fortsetzen | `uv run scripts/run.py resume <run-id> --data '<JSON>' --follow` |

Das Beispiel `w01-hello-world` lässt sich auch deployen und auf der Plattform starten. Bei einer einfachen Bedienbestätigung kann `--data` entfallen. Prüfe Änderungen zuerst lokal und anschließend über den vorgesehenen Plattformlauf. Halte für die Demo Startbefehl, Protokolleingabe und Lauf-ID fest. [Befehlsreferenz](https://gitlab.com/unitelabs/events/next-experiment-hackathon-2026/-/blob/main/README.md)

## Bewertung und Abgabe

- **Jury.** Am 1. Dezember 2026 um 16:30 Uhr MEZ beginnt der Pitch mit zwei Minuten Demo und einer Minute Fragen pro Team. Die Jury entscheidet anhand von fünf gleich gewichteten Kriterien. Sie bewertet die Bedienung für Forschende, die Bedienung am Laborplatz, den technischen Ansatz, Präsentation und Ausblick sowie das Vertrauen in den Betrieb an echten Geräten. Zeige den Agenten anhand von Aufzeichnungen, Transkripten und vorhandenen Läufen bei der Arbeit.
- **Optionaler Benchmark.** Ein Level zählt nur mit abgeschlossenem Plattformlauf, Team-Tag, `RESULT `-Zeile mit gültigem JSON, eigenem Geräteset, Aufrufen von `check_device()`, intakten geschützten Dateien und dem zum Stichtag deployten Workflow. Je Level gibt es 60 Punkte für Protokollprüfungen, 20 für die Bewertung per LLM und 20 für Effizienz. Für die Effizienz zählen Plattformversuche (10), Zeit (5) und Tokenverbrauch (5). Die Levelgewichte sind 1, 1,5, 1,5, 2, 1, 2,5, 3 und 3. Insgesamt sind 1.550 Punkte möglich.
- **Timed Runs.** Starte je Level eine frische Agentensitzung in einem frischen Klon mit dem eigenen System und ohne die schon erstellten Level-Workflows. Verwende den OpenAI-API-Schlüssel des Events. Speichere je Lauf das Transkript und den Tokenverbrauch pro Anfrage unter `timed-runs/level-N/`. Erzeuge `usage.json` mit `scripts/codex_usage.py` aus einem Codex-CLI-Sitzungslog oder mit `scripts/usage_log.py` im eigenen Agenten. Bei Level 8 gilt das Zeitfenster 15:15 bis 16:00 Uhr MEZ.
- **Abgabe bis 16:15 Uhr MEZ.** Fülle `SUBMISSION.md` anhand von `SUBMISSION.template.md` aus, inklusive Workflow-Slug, ID des abgeschlossenen Laufs und Angaben zum Timed Run je eingereichtem Level. Prüfe die Abgabe mit `uv run scripts/check.py` und erstelle aus dem Commit das Archiv mit `git archive --format=zip -o "<TEAM_NAME>.zip" HEAD`. Lade das ZIP in den Abgabeordner hoch. Es enthält den Agenten samt Code und Prompts, die Workflows, `SUBMISSION.md` sowie `usage.json` und Transkript je Timed Run. Ab 16:15 Uhr verwenden die Organisatoren die Gerätesets zur Bewertung. Beende bis dahin Deployments, Starts und Änderungen an Teachpoints. [Abgabeordner](https://drive.google.com/drive/folders/1RAv_tuCPE9G7AR7mSYdHML5pIH25hrbK)

[Offizielle Bewertungs- und Abgaberegeln](https://gitlab.com/unitelabs/events/next-experiment-hackathon-2026/-/blob/main/JUDGING.md)
