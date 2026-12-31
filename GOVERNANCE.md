# Adaptive Governance

PRUDENCE governs the continuity of consequential decisions. Its own development follows the same principle: preserve authority, evidence, accountability and history; make review proportionate to impact rather than multiply approvals.

## Authority and continuity

- **Signal Private Markets Infrastructure, Inc.** is the project sponsor, architect and developer; it owns its original PRUDENCE material and project name and retains final authority over the canonical public core, project governance and official releases. Signal appoints maintainers to review, administer and prepare releases; authorized officers direct internal development.
- The canonical public core and accepted contributions remain under Apache 2.0. Published licenses continue independently of Signal. Outside contributors retain ownership unless separately agreed; implementers may build commercial or proprietary implementations consistent with the license.
- If Signal permanently withdraws or ceases operating, project administration may pass to a continuity maintainer under arrangements made by Signal. Any transfer of release authority is publicly documented; it does not revoke published licenses, transfer third-party copyright or open proprietary assets.

## Review proportional to impact

| Change | Required review |
| --- | --- |
| Routine — documentation, examples, minor corrections | Concise PR description and applicable checks; lightweight maintainer review as required by repository protections. |
| Technical — compatible validator, implementation or workflow improvements | Relevant tests and technical review of the affected behavior. |
| Architectural — schema semantics, record rules, version migration or integrity requirements, breaking changes | Document the choice, alternatives/impact and compatibility or migration plan; independent maintainer technical and architectural review; passing regression checks. |
| Strategic — governance, license, project ownership, official releases | Recorded approval by an authorized Signal representative, with any applicable technical or rights review. |

A PR may itself be the change record; use an issue or design proposal when discussion or architectural impact warrants it. Classify consequential changes in the PR or issue text; a separate label is not a merge gate. Preserve the rationale, scope, review results and material amendments in the PR or linked PRUDENCE decision record. Do not duplicate records merely for procedure.

## Development and consultation

- Authorized internal (including eligible AI-assisted) development proceeds under standing authorization in [CONTRIBUTING.md](CONTRIBUTING.md). No repeated founder sign-off or per-PR rights certification is required where scope and rights are already established. External contributions retain DCO; unresolved rights are an exception to resolve before merge.
- **Signal-directed development, including changes to unpublished specification drafts, has no mandatory public-comment waiting period.** Once applicable tests, review and rights checks are complete, an authorized maintainer may merge. Publish material changes in the proposal/changelog and keep feedback welcome.
- For a change that would materially affect known external implementers of a published version, the maintainer determines and records the appropriate notice, migration assistance and, where beneficial, consultation period based on actual impact. No fixed period applies automatically, and urgent security or corrective changes can proceed with a documented rationale. Published contracts are never silently modified.
- All repository protections remain operative. No procedural amendment bypasses required checks, approvals or conversation resolution, and no one approves their own work in lieu of required independent review.

## Policy amendments

An authorized Signal representative may adopt procedural amendments through a written decision recorded in the project history or PR. The decision identifies the scope and effective date. An explicitly authorized procedural amendment may apply to pending, unmerged work, with notice in the affected proposal; prior records are retained. It cannot waive external DCO, confer missing IP rights, revoke existing licenses or authorize changes beyond Signal's authority.

## Official releases

A release is distinct from merging a development draft. The maintainer identifies the version, material changes and verified results; an authorized Signal representative approves publication in writing. Only then may the authorized release tag be created and the canonical version published through controlled release infrastructure. Versions use `MAJOR.MINOR`; while major is 0, releases may contain documented breaking changes. Published versions are immutable and superseded versions remain available. Each record set declares its version.

Implementers may accurately identify the version they implement. No endorsement or certification by Signal may be claimed without a separate written agreement.
