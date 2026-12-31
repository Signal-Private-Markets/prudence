"""Adversarial and positive regression cases from the first technical review."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_v02_deliberation import ROOT, load, lookup, dec, jus, codes, remove_record
import prudence_validate_versioned as validator

APPROVAL = "EVT-DEC-AWARD-014-02"
ACTION = "ACT-EXECUTE-014"
J2 = "JUS-AWARD-014-MEMBER"


def chain(d, subject):
    return [r for r in d["records"] if r["type"] == "RecordEvent" and r["subject"] == subject]


def append_event(d, subject, change, at="2026-09-24T10:00:00Z", actor="ACT-chair"):
    events = chain(d, subject)
    used = {e["prior"] for e in events}
    last = next((e["id"] for e in events if e["id"] not in used), None)
    event = dict(id=f"EVT-TEST-{subject}-{len(events)}", type="RecordEvent", subject=subject,
                 actor=actor, at=at, prior=last, change=change)
    d["records"].append(event)
    return event


def amend(d, subject, field, before, after, **kw):
    return append_event(d, subject, dict(kind="amended", field=field, **{"from": before, "to": after}), **kw)


def snapshot(d):
    return lookup(d, APPROVAL)["change"]["approvalSnapshot"]


def resnapshot(d):
    """Construct a self-consistent candidate snapshot to test substantive checks."""
    r = copy.deepcopy(dec(d))
    r["openQuestions"] = copy.deepcopy(lookup(d, "EVT-DEC-AWARD-014-QOPEN")["change"]["to"])
    r["status"] = "approved"
    r.pop("supersededBy", None)
    snapshot(d).update(decision=r, justifications=[copy.deepcopy(j) for j in d["records"]
        if j["type"] == "Justification" and j["about"] == r["id"] and j["context"] == "contemporaneous"])


def new_record(d, record, at, actor="ACT-chair"):
    d["records"].append(record)
    append_event(d, record["id"], {"kind": "created"}, at=at, actor=actor)


class IntegrityTests(unittest.TestCase):
    def test_post_approval_change_with_matching_amendment(self):
        d = load()
        dec(d)["selectedOption"] = "bidder-c"
        amend(d, dec(d)["id"], "selectedOption", "bidder-b", "bidder-c")
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_first_selected_after_approval_even_with_forged_snapshot(self):
        d = load()
        select = lookup(d, "EVT-DEC-AWARD-014-SELECT")
        lookup(d, APPROVAL)["prior"] = "EVT-DEC-AWARD-014-QOPEN"
        select.update(prior=APPROVAL, at="2026-09-22T19:00:00Z")
        lookup(d, "EVT-DEC-AWARD-014-QRESOLVE")["prior"] = select["id"]
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_post_approval_assessment_backdated(self):
        d = load()
        before = copy.deepcopy(jus(d)["optionAssessments"])
        before.pop("bidder-b")
        amend(d, jus(d)["id"], "optionAssessments", before, jus(d)["optionAssessments"])
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_choice_locked_even_when_approval_recorded_later(self):
        d = load()
        # Same chain, but choice at 18:30, record selection at 18:35,
        # approval at 18:40: this must not turn a later selection into the choice.
        lookup(d, "EVT-DEC-AWARD-014-SELECT")["at"] = "2026-09-22T18:35:00Z"
        lookup(d, APPROVAL)["at"] = "2026-09-22T18:40:00Z"
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_authority_recorded_after_approval(self):
        d = load()
        lookup(d, "EVT-AUTH-COMMITTEE-AWARD-v1-01")["at"] = "2026-09-25T09:00:00Z"
        self.assertIn("DELIB_AUTH", codes(d))

    def test_replaced_grant_is_no_longer_effective(self):
        d = load()
        auth = copy.deepcopy(lookup(d, "AUTH-COMMITTEE-AWARD-v1"))
        auth.update(id="AUTH-COMMITTEE-AWARD-v2", version=2,
                    supersedes="AUTH-COMMITTEE-AWARD-v1", validFrom="2026-09-21T00:00:00Z")
        new_record(d, auth, "2026-09-21T00:00:00Z")
        self.assertIn("DELIB_AUTH", codes(d))

    def test_approval_snapshot_required(self):
        d = load()
        del lookup(d, APPROVAL)["change"]["approvalSnapshot"]
        self.assertIn("SCHEMA", codes(d))

    def test_unrecorded_decision_critical_edit_detected(self):
        d = load()
        dec(d)["objective"] = "A different objective"
        self.assertIn("DELIB_SNAPSHOT", codes(d))

    def test_unrecorded_attributed_justification_edit_detected(self):
        d = load()
        jus(d)["statedBy"] = "ACT-member-2"
        self.assertIn("DELIB_SNAPSHOT", codes(d))

    def test_decided_at_after_approval_even_with_matching_snapshot(self):
        d = load()
        dec(d)["decidedAt"] = "2026-10-01T00:00:00Z"
        resnapshot(d)
        self.assertIn("DELIB_TIME", codes(d))

    def test_knowledge_cutoff_after_choice(self):
        d = load()
        dec(d)["knowledgeAsOf"] = "2026-09-23T00:00:00Z"
        resnapshot(d)
        self.assertIn("DELIB_TIME", codes(d))

    def test_late_evidence_cannot_satisfy_initial_approval(self):
        d = load()
        dec(d)["evidence"] = ["EV-CONTRACT"]
        jus(d)["citesEvidence"] = []
        lookup(d, J2)["citesEvidence"] = []
        resnapshot(d)
        self.assertIn("DELIB_TIME", codes(d))

    def test_later_justification_is_legitimate_if_retrospective(self):
        d = load()
        record = copy.deepcopy(jus(d))
        record.update(id="JUS-RETROSPECTIVE", context="retrospective",
                      statedAt="2026-09-29T17:00:00Z", citesEvidence=["EV-CONTRACT"],
                      statement="The final execution evidence confirms the contract was signed.")
        new_record(d, record, record["statedAt"])
        self.assertEqual(codes(d), set())
        record["context"] = "contemporaneous"
        self.assertIn("DELIB_TIME", codes(d))

    def test_earlier_statement_recorded_later_cannot_be_relied_on(self):
        d = load()
        lookup(d, "EVT-JUS-AWARD-014-01")["at"] = "2026-09-24T09:00:00Z"
        self.assertIn("DELIB_TIME", codes(d))

    def test_future_authority_invalid(self):
        d = load()
        lookup(d, "AUTH-COMMITTEE-AWARD-v1")["validFrom"] = "2026-10-01T00:00:00Z"
        self.assertIn("DELIB_AUTH", codes(d))

    def test_decision_authority_wrong_mandate(self):
        d = load()
        new = copy.deepcopy(lookup(d, "MAN-PW-PROC"))
        new["id"] = "MAN-OTHER"
        new_record(d, new, "2026-07-01T00:00:00Z")
        lookup(d, "AUTH-COMMITTEE-AWARD-v1")["mandate"] = new["id"]
        self.assertIn("DELIB_AUTH", codes(d))

    def test_supersession_of_itself(self):
        d = load()
        r = dec(d)
        r.update(status="superseded", supersededBy=r["id"])
        append_event(d, r["id"], {"kind": "status_changed", "field": "status",
            "from": "approved", "to": "superseded", "successor": r["id"]})
        self.assertIn("DELIB_SUCCESSOR", codes(d))

    def successor(self):
        d = load()
        old = dec(d)
        new = copy.deepcopy(old)
        at = "2026-10-01T12:00:00Z"
        new.update(id="DEC-SUCCESSOR", summary="A later choice", decidedAt=at,
                   knowledgeAsOf=at, effectiveAt=at, selectedOption="bidder-c", openQuestions=[])
        new_record(d, new, "2026-10-01T09:00:00Z")
        j = copy.deepcopy(jus(d))
        j.update(id="JUS-SUCCESSOR", about=new["id"], statedAt=at,
                 statement="A new synthetic assessment favors C after the earlier award.",
                 decisionLogic="Select C in the successor decision; retain the earlier B award.")
        new_record(d, j, at)
        append_event(d, new["id"], dict(kind="status_changed", field="status",
            **{"from": "proposed", "to": "approved"},
            approvalSnapshot={"decision": copy.deepcopy(new), "justifications": [copy.deepcopy(j)]}), at=at)
        old.update(status="superseded", supersededBy=new["id"])
        append_event(d, old["id"], {"kind": "status_changed", "field": "status",
            "from": "approved", "to": "superseded", "successor": new["id"]}, at=at)
        return d

    def test_legitimate_successor_retains_original(self):
        self.assertEqual(codes(self.successor()), set())

    def test_superseded_cannot_lose_human_approvers(self):
        d = self.successor()
        dec(d)["approval"]["approvedBy"] = []
        resnapshot(d)
        self.assertIn("DELIB_AUTH", codes(d))

    def test_superseded_cannot_point_to_unapproved_successor(self):
        d = self.successor()
        nxt = lookup(d, "DEC-SUCCESSOR")
        nxt.update(status="proposed", approval={"status": "pending"})
        d["records"] = [r for r in d["records"] if r["id"] != "EVT-TEST-DEC-SUCCESSOR-1"]
        self.assertIn("DELIB_SUCCESSOR", codes(d))

    def test_attribution_amendment_is_invalid(self):
        d = load()
        amend(d, jus(d)["id"], "statedBy", "ACT-chair", "ACT-member-1")
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_nonexistent_field_amendment_is_invalid(self):
        d = load()
        amend(d, dec(d)["id"], "notAField", "before", "after")
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_status_event_on_non_status_record(self):
        d = load()
        append_event(d, "ACT-chair", {"kind": "status_changed", "field": "status",
                     "from": "imaginary", "to": "also-imaginary"})
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_duplicate_creation(self):
        d = load()
        append_event(d, dec(d)["id"], {"kind": "created"})
        self.assertIn("DELIB_AMENDMENT", codes(d))

    def test_question_cannot_be_resolved_beyond_last_event(self):
        d = load()
        q = dec(d)["openQuestions"][0]
        q["resolvedAt"] = "2099-09-23T09:00:00Z"
        lookup(d, "EVT-DEC-AWARD-014-QRESOLVE")["change"]["to"] = [copy.deepcopy(q)]
        self.assertIn("DELIB_QUESTION", codes(d))

    def early_action(self):
        d = load()
        lookup(d, ACTION)["attempts"][0]["startedAt"] = "2026-09-20T14:00:00Z"
        for suffix, at in (("01","2026-09-20T09:00:00Z"), ("02","2026-09-20T10:00:00Z"),
                           ("03","2026-09-20T14:00:00Z")):
            lookup(d, f"EVT-{ACTION}-{suffix}")["at"] = at
        return d

    def test_execution_before_approval_is_not_valid_normal_execution(self):
        self.assertIn("DELIB_AUTH", codes(self.early_action()))

    def test_actual_early_execution_can_be_recorded_as_exception(self):
        d = self.early_action()
        at = "2026-09-20T15:00:00Z"
        new_record(d, dict(id="EX-UNAPPROVED",type="Exception", exceptionType="missing_decision",
            raisedOn=ACTION, attemptId="A1", raisedBy="ACT-chair", raisedAt=at,
            description="An action was attempted before the decision was approved."), at)
        self.assertEqual(codes(d), set())
        lookup(d, "EX-UNAPPROVED").pop("attemptId")
        self.assertIn("DELIB_AUTH", codes(d))

    def test_attempt_start_must_match_event(self):
        d = load()
        lookup(d, ACTION)["attempts"][0]["startedAt"] = "2026-09-29T13:00:00Z"
        self.assertIn("DELIB_TIME", codes(d))

    def test_empty_assessment_is_not_documented_reasoning(self):
        d = load()
        for j in (jus(d), lookup(d, J2)):
            j["optionAssessments"]["bidder-b"] = {k: [] for k in
                ("benefits", "costsAndRisks", "tradeOffs", "uncertainties")}
        resnapshot(d)
        self.assertIn("SCHEMA", codes(d))

    def test_unavailable_assessment_explanation_allowed(self):
        d = load()
        j = lookup(d, J2)
        j["optionAssessments"]["bidder-b"] = dict(benefits=[], costsAndRisks=[],
            tradeOffs=[], uncertainties=[], unavailableReason="The reviewer had not received schedule confirmation.")
        resnapshot(d)
        self.assertEqual(codes(d), set())

    def test_no_comparison_is_not_sufficient_when_alternatives_exist(self):
        d = load()
        for j in (jus(d), lookup(d, J2)):
            j["optionAssessments"] = {"bidder-b": j["optionAssessments"]["bidder-b"]}
        resnapshot(d)
        self.assertIn("DELIB_REQUIRED", codes(d))

    def test_raw_duplicate_key_nonfinite_and_downgrade_rejected_by_cli(self):
        raw = json.dumps(load())
        duplicate = raw.replace('"selectedOption": "bidder-b"', '"selectedOption": "bidder-a", "selectedOption": "bidder-b"',1)
        d = load()
        dec(d)["extensions"] = {"https://example.org/invalid-number": {"x": float("nan")}}
        nonfinite = json.dumps(d)
        overflow = nonfinite.replace("NaN", "1e999")
        downgrade = raw.replace('"prudence": "0.2"', '"prudence": "0.2", "prudence": "0.1"',1)
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in (("dup",duplicate),("nan",nonfinite),("overflow",overflow),("downgrade",downgrade)):
                with self.subTest(name=name):
                    p = Path(tmp) / (name+".json")
                    p.write_text(text)
                    self.assertEqual({c for c,_,_ in validator.validate_file(p).errors}, {"JSON_STRICT"})
                    r = subprocess.run([sys.executable, str(ROOT/"validate"/"prudence_validate_versioned.py"), str(p)],
                                       capture_output=True, text=True)
                    self.assertEqual(r.returncode, 1, r.stdout+r.stderr)
                    self.assertIn("JSON_STRICT", r.stdout)


if __name__ == "__main__":
    unittest.main()
