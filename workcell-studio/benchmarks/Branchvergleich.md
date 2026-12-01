# Workcell Studio im Vergleich mit dem GitHub-Standardbranch

Der [aktuelle Level-4-Vergleich](Level-4-Release.md) enthält die Ergebnisse des optimierten Workflows und vergleicht drei Versionen. Die folgenden Werte dokumentieren den vorherigen Stand.

Am 1. Dezember 2026 liefen die drei gemeinsamen Workflows auf beiden Ständen erfolgreich. Für die Hackathon-Abgabe hat `main` die breitere Abdeckung und einen belegten Level-1-Lauf auf Sim 7. Für eine Vorführung von Versuchsreihen mit 3D-Vorschau und Fortschritt je Arbeitsschritt eignet sich `Niklas`. Ein gemeinsamer Geschwindigkeitsvergleich auf der Event-Workcell steht aus.

Verglichen wurden die sauberen Checkouts [main · 5022f9e](https://github.com/Daniel-Altmann/unitelabs-challenge/commit/5022f9e776ebe02fd1fa01e268d560b86af6bfe1) und [Niklas · fd4df6d](https://github.com/Daniel-Altmann/unitelabs-challenge/commit/fd4df6de3c0a689b01ae28beba73d09f4894878f).

## Gleiche Eingaben, gleiche Ergebnisprüfung

| Workflow | Geprüfte Aufrufe je Branch | Median main | Median Niklas | P95 main | P95 Niklas |
|---|---:|---:|---:|---:|---:|
| Hello World | 128.000 | 0,432 µs | 0,475 µs | 0,626 µs | 0,682 µs |
| Level 1 · Wash Check | 640 | 4,26 ms | 3,94 ms | 7,76 ms | 7,49 ms |
| Level 4 · Lights Out | 192 | 16,37 ms | 18,80 ms | 26,48 ms | 33,72 ms |

Für Level 1 war `Niklas` in 41 von 64 Messpaaren schneller. Für Level 4 war `main` in 52 von 64 Messpaaren schneller. Der identische Hello-World-Code zeigt, wie stark die Zeitmessung bei sehr kurzen Aufrufen schwanken kann.

- **Wash Check.** Beide Versionen reproduzierten das gesamte archivierte Level-1-Ergebnis von Sim 7 mit gleichem Barcode, 96 Wells, einem Mittelwert von 0,00407507 und 40 Wells über der Schwelle. Beide meldeten die Qualitätsprüfung der Probe als fehlgeschlagen und beendeten den Workflow regulär. Auch der Grenzfall mit allen 96 Werten genau auf 0,005 bestand die Qualitätsprüfung in beiden Versionen. [Originaler Plattformbeleg](https://github.com/Daniel-Altmann/unitelabs-challenge/tree/5022f9e776ebe02fd1fa01e268d560b86af6bfe1/timed-runs/level-1)
- **Lights Out.** Beide Implementierungen führten einen ausgewuchteten Zentrifugenlauf, eine Messung aller 96 Wells, zehn Übergaben und 84 Roboterbewegungen aus. Die Probe kam auf `OUT_1`, das Gegengewicht auf `OUT_2`. Beide fragten die gespeicherten Roboterpositionen einmal pro Lauf ab. Für diese Positionen wurde das Geräteinventar auf `main` siebenmal und auf `Niklas` einmal abgefragt. `Niklas` erzeugte zusätzlich 36 Fortschrittsmeldungen für die Swimlane. Die Programme verwendeten unterschiedliche Bewegungsprofile und räumten die beiden Platten in unterschiedlicher Reihenfolge aus.
- **Abdeckung.** `main` enthält Implementierungen für Level 1 bis 5. Der mitgelieferte Offline-Test bestand acht Normal-, Abbruch- und Driftfälle über alle fünf Levels mit simulierten Geräten und Bedienereingaben. Auf `Niklas` sind die Challenge-Level 1 und 4 implementiert. Die Webapp bestand 75 Tests. Eine separate Prüfung über die lokale HTTP-Schnittstelle führte zwei aufeinanderfolgende Iterationen mit jeweils 18 Schritten bis zum Abschluss.

## Was die Zeiten messen

Die beiden Versionen liefen auf demselben Windows-Rechner mit Python 3.12.10 in getrennten, aufgewärmten Prozessen. In 64 Messpaaren wechselte die Reihenfolge zwischen `main` zuerst und `Niklas` zuerst. Gemessen wurde der Aufruf des tatsächlichen Workflow-Einstiegspunkts. Jeder Aufruf musste die gleiche Ergebnisprüfung bestehen. Die Tabelle zeigt Median und 95. Perzentil der durchschnittlichen Aufrufzeit je Messblock. Ein Block umfasste 2.000 Hello-World-, zehn Level-1- oder drei Level-4-Aufrufe.

SDK, Geräte, Plattform und Bedienereingaben wurden lokal nachgebildet. Gerätewartezeiten, echte Netzwerkaufrufe, Browser, SQLite-Seriensteuerung und Protokollgenerierung sind außerhalb dieser Messung. Der A/B-Test startete keinen neuen Lauf auf Sim 7. [Rohmessungen und Prüfergebnisse](GitHub-main-Niklas.json)

Der separate Vorher-Nachher-Test der SQLite-Seriensteuerung betrifft ausschließlich `Niklas`. Bei der 60-Sekunden-Variante sank der Median für 18 lokale Schritte von 168,6 auf 27,6 ms. Bei der 90-Sekunden-Variante sank er von 168,4 auf 27,8 ms. Auf beiden Ständen schlossen alle 48 Iterationen ab. [Vorher](Benchmark-Lokal-L4-Windows-Vorher.json) · [Nachher](Benchmark-Lokal-L4-Windows-Nachher.json)

## Vergleich wiederholen

Aus einem Checkout des Branches `Niklas` mit Python 3.12 und beiden Commits im lokalen Git-Repository ausführen. Die beiden neuen Verzeichnisse enthalten die getesteten Quellstände. Das JSON-Ziel liegt außerhalb dieser Checkouts.

```sh
git worktree add --detach ../bench-main 5022f9e776ebe02fd1fa01e268d560b86af6bfe1
git worktree add --detach ../bench-niklas fd4df6de3c0a689b01ae28beba73d09f4894878f
python benchmarks/workflow_comparison/compare.py --reference ../bench-main --candidate ../bench-niklas --pairs 64 --level1-replay ../bench-main/timed-runs/level-1/result.json --output ../branchvergleich.json
```
