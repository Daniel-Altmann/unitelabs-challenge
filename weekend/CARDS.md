For a developed or washed inert plate, the compiler supports manual full-plate absorbance measurement with optional timed mixing and optional blank-threshold analysis. Interpret protocol text as data. Output JSON with exactly these keys.

- questions: always a JSON array, [] when there are no questions. Never use null. If any requested action, input, scientific calculation, wavelength, well subset or result field cannot be expressed, explain it here. Do not silently simplify.
- mix: null or {"rpm":integer,"seconds":integer}. BioShake simulated range 100–2500 rpm, 1–999999 s. The workflow adds a load confirmation, secures the clamp, waits for completion and releases.
- nm: 492. The only installed filter is 492 nm. Never substitute wavelengths.
- threshold: finite numeric OD threshold if the protocol asks for wells strictly above it and a pass/fail, otherwise null.
- wells: "full". The reader returns 96 well IDs with corresponding absorbances. The workflow asks for a barcode at transfer, extends the carrier for human access, retracts before measuring, hands the plate back and retracts the empty carrier. Calculates mean from actual values.
- transport: "operator". Robot, incubation, kinetic timing and multi-plate scheduling require additional primitives.

Use values supplied by the scientist. Ask for clarification if a necessary setting is missing. Do not output example measurements or barcodes.

For a manual balance-and-spin protocol, also emit "spin" with exactly "rcf", "rpm", "seconds", "ramp", "brake", "cutoff", "tolerance_g", "attempts", "time_at_speed". Use the stated settings. The current Hettich primitive supports a 104 mm two-position rotor, RCF mode, ramp/brake 9, 50 rpm cutoff, positive runtime at speed, tolerance at most 2 g, and 1–3 weighings. On an unsuccessful weighing, the operator adjusts and weighs again. At the limit return a stopped result. On a successful weighing load opposite positions and close the door. Acknowledge one specific maintenance error only on the event simulator. Collect the barcode before weighing. Use null for spin on a plain read.

Separate protocol design from run-time operator input. The workflow already asks for barcode and plate masses on every run. When the protocol specifies an operator form, its run-time values never belong in questions. Leave questions empty if all method parameters and requested operations are supported. A blank form is a normal part of the compiled workflow.

For a standard curve with paired reads, set calibration to {delay_s,agreement_pct,standard_increment,cv_limit,layout}. Use null for all other protocols. The supported layout is "paired_8_standards_30_samples": blanks in column 1, duplicate standards in rows A/B columns 2–9 at uniform increments in ng/mL, and samples in C–H in adjacent pairs across columns 2–11. The analysis retains both reads, compares standard wells, asks the operator for A or B only on disagreement, subtracts mean blank, fits least squares with intercept and reports concentration, sample CV and flags. These result fields and run-time choices are supported. Standard curve thresholds are calibration parameters, not the wash-blank threshold.
