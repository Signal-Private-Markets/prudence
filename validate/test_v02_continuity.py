"""Continuity contract: migration provenance and trusted checkpoint verification."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_v02_deliberation import ROOT, EXAMPLE, OPEN, load, dec, jus, lookup, codes
from test_v02_integrity import amend, new_record
sys.path.insert(0, str(ROOT / "tools"))
from record_artifact import canonical, decode, digest
from prudence_migrate import migrate, verify_archive
from prudence_integrity import checkpoint, continuation, verify

LEGACY = ROOT / "examples/human-approved/procurement-award.json"


def raw(data):
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def seal(source):
    manifest = canonical(checkpoint(source)) + b"\n"
    return manifest, digest(manifest)


def supplement(source):
    # Synthetic contemporaneous documentary material for a positive test;
    # the real migration never creates or infers these fields.
    d = json.loads(source)
    original = dec(d)
    r = copy.deepcopy(original)
    alts = r.pop("alternatives")
    r["options"] = {f"opt-{i+1:03d}": a["description"] for i, a in enumerate(alts)}
    r["selectedOption"] = "opt-002"
    fields = {"objective": "Award a responsive bid under the procurement mandate.",
              "criteria": ["Price", "Responsiveness"], "constraints": ["Required bond"], "openQuestions": []}
    r.update(fields)
    reason = copy.deepcopy(jus(d))
    reason.pop("alternativesRejected")
    from_example = jus(load())
    assessments = {f"opt-{i+1:03d}": v for i, v in enumerate(from_example["optionAssessments"].values())}
    reasoning = {"assumptions": from_example["assumptions"], "optionAssessments": assessments,
                 "decisionLogic": from_example["decisionLogic"], "context": "contemporaneous"}
    reason.update(reasoning)
    return {"sourceSha256": digest(source), "records": {
        r["id"]: {"sourceRef": "synthetic committee minutes", "fields": fields},
        reason["id"]: {"sourceRef": "synthetic chair assessment", "fields": reasoning},
        "EVT-DEC-AWARD-014-02": {"sourceRef": "synthetic approval-time record",
                                "fields": {"approvalSnapshot": {"decision": r, "justifications": [reason]}}}}}


class MigrationTests(unittest.TestCase):
    def test_missing_history_blocks_and_does_not_create_target(self):
        source = LEGACY.read_bytes()
        report, target, manifest = migrate(source, "0.2", "reviewer")
        self.assertEqual("blocked", report["status"])
        self.assertIsNone(target)
        self.assertIsNone(manifest)
        self.assertTrue(report["gaps"])
        self.assertEqual(digest(source), report["sourceSha256"])

    def test_evidence_supplement_validated_successfully(self):
        source = LEGACY.read_bytes()
        report, target, manifest = migrate(source, "0.2", "reviewer", raw(supplement(source)))
        self.assertEqual([], report["gaps"])
        self.assertEqual("migrated", report["status"])
        self.assertEqual("opt-002", dec(decode(target))["selectedOption"])
        self.assertEqual([], list(codes(decode(target))))
        self.assertEqual(2, len(report["archivedFields"]))
        self.assertEqual(len(decode(source)["records"]), len(decode(target)["records"]))
        verify(target, manifest, report["targetCheckpointAnchor"])

    def test_source_bound_supplement(self):
        source = LEGACY.read_bytes()
        s = supplement(source)
        with self.assertRaisesRegex(ValueError, "sourceSha256"):
            migrate(source + b" ", "0.2", "reviewer", raw(s))

    def test_supplement_cannot_overwrite_recorded_facts(self):
        source = LEGACY.read_bytes()
        s = supplement(source)
        s["records"]["DEC-AWARD-014"]["fields"]["decidedAt"] = "2027-01-01T00:00:00Z"
        with self.assertRaisesRegex(ValueError, "overwrite"):
            migrate(source, "0.2", "reviewer", raw(s))

    def test_supplement_requires_provenance(self):
        source = LEGACY.read_bytes()
        s = supplement(source)
        s["records"]["DEC-AWARD-014"]["sourceRef"] = " "
        with self.assertRaisesRegex(ValueError, "sourceRef"):
            migrate(source, "0.2", "reviewer", raw(s))

    def test_unknown_version_fails(self):
        with self.assertRaisesRegex(ValueError, "no registered"):
            migrate(LEGACY.read_bytes(), "0.3", "reviewer")

    def test_legacy_ambiguity_not_silently_resolved(self):
        d = load(LEGACY)
        dec(d)["alternatives"][0]["chosen"] = True
        # v0.1 itself may reject ambiguous choices: either refusal is correct.
        try:
            report, target, _ = migrate(raw(d), "0.2", "reviewer")
            self.assertIsNone(target)
            self.assertEqual("blocked", report["status"])
        except ValueError as e:
            self.assertIn("invalid record set", str(e))

    def test_source_checkpoint_binding(self):
        source = LEGACY.read_bytes()
        manifest, anchor = seal(source)
        report, _, _ = migrate(source, "0.2", "reviewer", source_checkpoint=manifest, source_anchor=anchor)
        self.assertEqual(anchor, report["sourceCheckpointAnchor"])
        with self.assertRaises(ValueError):
            migrate(source + b" ", "0.2", "reviewer", source_checkpoint=manifest, source_anchor=anchor)

    def test_archive_cli_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            source = LEGACY.read_bytes()
            s = t / "supplement.json"
            s.write_bytes(raw(supplement(source)))
            archive = t / "out"
            cmd = [sys.executable, str(ROOT / "tools/prudence_migrate.py"), str(LEGACY),
                   "--to", "0.2", "--actor", "test", "--supplement", str(s), "--output", str(archive)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(source, (archive / "source.json").read_bytes())
            anchor = digest((archive / "migration-report.json").read_bytes())
            self.assertEqual("migrated", verify_archive(archive, anchor)["status"])
            self.assertNotEqual(0, subprocess.run(cmd, capture_output=True).returncode)
            path = archive / "migrated.json"
            path.write_bytes(path.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "reproducible"):
                verify_archive(archive, anchor)

    def test_blocked_archive_valid_and_no_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "out"
            result = subprocess.run([sys.executable, str(ROOT / "tools/prudence_migrate.py"),
                str(LEGACY), "--to", "0.2", "--actor", "test", "--output", str(archive)], capture_output=True)
            self.assertEqual(1, result.returncode)
            self.assertFalse((archive / "migrated.json").exists())
            self.assertEqual(LEGACY.read_bytes(), (archive / "source.json").read_bytes())
            anchor = digest((archive / "migration-report.json").read_bytes())
            self.assertEqual("blocked", verify_archive(archive, anchor)["status"])

    def test_numeric_tokens_preserved(self):
        source = LEGACY.read_bytes()
        # Inject high precision extension values into a legacy Actor.
        d = decode(source)
        next(r for r in d["records"] if r["type"] == "Actor")["extensions"] = {"https://example.org/precision":{"amount":"TOKEN"}}
        source = raw(d).replace(b'"TOKEN"', b'9007199254740993.0000000000000000001')
        s = supplement(source)
        report, target, _ = migrate(source, "0.2", "reviewer", raw(s))
        self.assertEqual([], report["gaps"])
        self.assertIn(b"9007199254740993.0000000000000000001", target)


class CheckpointTests(unittest.TestCase):
    def test_both_versions(self):
        for source in (LEGACY.read_bytes(), EXAMPLE.read_bytes(), OPEN.read_bytes()):
            manifest, anchor = seal(source)
            self.assertEqual(digest(source), verify(source, manifest, anchor)["recordsetSha256"])

    def test_modify_snapshot_even_if_schema_valid(self):
        source = EXAMPLE.read_bytes()
        manifest, anchor = seal(source)
        d = decode(source)
        next(r for r in d["records"] if r["type"] == "Actor")["name"] = "Altered actor"
        self.assertFalse(codes(d))
        with self.assertRaisesRegex(ValueError, "commitments"):
            verify(raw(d), manifest, anchor)
        with self.assertRaisesRegex(ValueError, "immutable"):
            continuation(raw(d), manifest, anchor)

    def test_resealed_forgery_not_trusted(self):
        source = EXAMPLE.read_bytes()
        _, anchor = seal(source)
        manifest, _ = seal(source + b" ")
        with self.assertRaisesRegex(ValueError, "trusted anchor"):
            verify(source + b" ", manifest, anchor)

    def test_events_reordered(self):
        source = EXAMPLE.read_bytes()
        manifest, anchor = seal(source)
        d = decode(source)
        positions = [i for i, r in enumerate(d["records"]) if r["type"] == "RecordEvent"]
        a, b = positions[0:2]
        d["records"][a], d["records"][b] = d["records"][b], d["records"][a]
        self.assertFalse(codes(d))
        with self.assertRaisesRegex(ValueError, "event sequence"):
            continuation(raw(d), manifest, anchor)

    def test_valid_question_amendment_continues_anchored_history(self):
        source = EXAMPLE.read_bytes()
        manifest, anchor = seal(source)
        d = decode(source)
        record = dec(d)
        before = copy.deepcopy(record["openQuestions"])
        question = {"questionId": "Q-FOLLOWUP", "question": "When will reporting begin?",
                    "status": "open", "raisedBy": "ACT-chair", "raisedAt": "2026-09-24T10:00:00Z"}
        record["openQuestions"].append(question)
        amend(d, record["id"], "openQuestions", before, record["openQuestions"])
        self.assertFalse(codes(d))
        next_manifest = continuation(raw(d), manifest, anchor)
        self.assertEqual(anchor, next_manifest["previousAnchor"])
        sealed = canonical(next_manifest) + b"\n"
        verify(raw(d), sealed, digest(sealed))

    def test_valid_new_evidence_continues(self):
        source = EXAMPLE.read_bytes()
        manifest, anchor = seal(source)
        d = decode(source)
        new_record(d, {"id":"EV-FOLLOWUP","type":"Evidence","description":"Later observation",
                     "source":"Synthetic test", "contentRef":"urn:example:followup",
                     "capturedAt":"2026-09-24T10:00:00Z","capturedBy":"ACT-chair"},
                   "2026-09-24T10:00:00Z")
        self.assertFalse(codes(d))
        continuation(raw(d), manifest, anchor)

    def test_unrecorded_proposed_decision_change_blocked(self):
        source = OPEN.read_bytes()
        manifest, anchor = seal(source)
        d = decode(source)
        dec(d)["summary"] = "Unrecorded new summary"
        self.assertFalse(codes(d))
        with self.assertRaisesRegex(ValueError, "without a new event"):
            continuation(raw(d), manifest, anchor)

    def test_new_event_wrong_from_value_blocked(self):
        source = OPEN.read_bytes()
        manifest, anchor = seal(source)
        d = decode(source)
        dec(d)["summary"] = "new"
        amend(d, dec(d)["id"], "summary", "not the previous value", "new")
        self.assertFalse(codes(d))
        with self.assertRaisesRegex(ValueError, "previous field"):
            continuation(raw(d), manifest, anchor)

    def test_false_round_trip_amendment_blocked_even_if_snapshot_unchanged(self):
        source = OPEN.read_bytes()
        manifest, anchor = seal(source)
        d = decode(source)
        summary = dec(d)["summary"]
        amend(d, dec(d)["id"], "summary", "invented prior", "intermediate")
        amend(d, dec(d)["id"], "summary", "intermediate", summary)
        self.assertFalse(codes(d))
        with self.assertRaisesRegex(ValueError, "previous field"):
            continuation(raw(d), manifest, anchor)

    def test_continuation_cli_requires_previous_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            source = EXAMPLE.read_bytes()
            old, anchor = seal(source)
            prior_path = t / "old.json"
            prior_path.write_bytes(old)
            new_path = t / "next.json"
            new_path.write_bytes(canonical(continuation(source, old, anchor)) + b"\n")
            cmd = [sys.executable, str(ROOT / "tools/prudence_integrity.py"), "verify",
                   str(EXAMPLE), str(new_path), "--anchor", digest(new_path.read_bytes())]
            self.assertNotEqual(0, subprocess.run(cmd, capture_output=True).returncode)
            self.assertEqual(0, subprocess.run(cmd + ["--previous", str(prior_path),
                             "--previous-anchor", anchor], capture_output=True).returncode)

    def test_execution_attempt_identity_retained_across_completion(self):
        d = load()
        action_id = "ACT-EXECUTE-014"
        final_event_id = "EVT-ACT-EXECUTE-014-04"
        result_id = "RES-EXECUTE-014-A1"
        done = [r for r in d["records"] if r["id"] in (final_event_id, result_id)
                or r.get("subject") == result_id]
        d["records"] = [r for r in d["records"] if r not in done]
        action = lookup(d, action_id)
        action["status"] = "attempted"
        action["attempts"][0]["status"] = "attempted"
        self.assertFalse(codes(d))
        prior, anchor = seal(raw(d))
        action["status"] = "completed"
        action["attempts"][0]["status"] = "completed"
        d["records"].extend(done)
        self.assertFalse(codes(d))
        continuation(raw(d), prior, anchor)
        action["attempts"][0]["attemptId"] = "rewritten"
        lookup(d, result_id)["attemptId"] = "rewritten"
        self.assertFalse(codes(d))
        with self.assertRaisesRegex(ValueError, "historical execution attempt changed"):
            continuation(raw(d), prior, anchor)

    def test_raw_precision_event_change_detected(self):
        d = load()
        event = next(r for r in d["records"] if r["type"] == "RecordEvent")
        event["extensions"] = {"https://example.org/precision":{"value":"TOKEN"}}
        source = raw(d).replace(b'"TOKEN"', b"1.00000000000000000000001")
        manifest, anchor = seal(source)
        modified = source.replace(b"1.00000000000000000000001", b"1.00000000000000000000002")
        with self.assertRaisesRegex(ValueError, "event sequence"):
            continuation(modified, manifest, anchor)

    def test_nonstandard_json_rejected(self):
        for bad in (b'{"prudence":"0.1","prudence":"0.2","records":[]}', b'{"a":NaN}'):
            with self.assertRaises(ValueError):
                seal(bad)

    def test_checkpoint_cli_requires_external_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "checkpoint.json"
            cmd = [sys.executable, str(ROOT / "tools/prudence_integrity.py")]
            self.assertEqual(0, subprocess.run(cmd + ["seal", str(EXAMPLE), str(path)], capture_output=True).returncode)
            trusted = digest(path.read_bytes())
            self.assertEqual(0, subprocess.run(cmd + ["verify", str(EXAMPLE), str(path), "--anchor", trusted], capture_output=True).returncode)
            self.assertNotEqual(0, subprocess.run(cmd + ["verify", str(EXAMPLE), str(path)], capture_output=True).returncode)
            self.assertNotEqual(0, subprocess.run(cmd + ["seal", str(EXAMPLE), str(path)], capture_output=True).returncode)


if __name__ == "__main__":
    unittest.main()
