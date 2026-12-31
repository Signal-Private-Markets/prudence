# PRUDENCE™ v0.1

**Public draft for implementation and feedback.**

PRUDENCE™: architecture and development by Signal Private Markets Infrastructure, Inc. Signal owns its original PRUDENCE material and directs the project. Outside contributions remain owned by their respective copyright holders unless separately agreed.

PRUDENCE is a shared foundation for recording consequential decisions and the actions taken under them, so that their purpose, authority, evidence, reasoning, actions, and outcomes remain intelligible as people, systems, and institutions change.

It applies the same structure whether an action is carried out by a person, by a person assisted by a system, or by a system acting alone: **actor, decision, authorization, action**, with each attempt and its observed result recorded separately.

## What v0.1 contains

| Path | Contents |
| --- | --- |
| `concepts.md` | The ten concepts and the record rules |
| `schema/` | JSON Schema (draft 2020-12) for each concept and for a record set |
| `validate/` | A runnable structural validator and its tests |
| `examples/human-approved/` | A procurement committee awards a contract; an officer executes it |
| `examples/automated/` | A system releases a payment under standing authority; the first attempt fails and is retried |
| `examples/invalid/` | One deliberately invalid record set and the error it produces |
| `examples/extension/` | The human-approved example with a domain extension attached |
| `extending.md` | How domain requirements attach without changing the core |
| `LIMITATIONS.md` | What the validator checks, what it does not, and open questions |
| `GOVERNANCE.md` | How changes are proposed, reviewed, and approved |
| `tools/` | Scripts that regenerate the schemas and examples |
| `namespace.json` | The canonical namespace, the single place it is set |

Start with `QUICKSTART.md`.

## Community participation

Participation in official PRUDENCE project spaces is governed by the [Code of Conduct](CODE_OF_CONDUCT.md). It includes a structured reporting and review process. Send concerns privately to admin@signalprivatemarkets.com. See [CONTRIBUTING.md](CONTRIBUTING.md) for standing authorization of eligible Signal-directed work and external DCO requirements, and [GOVERNANCE.md](GOVERNANCE.md) for Adaptive Governance, risk-proportionate review and separate release authority.

## The release test

An outside developer can represent a consequential decision, connect it to an authorized action, and validate the resulting record without anyone's permission or infrastructure.

## What validation means

The validator checks structure: required fields, valid references, permitted status transitions, the record rules, and the consistency of the supplied Record Event sequence. A valid record set is well-formed and internally consistent. Validity does not establish that evidence is authentic, that an authorization was validly granted, or that a decision was sound.

The specification describes records. Implementers provide enforcement. Recording an authorization does not itself authorize an action.

## Implementation and endorsement

Anyone may implement PRUDENCE, including commercially, under the Apache License 2.0, and may state accurately which version they implement. Implementation does not imply endorsement or certification by Signal or by any other party.

## Ownership and attribution

PRUDENCE™: architecture and development by Signal Private Markets Infrastructure, Inc. Signal owns its original PRUDENCE material and directs the project. Outside contributions remain owned by their respective copyright holders unless separately agreed. See `NOTICE`.

## Commitments to participants

Signal commits to keeping the canonical public PRUDENCE core and accepted contributions under Apache 2.0. Published Apache rights continue independently of Signal. This project commitment does not require other implementers to publish proprietary extensions or derivatives.

Contributors retain ownership of their contributions unless they separately agree otherwise. Accepted contributions are available to everyone under Apache 2.0, including for commercial use. DCO sign-off certifies the right to contribute; it does not transfer copyright. Attribution is provided, but contributions create no automatic entitlement to payment, equity, royalties, or revenue participation. Paid work or revenue participation requires a separate agreement.

## Signal enterprise implementations

[Signal](https://signalprivatemarkets.com) provides enterprise capabilities for governed implementation, domain-specific ontologies, specialized intelligence, and integrations. These commercial capabilities are separate from the public foundation. Other organizations may independently implement PRUDENCE without using Signal.

## Canonical namespace

`https://prudence.signalprivatemarkets.com/open/core/v0.1/`

Schema identifiers are permanent: published identifiers are never moved or reused, and they remain stable if repository hosting changes. The `open/core` path holds the public core; any future public profiles or extensions receive their own paths. The validator loads schemas locally and does not require network access to the namespace. Hosting of the schema identifiers is not required for local validation; until files are served at those paths, identifiers may not resolve.

## License

Apache License 2.0. See `LICENSE`.

## Development draft: v0.2 Decision Deliberation

The [Decision Deliberation Proposal](proposals/decision-deliberation.md) defines the versioned successor draft. The original v0.1 schemas and CLI remain unchanged. For local development use `python validate/prudence_validate_versioned.py FILE` to validate an explicitly declared v0.1 or v0.2 record set. Draft schemas are in `schema/v0.2/`; examples are in `examples/v0.2/`. This is not a released specification.

The corrected draft locks the approval snapshot and contemporaneous reasoning, checks time-bound authority, succession and attempt-specific exceptions, and distinguishes retrospective reasoning. The version-aware CLI rejects ambiguous/non-finite JSON; the original v0.1 CLI is unchanged. Publication is manual and version-isolated; no development push triggers deployment. See the proposal for limitations and release gates.


### Version continuity and finalized integrity

The v0.2 draft requires **independently anchored integrity checkpoints for finalized institutional record sets**. The core validator still validates drafts and legacy data structurally. The new reference tools seal/verify exact record bytes, verify append-only event continuity, and produce reproducible, attributable migration archives with source retention. An independently trusted anchor store is an institutional implementation responsibility; hashes alone are not signatures or proof of authenticity or complete history.

See [PRUDENCE version continuity and finalized integrity](proposals/continuity.md) for the protocol, migration adapter and command-line examples.

### Open Integrity Registry (v0.2 draft)

The [open registry reference profile](proposals/integrity-registry.md) implements digest-only, Ed25519-signed checkpoint and migration-report receipts, scoped registration, transactional lineage continuity and portable offline verification. Install the optional service/test dependencies with `python -m pip install -r requirements-registry.txt`. The legacy validator dependency set remains unchanged. Registry use is provider-neutral; the reference process is loopback-only, not production infrastructure. Independently managed keys and retained head witnesses remain necessary for institutional trust.
