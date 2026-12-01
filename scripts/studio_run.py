# /// script
# requires-python = ">=3.12"
# dependencies = ["requests>=2.34.1","python-dotenv>=1.2.2"]
# ///
"""Read status and results or answer an explicitly identified Wash Check form."""
import json
import sys
from run import Api, WAITING, logs_after


class InvalidOperatorInput(ValueError):
    """Local validation rejected the answer before the API submission."""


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
                    logs = logs_after(api, run_id, set())
                    prompts = [line["message"].split("OPERATOR ACTION REQUIRED:", 1)[1].strip()
                               for line in logs if "OPERATOR ACTION REQUIRED:" in line.get("message","")]
                    prompt = prompts[-1] if prompts else ""
                if prompt:
                    data["form"] = {"node":node,"field":fields[0],"prompt":prompt}
    elif state == "COMPLETED":
        for line in reversed(logs_after(api, run_id, set())):
            message = line.get("message","")
            if message.startswith("RESULT "):
                data["result"] = json.loads(message[7:])
                break
    return data


def answer(api, run_id, node, field, value):
    form = snapshot(api,run_id).get("form") or {}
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
    api = Api()
    if action == "snapshot":
        print(json.dumps(snapshot(api,run_id)))
    elif action == "answer":
        node, field, encoded = rest
        try:
            answer(api,run_id,node,field,json.loads(encoded))
        except InvalidOperatorInput:
            sys.exit(4)
    else:
        sys.exit(2)
