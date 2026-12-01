"""Local scientist review station. Start from the repository root."""
import argparse
import json
import secrets
import subprocess
import sys
import os
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from agent import ROOT, generate, propose
from preflight import verify_sources
from preview import steps_for


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/progress":
            audit = ROOT / f".weekend-runs/level-{args.level}"
            log = audit / "progress.txt"
            output = log.read_text(errors="replace")[-20000:] if log.exists() else ""
            for k in ("CLIENT_SECRET","OPENAI_API_KEY"):
                if os.environ.get(k):
                    output = output.replace(os.environ[k], "[redacted]")
            result = audit / "result.json"
            state = self.server.job.poll() if self.server.job else None
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(dict(output=output, finished=self.server.job is not None and state is not None,
                waiting=state == 3, result=json.loads(result.read_text()) if result.exists() else None)).encode())
            return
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
                self.server.approved = None
                self.server.pending = None
                protocol = body["protocol"].strip()
                if not protocol:
                    raise ValueError("Enter a protocol")
                audit = ROOT / f".weekend-runs/level-{args.level}"
                plan = propose(protocol, args.level, args.owner, args.model, audit)
                token = secrets.token_urlsafe(24)
                self.server.pending = (token, plan)
                result = dict(plan=plan, steps=steps_for(plan), token=token)
            elif self.path in {"/approve", "/reject"} and self.server.pending and body["token"] == self.server.pending[0]:
                plan = self.server.pending[1]
                self.server.pending = None
                message = "Plan rejected."
                if self.path == "/approve":
                    with tempfile.TemporaryDirectory() as tmp:
                        staged = generate(plan, args.level, Path(tmp))
                        target = ROOT / staged.name
                        if target.exists():
                            verify_sources(target)
                            if json.loads((target / "plan.json").read_text()) != plan:
                                raise ValueError("A different plan already exists for this level. Use a fresh checkout for this run.")
                        else:
                            target = generate(plan, args.level)
                    self.server.approved = token = secrets.token_urlsafe(24)
                    message = f"Approved {target.name}. Rehearse locally or start the platform preflight."

                result = dict(message=message, approved=self.server.approved if self.path == "/approve" else None)
            elif self.path in {"/rehearse","/start","/resume"} and self.server.approved and body.get("token") == self.server.approved:
                if self.server.job and self.server.job.poll() is None:
                    raise ValueError("An active operation is already running")
                slug = f"w{args.level + 1:02}-photometry"
                args_list = [sys.executable, "-u", str(ROOT / "weekend/verify.py"), slug] if self.path == "/rehearse" else [
                    sys.executable, "-u", str(ROOT / "weekend/run.py"), str(args.level), self.path[1:]]
                if self.path == "/resume":
                    args_list.extend(["--data", json.dumps(body["data"])])
                audit = ROOT / f".weekend-runs/level-{args.level}"
                audit.mkdir(parents=True, exist_ok=True)
                with (audit / "progress.txt").open("w") as log:
                    self.server.job = subprocess.Popen(args_list, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                        env=dict(os.environ, PYTHONUNBUFFERED="1"))
                result = dict(message="Following operation…")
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
    server.pending = server.job = server.approved = None
    print(f"http://127.0.0.1:{args.port}", flush=True)
    server.serve_forever()
