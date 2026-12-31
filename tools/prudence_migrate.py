#!/usr/bin/env python3
"""Explicit, lossless PRUDENCE version migration; never invent historical facts."""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
from pathlib import Path
import sys

from record_artifact import canonical, decode, digest, document, validator, write_new

PROFILE = "prudence-migration/1"
DECISION_FIELDS = {"objective", "criteria", "constraints", "options", "selectedOption",
                   "openQuestions", "decidedAt"}
JUSTIFICATION_FIELDS = {"assumptions", "optionAssessments", "decisionLogic", "context"}
EVENT_FIELDS = {"approvalSnapshot", "successor"}
SUPPLEMENTS = {"Decision": DECISION_FIELDS, "Justification": JUSTIFICATION_FIELDS,
               "RecordEvent": EVENT_FIELDS, "Authorization": {"mandate"},
               "Exception": {"attemptId"}}


def v01_to_v02(source, additions):
    """One registered adapter. Refuse ambiguous choices, overwrite, or missing facts."""
    target = copy.deepcopy(source)
    target["prudence"] = "0.2"
    gaps, mapping, archived, applied = [], {}, [], []
    records = {r["id"]: r for r in target["records"]}
    if set(additions) - records.keys():
        raise ValueError("supplement references unknown record IDs")
    for rid, r in records.items():
        kind = r["type"]
        if kind == "Decision" and "alternatives" in r:
            alts = r.pop("alternatives")
            archived.append({"record": rid, "field": "alternatives"})
            if alts:
                ids = [f"opt-{i:03d}" for i in range(1, len(alts) + 1)]
                r["options"] = {key: a["description"] for key, a in zip(ids, alts)}
                mapping[rid] = [{"index": i, "optionId": opt} for i, opt in enumerate(ids)]
                chosen = [key for key, a in zip(ids, alts) if a["chosen"]]
                if len(chosen) > 1 or (chosen and r["status"] == "rejected"):
                    gaps.append({"record": rid, "message": "ambiguous or conflicting legacy choice; retain v0.1"})
                elif chosen:
                    r["selectedOption"] = chosen[0]
                elif r["status"] in ("proposed", "rejected"):
                    r["selectedOption"] = None
                else:
                    gaps.append({"record": rid, "message": "no historically selected alternative; retain v0.1"})
        if kind == "Justification" and "alternativesRejected" in r:
            # Narrative rejection is not transformed into attributed comparative
            # assessments automatically. Its exact original remains archived.
            r.pop("alternativesRejected")
            archived.append({"record": rid, "field": "alternativesRejected"})
        if rid not in additions:
            continue
        supplement = additions[rid]
        if (not isinstance(supplement, dict) or set(supplement) != {"sourceRef", "fields"}
                or not isinstance(supplement["sourceRef"], str) or not supplement["sourceRef"].strip()
                or not isinstance(supplement["fields"], dict) or not supplement["fields"]):
            raise ValueError(f"{rid}: expected nonblank sourceRef and nonempty fields")
        fields = supplement["fields"]
        if set(fields) - SUPPLEMENTS.get(kind, set()):
            raise ValueError(f"{rid}: unsupported supplement fields; historical data cannot be rewritten")
        dest = r["change"] if kind == "RecordEvent" else r
        if set(fields) & dest.keys():
            raise ValueError(f"{rid}: supplement would overwrite a recorded or mechanically mapped field")
        dest.update(copy.deepcopy(fields))
        applied.append({"record": rid, "sourceRef": supplement["sourceRef"], "fields": sorted(fields)})
    # Require an actual historical record or an explicitly sourced supplement;
    # validation reports absent fields, including original approval snapshots.
    return target, gaps, mapping, archived, applied


# New revisions register an adapter rather than modifying preceding semantics.
ADAPTERS = {("0.1", "0.2"): v01_to_v02}


def migrate(source_raw, target_version, actor, supplement_raw=None, source_checkpoint=None, source_anchor=None):
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("migration requires a named responsible actor")
    source = document(source_raw)
    source_hash = digest(source_raw)
    if (source_checkpoint is None) != (source_anchor is None):
        raise ValueError("source checkpoint and independently trusted anchor must be supplied together")
    if source_checkpoint is not None:
        from prudence_integrity import verify
        verify(source_raw, source_checkpoint, source_anchor)
    if source["prudence"] == "0.2" and source_anchor is None:
        raise ValueError("finalized v0.2 source migration requires an independently verified checkpoint")
    key = (source["prudence"], target_version)
    if key not in ADAPTERS:
        raise ValueError(f"no registered migration adapter from {key[0]} to {key[1]}")
    additions = {}
    if supplement_raw is not None:
        supplied = decode(supplement_raw, lossless=True)
        if (not isinstance(supplied, dict) or set(supplied) != {"sourceSha256", "records"}
                or supplied["sourceSha256"] != source_hash or not isinstance(supplied["records"], dict)):
            raise ValueError("supplement must identify exact sourceSha256 and records")
        additions = supplied["records"]
    target, gaps, mapping, archived, applied = ADAPTERS[key](source, additions)
    candidate = canonical(target) + b"\n"
    report = validator.validate_data(decode(candidate))
    gaps.extend({"record": rid, "code": code, "message": msg} for code, rid, msg in report.errors)
    gaps.sort(key=lambda gap: (gap.get("record", ""), gap.get("code", ""), gap["message"]))
    target_checkpoint = None
    if not gaps:
        from prudence_integrity import checkpoint
        target_checkpoint = canonical(checkpoint(candidate)) + b"\n"
    result = {
        "profile": PROFILE, "sourceVersion": key[0], "targetVersion": key[1],
        "sourceSha256": source_hash, "sourceCheckpointAnchor": source_anchor,
        "migrationActor": actor, "recordedAt": datetime.now(timezone.utc).isoformat(),
        "supplementSha256": digest(supplement_raw) if supplement_raw is not None else None,
        "status": "blocked" if gaps else "migrated",
        "targetSha256": None if gaps else digest(candidate),
        "targetCheckpointAnchor": digest(target_checkpoint) if target_checkpoint is not None else None,
        "optionMapping": mapping, "archivedFields": archived, "supplements": applied,
        "gaps": gaps,
    }
    return result, None if gaps else candidate, target_checkpoint


def verify_archive(directory, anchor):
    """Verify an independently anchored migration report and exact archive contents."""
    from prudence_integrity import require_anchor, verify
    require_anchor(anchor)
    directory = Path(directory)
    report_raw = (directory / "migration-report.json").read_bytes()
    if digest(report_raw) != anchor:
        raise ValueError("migration report differs from trusted anchor")
    report = decode(report_raw)
    if not isinstance(report, dict) or report.get("profile") != PROFILE:
        raise ValueError("unknown migration profile")
    source = (directory / "source.json").read_bytes()
    supplement = (directory / "supplement.json").read_bytes() if report["supplementSha256"] else None
    src_checkpoint = (directory / "source-checkpoint.json").read_bytes() if report["sourceCheckpointAnchor"] else None
    regenerated, candidate, target_checkpoint = migrate(
        source, report["targetVersion"], report["migrationActor"], supplement,
        src_checkpoint, report["sourceCheckpointAnchor"])
    regenerated["recordedAt"] = report["recordedAt"]  # historical claimed timestamp
    if regenerated != report:
        raise ValueError("migration report does not match reproducible migration")
    if candidate is None:
        if (directory / "migrated.json").exists() or (directory / "target-checkpoint.json").exists():
            raise ValueError("blocked migration must not contain a purported migrated target")
    else:
        if (directory / "migrated.json").read_bytes() != candidate:
            raise ValueError("migrated document differs from reproducible result")
        if (directory / "target-checkpoint.json").read_bytes() != target_checkpoint:
            raise ValueError("target checkpoint differs from reproducible result")
        verify(candidate, target_checkpoint, report["targetCheckpointAnchor"])
    return report


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "verify":
        parser = argparse.ArgumentParser(description="Verify an anchored migration archive")
        parser.add_argument("archive", type=Path)
        parser.add_argument("--anchor", required=True)
        args = parser.parse_args(sys.argv[2:])
        try:
            report = verify_archive(args.archive, args.anchor)
            print(f"VERIFIED: {report['status']} migration archive")
            return 0
        except (ValueError, OSError, KeyError, TypeError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--to", required=True)
    parser.add_argument("--actor", required=True, help="responsible migration actor; self-reported")
    parser.add_argument("--supplement", type=Path)
    parser.add_argument("--source-checkpoint", type=Path)
    parser.add_argument("--source-anchor", help="independently retained checkpoint SHA-256")
    parser.add_argument("--output", type=Path, required=True, help="new archive directory")
    args = parser.parse_args()
    try:
        source = args.source.read_bytes()
        supplement = args.supplement.read_bytes() if args.supplement else None
        src_checkpoint = args.source_checkpoint.read_bytes() if args.source_checkpoint else None
        report, candidate, target_checkpoint = migrate(
            source, args.to, args.actor, supplement, src_checkpoint, args.source_anchor)
        args.output.mkdir(parents=True, exist_ok=False, mode=0o700)
        write_new(args.output / "source.json", source)
        if supplement is not None:
            write_new(args.output / "supplement.json", supplement)
        if src_checkpoint is not None:
            write_new(args.output / "source-checkpoint.json", src_checkpoint)
        if candidate is not None:
            write_new(args.output / "migrated.json", candidate)
            write_new(args.output / "target-checkpoint.json", target_checkpoint)
        # Report written last: incomplete output is never marked complete.
        report_raw = canonical(report) + b"\n"
        write_new(args.output / "migration-report.json", report_raw)
        print(f"MIGRATION REPORT SHA-256: {digest(report_raw)}")
        if target_checkpoint is not None:
            print(f"TARGET CHECKPOINT SHA-256: {report['targetCheckpointAnchor']}")
        print("Retain the digests independently in a protected audit store.")
        print(f"{report['status'].upper()}: {args.output}; {len(report['gaps'])} gaps")
        return 1 if report["gaps"] else 0
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
