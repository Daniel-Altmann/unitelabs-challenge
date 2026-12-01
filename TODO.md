# Lab 4 delivery order

| Priority | Owner and files | Evidence to collect |
|---|---|---|
| 1 | Integration owner · weekend/agent.py, compiler.py, fresh.py, scripts supplied by event | First real model response, reviewed plan, completed team run ID, token log. Escalate upstream scoring-tag mismatch. |
| 2 | Device owner · shared/src/shared/steps/ and weekend/verify.py | Confirm observed command order and stop behavior. Add balance form, three-attempt stop and centrifuge maintenance branch before Level 2. |
| 3 | Scientist UX owner · weekend/ui/ | Protocol entry, review, operator handback, result and replay from a completed platform run. |
| 4 | Analysis owner · shared/src/shared/library/ | Two-read agreement, blank subtraction and duplicate calibration. Then Level 5 forms. |
| 5 | Workcell owner · shared/src/shared/steps/arm and weekend/scheduler/ | Validate arm transfer and recovery on assigned set before timed or concurrent movements. |
 
Cut Level 7 optimization first if a robot transfer or first scored run is still unverified at 14:00 CET. Keep the 15:15 unseen request and 16:00 code freeze clear.

## Pitch decisions

- The model proposes a typed plan. Only supported actions compile. Show the protocol beside the generated steps and the operator's actual barcode beside the 96-well result.
- Treat uncertain hardware state as an operator checkpoint. Avoid replaying an action with an unknown outcome.
- The repo documents overlapping independent SDK phases with asyncio.gather. Resolve arm, carrier and rotor occupancy in team code before introducing concurrency.
