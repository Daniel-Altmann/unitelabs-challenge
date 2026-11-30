# Level 5: Manual read

> Monday, 09:10. The workcell is busy with the 40 plates. Kai, a student, walks up to the spare reader with a
> single plate and asks how to read it. Mara does not have time to explain it every time. "Make the reader
> explain itself," she says. "It asks, Kai answers, the reader reads, and the bench is clean afterwards."

## Purpose

Read 1 plate on a reader that an operator loads by hand. The workflow guides the operator through every step,
collects the read request in a form, and leaves the reader empty, clean, and closed at the end.

This level is about human in the loop (HITL): the run pauses, the operator answers through the platform
(the Input tab of the run, or the resume endpoint that `scripts/run.py resume` calls), and the workflow acts on
the answers.

## Devices

| Role | Device type |
|---|---|
| Reader | Tecan Infinite 200 Pro |

An operator does every plate move. There is no robot arm in this level.

## Materials

- 1 plate with a barcode label and a lid, on the bench.
- 70 % ethanol and lint-free tissue, next to the reader.

## Procedure

1. Ask the operator for the read request in one form (see "Operator inputs"): barcode, initials, read mode, and
   whether the lid is off.
2. If the lid is still on, tell the operator to take it off, and ask again. The new form can repeat all 4 fields
   or ask only `lid_removed`. Ask at most 3 times in total. After the third "no", do not read: leave the carrier
   retracted, and end the run normally with a RESULT line that has `"readings": {}` and `"stopped": "lid"`.
3. Extend the plate carrier. Ask the operator to put the plate on the carrier, well A1 at the back left.
4. Retract the carrier and read the absorbance at 492 nm: all 96 wells for `full plate`, columns 1 to 6 (48
   wells) for `columns 1-6`.
5. Tear down: extend the carrier, and ask the operator to take the plate off. Ask in a form whether the plate is
   off the carrier and whether liquid spilled on the carrier.
6. If the plate is still on the carrier, ask again (at most 3 times in total). If liquid spilled, tell the
   operator how to clean the carrier: 70 % ethanol on a lint-free tissue, then dry. Then ask in a form whether it
   is clean (`cleaned`). If the answer is "no", give the instruction again and ask again (at most 3 times).
7. Retract the carrier. The reader is empty and closed at the end of the run.

## Operator inputs

| Field | Type | When |
|---|---|---|
| `barcode` | text | step 1 |
| `initials` | text | step 1 |
| `read_mode` | choice: `full plate` or `columns 1-6` | step 1 |
| `lid_removed` | yes/no | step 1, and again in step 2 |
| `plate_removed` | yes/no | step 5 |
| `spill` | yes/no | step 5 |
| `cleaned` | yes/no | step 6, only after a spill |

Use these field names. A choice is a dropdown: in the SDK, a `Literal["full plate", "columns 1-6"]` field of
a `RunInput` form. Give each form a description that tells the operator what to do. Use
`ask_operator(message, Form, description="...")` from `shared.utils.operator_input`. It uses `with_initial_data`
(see the UniteLabs docs, "Human in the loop").

In the scored run, the scripted operator answers this level differently from the other levels:

- `lid_removed` is "no" the first time and "yes" after that.
- `read_mode` is one of the 2 choices.
- `plate_removed` is "yes", `spill` is "yes", and `cleaned` is "yes".

## Result

```json
{
  "protocol": "L5",
  "plate": "<barcode>",
  "initials": "<initials>",
  "read_mode": "columns 1-6",
  "wavelength_nm": 492,
  "readings": {"A1": 0.0, "...": 0.0},
  "mean": 0.0,
  "operator_steps": [
    {"step": "read request", "asked_at": "2026-12-01T10:00:00Z", "answered_at": "2026-12-01T10:00:40Z",
     "answer": {"barcode": "...", "initials": "...", "read_mode": "columns 1-6", "lid_removed": false}}
  ],
  "spill": true,
  "carrier": [
    {"action": "extend", "at": "2026-12-01T10:00:45Z"},
    {"action": "retract", "at": "2026-12-01T10:01:30Z"}
  ],
  "carrier_retracted": true
}
```

- `readings` has the wells of the read mode and no other wells.
- `carrier` has one entry for every carrier command, in order: `extend` or `retract`, with the time the command
  returned.
- `operator_steps` has one entry for every pause, in order, with the answer that the operator gave. Use these
  names for `step`: `read request`, `lid`, `load plate`, `unload plate`, `cleaning`, `cleaned`. A pause from
  `operator_confirm()` has the answer `{"confirmed": true}`.
- `carrier_retracted` is true when the last carrier command of the run was `retract`.
- `stopped` is present only when the run stopped early (`"lid"`).

## Workflow

Display name: `Level 5`.
