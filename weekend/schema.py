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
