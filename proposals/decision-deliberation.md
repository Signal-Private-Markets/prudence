# PRUDENCE v0.2 — Decision Deliberation Proposal

**Status:** Development draft for review; not an approved specification or release.
**Date:** 30 December 2026
**Project sponsor:** Signal Private Markets Infrastructure, Inc.
**Origin:** Decision-deliberation proposal of 25 November 2026, refined during the December 2026 formation pilot.
**Classification:** Breaking for documents opting into v0.2; non-breaking for retained v0.1 documents, schemas and validator.

## 1. Problem and objective

PRUDENCE v0.1 establishes a record of mandate, authority, decision, action, evidence, justification, observed result, exception and history. It permits a structurally valid approved Decision with no alternatives, evidence or Justification. A stated justification is attributable, but alternatives are anonymous descriptions and a chosen boolean. The validator cannot associate an individual actor's assessment with an identifiable option or consistently retain unresolved questions.

The objective of v0.2 is to make deliberation interoperable and reconstructible across human and AI decision-makers, while maintaining the separation of stated judgment, captured Evidence, actual Authorization, execution and observed Result. The specification records stated reasons and provenance, not private model chain-of-thought or a guarantee of sound judgment.

## 2. Proposed normative semantics

The v0.2 envelope declares `"prudence": "0.2"`. Every new Decision has the following fields in addition to applicable v0.1 core fields; no extension is required for these fields.

| Field | Record | Meaning |
| --- | --- | --- |
| objective | Decision | What this particular choice seeks to accomplish. Distinct from Mandate.purpose and Decision.summary. Nonblank and required even for proposed Decisions. |
| criteria | Decision | Documented factors for comparing options; an array of nonblank statements. |
| constraints | Decision | Documented conditions delimiting viable options; distinguish mandatory requirements from preferences. |
| options | Decision | Nonempty map from stable, Decision-local IDs to descriptions. Include the status quo, deferral or other options where actually considered. Do not recycle an ID for a different option. |
| selectedOption | Decision | ID of the selected option, or null when none is selected. Proposed Decisions may record a provisional selection, but not implied approval. Approved/superseded Decisions require a selection; rejected Decisions have null. |
| openQuestions | Decision | Array of identified questions and their lifecycle, including origin, timestamps, assignment, resolution and optional Evidence links. An empty array means no questions are recorded, not that all uncertainty is eliminated. |
| assumptions | Justification | Premises stated by the author, including those requiring verification. |
| optionAssessments | Justification | Nonempty map keyed by the target Decision's option IDs; each assessment distinguishes benefits, costs and risks, trade-offs, uncertainties. |
| decisionLogic | Justification | The author's stated evaluation logic, including preference, rejection, deferral or conditions for revision where known. |
| context | Justification | `contemporaneous` for reasoning stated by the choice and recorded by approval; `retrospective` for later reasoning (never counts toward initial approval). |

Each Decision Justification retains `about`, `statedBy`, `statedAt`, `statement` and optional `citesEvidence`. The four new Justification fields are required together when the target is a Decision. Narrative Action Justifications remain possible without option assessments. An empty list means no entries were documented, not that a risk or constraint does not exist. Each option assessment must contain at least one documented item in benefits, costs and risks, trade-offs or uncertainties, or a nonblank `unavailableReason` explicitly explaining missing information. An option may remain unassessed by an individual actor; do not invent an assessment to fill a field. Where more than one candidate exists, the collective contemporaneous reasoning must assess the selected option and at least one alternative (explicitly documented unavailability is acceptable). No validator can determine the substantive adequacy of free-text reasons.

The successor removes `Decision.alternatives` and `Justification.alternativesRejected` in v0.2 to avoid contradictory duplicate representations. Existing v0.1 records and contracts retain those exact fields.

Every approved or superseded v0.2 Decision requires `decidedAt`, an explicit `knowledgeAsOf` no later than the choice, at least one attributable contemporaneous Decision Justification, and at least one linked Evidence record from the Decision or a contemporaneous Justification. Evidence supporting initial approval must have been captured by the knowledge cutoff (and by the citing statement's time) and its creation event recorded by the approval event. A later capture or later reasoning belongs in a new, explicitly retrospective Justification; it does not retroactively satisfy initial approval. This is a conservative recorded-evidence threshold: retain historically reconstructed records under v0.1 if timely capture or original approval cannot be established. Do not invent dates or observations. Pending questions do not automatically prohibit approval; domain rules may impose stricter requirements.

The approval status event contains `approvalSnapshot`: the full approved Decision at that event, including its then-current questions, and exact copies of all contemporaneous Justifications. Its timestamps satisfy `knowledgeAsOf <= decidedAt <= approval event at`. Decision-critical fields (including selected option, objective, constraints, criteria and authority) cannot be amended after choice or approval; a materially different choice requires a new Decision. A rejected decision is likewise locked except for question follow-up. Record subsequent information in new records. The successor retains the original decision/approval and identifies a distinct approved successor under the same mandate at supersession. Successor links cannot form cycles, and the supersession event records `successor` explicitly.

`Authorization.mandate` must match the Decision's mandate; the cited grant must be valid at decision and approval and the grant and mandate recorded by approval. An explicitly superseded grant ceases to be valid at the replacement grant’s validFrom. Forked replacement chains and duplicate grant versions are invalid. The approval event actor must be among recorded approvers when approval is required. Human approval must remain present even after supersession. A documented Action attempt must match its attempted event timestamp and fall within the approved decision interval, effective date (if supplied), and authorization validity. Attempts at or after supersession are not normal execution of the original decision. To preserve actual unauthorized actions, link an Exception to the specific attempt (`missing_decision`, `missing_authorization`, or `expired_authority`, as applicable). An Exception records the deviation; it does not confer authority. Recorded grants do not certify real-world legal or organizational authority.

Each question has a stable `questionId`, text, `status` (open/resolved), `raisedBy`, `raisedAt`, optional `assignedTo` and Evidence links. Resolved questions require `resolvedBy`, `resolvedAt` and `resolution`; open questions do not carry closure fields. Resolutions must follow their origin. Question IDs remain present across amendments; reopening is recorded explicitly. An Exception remains a different concept: it records a condition that stops normal completion.

## 3. Validation and continuity

The version-aware validator applies the existing v0.1 record rules, with the version-specific schema set, then checks v0.2 option membership, attribution, timely justification/evidence, selection and question lifecycle. It accepts multiple authors' different assessments of the same option without collapsing them into a single institutional opinion.

In v0.2, each record has exactly one creation event; status events are allowed only on Decision and Action. Only explicitly listed Decision fields (`summary`, `objective`, `criteria`, `constraints`, `options`, `selectedOption`, `openQuestions`, `evidence`, `knowledgeAsOf`) may have amendment events; all except `openQuestions` lock at choice/final disposition. A change requires schema-valid distinct before/after values, sequence consistency and final snapshot agreement. Other substantive records are immutable: e.g., preserve the stated attribution and record corrected reasoning as a separate Justification. Authorization changes use new versioned grants. Action status and attempts use their lifecycle, not arbitrary amendments. Option IDs and descriptions cannot be repurposed; new options receive distinct IDs. Questions preserve original text and attribution; a resolved question must be reopened before its closure details change. Current and historical question dates must not be later than their respective event checkpoints. The supplied approval snapshot must agree with the current locked Decision, the replayed question state at approval and exactly the contemporaneous Justifications.

The versioned file parser rejects duplicate JSON properties, nonstandard NaN/Infinity and numbers outside its finite numeric range (including ambiguous duplicate version declarations). The original v0.1 validator remains unchanged; valid interoperable v0.1 JSON retains v0.1 rules in the version-aware entrypoint.

These structural guarantees establish consistency of the supplied records, not proof that history is complete or authentic. As a separate **mandatory finalization requirement for v0.2**, institutional records must be sealed and verified against an independently trusted integrity checkpoint; see the [version continuity and finalized integrity contract](continuity.md). A jointly rewritten snapshot and history can be distinguished from an earlier anchored checkpoint, but never-recorded events, factual truth, digital signatures, trusted timestamping, and independent anchor storage are outside structural validation.

| Additional error code | Meaning |
| --- | --- |
| DELIB_REQUIRED | Missing required cross-record deliberation material. |
| DELIB_REF | Dangling or wrong-type option, question actor or Evidence reference. |
| DELIB_TARGET | Option assessments attached to an Action rather than a Decision. |
| DELIB_QUESTION | Duplicate question ID or inconsistent question chronology. |
| DELIB_AMENDMENT | Invalid, disallowed or inconsistent recorded amendment/lifecycle. |
| DELIB_SNAPSHOT | The approval snapshot disagrees with locked decision fields, question history or contemporaneous Justifications. |
| DELIB_TIME | Inconsistent choice, knowledge, recording, or execution timing. |
| DELIB_AUTH | Invalid authority, mandate, approval or attempt-specific exception relationship. |
| DELIB_SUCCESSOR | Invalid or cyclic decision succession. |
| JSON_STRICT | Duplicate JSON property or non-finite numeric value. |

## 4. Version and migration contract

- The original v0.1 schemas under `schema/*.schema.json`, generator and validator are untouched.
- The separate draft schemas under `schema/v0.2/` have their own proposed future canonical IDs. They are not served as a released namespace by this branch. Generate via `python tools/gen_v02_schemas.py`.
- Existing v0.1 records remain v0.1; do not change their version merely to satisfy the successor.
- The version-aware entrypoint chooses schema by the declared version. It does not silently upgrade data.
- To migrate, create a separate v0.2 record set while retaining the source v0.1 record set and its evidence. A migration is an explicit, attributed act, not a retroactive claim that omitted reasoning was originally recorded.

| Original field | Migration target / rule |
| --- | --- |
| Decision summary or Mandate.purpose | Keep unchanged; obtain the distinct objective from documented evidence. Do not infer or fabricate it. |
| Decision.alternatives | Assign stable IDs to each documented description. If exactly one historical option was demonstrably selected, reference it. More than one or ambiguous matches require review. A false chosen flag is not proof of rejection. |
| formation-deliberation/v1 Decision extension | Copy documented objective, criteria, constraints, options and selectedOption; match option IDs consistently; convert each documented question into an identified question with evidence-supported attribution and dates. |
| Justification.alternativesRejected and narrative statement | Retain original records; map reasons to documented option assessments only when the source supports that mapping. Retain the author's statement, timestamp and Evidence links. |
| formation-deliberation/v1 Justification extension | Copy documented assumptions, optionAssessments and decisionLogic to the matching attributed Justification. Do not merge different actors' views. |
| Missing or ambiguous historical information | Flag for review; keep the source valid under v0.1 instead of asserting v0.2 conformance. |

The reference migration engine (`tools/prudence_migrate.py`) implements an explicit 0.1 → 0.2 adapter, archives the exact source and any supplements, and emits a verifiable migration report and target checkpoint only when target validation succeeds. Unknown or ambiguous historical information blocks migration; source-supported supplements can add absent fields, never overwrite recorded facts. Later version adapters reuse the [continuity contract](continuity.md). Do not mutate signed or published source records or invent undocumented values.

## 5. Acceptance and implementation

- Separate v0.2 schemas for all ten existing record concepts plus common definitions and record set.
- A version-aware validator checks original rules and new schema/cross-record invariants.
- A synthetic approved procurement decision captures competing actor-specific assessments, criteria, a trade-off, assumptions, uncertainty and an open question later resolved. A synthetic proposed decision preserves candidate options without approval or selection.
- Positive and negative regression tests cover v0.1 compatibility, missing objective, ambiguous/unknown selections, inconsistent assessment references, missing or late reasoning, question lifecycle and amendment integrity.
- Finalized record sets require independently anchored checkpoints; migration requires reproducible validation, provenance and source retention. Continuity regression tests cover successful and blocked migrations, amended and appended history, and tampering.
- Public repository examples are synthetic; private formation and real implementation decision records stay outside the public repository.

### Local verification

```sh
python tools/gen_v02_schemas.py
python -m unittest discover -s validate
python validate/prudence_validate.py examples/human-approved/procurement-award.json examples/automated/payment-release.json
python validate/prudence_validate_versioned.py examples/v0.2/open-deliberation.json examples/v0.2/procurement-deliberation.json
```

## 6. Governance and remaining decisions

This branch is a development draft only. Follow [GOVERNANCE.md](../GOVERNANCE.md) and [CONTRIBUTING.md](../CONTRIBUTING.md): record the architectural decision and impact, verify the standing authorization and established rights for qualifying Signal-directed internal work or individual DCO for external contributions, obtain independent maintainer review and passing regression checks, and obtain separate written release approval from Signal's authorized representative. Signal-directed draft development has no fixed public-comment waiting period under Adaptive Governance; feedback remains welcome, and consultation for materially affected external implementers of published versions is proportionate to actual impact. The corrective draft preserves the published v0.1 namespace and rights granted under Apache 2.0. The release workflow is manual-only: it builds v0.1 from a pinned immutable baseline, maps v0.2 to its own canonical namespace from the authorized `v0.2` tag reachable from main, requires a written release-approval reference, and re-runs tests on the tagged source before deployment. The source reference is not proof of approval; an administrator must protect the `github-pages` deployment environment and release tag and require the PR checks before merge/release. No workflow is dispatched by development or merge, and this draft does not authorize release.

Review topics before release include whether to separate question records from Decision snapshots, whether an additional lightweight profile is appropriate for routine low-impact operations, structured evaluation/constraints, and confirming the administrative release protections before serving/tagging v0.2. Domain-specific requirements remain extensions and must be validated separately.
