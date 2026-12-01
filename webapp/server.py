import json
import os
import re
import secrets
import socket
import subprocess
import sys
import webbrowser
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
API_VERSION = 2
sys.path.insert(0,str(HERE.parent/"shared/src"))
import live
from planner import compile_plan, EXAMPLE
from model import extract
from shared.utils.lights_out import preview as preview_cell
import cell_protocol


class StudioServer(ThreadingHTTPServer):
    def server_bind(self):
        if os.name == "nt":
            # Windows SO_REUSEADDR permits two listeners to share a port.
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()


class App(BaseHTTPRequestHandler):
    def send(self, code, data, mime="application/json; charset=utf-8"):
        payload = json.dumps(data,ensure_ascii=False).encode() if mime.startswith("application/json") else data
        self.send_response(code)
        for k,v in [("Content-Type",mime),("Content-Length",str(len(payload))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff"),("X-Frame-Options","DENY")]:
            self.send_header(k,v)
        self.end_headers()
        self.wfile.write(payload)

    def valid_host(self):
        return self.headers.get("Host") in {f"{host}:{self.server.server_port}" for host in ("127.0.0.1","localhost")}

    def do_GET(self):
        if not self.valid_host():
            return self.send(403,{"error":"Nur lokaler Zugriff."})
        path = urlsplit(self.path).path
        static = {"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","text/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}
        if path in static:
            if path=="/":
                self.send(200,(HERE/"cell.html").read_bytes(),"text/html; charset=utf-8")
                page_loaded = getattr(self.server, "page_loaded", None)
                if page_loaded is not None:
                    page_loaded.set()
                return
            file,mime=static[path]
            return self.send(200,(HERE/file).read_bytes(),mime)
        if path in ("/wash","/cell.css","/cell.js"):
            file,mime={"/wash":("index.html","text/html"),"/cell.css":("cell.css","text/css"),"/cell.js":("cell.js","text/javascript")}[path]
            return self.send(200,(HERE/file).read_bytes(),mime+"; charset=utf-8")
        if path=="/config":
            return self.send(200,{"api_version":API_VERSION,"example":EXAMPLE,"block":live.availability(),"platform":live.PLATFORM,
                                  "active":live.latest_active(),"ai":bool(live.config().get("OPENAI_API_KEY"))})
        if re.fullmatch(r"/status/[0-9a-f]{32}",path):
            try:
                return self.send(200,live.status(path.rsplit("/",1)[1],refresh=True))
            except ValueError as e:
                return self.send(404,{"error":str(e)})
        self.send(404,{"error":"Unbekannte Adresse."})

    def do_POST(self):
        if not self.valid_host() or self.headers.get("Origin","") not in {"","http://"+self.headers["Host"]} or self.headers.get_content_type()!="application/json":
            return self.send(403,{"error":"Lokale JSON-Anfrage erforderlich."})
        try:
            n=int(self.headers.get("Content-Length",0))
            if not 0<n<=32768:
                raise ValueError("Protokoll zu lang oder leer.")
            body=json.loads(self.rfile.read(n))
            if not isinstance(body,dict):
                raise ValueError("JSON-Objekt erwartet.")
            if self.path=="/cell-plan":
                barcode=body.get("barcode")
                if not isinstance(barcode,str) or not barcode.strip() or len(barcode)>128:
                    raise ValueError("Barcode mit 1 bis 128 Zeichen erforderlich.")
                parameters=cell_protocol.parse(body.get("source",""))
                frames=preview_cell(**parameters)
                pid=secrets.token_hex(16)
                payload={"workflow":"w04-lights-out","expected_barcode":barcode.strip(),**parameters}
                with closing(live.connection()) as c,c:
                    c.execute("INSERT INTO plans VALUES (?,?, 'preview',NULL,'Vorschau bereit')",(pid,json.dumps(payload)))
                return self.send(200,{"id":pid,"frames":frames,"parameters":parameters,"block":live.availability()})
            if self.path=="/layout":
                return self.send(200,live.read_layout())
            if self.path=="/probe":
                return self.send(200,{"devices":live.probe()})
            if self.path=="/answer" and re.fullmatch(r"[a-f0-9]{32}",str(body.get("id",""))):
                live.operator_answer(body["id"],body.get("node"),body.get("field"),body.get("value"))
                return self.send(200,{"sent":True})
            if self.path=="/plan":
                source=body.get("source","")
                if not isinstance(source,str) or not source.strip():
                    raise ValueError("Bitte ein Protokoll eingeben.")
                params,quotes = extract(source) if body.get("ai") is True else (compile_plan(source),[])
                run=subprocess.run([sys.executable,str(HERE/"dry_run.py")], input=json.dumps(params), text=True,
                                    capture_output=True,timeout=15,encoding="utf-8",env={**os.environ,"PYTHONUTF8":"1"})
                if run.returncode:
                    raise ValueError("Der Probelauf konnte den Endzustand nicht erreichen.")
                twin=json.loads(run.stdout)
                pid=secrets.token_hex(16)
                with closing(live.connection()) as c,c:
                    c.execute("INSERT INTO plans VALUES (?,?, 'preview',NULL,'Vorschau bereit')",(pid,json.dumps(params)))
                return self.send(200,{"id":pid,"params":params,"quotes":quotes,**twin})
            if self.path=="/start" and re.fullmatch(r"[a-f0-9]{32}",str(body.get("id",""))):
                live.start(body["id"], reviewed=body.get("reviewed") is True)
                return self.send(202,live.status(body["id"]))
            self.send(404,{"error":"Unbekannte Aktion."})
        except (ValueError,TypeError) as e:
            self.send(400,{"error":str(e)})
        except Exception:
            self.send(500,{"error":"Lokale Verarbeitung fehlgeschlagen."})


def request_windows_browser(url):
    browsers = (
        ("Microsoft/Edge/Application/msedge.exe", "--new-window"),
        ("Google/Chrome/Application/chrome.exe", "--new-window"),
        ("Mozilla Firefox/firefox.exe", "-new-window"),
    )
    for folder in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(folder)
        if not base:
            continue
        for relative_path, window_flag in browsers:
            executable = Path(base) / relative_path
            if executable.is_file():
                try:
                    subprocess.Popen([str(executable), window_flag, url])
                    return True
                except OSError:
                    continue
    return False


def open_studio_window(url, page_loaded=None):
    def check_request():
        print("Browserstart angefordert.", flush=True)
        if page_loaded is None:
            return True
        if page_loaded.wait(5):
            print("Die Studio-Startseite wurde abgerufen.", flush=True)
            return True
        return False

    try:
        requested = webbrowser.open_new(url)
    except (OSError, webbrowser.Error):
        requested = False
    if requested and check_request():
        return True
    if sys.platform == "win32" and request_windows_browser(url) and check_request():
        return True

    print(f"Bitte diese Adresse im Browser öffnen: {url}", flush=True)
    return False


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("port", nargs="?", type=int, default=8743)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    from setup_config import prepare
    prepare(HERE.parent)
    port = args.port
    try:
        listener = StudioServer(("127.0.0.1",port), App)
    except OSError as error:
        if not port or error.errno not in (48, 98, 10048, 10013):
            raise
        import urllib.request
        address = f"http://127.0.0.1:{port}"
        try:
            with urllib.request.urlopen(address+"/config",timeout=3) as reply:
                running = json.loads(reply.read(32769))
            if running.get("platform") != live.PLATFORM or "example" not in running:
                raise ValueError("Unbekannter Dienst")
        except (OSError,ValueError,AttributeError):
            running = {}
        if running.get("api_version") == API_VERSION:
            print(f"Workcell Studio läuft bereits: {address}", flush=True)
            if args.open and not open_studio_window(address) and sys.stdin.isatty():
                input("Nach dem Kopieren der Adresse die Eingabetaste drücken. ")
            sys.exit(0)
        print(f"Port {port} ist belegt oder nicht verfügbar. Studio startet auf einem freien Port.",flush=True)
        listener = StudioServer(("127.0.0.1",0),App)
    with listener as server:
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"Workcell Studio: {url}", flush=True)
        if args.open:
            server.page_loaded = Event()
            Thread(target=open_studio_window, args=(url, server.page_loaded), daemon=True).start()
        server.serve_forever()
