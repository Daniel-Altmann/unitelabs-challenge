# Level 2: Spin down

> Saturday, 08:15. The first validation plate is developed and stopped. Overnight condensation left droplets
> on the well walls, and droplets scatter light. The plate must be spun down before the read. The lab has a
> Hettich SBS 300, a centrifuge with a swing-out rotor for 2 plates. Mara, the postdoc on duty, writes on the
> whiteboard: "Spin it, read it. And do not break my centrifuge."

## Purpose

Remove droplets from the well walls by a short spin, then read the developed plate at 450 nm.

## Devices

| Role | Device type |
|---|---|
| Shaker | BioShake 3000 elm |
| Centrifuge | Hettich SBS 300 (robotic, swing-out rotor, 2 positions) |
| Reader | Byonoy Absorbance 96 |

Use the devices of these types in your device set. An operator moves the plates. There is no robot arm.

## Materials

- 1 developed and stopped ELISA plate (the sample plate), with a barcode label.
- 1 empty plate and water, to make a counterweight.
- A balance.

## Procedure

1. Mix the sample plate on the shaker for 120 s at 800 rpm.
2. Centrifuge the sample plate for 120 s at 1000 × g, at the slowest acceleration and braking that the
   centrifuge allows within 5 min for the whole spin, from start to standstill.
3. The operator weighs the sample plate and the counterweight before they go into the centrifuge. The 2 plates
   must not differ by more than 2 g. If they differ by more, the operator adjusts the counterweight and
   weighs again.
4. Read the sample plate at 450 nm with 620 nm as the reference wavelength, all 96 wells.

## Operator inputs

| Field | Type | When |
|---|---|---|
| `barcode` | text | before the sample plate goes into the centrifuge |
| `sample_plate_g` | number | each time the operator weighs the plates |
| `counterweight_g` | number | each time the operator weighs the plates |

## Result

```json
{
  "protocol": "L2",
  "plate": "<barcode>",
  "weighings": [{"sample_plate_g": 0.0, "counterweight_g": 0.0}],
  "spin": {"rcf_g": 1000, "seconds": 120},
  "wavelength_nm": 450,
  "reference_nm": 620,
  "readings": {"A1": 0.0, "...": 0.0},
  "mean": 0.0
}
```

`weighings` lists every weighing in order, the last one is the one that was accepted.

## Workflow

Display name: `Level 2`.
