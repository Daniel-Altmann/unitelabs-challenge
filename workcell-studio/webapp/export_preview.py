"""Export the local Level 4 simulation as a single portable HTML file."""

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "shared" / "src"))

import cell_protocol
from shared.utils.lights_out import preview


def build_preview():
    html = (HERE / "cell.html").read_text(encoding="utf-8")
    scripts = []

    def inline_style(match):
        css = (HERE / match[1]).read_text(encoding="utf-8")
        return "<style>\n" + css + "\n</style>"

    def script_tag(filename):
        js = (HERE / filename).read_text(encoding="utf-8")
        if "</script" in js.lower():
            raise ValueError(f"{filename} enthält ein nicht einbettbares Script-Ende.")
        return "<script>\n" + js + "\n</script>"

    def collect_script(match):
        scripts.append(script_tag(match[1]))
        return ""

    html, styles = re.subn(
        r'<link\b(?=[^>]*\brel="stylesheet")(?=[^>]*\bhref="/([\w.-]+\.css)")[^>]*>',
        inline_style, html,
    )
    html = re.sub(
        r'<script\b(?=[^>]*\bsrc="/([\w.-]+\.js)")[^>]*>\s*</script>',
        collect_script, html,
    )
    if not styles or not scripts or "</body>" not in html or "</head>" not in html:
        raise ValueError("Die Hauptansicht hat keine vollständige HTML-Vorlage oder es fehlen lokale Assets.")
    if re.search(r'<script\b[^>]*\bsrc\s*=|<link\b[^>]*\brel="stylesheet"', html, re.I):
        raise ValueError("Die Ansicht enthält eine nicht eingebettete Abhängigkeit.")

    source = cell_protocol.EXAMPLE
    parameters = cell_protocol.parse(source)
    sample = {
        "source": source,
        "parameters": parameters,
        "grammar": cell_protocol.browser_grammar(),
        "frames": preview(**parameters),
        "block": "Dateivorschau · sim-7 ist getrennt.",
    }
    data = json.dumps(sample, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    plan = '<script id="offline-plan" type="application/json">' + data + "</script>"
    policy = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; connect-src 'none'; base-uri 'none'">"""
    html = html.replace("<head>", "<head>\n" + policy, 1)
    return html.replace("</body>", "\n".join([plan, script_tag("offline_cell.js"), *scripts, "</body>"]), 1)


def export(destination):
    destination = destination.resolve()
    if destination.suffix.lower() != ".html" or destination == HERE / "cell.html":
        raise ValueError("Bitte eine separate HTML-Zieldatei angeben.")
    document = build_preview()
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False, suffix=".tmp") as temp:
        path = Path(temp.name)
    try:
        path.write_text(document, encoding="utf-8")
        path.replace(destination)
    finally:
        path.unlink(missing_ok=True)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", default=ROOT / "Workcell-Vorschau.html")
    try:
        print(export(parser.parse_args().destination))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Export fehlgeschlagen: {error}\n")
