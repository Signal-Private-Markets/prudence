# Changelog

## 0.2 — Decision Deliberation (development draft; not released)

- New version-specific core schemas for objective, criteria, constraints, stable options and selected option, and structured open questions on Decision; attributed assumptions, option assessments and decision logic on Justification.
- Version-aware validator with additional deliberation references, contemporaneous selected-option assessment and evidence requirements for approved/superseded decisions, and supplied deliberation amendment consistency checks.
- Synthetic open and approved examples and regression tests.
- Breaking only for the v0.2 format: legacy alternatives and alternativesRejected are replaced by identified options and attributed assessments. Existing v0.1 schemas and validator remain intact. See [the proposal and migration contract](proposals/decision-deliberation.md).
- Proposed contribution-policy clarification: externally submitted work retains individual DCO sign-off; authorized Signal internal development uses standing authorization and established rights under Adaptive Governance. External contributor rights and Signal release authority are unchanged.
- Pending maintainer review, contribution-policy approval and applicable authorization checks, and Signal release approval. No public release or namespace change.

## 0.1 — public draft (unreleased)

First public draft for implementation and feedback.

- Ten concepts: Mandate, Actor, Authorization, Decision, Evidence, Justification, Action, Result, Exception, Record Event.
- Nine record rules, including retention of unauthorized actions with linked Exceptions, and separation of stated justification from captured evidence.
- One structure for human, semi-automated, and automated actions, with separate execution attempts and observed results.
- JSON Schema for each concept and a record set.
- Structural validator with tests, including a check that every documented error code is exercised and that wrong-typed input is reported rather than causing a failure.
- Two synthetic examples (human-approved contract award; automated payment release with a retry), one invalid example, one extension example.

Credits: architecture and development by Signal Private Markets Infrastructure, Inc.; outside contributions credited to their respective contributors.

Release preparation: clarified Signal ownership and release authority, contributor rights, the open-core commitment and the canonical namespace (https://prudence.signalprivatemarkets.com/open/core/v0.1/). No concept, schema rule or validator behavior changed.

### v0.2 corrective review cycle (development draft)

- Require an approval-time Decision/Justification snapshot, lock critical fields at choice, and preserve original approval/authority through succession.
- Distinguish contemporaneous from retrospective Justifications; require documented comparative assessment or explicit unavailability, timely supporting Evidence, and coherent record events.
- Reject unauthorized attempts unless individually documented as exceptions; validate effective dates, mandate, authorization interval and execution event timestamps.
- Reject duplicate keys and non-finite numbers in the version-aware entrypoint. The original v0.1 CLI and schemas are unchanged.
- Add adversarial/positive regression tests, pull-request CI and manual-only version-isolated release assembly. Preserve v0.1 normative files from the immutable baseline; deploy no draft from a push to main.
- Supplied snapshot consistency is not cryptographic integrity or proof of history completeness.


### v0.2 foundational version continuity and integrity (development draft)

- Introduce a reusable migration adapter registry and explicit 0.1 → 0.2 conversion, preserving original bytes, actor and source provenance, unmapped fields, supplemental documentation and verification of independently anchored migration reports. Block incomplete historical conversion rather than inventing deliberation; validate and checkpoint successful targets.
- Require independently anchored integrity checkpoints for finalized v0.2 institutional records. Commit exact source bytes, records, field hashes and an ordered SHA-256 event chain. Verify same-version continuation against old trusted checkpoints, preserve immutable records and reject unrecorded field changes, omission or reordering of anchored events.
- Add reference CLIs, protocol documentation and regression tests; no modification to original v0.1 schema or validator. Authentication of anchors, signatures, timestamp trust and proof of unrecorded events remain implementation responsibilities.


### v0.2 Adaptive Governance (development draft)

- Replace repeated internal commit or pull-request certifications with standing authorization for qualifying Signal-directed development; documented rights and scope are checked once and on material changes or exceptions. External DCO and unresolved-rights safeguards remain.
- Remove the automatic 14-day public-comment gate for Signal-directed development, including unpublished specification drafts. Consultation for material impacts on external implementers of published versions is proportionate to actual impact. Record architectural decisions and retain independent review, required checks, protected main and separate written official-release approval.
- Allow the authorized sponsor's procedural decision to apply to pending unmerged work with notice in its proposal. Existing contribution rights, Apache 2.0, prior records, and immutable published-version contracts remain unchanged.

- v0.2 development: open Integrity Registry reference profile, including signed checkpoint and migration-report receipts, scoped append/read, transactional lineage continuity and pinned-key offline verification. No schema or legacy validator changes. Independent custody and deployment remain implementation responsibilities.
