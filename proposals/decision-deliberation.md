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

Each Decision Justification retains `about`, `statedBy`, `statedAt`, `statement` and optional `citesEvidence`. The three new Justification fields are required together when the target is a Decision. Narrative Action Justifications remain possible without option assessments. An empty list means no entries were documented, not that a risk or constraint does not exist. An option may remain unassessed by an individual actor; do not invent an assessment to fill a field.

The successor removes `Decision.alternatives` and `Justification.alternativesRejected` in v0.2 to avoid contradictory duplicate representations. Existing v0.1 records and contracts retain those exact fields.

Every approved or superseded v0.2 Decision requires `decidedAt`, at least one attributed Decision Justification stated no later than that time, at least one linked Evidence record (directly or through such a Justification), and a contemporaneous assessment of the selected option. Proposed decisions can be recorded before reasoning, evidence or selection is complete. This is a minimum documentation threshold, not a mandate to invent an assessment or certify evidence authenticity. Pending open questions do not automatically prohibit approval: applicable domain rules or authority may impose stricter requirements.

Each question has a stable `questionId`, text, `status` (open/resolved), `raisedBy`, `raisedAt`, optional `assignedTo` and Evidence links. Resolved questions require `resolvedBy`, `resolvedAt` and `resolution`; open questions do not carry closure fields. Resolutions must follow their origin. Question IDs remain present across amendments; reopening is recorded explicitly. An Exception remains a different concept: it records a condition that stops normal completion.

## 3. Validation and continuity

The version-aware validator applies the existing v0.1 record rules, with the version-specific schema set, then checks v0.2 option membership, attribution, timely justification/evidence, selection and question lifecycle. It accepts multiple authors' different assessments of the same option without collapsing them into a single institutional opinion.

In v0.2, supplied amendment events must have top-level field, before and after values. Deliberation-field amendments must have schema-valid values, a consistent sequence and a last value matching the current record. Stable IDs for options and questions cannot be removed by an amendment. Question origin cannot be overwritten. Both current and historical selection/assessment references must target options of the associated Decision. Core status events remain distinct.

A record event chain cannot prove that a prior amendment was supplied, that original contents are authentic, or that a record was not modified outside the chain. Full event replay, creation-state attestations, cryptographic integrity, cross-record-set references, and machine-enforceable substantive constraints are outside this draft. Approval and release authority remain governed by the project's rules.

| Additional error code | Meaning |
| --- | --- |
| DELIB_REQUIRED | Missing required cross-record deliberation material. |
| DELIB_REF | Dangling or wrong-type option, question actor or Evidence reference. |
| DELIB_TARGET | Option assessments attached to an Action rather than a Decision. |
| DELIB_QUESTION | Duplicate question ID or inconsistent question chronology. |
| DELIB_AMENDMENT | Malformed or inconsistent recorded deliberation amendment. |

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

Migration is specified but not automated in this draft: the conversion requires evidence-backed human judgment when historical identities, objective, timing or selection are ambiguous. Do not mutate signed or published source records. Unknown historical values must not be represented as empty lists solely to achieve validation.

## 5. Acceptance and implementation

- Separate v0.2 schemas for all ten existing record concepts plus common definitions and record set.
- A version-aware validator checks original rules and new schema/cross-record invariants.
- A synthetic approved procurement decision captures competing actor-specific assessments, criteria, a trade-off, assumptions, uncertainty and an open question later resolved. A synthetic proposed decision preserves candidate options without approval or selection.
- Positive and negative regression tests cover v0.1 compatibility, missing objective, ambiguous/unknown selections, inconsistent assessment references, missing or late reasoning, question lifecycle and amendment integrity.
- Public repository examples are synthetic; private formation and real implementation decision records stay outside the public repository.

### Local verification

```sh
python tools/gen_v02_schemas.py
python -m unittest discover -s validate
python validate/prudence_validate.py examples/human-approved/procurement-award.json examples/automated/payment-release.json
python validate/prudence_validate_versioned.py examples/v0.2/open-deliberation.json examples/v0.2/procurement-deliberation.json
```

## 6. Governance and remaining decisions

This branch is a development draft only. Follow [GOVERNANCE.md](../GOVERNANCE.md) and [CONTRIBUTING.md](../CONTRIBUTING.md): discuss via issue, verify individual DCO sign-offs for external contributions or recorded authorization for eligible internal contributions, subject to approval of the proposed contribution-policy amendment, submit for maintainer review, allow the required comment period for breaking changes, and obtain written release approval from Signal's authorized representative. This draft does not modify the published v0.1 namespace, release workflow or rights granted under Apache 2.0.

Review topics before release include whether to separate question records from Decision snapshots, whether an additional lightweight profile is appropriate for routine low-impact operations, structured evaluation/constraints, and serving/tagging v0.2 under the canonical namespace. Domain-specific requirements remain extensions and must be validated separately.
