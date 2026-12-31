"""Deliberation draft conformance and v0.1 compatibility regression tests."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import prudence_validate as legacy
import prudence_validate_versioned as versioned
import test_validator as legacy_tests

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "v0.2" / "procurement-deliberation.json"
OPEN = ROOT / "examples" / "v0.2" / "open-deliberation.json"


def load(path=EXAMPLE):
    return json.loads(path.read_text())


def lookup(data, rid):
    return next(r for r in data["records"] if r["id"] == rid)


def dec(data):
    return lookup(data, "DEC-AWARD-014")


def jus(data):
    return lookup(data, "JUS-AWARD-014")


def codes(data):
    return {code for code, _, _ in versioned.validate_data(data).errors}


def remove_record(data, rid):
    data["records"] = [r for r in data["records"] if r["id"] != rid and not
                       (r["type"] == "RecordEvent" and r["subject"] == rid)]


class DeliberationTests(unittest.TestCase):
    def test_approved_example(self):
        self.assertEqual(codes(load()), set())

    def test_proposed_example_without_selection(self):
        self.assertEqual(codes(load(OPEN)), set())

    def test_every_legacy_fixture_agrees(self):
        """Re-run all positive and negative historical fixtures via the versioned CLI."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.json"
            legacy_schemas = legacy.load_schemas()
            builders = [(n, b) for n, b in legacy_tests.VALID_CASES]
            builders += [(n, b) for n, _, b in legacy_tests.FAILING_CASES]
            for name, build in builders:
                with self.subTest(name=name):
                    doc = build()
                    path.write_text(json.dumps(doc))
                    original = legacy.validate_file(path, legacy_schemas)
                    actual = versioned.validate_file(path)
                    if doc.get("prudence") == "0.1":
                        self.assertEqual(original.errors, actual.errors)
                    else:
                        # A legacy test deliberately supplies version 0.2 with a v0.1
                        # payload; the version-aware validator must still reject it.
                        self.assertTrue(original.errors)
                        self.assertTrue(actual.errors)

    def test_original_invalid_fixture(self):
        self.assertEqual(codes(load(legacy_tests.INVALID)), {"AUTH_VERSION"})

    def test_version_is_not_inferred(self):
        self.assertEqual(codes({"records": []}), {"ENVELOPE"})
        self.assertEqual(codes({"prudence":"0.3","records":[]}), {"ENVELOPE"})

    def test_missing_objective(self):
        d = load()
        del dec(d)["objective"]
        self.assertIn("SCHEMA", codes(d))

    def test_whitespace_objective(self):
        d = load()
        dec(d)["objective"] = "  "
        self.assertIn("SCHEMA", codes(d))

    def test_empty_options(self):
        d = load()
        dec(d)["options"] = {}
        self.assertIn("SCHEMA", codes(d))

    def test_approved_without_selection(self):
        d = load()
        dec(d)["selectedOption"] = None
        self.assertIn("SCHEMA", codes(d))

    def test_rejected_cannot_claim_selection(self):
        d = load()
        dec(d)["status"] = "rejected"
        self.assertIn("SCHEMA", codes(d))

    def test_dangling_selected_option(self):
        d = load()
        dec(d)["selectedOption"] = "other-decision-option"
        self.assertIn("DELIB_REF", codes(d))

    def test_dangling_option_assessment(self):
        d = load()
        jus(d)["optionAssessments"]["other-decision-option"] = copy.deepcopy(jus(d)["optionAssessments"]["bidder-b"])
        self.assertIn("DELIB_REF", codes(d))

    def test_legacy_alternatives_cannot_duplicate_model(self):
        d = load()
        dec(d)["alternatives"] = [{"description": "Duplicate", "chosen": True}]
        self.assertIn("SCHEMA", codes(d))

    def test_decision_justification_requires_deliberation_fields(self):
        d = load()
        for f in versioned.JUSTIFICATION_FIELDS:
            del jus(d)[f]
        self.assertIn("DELIB_REQUIRED", codes(d))

    def test_action_cannot_claim_decision_assessments(self):
        d = load()
        jus(d)["about"] = "ACT-EXECUTE-014"
        self.assertIn("DELIB_TARGET", codes(d))

    def test_approved_without_justifications(self):
        d = load()
        for rid in ("JUS-AWARD-014", "JUS-AWARD-014-MEMBER"):
            remove_record(d, rid)
        self.assertIn("DELIB_REQUIRED", codes(d))

    def test_approved_without_linked_evidence(self):
        d = load()
        dec(d).pop("evidence")
        for r in d["records"]:
            if r["type"] == "Justification" and r["about"] == dec(d)["id"]:
                r.pop("citesEvidence", None)
        self.assertIn("DELIB_REQUIRED", codes(d))

    def test_selected_unassessed(self):
        d = load()
        for r in d["records"]:
            if r["type"] == "Justification" and r["about"] == dec(d)["id"]:
                r["optionAssessments"].pop("bidder-b")
        self.assertIn("DELIB_REQUIRED", codes(d))

    def test_late_reasons_do_not_cure_missing_contemporaneous_assessment(self):
        d = load()
        for r in d["records"]:
            if r["type"] == "Justification":
                r["statedAt"] = "2026-09-24T10:00:00Z"
        self.assertTrue({"DELIB_REQUIRED", "DELIB_TIME"} & codes(d))

    def test_missing_decided_at(self):
        d = load()
        del dec(d)["decidedAt"]
        self.assertIn("DELIB_REQUIRED", codes(d))

    def test_duplicate_question_id(self):
        d = load()
        dec(d)["openQuestions"].append(copy.deepcopy(dec(d)["openQuestions"][0]))
        self.assertIn("DELIB_QUESTION", codes(d))

    def test_question_unknown_actor(self):
        d = load()
        dec(d)["openQuestions"][0]["assignedTo"] = "NOT-AN-ACTOR"
        self.assertIn("DELIB_REF", codes(d))

    def test_question_wrong_evidence_type(self):
        d = load()
        dec(d)["openQuestions"][0]["evidence"] = ["ACT-member-1"]
        self.assertIn("DELIB_REF", codes(d))

    def test_question_resolution_requires_actor_time_statement(self):
        d = load()
        del dec(d)["openQuestions"][0]["resolvedBy"]
        self.assertIn("SCHEMA", codes(d))

    def test_open_question_cannot_claim_resolution(self):
        d = load(OPEN)
        dec(d)["openQuestions"][0]["resolvedAt"] = "2026-09-23T09:00:00Z"
        self.assertIn("SCHEMA", codes(d))

    def test_resolution_before_question_raised(self):
        d = load()
        dec(d)["openQuestions"][0]["resolvedAt"] = "2026-09-20T09:00:00Z"
        self.assertIn("DELIB_QUESTION", codes(d))

    def test_amendment_requires_before_and_after(self):
        d = load()
        del lookup(d,"EVT-DEC-AWARD-014-SELECT")["change"]["from"]
        self.assertIn("SCHEMA", codes(d))

    def test_amendment_must_match_current_value(self):
        d = load()
        dec(d)["selectedOption"] = "bidder-c"
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_amendment_from_must_match_preceding_to(self):
        d = load()
        lookup(d,"EVT-DEC-AWARD-014-QRESOLVE")["change"]["from"] = []
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_amendment_values_must_conform_to_field_schema(self):
        d = load()
        lookup(d,"EVT-DEC-AWARD-014-SELECT")["change"]["from"] = False
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_proposed_cannot_claim_approval(self):
        d = load(OPEN)
        dec(d)["approval"] = {"status": "approved", "approvedBy": ["ACT-chair"]}
        self.assertIn("DELIB_REQUIRED", codes(d))

    def test_historical_selection_cannot_reference_other_decision(self):
        d = load()
        lookup(d,"EVT-DEC-AWARD-014-SELECT")["change"]["from"] = "other-decision-option"
        self.assertIn("DELIB_REF", codes(d))

    def test_schema_documents_are_valid_draft_2020_12(self):
        from jsonschema import Draft202012Validator
        for path in versioned.V02_SCHEMA_DIR.glob("*.schema.json"):
            with self.subTest(path=path):
                Draft202012Validator.check_schema(load(path))

    def test_v01_original_cli_rejects_v02(self):
        self.assertIn("ENVELOPE", {c for c,_,_ in legacy.validate_file(EXAMPLE,legacy.load_schemas()).errors})

    def test_recordset_schema_independently_validates_both_examples(self):
        schemas = legacy.Schemas(versioned.V02_SCHEMA_DIR)
        validator = schemas.validator("recordset.schema.json")
        for path in (EXAMPLE, OPEN):
            with self.subTest(path=path):
                self.assertEqual(list(validator.iter_errors(load(path))), [])


if __name__ == "__main__":
    unittest.main()
