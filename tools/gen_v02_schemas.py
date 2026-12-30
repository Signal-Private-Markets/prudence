"""Generate draft v0.2 schemas from the preserved v0.1 schema directory."""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "schema"
OUT = SOURCE / "v0.2"
BASE = "https://prudence.signalprivatemarkets.com/open/core/v0.2/schema/"

def ref(name):
    return {"$ref": f"common.schema.json#/$defs/{name}"}

TEXT = {"type": "string", "minLength": 1, "pattern": r"\S"}
TEXTS = {"type": "array", "items": TEXT}
ID = ref("recordId")
REF = ref("recordRef")
TIME = ref("timestamp")
REFS = {"type": "array", "items": REF, "uniqueItems": True}
QUESTION = {
    "type": "object",
    "properties": {
        "questionId": ID, "question": TEXT,
        "status": {"enum": ["open", "resolved"]},
        "raisedBy": REF, "raisedAt": TIME, "assignedTo": REF,
        "resolvedBy": REF, "resolvedAt": TIME, "resolution": TEXT,
        "evidence": REFS,
    },
    "required": ["questionId", "question", "status", "raisedBy", "raisedAt"],
    "additionalProperties": False,
    "allOf": [{
        "if": {"properties": {"status": {"const": "resolved"}}},
        "then": {"required": ["resolvedBy", "resolvedAt", "resolution"]},
        "else": {"not": {"anyOf": [{"required": [f]} for f in ("resolvedBy", "resolvedAt", "resolution")]}}
    }],
}
ASSESSMENT = {
    "type": "object",
    "properties": {f: TEXTS for f in ("benefits", "costsAndRisks", "tradeOffs", "uncertainties")},
    "required": ["benefits", "costsAndRisks", "tradeOffs", "uncertainties"],
    "additionalProperties": False,
}
DECISION_FIELDS = {
    "objective": TEXT,
    "criteria": TEXTS,
    "constraints": TEXTS,
    "options": {"type": "object", "minProperties": 1, "propertyNames": ID, "additionalProperties": TEXT},
    "selectedOption": {"oneOf": [ID, {"type": "null"}]},
    "openQuestions": {"type": "array", "items": QUESTION},
}
JUSTIFICATION_FIELDS = {
    "assumptions": TEXTS,
    "optionAssessments": {"type": "object", "minProperties": 1, "propertyNames": ID, "additionalProperties": ASSESSMENT},
    "decisionLogic": TEXT,
}

def generate():
    OUT.mkdir(exist_ok=True)
    for path in sorted(SOURCE.glob("*.schema.json")):
        doc = json.loads(path.read_text())
        doc["$id"] = BASE + path.name
        if path.name == "recordset.schema.json":
            doc["title"] = "PRUDENCE v0.2 draft record set"
            doc["properties"]["prudence"]["const"] = "0.2"
        elif path.name == "common.schema.json":
            doc["title"] = "PRUDENCE v0.2 draft common definitions"
        elif path.name == "decision.schema.json":
            del doc["properties"]["alternatives"]
            doc["properties"].update(copy.deepcopy(DECISION_FIELDS))
            doc["required"].extend(DECISION_FIELDS)
            doc["allOf"] = [
                {"if": {"properties": {"status": {"enum": ["approved", "superseded"]}}},
                 "then": {"properties": {"selectedOption": ID}}},
                {"if": {"properties": {"status": {"const": "rejected"}}},
                 "then": {"properties": {"selectedOption": {"type": "null"}}}},
            ]
        elif path.name == "justification.schema.json":
            del doc["properties"]["alternativesRejected"]
            doc["properties"].update(copy.deepcopy(JUSTIFICATION_FIELDS))
            # The target type is a cross-record property; the validator requires these
            # for Decision justifications and forbids them for narrative Action justifications.
            doc["dependentRequired"] = {
                k: [f for f in JUSTIFICATION_FIELDS if f != k] for k in JUSTIFICATION_FIELDS
            }
        elif path.name == "recordEvent.schema.json":
            doc["properties"]["change"]["allOf"][0]["then"]["properties"]["field"] = {"const": "status"}
            doc["properties"]["change"]["allOf"].append({
                "if": {"properties": {"kind": {"const": "amended"}}},
                "then": {"required": ["field", "from", "to"],
                         "properties": {"field": TEXT}},
            })
        (OUT / path.name).write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

if __name__ == "__main__":
    generate()
