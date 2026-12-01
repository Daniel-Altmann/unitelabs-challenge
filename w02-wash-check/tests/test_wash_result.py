import math
import unittest

from shared.utils.plate_qc import WELLS, read_wells, summarize


class BlankPlateTests(unittest.TestCase):
    def setUp(self):
        self.reply = {"Wavelength": 492, "WellIds": list(reversed(WELLS)),
                      "Absorbances": [0.005] * len(WELLS)}

    def test_equal_to_threshold_passes(self):
        result = summarize("plate-17", read_wells(self.reply), 0.005)
        self.assertTrue(result["passed"])
        self.assertEqual(result["plate"], "plate-17")
        self.assertEqual(result["above_threshold"], [])

    def test_flags_returned_well_even_if_reordered(self):
        self.reply["Absorbances"][0] = 0.008
        result = summarize("plate-18", read_wells(self.reply), 0.005)
        self.assertEqual(result["above_threshold"], ["H12"])
        self.assertAlmostEqual(result["mean"], (95 * 0.005 + 0.008) / 96)
        self.assertFalse(result["passed"])

    def test_incomplete_response(self):
        self.reply["Absorbances"].pop()
        with self.assertRaises(ValueError):
            read_wells(self.reply)

    def test_duplicate_well(self):
        self.reply["WellIds"][1] = self.reply["WellIds"][0]
        with self.assertRaises(ValueError):
            read_wells(self.reply)

    def test_wrong_filter(self):
        self.reply["Wavelength"] = 450
        with self.assertRaises(ValueError):
            read_wells(self.reply)

    def test_nonfinite_density(self):
        self.reply["Absorbances"][0] = math.nan
        with self.assertRaises(ValueError):
            read_wells(self.reply)

    def test_missing_barcode(self):
        with self.assertRaises(ValueError):
            summarize(" ", read_wells(self.reply), 0.005)
