# Changelog

## 0.2 — Decision Deliberation (development draft; not released)

- New version-specific core schemas for objective, criteria, constraints, stable options and selected option, and structured open questions on Decision; attributed assumptions, option assessments and decision logic on Justification.
- Version-aware validator with additional deliberation references, contemporaneous selected-option assessment and evidence requirements for approved/superseded decisions, and supplied deliberation amendment consistency checks.
- Synthetic open and approved examples and regression tests.
- Breaking only for the v0.2 format: legacy alternatives and alternativesRejected are replaced by identified options and attributed assessments. Existing v0.1 schemas and validator remain intact. See [the proposal and migration contract](proposals/decision-deliberation.md).
- Proposed contribution-policy clarification: externally submitted work retains individual DCO sign-off; authorized Signal internal development uses recorded pull-request-level authorization and rights confirmation. External contributor rights and Signal release authority are unchanged.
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
