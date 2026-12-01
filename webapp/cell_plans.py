"""Prepare and freeze a Level 4 plan shared by the laboratory and series views."""
import json
import secrets
from contextlib import closing

import cell_protocol
import live
from shared.utils.lights_out import preview

WORKFLOW = "w04-lights-out"


def prepare(source, barcode):
    if not isinstance(barcode, str) or not barcode.strip() or len(barcode) > 128:
        raise ValueError("Barcode mit 1 bis 128 Zeichen erforderlich.")
    parameters = cell_protocol.parse(source)
    frames = preview(**parameters)
    pid = secrets.token_hex(16)
    payload = {"workflow": WORKFLOW, "expected_barcode": barcode.strip(), **parameters}
    with closing(live.connection()) as conn, conn:
        conn.execute(
            "INSERT INTO plans (id,params,status,run,detail) VALUES (?,?,'preview',NULL,'Vorschau bereit')",
            (pid, json.dumps(payload)),
        )
    return {"id": pid, "frames": frames, "parameters": parameters, "block": live.availability()}
