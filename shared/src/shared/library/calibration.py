"""Duplicate standards and sample pairs in a full-plate absorbance calibration."""
from statistics import mean, stdev


def standard_wells():
    return [f"{row}{col}" for col in range(2, 10) for row in "AB"]


def disagreement(first, second):
    differences = []
    for well in standard_wells():
        midpoint = (first[well] + second[well]) / 2
        if midpoint == 0:
            return None
        differences.append(abs(first[well] - second[well]) / midpoint)
    return 100 * mean(differences)


def quantify(first, second, used, increment, cv_limit):
    raw = {"A": first, "B": second}
    values = raw[used] if used in raw else {w: (v + second[w]) / 2 for w, v in first.items()}
    blank = mean(values[f"{r}1"] for r in "ABCDEFGH")
    corrected = {w: v - blank for w, v in values.items()}
    x = [(int(w[1:]) - 1) * increment for w in standard_wells()]
    y = [corrected[w] for w in standard_wells()]
    mx, my = mean(x), mean(y)
    slope = sum((a - mx) * (b - my) for a, b in zip(x, y)) / sum((a - mx)**2 for a in x)
    if slope == 0:
        raise ValueError("Flat standard curve. Review the standards before reporting concentrations.")
    intercept = my - slope * mx
    residual = sum((b - intercept - slope*a)**2 for a, b in zip(x, y))
    r2 = 1 - residual / sum((b - my)**2 for b in y)
    samples = {}
    for pair in range(5):
        for index, row in enumerate("CDEFGH"):
            conc = [(corrected[f"{row}{2 + 2*pair + offset}"] - intercept) / slope for offset in range(2)]
            average = mean(conc)
            cv = 100 * stdev(conc) / average if average else None
            flags = [label for label, yes in (("below", average < increment), ("above", average > 8*increment),
                                               ("cv", cv is not None and cv > cv_limit)) if yes]
            samples[f"S{6*pair+index+1:02}"] = dict(conc_ng_ml=average, cv_pct=cv, flags=flags)
    return dict(raw=raw, read_difference_pct=disagreement(first, second), used=used, blank=blank,
                fit=dict(slope=slope, intercept=intercept, r2=r2), samples=samples)
