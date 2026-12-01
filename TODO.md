# Lab 4 delivery order

| Priority | Owner and files | Current evidence and next acceptance check |
|---|---|---|
| 1 | Integration · weekend/run.py, preflight.py and inventory.py | Resolve sim-7 provisioning and upstream scoring tag. Prove one real run, then record its ID and RESULT before optimizing throughput. |
| 2 | Operator & devices · shared/src/shared/steps | Levels 1–5 passed generated-workflow rehearsals. Validate commands on the assigned connectors, especially Hettich radius and maintenance response, arm teach points and physical custody. |
| 3 | Scientist UX · weekend/ui.py, weekend/ui | Browser rehearsal of an unseen protocol passed. Capture the equivalent platform run and record a two-minute demo. |
| 4 | Analytics · shared/src/shared/library | Cross-check calibration and disagreement decisions on actual reader output. |
| 5 | Scheduling · weekend/scheduler and kinetic workflow packages | Measure real command durations before committing to the five-minute windows. Verify Level 6 first. Cut Level 7 optimization if the first scored run is still blocked at 14:00 CET. |

At 15:15 use a fresh clone and original unseen text. Level 8 stops at 16:00. Freeze deployment and upload by 16:15 CET.

## Decision log for the pitch

- Use the event API with a schema-constrained plan and the supplied UsageLog. Run-time operator answers come from the forms. An initial model response asked for a barcode at design time. A file-based instruction fixed that on the fresh-clone rehearsal.
- Compare generated bundle code against the reviewed plan, then execute its steps against device doubles. The official checker alone cannot detect an omitted clamp, occupied loader or invalid plate custody.
- Unknown arm pose or grip stops motion and identifies the failing station. The safe supervised retreat depends on the observed pose.
- The repo documents overlapping independent SDK phases with asyncio.gather. Team code must account for exclusive devices and shared transfer points.
