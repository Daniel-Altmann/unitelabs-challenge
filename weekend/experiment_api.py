# /// script
# requires-python = ">=3.12"
# dependencies = ["requests>=2.34.1", "python-dotenv>=1.2.2"]
# ///
"""Serve the local experiment JSON API, backed by a SQLite file."""

import argparse
import json
import math
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from experiment_pipeline import ExperimentPipeline
from experiment_runner import ExperimentRunner
from experiments import Conflict, ExperimentStore, NotFound

ROOT = Path(__file__).resolve().parents[1]
MAX_BODY = 1_000_000
WEB_ROOT = Path(__file__).resolve().parent / "experiment_ui"
WEB_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/assets/experiments.css": ("experiments.css", "text/css; charset=utf-8"),
    "/assets/experiments.js": ("experiments.js", "text/javascript; charset=utf-8"),
}


class ExperimentServer(ThreadingHTTPServer):
    def __init__(self, port: int, store: ExperimentStore, *, demo: bool = False, model: str = "gpt-5-mini"):
        super().__init__(("127.0.0.1", port), Handler)
        self.store = store
        self.demo = demo
        self.pipeline = ExperimentPipeline(store, demo=demo, model=model)
        self.runner = ExperimentRunner(self.pipeline)


class Handler(BaseHTTPRequestHandler):
    server: ExperimentServer

    def do_GET(self):
        self.handle_api("GET")

    def do_POST(self):
        self.handle_api("POST")

    def handle_api(self, method: str):
        port = self.server.server_port
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if host not in {f"127.0.0.1:{port}", f"localhost:{port}"} or (origin and origin != f"http://{host}"):
            self.reply(HTTPStatus.FORBIDDEN, {"error": "Use the local API origin"})
            return
        try:
            request_path = urlsplit(self.path).path
            if method == "GET" and request_path in WEB_FILES:
                filename, content_type = WEB_FILES[request_path]
                body = (WEB_ROOT / filename).read_bytes()
                if request_path == "/" and self.server.demo:
                    body = body.replace(b"Lokaler Workspace", b"Demo-Workspace")
                    body = body.replace(b'data-mode="live"', b'data-mode="demo"')
                self.send_body(HTTPStatus.OK, body, content_type)
                return
            path = request_path.strip("/").split("/")
            if path[:2] != ["api", "experiments"]:
                raise NotFound("Endpoint not found")
            if method == "GET":
                payload = self.get_resource(path[2:])
                code = HTTPStatus.OK
            else:
                code, payload = self.post_resource(path[2:], self.read_object())
        except NotFound as error:
            code, payload = HTTPStatus.NOT_FOUND, {"error": str(error)}
        except Conflict as error:
            code, payload = HTTPStatus.CONFLICT, {"error": str(error)}
        except (UnicodeError, ValueError) as error:
            code, payload = HTTPStatus.BAD_REQUEST, {"error": str(error)}
        self.reply(code, payload)

    def get_resource(self, path: list[str]) -> dict:
        match path:
            case []:
                return {"experiments": self.server.store.list_experiments()}
            case [experiment_id]:
                return self.server.store.detail(experiment_id)
            case _:
                raise NotFound("Endpoint not found")

    def post_resource(self, path: list[str], data: dict) -> tuple[HTTPStatus, dict]:
        store = self.server.store
        match path:
            case []:
                return HTTPStatus.CREATED, store.create_experiment(data)
            case [experiment_id, "proposals"]:
                return HTTPStatus.CREATED, store.add_proposal(experiment_id, data)
            case [experiment_id, "agent-jobs"]:
                return HTTPStatus.ACCEPTED, self.server.pipeline.start(experiment_id, data)
            case [experiment_id, "proposals", proposal_id, "comments"]:
                return HTTPStatus.CREATED, store.comment_on_proposal(experiment_id, proposal_id, data)
            case [experiment_id, "proposals", proposal_id, "decision"]:
                proposal = store.decide(experiment_id, proposal_id, data)
                if proposal["status"] == "approved":
                    self.server.pipeline.consider_deploy(experiment_id, proposal_id)
                return HTTPStatus.OK, proposal
            case [experiment_id, "runs"]:
                return HTTPStatus.CREATED, store.create_run(experiment_id, data)
            case [experiment_id, "proposals", proposal_id, "start"]:
                return HTTPStatus.ACCEPTED, self.server.runner.start(experiment_id, proposal_id, name=data.get("name"))
            case [experiment_id, "runs", run_id, "name"]:
                return HTTPStatus.OK, store.rename_run(experiment_id, run_id, data)
            case [experiment_id, "runs", run_id, "status"]:
                self.require_manual_run(experiment_id, run_id)
                if data.get("status") == "completed" and "goal_met" not in data:
                    result = data.get("result")
                    if isinstance(result, dict) and isinstance(result.get("passed"), bool):
                        data["goal_met"] = result["passed"]
                run = store.update_run(experiment_id, run_id, data)
                self.server.pipeline.follow_up(experiment_id, run)
                return HTTPStatus.OK, run
            case [experiment_id, "runs", run_id, "operator-requests"]:
                self.require_manual_run(experiment_id, run_id)
                return HTTPStatus.CREATED, store.request_operator(experiment_id, run_id, data)
            case [experiment_id, "runs", run_id, "operator-requests", request_id, "answer"]:
                return HTTPStatus.OK, store.answer_operator(experiment_id, run_id, request_id, data)
            case [experiment_id, "close"]:
                return HTTPStatus.OK, store.close(experiment_id)
            case _:
                raise NotFound("Endpoint not found")

    def require_manual_run(self, experiment_id, run_id):
        store = self.server.store
        with store.connect() as db:
            if store.run_record(db, experiment_id, run_id)["managed"]:
                raise Conflict("Studio synchronisiert diesen Lauf automatisch.")

    def read_object(self) -> dict:
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Send Content-Type: application/json")
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= MAX_BODY:
            raise ValueError(f"Request body must contain 1 to {MAX_BODY} bytes")

        def invalid_number(value: str):
            raise ValueError(f"Invalid JSON number: {value}")

        def finite_number(value: str) -> float:
            number = float(value)
            if not math.isfinite(number):
                invalid_number(value)
            return number

        data = json.loads(self.rfile.read(size).decode("utf-8"), parse_constant=invalid_number, parse_float=finite_number)
        if not isinstance(data, dict):
            raise ValueError("The request body must be a JSON object")
        return data

    def reply(self, code: HTTPStatus, data: dict):
        self.send_body(code, json.dumps(data).encode("utf-8"), "application/json; charset=utf-8")

    def send_body(self, code: HTTPStatus, body: bytes, content_type: str):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8792)
    parser.add_argument("--db", type=Path, help="Path to the SQLite file")
    parser.add_argument("--demo", action="store_true", help="Open a separate database with synthetic demo records")
    parser.add_argument("--model", default="gpt-5-mini", help="Model for protocol planning")
    args = parser.parse_args()
    if args.demo and args.db is not None:
        parser.error("--demo uses its own database; use --db for a different workspace")
    filename = "experiments-demo.sqlite3" if args.demo else "experiments.sqlite3"
    store = ExperimentStore(args.db or ROOT / ".weekend-runs" / filename)
    if args.demo:
        from experiment_demo import seed_experiments

        seed_experiments(store)
    with ExperimentServer(args.port, store, demo=args.demo, model=args.model) as server:
        server.pipeline.recover_interrupted()
        server.runner.recover_interrupted()
        print(f"Experiment Studio at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
