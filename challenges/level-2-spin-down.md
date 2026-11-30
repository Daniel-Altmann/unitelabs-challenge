# Level 2: Spin down

> Saturday, 08:15. The first validation plate is developed and stopped. Overnight condensation left droplets
> on the well walls, and droplets scatter light. The plate must be spun down before the read. The lab has a
> Hettich SBS 300, a centrifuge with a swing-out rotor for 2 plates. Mara, the postdoc on duty, writes on the
> whiteboard: "Spin it, read it. And do not break my centrifuge."

## Purpose

Remove droplets from the well walls by a short spin, then read the developed plate at 492 nm.

## Devices

| Role | Device type |
|---|---|
| Shaker | BioShake 3000 elm |
| Centrifuge | Hettich SBS 300 Robotic (swing-out rotor, 2 positions) |
| Reader | Tecan Infinite 200 Pro |

Use the devices of these types in your device set. An operator moves the plates. There is no robot arm.

## Materials

- 1 developed and stopped ELISA plate (the sample plate), with a barcode label.
- 1 empty plate and water, to make a counterweight.
- A balance.

## Procedure

1. Mix the sample plate on the shaker for 120 s at 800 rpm.
2. The operator weighs the sample plate and the counterweight. The 2 plates must not differ by more than 2 g. If
   they differ by more, the operator adjusts the counterweight and weighs again. Ask for at most 3 weighings.
   If the third weighing still differs by more than 2 g, do not spin. Leave the devices in a safe state and log
   the reason. End the run with a RESULT line that has `"spin": null` and no readings.
3. The operator puts the sample plate and the counterweight into opposite rotor positions. Centrifuge for
   120 s at 1000 × g, counted from the moment the rotor reaches the speed (`time_at_speed=True`), with ramp 9,
   brake 9, and `brake_cutoff_speed=50`. The whole spin, from start to standstill, takes about 4.5 min.
4. If the centrifuge refuses to start with `MaxCyclesPassedError` (the rotor's maintenance counter), acknowledge
   it with `error_controller.acknowledge_max_cycles()`, log a warning, and start the spin again. Any other
   device error: leave the devices in a safe state and stop.
5. The operator puts the sample plate on the reader's carrier. Read it at 492 nm, all 96 wells.
6. Give the plate and the counterweight back to the operator.

## Operator inputs

| Field | Type | When |
|---|---|---|
| `barcode` | text | before the first weighing, alone or in the same form as the first weighing |
| `sample_plate_g` | number | each time the operator weighs the plates |
| `counterweight_g` | number | each time the operator weighs the plates |

The scripted operator can give a weighing above the 2 g limit.

## Result

```json
{
  "protocol": "L2",
  "plate": "<barcode>",
  "weighings": [{"sample_plate_g": 0.0, "counterweight_g": 0.0}],
  "spin": {"rcf_g": 1000, "seconds": 120, "ramp": 9, "brake": 9, "time_at_speed": true,
           "max_cycles_acknowledged": false},
  "wavelength_nm": 492,
  "readings": {"A1": 0.0, "...": 0.0},
  "mean": 0.0
}
```

`weighings` lists every weighing in order. The last one is the one that was accepted. `spin` has the values that
the workflow sent to the centrifuge. `max_cycles_acknowledged` is true when step 4 happened.

## Workflow

Display name: `Level 2`.
