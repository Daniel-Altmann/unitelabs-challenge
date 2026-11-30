# Level 4: Lights out

> Sunday, 23:00. The validation passed. On Monday the lab runs the assay on 40 plates, and nobody wants to
> carry plates all night. Lab 4 has a workcell: a PF400 robot arm on a rail, with a shaker, a VSpin centrifuge
> with a loader, and a reader along the rail. Nobody has taught the arm yet. Mara leaves a sketch of the bench
> and a note: "If it runs one plate without me, it runs forty."

## Purpose

Process 1 plate through the workcell with the robot arm: mix, spin, read, and put it back. The operator only
loads the workcell at the start and unloads it at the end, plus any step that no device can do.

## Devices

| Role | Device type |
|---|---|
| Robot arm | Brooks PreciseFlex 400 on a linear rail |
| Shaker | BioShake 3000 elm |
| Centrifuge | Agilent VSpin with Access2 loader |
| Reader | Byonoy Absorbance 96 |

## The bench

The stations stand along the rail in this order. Each station is a nest where the arm can put and pick a plate.

```
rail −500 mm ──────────────────────────────────────────────────────────── +500 mm
      IN_1  IN_2        BIOSHAKE        VSPIN_LOADER        READER        OUT_1  OUT_2
```

The arm has no teach points. You decide where the nests are and how the arm moves between them. The
simulated arm accepts any reachable position. The drawing gives the order of the stations, not their
coordinates.

Teaching the arm is part of the level. Teach the nests in the platform's Teach view, or with the SDK
(see [DEVICES.md](../DEVICES.md)). The arm and its teach points are your team's. The organizers do not
delete your teach points before the scored run. If your workflow needs a teach point, it can check that the
teach point exists, or create it.

## Materials

- 1 developed ELISA plate (P1) with a barcode, at `IN_1`.
- 1 counterweight plate (CW), balanced to P1, at `IN_2`.

## Procedure

1. Mix P1 on the shaker for 60 s at 500 rpm.
2. Centrifuge P1 for 60 s at 1500 rpm, with CW as the counterweight.
3. Read P1 at 450 nm with 620 nm as the reference wavelength, all 96 wells.
4. Put P1 on `OUT_1` and CW on `OUT_2`.
5. Report where each plate was, and when.

## Operator inputs

| Field | Type | When |
|---|---|---|
| `barcode` | text | at the start, the barcode of P1 |

## Result

```json
{
  "protocol": "L4",
  "plate": "<barcode>",
  "history": [
    {"plate": "P1", "from": "IN_1", "to": "BIOSHAKE", "at": "2026-12-05T10:00:00Z"}
  ],
  "readings": {"A1": 0.0, "...": 0.0},
  "mean": 0.0
}
```

`history` has one entry for every move of every plate, in order. A move into or out of the centrifuge
buckets is a move to or from `VSPIN_BUCKET_1` or `VSPIN_BUCKET_2`.

## Workflow

Display name: `Level 4`.
