"""Install series routes and the local execution workers on the Studio server."""
import json
import re
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

import benchmark
import cell_protocol
import score_evidence
import sim7_check
import live
from shared.utils.lights_out import preview

from .bridge import StudioBridge
from .engine import Engine

STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/series/": ("index.html", "text/html"),
    "/series/app.js": ("app.js", "text/javascript"),
    "/series/style.css": ("style.css", "text/css"),
}
SERIES_ID = r"[a-f0-9]{32}"


def example_steps(seconds):
    frames = preview(mix_s=seconds)
    return [{**f, "lane": f["device"], "action": f["description"],
             "destination": f["target"], "state": "pending"} for f in frames]


def series_handler(original, engine, bridge):
    report_path = engine.db.with_name("benchmark-l4.json")
    bench_lock = threading.Lock()
    diagnostic_lock = threading.Lock()

    def last_report():
        try:
            return json.loads(report_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"kind": "not-run"}

    def measure():
        # Write beside the final path to preserve the preceding report if benchmarking fails.
        report = benchmark.run_benchmark()
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=report_path.parent,
                                         delete=False, suffix=".tmp") as file:
            staging = Path(file.name)
            try:
                json.dump(report, file, ensure_ascii=False, allow_nan=False)
            except BaseException:
                file.close()
                staging.unlink(missing_ok=True)
                raise
        try:
            staging.replace(report_path)
        finally:
            staging.unlink(missing_ok=True)
        return report

    class SeriesApp(original):
        def redirect(self, target):
            self.send_response(303)
            self.send_header("Location", target)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            path = urlsplit(self.path).path
            if not self.valid_host():
                return self.send(403, {"error":"Nur lokaler Zugriff."})
            if path == "/series":
                return self.redirect("/series/")
            if path in ASSETS:
                name, mime = ASSETS[path]
                self.send(200, (STATIC / name).read_bytes(), mime + "; charset=utf-8")
                if path == "/series/" and hasattr(self.server, "page_loaded"):
                    self.server.page_loaded.set()
                return
            if path == "/api/benchmarks":
                try:
                    return self.send(200, {**last_report(), "sim7_receipt": score_evidence.latest()})
                except (ValueError, sqlite3.Error, OSError):
                    return self.send(503, {"error":"Gespeicherte Prüfergebnisse sind zurzeit nicht lesbar."})
            if path == "/api/config":
                config = bridge.config()
                config.update(example_local=cell_protocol.EXAMPLE, example_studio=cell_protocol.EXAMPLE,
                              example_steps=example_steps(60), example_steps_double=example_steps(90),
                              studio_url="/", active_id=engine.active_id())
                return self.send(200, config)
            match = re.fullmatch(r"/studio/run/(" + SERIES_ID + ")", path)
            if match:
                return self.redirect("/wash#run/" + match[1])
            match = re.fullmatch(r"/api/series/(" + SERIES_ID + ")", path)
            if match:
                try:
                    return self.send(200, engine.get(match[1]))
                except KeyError:
                    return self.send(404, {"error":"Versuchsreihe nicht gefunden."})
            return super().do_GET()

        def do_POST(self):
            path = urlsplit(self.path).path
            if not path.startswith("/api/"):
                return super().do_POST()
            if not self.valid_host() or self.headers.get("Origin", "") not in {"", "http://" + self.headers["Host"]}:
                return self.send(403, {"error":"Lokale Anfrage erforderlich."})
            if self.headers.get_content_type() != "application/json":
                return self.send(415, {"error":"JSON-Daten erforderlich."})
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 131072:
                    raise ValueError("Anfragedaten fehlen oder sind zu groß.")
                body = json.loads(self.rfile.read(n))
                if not isinstance(body, dict):
                    raise ValueError("Ein JSON-Objekt wird erwartet.")
                if path == "/api/benchmarks":
                    if not bench_lock.acquire(blocking=False):
                        return self.send(409, {"error":"Der lokale Benchmark läuft bereits."})
                    try:
                        return self.send(200, {**measure(), "sim7_receipt": score_evidence.latest()})
                    finally:
                        bench_lock.release()
                if path == "/api/sim7/check":
                    if not diagnostic_lock.acquire(blocking=False):
                        return self.send(409, {"error":"Eine Geräteprüfung läuft bereits."})
                    try:
                        return self.send(200, sim7_check.check())
                    finally:
                        diagnostic_lock.release()
                if path == "/api/series":
                    return self.send(201, engine.prepare(body))
                match = re.fullmatch(r"/api/series/(" + SERIES_ID + r")/(start|load|reconcile)", path)
                if match:
                    if match[2] == "load":
                        snapshot = engine.confirm_loading(match[1], body.get("index"), body.get("barcode"))
                    elif match[2] == "start":
                        snapshot = engine.start(match[1])
                    else:
                        snapshot = engine.reconcile(match[1])
                    return self.send(202, snapshot)
                return self.send(404, {"error":"Adresse nicht gefunden."})
            except KeyError:
                return self.send(404, {"error":"Versuchsreihe nicht gefunden."})
            except (ValueError, RecursionError) as exc:
                return self.send(400, {"error": str(exc)})
            except RuntimeError as exc:
                return self.send(409, {"error": str(exc)})
            except (sqlite3.Error, OSError):
                return self.send(503, {"error":"Versuchsreihe vorübergehend nicht verfügbar. Laufstatus erneut prüfen."})

    return SeriesApp


def install(server):
    bridge = StudioBridge()
    engine = Engine(live.DB.with_name("series.sqlite3"), bridge)
    server.RequestHandlerClass = series_handler(server.RequestHandlerClass, engine, bridge)
    stop = threading.Event()

    def worker(target):
        while not stop.is_set():
            try:
                with engine.worker_session():
                    while not stop.wait(0.35):
                        engine.tick(target)
            except sqlite3.Error as exc:
                print(f"Serien-Datenbank: {exc}", file=sys.stderr, flush=True)
                stop.wait(0.35)

    for target in ("local", "sim-7"):
        threading.Thread(target=worker, args=(target,), daemon=True, name=f"series-{target}").start()
    return stop
