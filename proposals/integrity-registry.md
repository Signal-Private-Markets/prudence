# PRUDENCE Integrity Registry — open reference profile (v0.2 draft)

**Status:** Proposed, included in the v0.2 development branch. Registration does not require Signal, any particular provider, or an internet service. Core schemas and v0.1 behavior remain unchanged.

## Purpose and trust boundary

A checkpoint is a SHA-256 commitment to exact record-set bytes, ordered events and record snapshots. A registry accepts the checkpoint's digest, not the underlying institutional record. The signed receipt makes a specific previously recorded commitment independently verifiable. The registry cannot infer whether evidence is true, authority lawful, decisions sound, or history complete before its first independently witnessed checkpoint.

Use a registry controlled independently of record authors, with independently pinned verification keys and independently retained receipts/head commitments. A signature alone does not guarantee an honest registry operator, trusted timestamp, global completeness, latest head, or resistance to key compromise. An operator can delete or restore SQLite files or sign competing histories with its key. Compare retained, independently witnessed heads before trusting a continuation; preserve old receipts and investigate mismatches, never silently restart a lineage. This implementation is not a public transparency log, distributed consensus system, or qualified timestamp authority.

## Wire protocol: prudence-registry-receipt/1

All requests are UTF-8 JSON with exactly these fields:

| Field | Rule |
|---|---|
| artifactKind | checkpoint or migration-report; fixed for a lineage |
| sequence | Integer 1 through 2^63−1; contiguous |
| anchor | Lowercase 64-character SHA-256 hex of exact checkpoint or migration report bytes |
| previousAnchor | null for genesis, otherwise previous receipt's anchor |
| previousReceiptSha256 | null for genesis, otherwise SHA-256 of canonical previous receipt envelope |

Registry and lineage identifiers are canonical lowercase random UUIDv4 identifiers unrelated to confidential business names. Assign independently; never reuse. The server authenticates a bearer credential, verifies scope and binds its configured opaque subject to the receipt. The receipt is an object with exactly `payload` and `signature`. The payload contains the five request fields plus `profile` (prudence-registry-receipt/1), `registryId`, `lineageId`, `submittedBy` (opaque subject), `receivedAt` (UTC with six fractional digits and Z; registry's clock assertion), and `keyId` (SHA-256 of raw 32-byte Ed25519 public key). The signature is lowercase hex of the 64-byte Ed25519 signature over the ASCII bytes `PRUDENCE:registry-receipt:v1` followed by a single zero byte and the canonical payload. Canonical JSON sorts object keys lexicographically, escapes non-ASCII characters as Python JSON ASCII escapes, uses comma/colon separators with no whitespace, and encodes integers as decimal digits. All valid receipt strings are ASCII and no floating-point numbers are allowed. Receipt chain hashing uses the same canonical envelope without newline; artifact hashing uses exact file bytes including whitespace. This is the PRUDENCE profile, not JCS.

### Endpoints

All paths below begin `/v1/lineages/{lineageId}`.

- POST `/receipts`: authenticated append, identical retry by the same subject returns original receipt (200), new commitment returns 201. Invalid shape 400; unauthorized 401/403; stale/noncontiguous/forked commitment or conflicting anchor 409.
- GET `/head` or `/receipts/{sequence}`: authorized read, signed receipt (200), missing 404.
- Only scoped access; no discovery/listing of other lineages. Exact JSON fields, body limit 4096 bytes. No raw manifests, evidence, decisions, personal data or free text. Even digests, sequence, timestamps and access metadata can be sensitive; restrict access.

SQLite transactions serialize competing appends and require the current exact predecessor. SQL guards prevent ordinary update/delete; they are not immutable storage against administrators. Startup audit verifies stored signatures and chains. One fixed key per registry identity for this profile; key replacement is not supported in place. See recovery below.

## Reference quickstart (local exercise)

Requires Python 3.11 or 3.12 and `python -m pip install -r requirements-registry.txt`. Existing v0.1 validator dependencies and commands are unaffected. Generate distinct random UUIDv4 values for REGISTRY and LINEAGE, and a cryptographically random URL-safe token of at least 32 random bytes (e.g. Python secrets.token_urlsafe(32)). Keep the token and private key outside Git. Publish the public key and registry/lineage assignment through a separately authenticated channel, not the registry endpoint alone.

```sh
python tools/prudence_registry.py keygen --private-key key.pem --public-key public.pem
python tools/prudence_registry.py init --db registry.db --registry-id "$REGISTRY" --public-key public.pem
```

Create an independently managed access configuration with the following shape (substitute random IDs and the lowercase SHA-256 of the token's ASCII bytes, not the token itself). Restrict access to this file. Production should use managed identity, not static shared credentials.

```json
{"registryId":"REGISTRY","lineages":{"LINEAGE":"checkpoint"},"credentials":[{"tokenSha256":"TOKEN_SHA256","subject":"writer-opaque-01","read":["LINEAGE"],"append":["LINEAGE"]}]}
```

```sh
python tools/prudence_registry.py serve --db registry.db --registry-id "$REGISTRY" --private-key key.pem --access-config access.json
```

In a different shell, set PRUDENCE_REGISTRY_TOKEN securely and use the independently pinned public key. Example only: use synthetic records. For real finalized decisions, separate author and custodian.

```sh
python tools/prudence_integrity.py seal examples/v0.2/procurement-deliberation.json checkpoint.json
python tools/prudence_registry.py register-checkpoint examples/v0.2/procurement-deliberation.json checkpoint.json --url http://127.0.0.1:8765 --registry-id "$REGISTRY" --lineage-id "$LINEAGE" --public-key public.pem --output receipt.json
python tools/prudence_registry.py verify-checkpoint examples/v0.2/procurement-deliberation.json checkpoint.json --receipt receipt.json --registry-id "$REGISTRY" --lineage-id "$LINEAGE" --public-key public.pem
```

For each later checkpoint, use the continuity tool's advance command and pass both `--previous-checkpoint` and `--previous-receipt` to registration and verification. The client verifies the exact local record set, previous signed anchor and semantic/event continuity before submitting. The registry itself checks only the chain of commitments, not the confidential artifact. A separate migration-report lineage can use register-migration / verify-migration with the archive directory; verified blocked reports are not successful migrations and receipts do not by themselves establish the source's prior independent anchoring. Pin source and target checkpoint receipts separately when applicable.

Use fetch with --kind checkpoint (or migration-report) to retrieve a signed head or --sequence N. Verify consecutive receipts offline using verify-chain, optionally --known-prior for a retained signed receipt. Supply --latest-receipt to verification with a known independently retained expected head; an older valid signature alone is not evidence of freshness. Signed receipts are portable; the registry need not be online for verification. Retain receipts in a separate trust domain before treating finalization as independently witnessed.

## Deployment and operation

This is a deliberately small Apache-licensed **reference** service, bound only to IPv4 loopback. Its local PEM key, static bearer config and SQLite database are for integration testing, not a hardened institutional service. Use TLS, managed identities, scoped authorization, independent security administration, isolated signer, immutable backup and separately administered write-once receipt witnesses for operational deployment. Keep full records and evidence with the organization authorized to hold them. Restrict and monitor the commitment metadata. For each registry, assign an owner, independent key custodian, receipt-witness custodian and incident/recovery authority; avoid giving the author control over the signer and witness. Record operator, key fingerprint, lineage inception, configuration changes and incident outcomes without per-decision governance approvals.

For recovery, stop appends if signatures, integrity audit, or independent head comparisons fail. Reconstruct verified history from secured backups and receipts; compare to the latest independently retained witnesses. Never issue genesis again for an existing lineage. Lost/compromised keys require a new registry identity and externally documented succession linking the old verified head to the new identity, retaining the old pinned public key and revocation/incident information. Automated key rotation, external timestamping, cross-witness gossip, immutable storage deployment, distributed availability, and formal security assurance are outside this reference implementation. A production design must explicitly resolve them before reliance.

This protocol adds interoperability, not centralized governance. Any organization may operate or choose its own compatible registry, retain its own keys, and verify its own receipts independently of Signal.
