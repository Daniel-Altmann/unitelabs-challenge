# /// script
# requires-python = ">=3.12"
# dependencies = ["requests>=2.34.1","python-dotenv>=1.2.2"]
# ///
"""Read a Workcell run and its acknowledgements or answer its current operator form."""
import json
import sys
from requests import RequestException
from run import Api, TERMINAL, WAITING, logs_after


class InvalidOperatorInput(ValueError):
    """Local validation rejected the answer before the API submission."""


class OperatorReadError(Exception):
    """The form could not be checked. No resume request was sent."""


def snapshot(api, run_id):
    run = api.get(f"/runs/{run_id}")
    state = run["status"]
    data = {"status": state}
    if state in WAITING:
        forms = api.get(f"/runs/{run_id}/status").get("input") or {}
        if len(forms) == 1:
            node, spec = next(iter(forms.items()))
            schema = spec.get("schema") or {}
            props = schema.get("properties", {})
            fields = list(props)
            if fields in (["confirmed"], ["barcode"]):
                prompt = schema.get("description")
                if not prompt:
                    logs = read_logs(api, run_id)
                    prompts = [line["message"].split("OPERATOR ACTION REQUIRED:", 1)[1].strip()
                               for line in logs if "OPERATOR ACTION REQUIRED:" in line.get("message","")]
                    prompt = prompts[-1] if prompts else ""
                # The barcode is unambiguous. A generic confirmation could concern
                # a physical action, so it still needs its actual instruction.
                if not prompt and fields == ["barcode"]:
                    prompt = "Barcode der eingelegten Probenplatte scannen."
                if prompt:
                    data["form"] = {"node":node,"field":fields[0],"prompt":prompt}
    elif state == "RUNNING" or state in TERMINAL:
        for line in read_logs(api, run_id):
            message = line.get("message", "")
            if not isinstance(message, str):
                continue
            if message.startswith("STUDIO_STEP "):
                try:
                    event = json.loads(message[len("STUDIO_STEP "):])
                except ValueError:
                    continue
                if (isinstance(event, dict) and type(event.get("index")) is int
                        and type(event.get("total")) is int and 1 <= event["index"] <= event["total"]
                        and event.get("state") in ("started", "done")
                        and isinstance(event.get("device"), str) and isinstance(event.get("kind"), str)):
                    data["progress"] = {key: event[key] for key in ("index", "total", "device", "kind", "state")}
            elif state == "COMPLETED" and message.startswith("RESULT "):
                try:
                    receipt = json.loads(message[7:])
                except ValueError:
                    continue
                if isinstance(receipt, dict):
                    data["result"] = receipt
    return data


def read_logs(api, run_id):
    try:
        return logs_after(api, run_id, set())
    except RequestException:
        # A temporary log outage must not conceal a known terminal status or
        # a separately available barcode form.
        return []


def answer(api, run_id, node, field, value):
    try:
        form = snapshot(api,run_id).get("form") or {}
    except (RequestException, OSError, SystemExit) as error:
        raise OperatorReadError from error
    if form.get("node") != node or form.get("field") != field:
        raise InvalidOperatorInput("Das Operatorformular hat sich geändert.")
    if field == "confirmed" and value is True:
        response = True
    elif field == "barcode" and isinstance(value,str) and value.strip() and len(value)<=256:
        response = value.strip()
    else:
        raise InvalidOperatorInput("Ungültige Eingabe.")
    api.post(f"/runs/{run_id}/status", {"status":"RUNNING","data":{node:{field:response}}})


if __name__ == "__main__":
    action, run_id, *rest = sys.argv[1:]
    if action == "snapshot":
        print(json.dumps(snapshot(Api(),run_id)))
    elif action == "answer":
        node, field, encoded = rest
        try:
            try:
                api = Api()
            except (RequestException, OSError, SystemExit) as error:
                raise OperatorReadError from error
            answer(api,run_id,node,field,json.loads(encoded))
        except InvalidOperatorInput:
            sys.exit(4)
        except OperatorReadError:
            sys.exit(5)
    else:
        sys.exit(2)
