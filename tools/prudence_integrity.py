#!/usr/bin/env python3
"""Finalization checkpoints: verify anchored bytes and append-only event history."""
from __future__ import annotations

import argparse
import hmac
import re
from pathlib import Path
import sys

from record_artifact import canonical, decode, digest, document, write_new

PROFILE = "prudence-integrity/1"
GENESIS = digest(b"PRUDENCE:event-chain:v1:genesis")
DOMAIN = b"PRUDENCE:event-chain:v1\x00"
HEX = re.compile(r"^[0-9a-f]{64}$")


def require_anchor(value):
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise ValueError("expected a lowercase SHA-256 anchor (64 hex characters)")


def record_entry(r):
    return {"id": r["id"], "type": r["type"], "hash": digest(canonical(r)),
            "fields": {k: digest(canonical(v)) for k, v in r.items()},
            "attempts": [{"id": a["attemptId"], "startHash": digest(canonical(a["startedAt"])),
                          "status": a["status"]} for a in r.get("attempts", [])]}


def checkpoint(raw, previous_anchor=None):
    """Seal exact document bytes, all records, and a global event chain."""
    if previous_anchor is not None:
        require_anchor(previous_anchor)
    data = document(raw)
    previous = GENESIS
    events = []
    for r in data["records"]:
        if r["type"] == "RecordEvent":
            previous = digest(DOMAIN + bytes.fromhex(previous) + canonical(r))
            events.append({"id": r["id"], "subject": r["subject"], "hash": previous})
    return {"profile": PROFILE, "recordsetVersion": data["prudence"],
            "recordsetSha256": digest(raw), "previousAnchor": previous_anchor,
            "records": [record_entry(r) for r in data["records"]],
            "events": events, "eventHead": previous}


def anchored(manifest_raw, expected_anchor):
    """An independently trusted expected anchor is mandatory."""
    require_anchor(expected_anchor)
    if not hmac.compare_digest(digest(manifest_raw), expected_anchor):
        raise ValueError("checkpoint does not match independently trusted anchor")
    manifest = decode(manifest_raw)
    if (not isinstance(manifest, dict) or manifest.get("profile") != PROFILE
            or set(manifest) != {"profile", "recordsetVersion", "recordsetSha256", "previousAnchor",
                                 "records", "events", "eventHead"}):
        raise ValueError("invalid checkpoint format")
    if manifest["recordsetVersion"] not in ("0.1", "0.2"):
        raise ValueError("unsupported checkpoint record-set version")
    require_anchor(manifest["recordsetSha256"])
    require_anchor(manifest["eventHead"])
    if manifest["previousAnchor"] is not None:
        require_anchor(manifest["previousAnchor"])
    if not isinstance(manifest["records"], list) or not isinstance(manifest["events"], list):
        raise ValueError("invalid checkpoint arrays")
    for r in manifest["records"]:
        if not isinstance(r, dict) or set(r) != {"id", "type", "hash", "fields", "attempts"} or not isinstance(r["fields"], dict) or not isinstance(r["attempts"], list):
            raise ValueError("invalid record commitment")
        require_anchor(r["hash"])
        for value in r["fields"].values():
            require_anchor(value)
        for attempt in r["attempts"]:
            if (not isinstance(attempt, dict) or set(attempt) != {"id", "startHash", "status"}
                    or attempt["status"] not in ("attempted", "failed", "completed")):
                raise ValueError("invalid attempt commitment")
            require_anchor(attempt["startHash"])
        if r["type"] != "Action" and r["attempts"]:
            raise ValueError("attempt commitments belong to Action")
    for event in manifest["events"]:
        if not isinstance(event, dict) or set(event) != {"id", "subject", "hash"}:
            raise ValueError("invalid event commitment")
        require_anchor(event["hash"])
    if len({r["id"] for r in manifest["records"]}) != len(manifest["records"]):
        raise ValueError("duplicate record commitment")
    if len({e["id"] for e in manifest["events"]}) != len(manifest["events"]):
        raise ValueError("duplicate event commitment")
    if manifest["eventHead"] != (manifest["events"][-1]["hash"] if manifest["events"] else GENESIS):
        raise ValueError("event head inconsistent")
    return manifest


def verify(raw, manifest_raw, expected_anchor):
    manifest = anchored(manifest_raw, expected_anchor)
    if manifest != checkpoint(raw, manifest["previousAnchor"]):
        raise ValueError("record-set bytes or event/record commitments differ from trusted checkpoint")
    return manifest


def continuation(raw, previous_raw, previous_anchor):
    """Retain the old event prefix, record identities, and immutable snapshots."""
    old = anchored(previous_raw, previous_anchor)
    new = checkpoint(raw, previous_anchor)
    if old["recordsetVersion"] != new["recordsetVersion"]:
        raise ValueError("version changes require a migration archive, not a same-version continuation")
    if new["events"][:len(old["events"])] != old["events"]:
        raise ValueError("previous event sequence was modified, omitted or reordered")
    current = {r["id"]: r for r in new["records"]}
    new_event_ids = {e["id"] for e in new["events"][len(old["events"]):]}
    data = document(raw)
    events_by_subject = {}
    for r in data["records"]:
        if r["type"] == "RecordEvent" and r["id"] in new_event_ids:
            events_by_subject.setdefault(r["subject"], []).append(r)
    for prior in old["records"]:
        rid = prior["id"]
        now = current.get(rid)
        if now is None or now["type"] != prior["type"]:
            raise ValueError(f"previous record removed or retyped: {rid}")
        new_events = events_by_subject.get(rid, [])
        if now["hash"] == prior["hash"] and not new_events:
            continue
        # Check new events even when the final snapshot is unchanged: a
        # round-trip amendment must still start at the previously anchored value.
        if old["recordsetVersion"] == "0.2" and prior["type"] not in ("Decision", "Action"):
            raise ValueError(f"immutable historical record changed: {rid}")
        if not new_events:
            raise ValueError(f"record changed without a new event: {rid}")
        if prior["type"] == "Action":
            previous_attempts = prior["attempts"]
            current_attempts = now["attempts"]
            if len(current_attempts) < len(previous_attempts):
                raise ValueError(f"historical execution attempt omitted: {rid}")
            for before, after in zip(previous_attempts, current_attempts):
                if before["id"] != after["id"] or before["startHash"] != after["startHash"]:
                    raise ValueError(f"historical execution attempt changed: {rid}")
                if before["status"] != after["status"]:
                    if before["status"] != "attempted" or not any(
                            e["change"].get("kind") == "status_changed"
                            and e["change"].get("from") == "attempted"
                            and e["change"].get("to") == after["status"] for e in new_events):
                        raise ValueError(f"historical execution attempt outcome changed: {rid}")
        # Check each changed field against the previously committed value and
        # the newly supplied amendment/status sequence. Approval/attempt
        # bookkeeping follows status changes and is checked by core validator.
        expected = dict(prior["fields"])
        bookkeeping = set()
        for event in new_events:
            change = event["change"]
            if change["kind"] not in ("amended", "status_changed"):
                continue
            field = change["field"]
            if field not in expected or expected[field] != digest(canonical(change["from"])):
                raise ValueError(f"new event does not continue previous field value: {rid}.{field}")
            expected[field] = digest(canonical(change["to"]))
            if field == "status" and change["kind"] == "status_changed":
                if prior["type"] == "Decision":
                    bookkeeping.update(("approval", "supersededBy"))
                elif prior["type"] == "Action":
                    bookkeeping.add("attempts")
        for field in set(expected) | set(now["fields"]):
            if field not in bookkeeping and expected.get(field) != now["fields"].get(field):
                raise ValueError(f"unrecorded field change: {rid}.{field}")
    return new


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for command in ("seal", "advance", "verify"):
        p = sub.add_parser(command)
        p.add_argument("recordset", type=Path)
        p.add_argument("checkpoint", type=Path)
        if command == "verify":
            p.add_argument("--anchor", required=True)
        if command in ("advance", "verify"):
            p.add_argument("--previous", type=Path, required=command == "advance")
            p.add_argument("--previous-anchor", required=command == "advance")
    args = parser.parse_args()
    try:
        raw = args.recordset.read_bytes()
        if args.cmd == "seal":
            manifest = checkpoint(raw)
        elif args.cmd == "advance":
            manifest = continuation(raw, args.previous.read_bytes(), args.previous_anchor)
        else:
            manifest = verify(raw, args.checkpoint.read_bytes(), args.anchor)
            if bool(args.previous) != bool(args.previous_anchor):
                raise ValueError("previous checkpoint and previous anchor must be supplied together")
            if manifest["previousAnchor"] is not None and not args.previous:
                raise ValueError("continuation verification requires the previous checkpoint and its trusted anchor")
            if args.previous and manifest != continuation(raw, args.previous.read_bytes(), args.previous_anchor):
                raise ValueError("checkpoint is not a verified extension of previous checkpoint")
            print("VERIFIED: checkpoint and record set match trusted anchor")
            return 0
        content = canonical(manifest) + b"\n"
        write_new(args.checkpoint, content)
        print(f"CHECKPOINT SHA-256: {digest(content)}")
        print("Retain this digest independently in an authorized, protected audit store.")
        return 0
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
