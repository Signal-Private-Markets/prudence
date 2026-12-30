#!/usr/bin/env python3
"""Validate PRUDENCE v0.1 or the v0.2 deliberation draft, by declared version.

The original v0.1 CLI, schemas, and checks remain unchanged. v0.2 uses its own
schema namespace plus the v0.1 record rules and additional deliberation checks.
Usage: python validate/prudence_validate_versioned.py FILE [FILE ...]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

import prudence_validate as core

V02_SCHEMA_DIR = core.SCHEMA_DIR / "v0.2"
DECISION_FIELDS = frozenset(("objective", "criteria", "constraints", "options", "selectedOption", "openQuestions"))
JUSTIFICATION_FIELDS = frozenset(("assumptions", "optionAssessments", "decisionLogic"))
TRACKED = {"Decision": DECISION_FIELDS, "Justification": JUSTIFICATION_FIELDS}
QUESTION_ACTORS = ("raisedBy", "assignedTo", "resolvedBy")


def check_core(data, schemas):
    """Apply the original rules to one already-parsed document."""
    report = core.Report()
    records = core.check_schema(data, schemas, report)
    by_id = {}
    for record in records:
        rid = record["id"]
        if rid in by_id:
            report.add("DUPLICATE_ID", rid, "id is used by more than one record")
        by_id[rid] = record
    if report.errors:
        return report, records, by_id
    core.check_references(records, by_id, report)
    if report.errors:
        return report, records, by_id
    for check in (core.check_authorization_links, core.check_missing_links, core.check_approval,
                  core.check_attempts, core.check_events):
        check(records, by_id, report)
    return report, records, by_id


def check_question_list(questions, rid, by_id, report, event_at=None):
    seen = set()
    for question in questions:
        qid = question["questionId"]
        if qid in seen:
            report.add("DELIB_QUESTION", rid, f"duplicate questionId {qid!r}")
        seen.add(qid)
        for field in QUESTION_ACTORS:
            if field in question and by_id.get(question[field], {}).get("type") != "Actor":
                report.add("DELIB_REF", rid, f"question {qid!r} {field} must reference an Actor")
        for eid in question.get("evidence", []):
            if by_id.get(eid, {}).get("type") != "Evidence":
                report.add("DELIB_REF", rid, f"question {qid!r} evidence {eid!r} must reference Evidence")
        raised = core.ts(question["raisedAt"])
        closed = core.ts(question["resolvedAt"]) if "resolvedAt" in question else None
        if closed is not None and closed < raised:
            report.add("DELIB_QUESTION", rid, f"question {qid!r} resolved before it was raised")
        if event_at is not None and (raised > event_at or (closed is not None and closed > event_at)):
            report.add("DELIB_QUESTION", rid, f"question {qid!r} contains a future date relative to its amendment")


def check_deliberation(records, by_id, report):
    justifications = {}
    for record in records:
        if record["type"] != "Justification":
            continue
        target = by_id[record["about"]]
        if target["type"] == "Action":
            if JUSTIFICATION_FIELDS.intersection(record):
                report.add("DELIB_TARGET", record["id"], "option assessments belong to a Decision, not an Action")
            continue
        missing = JUSTIFICATION_FIELDS.difference(record)
        if missing:
            report.add("DELIB_REQUIRED", record["id"], f"Decision Justification lacks {', '.join(sorted(missing))}")
            continue
        for option in record["optionAssessments"]:
            if option not in target["options"]:
                report.add("DELIB_REF", record["id"], f"assessed option {option!r} is not defined by Decision {target['id']}")
        justifications.setdefault(target["id"], []).append(record)

    for record in records:
        if record["type"] != "Decision":
            continue
        rid = record["id"]
        selected = record["selectedOption"]
        if selected is not None and selected not in record["options"]:
            report.add("DELIB_REF", rid, f"selectedOption {selected!r} is not defined by this Decision")
        check_question_list(record["openQuestions"], rid, by_id, report)
        approval = record["approval"]["status"]
        allowed_approvals = {
            "proposed": {"pending", "not_required_standing_authority"},
            "approved": {"approved", "not_required_standing_authority"},
            "rejected": {"rejected", "not_required_standing_authority"},
            "superseded": {"approved", "not_required_standing_authority"},
        }
        if approval not in allowed_approvals[record["status"]]:
            report.add("DELIB_REQUIRED", rid, "approval status conflicts with Decision status")
        if record["status"] in ("approved", "superseded"):
            related = justifications.get(rid, [])
            # A later assessment cannot retroactively supply missing deliberation at decision time.
            as_of = core.ts(record["decidedAt"]) if "decidedAt" in record else None
            if as_of is None:
                report.add("DELIB_REQUIRED", rid, "approved or superseded Decision requires decidedAt")
            timely = [j for j in related if as_of is not None and core.ts(j["statedAt"]) <= as_of]
            if not timely:
                report.add("DELIB_REQUIRED", rid, "approved or superseded Decision requires a contemporaneous Decision Justification")
            if not record.get("evidence") and not any(j.get("citesEvidence") for j in timely):
                report.add("DELIB_REQUIRED", rid, "approved or superseded Decision requires linked Evidence")
            if selected is not None and not any(selected in j["optionAssessments"] for j in timely):
                report.add("DELIB_REQUIRED", rid, "selected option requires a contemporaneous attributed assessment")


def same_json(a, b):
    # JSON booleans and numbers are distinct (unlike Python's True == 1).
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)


def check_amendments(records, by_id, schemas, report):
    """Validate supplied amendment chains; cannot prove that events were not omitted."""
    events = {}
    for item in records:
        if item["type"] == "RecordEvent":
            events.setdefault(item["subject"], []).append(item)
    for record in records:
        rtype = record["type"]
        fields = TRACKED.get(rtype)
        if fields is None:
            continue
        rid = record["id"]
        chain = events.get(rid, [])
        # The unchanged core validator has already checked single, unbroken chains.
        root = next(e for e in chain if e["prior"] is None)
        succeeding = {e["prior"]: e for e in chain if e["prior"] is not None}
        ordered = [root]
        while ordered[-1]["id"] in succeeding:
            ordered.append(succeeding[ordered[-1]["id"]])
        last = {}
        for event in ordered:
            change = event["change"]
            if change["kind"] != "amended":
                continue
            field = change["field"]
            if field in ("id", "type", "status"):
                report.add("DELIB_AMENDMENT", event["id"], f"{field!r} cannot be changed by an amended event")
                continue
            if field not in fields:
                continue
            schema_name = core.TYPE_SCHEMA[rtype] + ".schema.json"
            uri = schemas.by_name[schema_name]["$id"] + "#/properties/" + field
            validator = Draft202012Validator({"$ref": uri}, registry=schemas.registry, format_checker=FormatChecker())
            if field not in record:
                report.add("DELIB_AMENDMENT", event["id"], f"tracked field {field!r} not present on subject")
            valid_values = True
            for side in ("from", "to"):
                errs = list(validator.iter_errors(change[side]))
                if errs:
                    valid_values = False
                    report.add("DELIB_AMENDMENT", event["id"], f"{field}.{side}: {errs[0].message}")
            if field in last and not same_json(last[field], change["from"]):
                report.add("DELIB_AMENDMENT", event["id"], f"{field!r} from does not match preceding to")
            last[field] = change["to"]
            if not valid_values:
                continue
            if field == "selectedOption":
                for side in ("from", "to"):
                    value = change[side]
                    if value is not None and value not in record["options"]:
                        report.add("DELIB_REF", event["id"], f"historical selectedOption {value!r} is not defined by this Decision")
            if field == "optionAssessments":
                target = by_id[record["about"]]
                if target["type"] == "Decision":
                    for side in ("from", "to"):
                        for option in change[side]:
                            if option not in target["options"]:
                                report.add("DELIB_REF", event["id"], f"historical assessed option {option!r} is not defined by its Decision")
            if field == "options" and not set(change["from"]).issubset(change["to"]):
                report.add("DELIB_AMENDMENT", event["id"], "option IDs must be preserved across amendments")
            if field == "openQuestions":
                old = {q["questionId"]: q for q in change["from"]}
                new = {q["questionId"]: q for q in change["to"]}
                if not old.keys() <= new.keys():
                    report.add("DELIB_AMENDMENT", event["id"], "question IDs must be preserved across amendments")
                for qid in old.keys() & new.keys():
                    if any(old[qid][k] != new[qid][k] for k in ("raisedBy", "raisedAt")):
                        report.add("DELIB_AMENDMENT", event["id"], f"question {qid!r} origin cannot be overwritten")
                for side in ("from", "to"):
                    check_question_list(change[side], event["id"], by_id, report, core.ts(event["at"]))
        for field, value in last.items():
            if field not in record or not same_json(record[field], value):
                report.add("DELIB_AMENDMENT", rid, f"{field!r} does not match latest amendment")


def validate_data(data):
    if not isinstance(data, dict) or "prudence" not in data or data["prudence"] not in ("0.1", "0.2"):
        report = core.Report()
        report.add("ENVELOPE", "-", "record set must declare supported prudence version 0.1 or 0.2")
        return report
    version = data["prudence"]
    schemas = core.Schemas(V02_SCHEMA_DIR if version == "0.2" else core.SCHEMA_DIR)
    report, records, by_id = check_core(data, schemas)
    if version == "0.2" and not report.errors:
        check_deliberation(records, by_id, report)
        check_amendments(records, by_id, schemas, report)
    return report


def validate_file(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        report = core.Report()
        report.add("FILE", "-", str(error))
        return report
    return validate_data(data)


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 2
    failed = False
    for arg in argv:
        try:
            report = validate_file(arg)
        except Exception as error:
            print(f"ERROR    {arg}  validator fault: {type(error).__name__}: {error}", file=sys.stderr)
            return 3
        if report.errors:
            failed = True
            print(f"INVALID  {arg}  ({len(report.errors)} errors)")
            for code, rid, message in report.errors:
                print(f"  [{code}] {rid}: {message}")
        else:
            print(f"VALID    {arg}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
