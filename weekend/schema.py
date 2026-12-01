"""Wire schema for the planner. The compiler additionally validates device constraints."""

def record(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


integer = {"type": "integer"}
nullable = {"type": "null"}
spin = record({**dict.fromkeys(("rcf", "rpm", "seconds", "ramp", "brake", "cutoff", "attempts"), integer),
               "tolerance_g": {"type": "number"}, "time_at_speed": {"type": "boolean"}})

PLAN = record({"questions": {"type": "array", "items": {"type": "string"}},
               "mix": {"anyOf": [record({"rpm": integer, "seconds": integer}), nullable]},
               "nm": integer, "threshold": {"type": ["number", "null"]},
               "wells": {"type": "string"}, "transport": {"type": "string"},
               "robot": {"anyOf": [record({**dict.fromkeys(("sample_in","counter_in","sample_out","counter_out"), {"type":"string"}),
                                                    "rpm": integer, "seconds": integer}), nullable]},
               "guided": {"anyOf": [record({"attempts": integer}), nullable]},
               "calibration": {"anyOf": [record({"delay_s": integer, "agreement_pct": {"type": "number"},
                    "standard_increment": {"type": "number"}, "cv_limit": {"type": "number"},
                    "layout": {"type": "string"}}), nullable]},
               "spin": {"anyOf": [spin, nullable]}})

def operation(kind, fields):
    return record({"type": {"type": "string", "enum": [kind]}, **fields})


SEQUENCE = record({
    "operations": {"type": "array", "items": {"anyOf": [
        operation("mix", {"plate": {"type": "string"}, "rpm": integer, "seconds": integer}),
        operation("wait", {"seconds": integer}),
        operation("read", {"plate": {"type": "string"}, "columns": {"type": "integer", "enum": [6, 12]}}),
    ]}},
    "threshold": {"type": ["number", "null"]},
})
STUDIO_PLAN = record({
    "summary": {"type": "string"}, "rationale": {"type": "string"},
    "issues": {"type": "array", "items": record({
        "kind": {"type": "string", "enum": ["question", "unsupported"]},
        "text": {"type": "string"},
    })},
    "plan": {"anyOf": [SEQUENCE, PLAN, nullable]},
})
