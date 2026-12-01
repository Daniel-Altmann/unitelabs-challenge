import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "shared/src")]
from cell_protocol import EXAMPLE, browser_grammar, parse
from shared.utils.lights_out import preview

GERMAN = ("Bitte schüttle die Platte P1 auf dem BioShake bei 620 U/min für 1,5 Minuten. "
          "Danach zentrifugiere P1 zusammen mit dem Gegengewicht CW 45 Sekunden lang bei 1250 rpm. "
          "Miss die Absorbanz aller 96 Wells bei 492 nm und lege P1 auf OUT-1 und CW auf OUT-2 ab.")
ENGLISH = ("1. Mix P1 on the shaker for 90 s at 620 rpm.\n"
           "2. Centrifuge P1 for 45 seconds at 1250 rpm in the VSpin, with CW as the counterweight.\n"
           "3. Read P1 at 492 nm, all 96 wells.\n4. Put P1 on OUT_1 and CW on OUT_2.")
INVALID = [
    GERMAN.replace("1250 rpm", "1250 rpm für 5 Sekunden"),
    GERMAN.replace("CW 45", "CW ohne P1 45"),
    GERMAN.replace("OUT-1", "OUT-2"),
    ENGLISH.replace("Read", "Do not read"),
    ENGLISH.replace("492 nm", "422 nm"),
    ENGLISH.replace("90 s", "-90 s"),
    ENGLISH.replace("90 s", "0.001 min"),
    ENGLISH.replace("on the shaker", "on the centrifuge"),
    ENGLISH + " Add another sample.",
]


class CellLanguageTests(unittest.TestCase):
    def test_variants(self):
        for text in [GERMAN, ENGLISH]:
            self.assertEqual(parse(text), dict(mix_s=90, mix_rpm=620, spin_s=45, spin_rpm=1250))
        for text in INVALID:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text)

    @unittest.skipUnless(shutil.which("node"), "JavaScript runtime absent")
    def test_offline_and_server_plan_match(self):
        params = parse(EXAMPLE)
        example = dict(source=EXAMPLE, grammar=browser_grammar(), parameters=params, frames=preview(**params))
        sources = [EXAMPLE, GERMAN, ENGLISH, example["grammar"]["official"], *INVALID]
        js = (ROOT / "webapp/offline_cell.js").read_text(encoding="utf-8") + """
const input=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(input.sources.map(s => {
  try {
    const plan=compileOfflineCell(s,input.example);
    return [plan.parameters,plan.frames];
  } catch { return null; }
})));
"""
        result = subprocess.run(["node", "-e", js], text=True, encoding="utf-8", capture_output=True,
                                input=json.dumps(dict(example=example, sources=sources)),check=True)
        for source, portable in zip(sources, json.loads(result.stdout), strict=True):
            with self.subTest(source=source[:60]):
                if source in INVALID:
                    self.assertIsNone(portable)
                else:
                    parsed = parse(source)
                    self.assertEqual(portable, [parsed, preview(**parsed)])


if __name__ == "__main__":
    unittest.main()
