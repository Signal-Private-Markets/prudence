#!/usr/bin/env python3
"""Validate PRUDENCE v0.1 or the v0.2 deliberation draft, by declared version.

The original v0.1 CLI, schemas, and checks remain unchanged. v0.2 uses its own
schema namespace plus the v0.1 record rules and additional deliberation checks.
VALID means structural validation; finalization of v0.2 institutional records
requires the independently anchored checkpoint verified by tools/prudence_integrity.py.
Usage: python validate/prudence_validate_versioned.py FILE [FILE ...]
"""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

import prudence_validate as core

V02_SCHEMA_DIR = core.SCHEMA_DIR / "v0.2"
JUSTIFICATION_FIELDS = frozenset(("assumptions", "optionAssessments", "decisionLogic", "context"))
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


def same_json(a, b):
    # JSON booleans and numbers are distinct (unlike Python's True == 1).
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)


# Changes to other record types are expressed as new records, versioned grants,
# or the dedicated status/attempt lifecycle, not arbitrary field rewrites.
MUTABLE = frozenset(("summary", "objective", "criteria", "constraints", "options",
                     "selectedOption", "openQuestions", "evidence", "knowledgeAsOf"))


def ordered_events(records):
    grouped = {}
    for event in records:
        if event["type"] == "RecordEvent":
            grouped.setdefault(event["subject"], []).append(event)
    chains = {}
    for rid, events in grouped.items():
        root = next(e for e in events if e["prior"] is None)
        following = {e["prior"]: e for e in events if e["prior"] is not None}
        chain = [root]
        while chain[-1]["id"] in following:
            chain.append(following[chain[-1]["id"]])
        chains[rid] = chain
    return chains


def transition(chain, to):
    return next((e for e in chain if e["change"]["kind"] == "status_changed"
                 and e["change"]["to"] == to), None)


def decision_at_approval(record, chain):
    """Undo supplied post-approval amendments; other critical fields are locked."""
    snapshot = copy.deepcopy(record)
    snapshot["status"] = "approved"
    snapshot.pop("supersededBy", None)
    for event in reversed(chain):
        change = event["change"]
        if change["kind"] == "status_changed" and change["to"] == "approved":
            break
        if change["kind"] == "amended" and change["field"] == "openQuestions":
            snapshot["openQuestions"] = copy.deepcopy(change["from"])
    return snapshot


def check_history(records, by_id, chains, schemas, report):
    """Check all supplied chains, including the decision-time question state."""
    for record in records:
        if record["type"] == "RecordEvent":
            continue
        rid, rtype = record["id"], record["type"]
        chain = chains[rid]
        locked = False
        last = {}
        for event in chain:
            change = event["change"]
            kind = change["kind"]
            if kind == "created":
                if event is not chain[0]:
                    report.add("DELIB_AMENDMENT", event["id"], "only the root event may create a record")
                continue
            if kind == "status_changed":
                if rtype not in core.TRANSITIONS:
                    report.add("DELIB_AMENDMENT", event["id"], "subject has no status lifecycle")
                if rtype == "Decision" and change["to"] in ("approved", "rejected"):
                    locked = True
                if rtype == "Decision" and change["to"] == "superseded" and change.get("successor") != record.get("supersededBy"):
                    report.add("DELIB_SUCCESSOR", event["id"], "successor must match supersededBy")
                continue
            field = change["field"]
            if rtype != "Decision" or field not in MUTABLE or field not in record:
                report.add("DELIB_AMENDMENT", event["id"], f"{field!r} is not an amendable field on {rtype}")
                continue
            after_choice = (record["status"] in ("approved", "superseded")
                            and "decidedAt" in record and core.ts(event["at"]) > core.ts(record["decidedAt"]))
            if (locked or after_choice) and field != "openQuestions":
                report.add("DELIB_AMENDMENT", event["id"], "decision-critical fields are locked at choice and after final disposition; record a successor decision")
            uri = schemas.by_name["decision.schema.json"]["$id"] + "#/properties/" + field
            validator = Draft202012Validator({"$ref": uri}, registry=schemas.registry, format_checker=FormatChecker())
            valid = True
            for side in ("from", "to"):
                error = next(validator.iter_errors(change[side]), None)
                if error:
                    valid = False
                    report.add("DELIB_AMENDMENT", event["id"], f"{field}.{side}: {error.message}")
            if not valid:
                continue
            if same_json(change["from"], change["to"]):
                report.add("DELIB_AMENDMENT", event["id"], "amendment must actually change the field")
            if field in last and not same_json(last[field], change["from"]):
                report.add("DELIB_AMENDMENT", event["id"], f"{field!r} from does not match preceding to")
            last[field] = change["to"]
            if field == "options":
                if not all(k in change["to"] and change["to"][k] == v for k, v in change["from"].items()):
                    report.add("DELIB_AMENDMENT", event["id"], "existing option IDs and descriptions are immutable; add a distinct option")
            if field == "selectedOption":
                for side in ("from", "to"):
                    value = change[side]
                    if value is not None and value not in record["options"]:
                        report.add("DELIB_REF", event["id"], f"historical selectedOption {value!r} is not defined")
            if field == "evidence":
                for side in ("from", "to"):
                    for eid in change[side]:
                        if by_id.get(eid, {}).get("type") != "Evidence":
                            report.add("DELIB_REF", event["id"], f"historical evidence {eid!r} is not Evidence")
            if field == "openQuestions":
                old = {q["questionId"]: q for q in change["from"]}
                new = {q["questionId"]: q for q in change["to"]}
                if not old.keys() <= new.keys():
                    report.add("DELIB_AMENDMENT", event["id"], "question IDs must be preserved")
                for qid in old.keys() & new.keys():
                    if any(old[qid][k] != new[qid][k] for k in ("question", "raisedBy", "raisedAt")):
                        report.add("DELIB_AMENDMENT", event["id"], f"question {qid!r} origin and text cannot be overwritten")
                    if old[qid]["status"] == new[qid]["status"] == "resolved" and any(
                            old[qid][k] != new[qid][k] for k in ("resolvedBy", "resolvedAt", "resolution")):
                        report.add("DELIB_AMENDMENT", event["id"], f"question {qid!r} must be reopened before changing its resolution")
                for side in ("from", "to"):
                    check_question_list(change[side], event["id"], by_id, report, core.ts(event["at"]))
        for field, value in last.items():
            if not same_json(record[field], value):
                report.add("DELIB_AMENDMENT", rid, f"{field!r} does not match latest amendment")
        # Replay the supplied option/selection sequence: a choice cannot name an
        # option that was only added later, even if it exists in the final map.
        if rtype == "Decision":
            if record["selectedOption"] is not None and record["selectedOption"] not in record["options"]:
                report.add("DELIB_REF", rid, "current selection refers to an undefined option")
            state = {f: copy.deepcopy(record[f]) for f in ("options", "selectedOption", "openQuestions")}
            for e in reversed(chain):
                c = e["change"]
                if c["kind"] == "amended" and c["field"] in state:
                    state[c["field"]] = c["from"]
            for e in chain:
                c = e["change"]
                if c["kind"] == "amended" and c["field"] in state:
                    state[c["field"]] = c["to"]
                if (isinstance(state["options"], dict) and isinstance(state["selectedOption"], str)
                        and state["selectedOption"] not in state["options"]):
                    report.add("DELIB_REF", e["id"], "selection refers to an option not yet recorded")
                # Skip replay of schema-invalid amendment values already reported above.
                if not report.errors:
                    check_question_list(state["openQuestions"], e["id"], by_id, report, core.ts(e["at"]))
            check_question_list(record["openQuestions"], rid, by_id, report, core.ts(chain[-1]["at"]))
        if rtype == "Justification" and core.ts(record["statedAt"]) > core.ts(chain[0]["at"]):
            report.add("DELIB_TIME", rid, "statedAt is later than the recording of the justification")
        if rtype == "Evidence" and core.ts(record["capturedAt"]) > core.ts(chain[0]["at"]):
            report.add("DELIB_TIME", rid, "capturedAt is later than the recording of the evidence")


def check_deliberation(records, by_id, chains, report):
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
        options = copy.deepcopy(target["options"])
        recorded = core.ts(chains[record["id"]][0]["at"])
        for event in reversed(chains[target["id"]]):
            change = event["change"]
            if (change["kind"] == "amended" and change["field"] == "options"
                    and core.ts(event["at"]) > recorded):
                options = change["from"]
        for option in record["optionAssessments"]:
            if option not in options:
                report.add("DELIB_REF", record["id"], f"assessed option {option!r} is not defined by Decision {target['id']}")
        justifications.setdefault(target["id"], []).append(record)

    for record in records:
        if record["type"] != "Decision":
            continue
        rid = record["id"]
        selected = record["selectedOption"]
        if selected is not None and selected not in record["options"]:
            report.add("DELIB_REF", rid, f"selectedOption {selected!r} is not defined by this Decision")
        allowed_approvals = {
            "proposed": {"pending", "not_required_standing_authority"},
            "approved": {"approved", "not_required_standing_authority"},
            "rejected": {"rejected", "not_required_standing_authority"},
            "superseded": {"approved", "not_required_standing_authority"},
        }
        if record["approval"]["status"] not in allowed_approvals[record["status"]]:
            report.add("DELIB_REQUIRED", rid, "approval status conflicts with Decision status")
        if record["status"] not in ("approved", "superseded"):
            continue
        related = justifications.get(rid, [])
        event = transition(chains[rid], "approved")
        cutoff = core.ts(record["knowledgeAsOf"])
        as_of = core.ts(record["decidedAt"]) if "decidedAt" in record else None
        if as_of is None:
            report.add("DELIB_REQUIRED", rid, "approved or superseded Decision requires decidedAt")
            continue
        if cutoff > as_of or as_of > core.ts(event["at"]):
            report.add("DELIB_TIME", rid, "knowledgeAsOf <= decidedAt <= approval event time is required")
        approval_time = core.ts(event["at"])

        def timely_evidence(eid, latest):
            evidence = by_id[eid]
            return core.ts(evidence["capturedAt"]) <= latest and core.ts(chains[eid][0]["at"]) <= approval_time

        for eid in record.get("evidence", []):
            if not timely_evidence(eid, cutoff):
                report.add("DELIB_TIME", rid, f"approval evidence {eid!r} was captured after the knowledge cutoff or recorded after approval")

        timely = []
        for j in related:
            if j["context"] == "retrospective":
                continue
            if core.ts(j["statedAt"]) > as_of or core.ts(chains[j["id"]][0]["at"]) > approval_time:
                report.add("DELIB_TIME", j["id"], "post-decision justification must be identified as retrospective")
                continue
            if any(not timely_evidence(eid, min(cutoff, core.ts(j["statedAt"]))) for eid in j.get("citesEvidence", [])):
                report.add("DELIB_TIME", j["id"], "contemporaneous justification cites evidence not available at its stated time and decision knowledge cutoff")
                continue
            timely.append(j)
        if not timely:
            report.add("DELIB_REQUIRED", rid, "approved or superseded Decision requires contemporaneous Decision Justification")
        if not record.get("evidence") and not any(j.get("citesEvidence") for j in timely):
            report.add("DELIB_REQUIRED", rid, "approved or superseded Decision requires linked Evidence")
        if selected is not None and not any(selected in j["optionAssessments"] for j in timely):
            report.add("DELIB_REQUIRED", rid, "selected option requires contemporaneous attributed assessment")
        if len(record["options"]) > 1 and not any(
                any(option != selected for option in j["optionAssessments"]) for j in timely):
            report.add("DELIB_REQUIRED", rid, "comparative reasoning must assess at least one alternative or explicitly document unavailable information")
        # The full snapshots include all critical decision fields and the exact
        # contemporaneous reasoning relied upon. Compare order-independently.
        snapshot = event["change"]["approvalSnapshot"]
        expected = decision_at_approval(record, chains[rid])
        if not same_json(snapshot["decision"], expected):
            report.add("DELIB_SNAPSHOT", event["id"], "approval-time Decision snapshot disagrees with current record and supplied history")
        included = snapshot["justifications"]
        by_jid = {j["id"]: j for j in included}
        if len(by_jid) != len(included) or not same_json(by_jid, {j["id"]: j for j in timely}):
            report.add("DELIB_SNAPSHOT", event["id"], "approval snapshot must contain exact contemporaneous Justifications, without duplicates")
        check_question_list(snapshot["decision"]["openQuestions"], event["id"], by_id, report, approval_time)


def check_authority(records, by_id, chains, report):
    replacements = {}
    for grant in records:
        if grant["type"] == "Authorization" and "supersedes" in grant:
            replacements.setdefault(grant["supersedes"], []).append(grant)

    def valid(auth, time):
        return (core.ts(auth["validFrom"]) <= time
                and ("validTo" not in auth or time <= core.ts(auth["validTo"]))
                and not any(core.ts(successor["validFrom"]) <= time
                            for successor in replacements.get(auth["id"], [])))

    def exception(rid, kind, attempt):
        # Require the exception to identify the particular unauthorized attempt.
        return any(e.get("attemptId") == attempt for e in core.exceptions_on(records, rid, kind))

    seen_grants = set()
    for r in records:
        rid, kind = r["id"], r["type"]
        if kind == "Authorization":
            grant_version = (r["authorizationId"], r["version"])
            if grant_version in seen_grants:
                report.add("DELIB_AUTH", rid, "duplicate authorizationId and version")
            seen_grants.add(grant_version)
            if len(replacements.get(rid, [])) > 1:
                report.add("DELIB_AUTH", rid, "authorization successor chain forks")
            if "supersedes" in r and core.ts(r["validFrom"]) < core.ts(by_id[r["supersedes"]]["validFrom"]):
                report.add("DELIB_AUTH", rid, "replacement authorization starts before its predecessor")
            if "validTo" in r and core.ts(r["validTo"]) < core.ts(r["validFrom"]):
                report.add("DELIB_AUTH", rid, "authorization validity interval is reversed")
            continue
        if kind == "Decision":
            auth = by_id[r["authorization"]]
            if auth.get("mandate") != r["mandate"]:
                report.add("DELIB_AUTH", rid, "authorization does not explicitly cover the Decision mandate")
            if r["status"] in ("approved", "superseded"):
                approved = transition(chains[rid], "approved")
                if ("decidedAt" in r and
                        (not valid(auth, core.ts(r["decidedAt"])) or not valid(auth, core.ts(approved["at"])))
                        or core.ts(chains[auth["id"]][0]["at"]) > core.ts(approved["at"])
                        or core.ts(chains[r["mandate"]][0]["at"]) > core.ts(approved["at"])):
                    report.add("DELIB_AUTH", rid, "authorization not valid at decision and approval")
                if r["approval"]["status"] == "approved":
                    actors = r["approval"].get("approvedBy", [])
                    if not actors or (auth["humanApprovalRequired"] and not any(by_id[a]["actorKind"] == "human" for a in actors)):
                        report.add("DELIB_AUTH", rid, "original approvers, including required human approval, must be retained")
                    if approved["actor"] not in actors:
                        report.add("DELIB_AUTH", rid, "approval event actor must be one of the recorded approvers")
                elif auth["humanApprovalRequired"]:
                    report.add("DELIB_AUTH", rid, "standing authority cannot substitute for required human approval")
            elif "supersededBy" in r:
                report.add("DELIB_SUCCESSOR", rid, "only superseded decisions may name a successor")
            if r["status"] == "approved" and "supersededBy" in r:
                report.add("DELIB_SUCCESSOR", rid, "only superseded decisions may name a successor")
            if r["status"] == "superseded":
                nxt = by_id[r["supersededBy"]]
                successor = transition(chains[nxt["id"]], "approved")
                end = transition(chains[rid], "superseded")
                start = transition(chains[rid], "approved")
                if (nxt["id"] == rid or nxt["mandate"] != r["mandate"] or successor is None
                        or nxt["status"] not in ("approved", "superseded")
                        or core.ts(successor["at"]) < core.ts(start["at"])
                        or core.ts(successor["at"]) > core.ts(end["at"])):
                    report.add("DELIB_SUCCESSOR", rid, "successor must be a distinct approved Decision under the same mandate, approved by supersession")
                visited = {rid}
                while nxt["status"] == "superseded":
                    if nxt["id"] in visited:
                        report.add("DELIB_SUCCESSOR", rid, "supersession cycle")
                        break
                    visited.add(nxt["id"])
                    nxt = by_id[nxt["supersededBy"]]
        if kind != "Action":
            continue
        decision = by_id.get(r["decision"])
        auth = by_id.get(r["authorization"])
        starts = [e for e in chains[rid] if e["change"]["kind"] == "status_changed" and e["change"]["to"] == "attempted"]
        if len(starts) != len(r["attempts"]):
            report.add("DELIB_TIME", rid, "each execution attempt must have one attempted status event")
        for attempt, event in zip(r["attempts"], starts):
            if core.ts(attempt["startedAt"]) != core.ts(event["at"]):
                report.add("DELIB_TIME", rid, "attempt start must match its attempted event")
        for attempt in r["attempts"]:
            time = core.ts(attempt["startedAt"])
            aid = attempt["attemptId"]
            approved = transition(chains[decision["id"]], "approved") if decision else None
            end = transition(chains[decision["id"]], "superseded") if decision else None
            decision_ok = approved is not None and time >= core.ts(approved["at"])
            if decision and decision.get("effectiveAt"):
                decision_ok = decision_ok and time >= core.ts(decision["effectiveAt"])
            if end:
                decision_ok = decision_ok and time < core.ts(end["at"])
            if not decision_ok and not exception(rid, "missing_decision", aid):
                report.add("DELIB_AUTH", rid, f"attempt {aid} outside approved/effective Decision interval requires a linked missing_decision Exception")
            if auth and (not valid(auth, time)) and not exception(rid, "expired_authority", aid):
                report.add("DELIB_AUTH", rid, f"attempt {aid} outside authorization interval requires a linked expired_authority Exception")
            if (not auth or core.ts(chains[auth["id"]][0]["at"]) > time
                    or (decision and auth.get("mandate") != decision["mandate"])) and not exception(rid, "missing_authorization", aid):
                report.add("DELIB_AUTH", rid, f"attempt {aid} lacks mandate-matching authorization; record a linked missing_authorization Exception")
        if not r["attempts"] and decision and auth and auth.get("mandate") != decision["mandate"]:
            report.add("DELIB_AUTH", rid, "Action authorization must match Decision mandate")


def validate_data(data):
    if not isinstance(data, dict) or "prudence" not in data or data["prudence"] not in ("0.1", "0.2"):
        report = core.Report()
        report.add("ENVELOPE", "-", "record set must declare supported prudence version 0.1 or 0.2")
        return report
    version = data["prudence"]
    if version == "0.2":
        try:
            json.dumps(data, allow_nan=False)
        except (ValueError, TypeError) as error:
            report = core.Report()
            report.add("JSON_STRICT", "-", str(error))
            return report
    schemas = core.Schemas(V02_SCHEMA_DIR if version == "0.2" else core.SCHEMA_DIR)
    report, records, by_id = check_core(data, schemas)
    if version == "0.2" and not report.errors:
        chains = ordered_events(records)
        check_history(records, by_id, chains, schemas, report)
        # Only replay schema-valid amendment values; previously reported invalid
        # histories must not result in a fault while reconstructing the snapshot.
        if not report.errors:
            check_deliberation(records, by_id, chains, report)
            check_authority(records, by_id, chains, report)
    return report


def validate_file(path):
    # The version-aware entrypoint requires interoperable JSON for both versions.
    # The original v0.1 CLI retains its exact historical parsing behavior.
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"),
                          object_pairs_hook=unique_pairs,
                          parse_constant=reject_constant,
                          parse_float=finite_float)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        report = core.Report()
        report.add("FILE", "-", str(error))
        return report
    except ValueError as error:
        report = core.Report()
        report.add("JSON_STRICT", "-", str(error))
        return report
    return validate_data(data)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON property {key!r}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"non-standard JSON numeric value {value}")


def finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"JSON number outside finite parser range: {value}")
    return number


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
