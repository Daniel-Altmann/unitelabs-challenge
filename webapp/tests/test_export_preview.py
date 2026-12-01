import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "webapp"))
from export_preview import build_preview, export
from cell_protocol import browser_grammar, parse
from shared.utils.lights_out import preview


class OfflineExportTests(unittest.TestCase):
    def test_self_contained_preview_matches_protocol(self):
        html = build_preview()
        block = re.search(r'<script id="offline-plan" type="application/json">(.*?)</script>', html)
        self.assertIsNotNone(block)
        plan = json.loads(block[1])
        self.assertEqual(parse(plan["source"]), plan["parameters"])
        self.assertEqual(plan["grammar"], browser_grammar())
        self.assertEqual(preview(**plan["parameters"]), plan["frames"])
        self.assertNotRegex(html, r'<script\b[^>]*\bsrc\s*=|<link\b[^>]*\brel="stylesheet"')
        self.assertIn("connect-src 'none'", html)
        helper = (ROOT / "webapp" / "offline_cell.js").read_text(encoding="utf-8")
        main_script = (ROOT / "webapp" / "cell.js").read_text(encoding="utf-8")
        self.assertLess(html.index(helper), html.index(main_script))

    def test_export_replaces_previous_snapshot_deterministically(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Vorschau.html"
            path.write_text("vorher", encoding="utf-8")
            export(path)
            data = path.read_bytes()
            self.assertIn(b"offline-plan", data)
            export(path)
            self.assertEqual(path.read_bytes(), data)
