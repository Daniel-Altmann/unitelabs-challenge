"""Serve the local experiment JSON API, backed by a SQLite file."""

import argparse
import json
import math
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from experiments import Conflict, ExperimentStore, NotFound

ROOT = Path(__file__).resolve().parents[1]
MAX_BODY = 1_000_000


class ExperimentServer(ThreadingHTTPServer):
    def __init__(self, port: int, store: ExperimentStore):
        super().__init__(("127.0.0.1", port), Handler)
        self.store = store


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
            path = urlsplit(self.path).path.strip("/").split("/")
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
            case [experiment_id, "proposals", proposal_id, "decision"]:
                return HTTPStatus.OK, store.decide(experiment_id, proposal_id, data)
            case [experiment_id, "runs"]:
                return HTTPStatus.CREATED, store.create_run(experiment_id, data)
            case [experiment_id, "runs", run_id, "status"]:
                return HTTPStatus.OK, store.update_run(experiment_id, run_id, data)
            case [experiment_id, "runs", run_id, "operator-requests"]:
                return HTTPStatus.CREATED, store.request_operator(experiment_id, run_id, data)
            case [experiment_id, "runs", run_id, "operator-requests", request_id, "answer"]:
                return HTTPStatus.OK, store.answer_operator(experiment_id, run_id, request_id, data)
            case [experiment_id, "close"]:
                return HTTPStatus.OK, store.close(experiment_id)
            case _:
                raise NotFound("Endpoint not found")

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
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8792)
    parser.add_argument("--db", type=Path, default=ROOT / ".weekend-runs/experiments.sqlite3")
    args = parser.parse_args()
    with ExperimentServer(args.port, ExperimentStore(args.db)) as server:
        print(f"Experiment API at http://127.0.0.1:{server.server_port}/api/experiments", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
