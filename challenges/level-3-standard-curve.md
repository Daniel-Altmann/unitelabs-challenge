# Level 3: Standard curve

> Saturday, 14:30. This is the plate that the validation report is about: a standard series and 32 samples
> in duplicate. Lab 4 has 2 Absorbance 96 readers, and last month they disagreed. Mara wants both reads, and
> she wants to know when they disagree before anyone trusts a number.

## Purpose

Quantify the antibody in 32 samples against a standard series, from a 450 nm read on 2 readers.

## Devices

| Role | Device type |
|---|---|
| Shaker | BioShake 3000 elm |
| Reader A | Byonoy Absorbance 96 with `Reader A` in its display name in your device set |
| Reader B | Byonoy Absorbance 96 with `Reader B` in its display name in your device set |

An operator moves the plate. There is no robot arm.

## Plate map

| Columns | Content |
|---|---|
| 1 | Blanks, A1 to H1 |
| 2 and 3 | Standards in duplicate. Row A to H: 1000, 500, 250, 125, 62.5, 31.25, 15.625, 7.8125 ng/mL |
| 4 to 11 | Samples in duplicate, side by side: columns 4 and 5 hold S01 (row A) to S08 (row H), columns 6 and 7 hold S09 to S16, columns 8 and 9 hold S17 to S24, columns 10 and 11 hold S25 to S32 |
| 12 | Empty |

## Procedure

1. Mix the plate on the shaker for 60 s at 600 rpm.
2. Read all 96 wells on reader A at 450 nm with 620 nm as the reference wavelength.
3. Read all 96 wells on reader B in the same way.
4. Compare the readers on the 16 standard wells: the relative difference of each well is
   |A − B| / mean(A, B). If the mean of these 16 differences is above 5 %, the operator decides which reader
   to use. Otherwise use the mean of both readers for each well.
5. Subtract the mean of the 8 blanks from every well.
6. Fit a straight line, optical density against concentration, through the 16 blank-corrected standard
   wells, by least squares.
7. For each sample: the concentration of each of its 2 wells from the line, their mean, and the coefficient
   of variation of the 2 wells in percent (sample standard deviation / mean × 100).
8. Flag a sample `"below"` when its mean concentration is below 7.8125 ng/mL, `"above"` when it is above
   1000 ng/mL, and `"cv"` when its coefficient of variation is above 20 %. A sample can have several flags.

## Operator inputs

| Field | Type | When |
|---|---|---|
| `barcode` | text | when the plate goes into reader A |
| `reader` | text, `"A"` or `"B"` | only when the readers disagree (step 4) |

## Result

```json
{
  "protocol": "L3",
  "plate": "<barcode>",
  "raw": {"A": {"A1": 0.0, "...": 0.0}, "B": {"A1": 0.0, "...": 0.0}},
  "reader_difference_pct": 0.0,
  "used": "mean",
  "blank": 0.0,
  "fit": {"slope": 0.0, "intercept": 0.0, "r2": 0.0},
  "samples": {"S01": {"conc_ng_ml": 0.0, "cv_pct": 0.0, "flags": []}, "...": {}}
}
```

`used` is `"mean"`, `"A"`, or `"B"`. `samples` has S01 to S32.

## Workflow

Display name: `Level 3`.
