"""Local scientist review station. Start from the repository root."""
import argparse
import json
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from agent import ROOT, generate, propose


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write((ROOT / "weekend/ui/index.html").read_bytes())

    def do_POST(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host or self.headers.get("Origin") != "http://" + host:
            return self.send_error(403)
        status = 200
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 100000:
                raise ValueError("Protocol exceeds size limit")
            body = json.loads(self.rfile.read(size))
            if self.path == "/plan":
                protocol = body["protocol"].strip()
                if not protocol:
                    raise ValueError("Enter a protocol")
                audit = ROOT / f".weekend-runs/level-{args.level}"
                plan = propose(protocol, args.level, args.owner, args.model, audit)
                token = secrets.token_urlsafe(24)
                self.server.pending = (token, plan)
                steps = []
                if plan["mix"]:
                    steps.append(f"Load and clamp sample. Mix at {plan['mix']['rpm']} rpm for {plan['mix']['seconds']} s. Release clamp.")
                if "spin" in plan:
                    spin = plan["spin"]
                    steps.extend([f"Weigh both plates. Accept up to {spin['tolerance_g']} g difference over {spin['attempts']} attempts.",
                                  f"Load opposite rotor positions, close door, spin at {spin['rcf']} × g for {spin['seconds']} s at speed, unload."])
                steps.extend(["Extend carrier. Confirm transfer of the identified plate." if "spin" in plan else "Extend carrier. Ask operator to load plate and enter barcode.",
                              "Retract carrier and measure all 96 wells at 492 nm.",
                              "Return the plate, retract empty carrier and report measured values."])
                result = dict(plan=plan, steps=steps, token=token)
            elif self.path in {"/approve", "/reject"} and self.server.pending and body["token"] == self.server.pending[0]:
                plan = self.server.pending[1]
                self.server.pending = None
                message = "Plan rejected."
                if self.path == "/approve":
                    message = f"Generated {generate(plan, args.level).name}. Ready for preflight."
                result = dict(message=message)
            else:
                raise ValueError("This review is no longer active")
        except (ValueError, KeyError, TypeError, OSError) as exc:
            status = 400
            result = dict(error=str(exc))
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(result).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--level", required=True, type=int, choices=range(1, 9))
    parser.add_argument("--owner", default=json.loads((ROOT / "weekend/event.json").read_text())["openai_key_owner"])
    parser.add_argument("--model", required=True)
    parser.add_argument("--port", type=int, default=8791)
    args = parser.parse_args()
    server = HTTPServer(("127.0.0.1", args.port), Handler)
    server.pending = None
    print(f"http://127.0.0.1:{args.port}", flush=True)
    server.serve_forever()
