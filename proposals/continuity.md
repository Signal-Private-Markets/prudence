# PRUDENCE v0.2 — Version continuity and finalized integrity

**Status:** Development draft for review; not a released specification.
**Classification:** Normative finalization and migration requirements for the v0.2 draft; original v0.1 contracts unchanged.

## 1. Two distinct guarantees

Structural validation establishes internally consistent records under their declared version. An institutional record set is **finalized** under v0.2 only when the matching integrity checkpoint has been independently anchored and verified. This requirement applies to finalized institutional records, including migration targets, not just installations choosing an extension. Working drafts can be structurally validated before finalization, including drafts containing pending or approved Decisions. Decision approval is not the same as record-set finalization.

The checkpoint is separate from the record set: a digest contained exclusively in the same mutable document cannot establish that the document has remained unchanged. No new fields or trust assumptions are added to v0.1 schemas. Existing v0.1 records can remain valid legacy records and optionally be sealed before migration or archival.

## 2. Finalization protocol

1. Run the version-aware validator against the exact record-set bytes. Do not publish confidential institutional records or their checkpoints by default.
2. An authorized checkpoint operator seals a new lineage, or advances an existing lineage from its prior verified checkpoint. Never silently begin a new lineage to conceal modification, omission or truncation of an existing one.
3. Store the checkpoint and record set together; independently retain the returned checkpoint SHA-256 digest in a protected, authenticated audit store under institutional control (for example, an access-controlled append-only audit log or independently signed attestation). The implementation must establish the identity and authority of the operator and the provenance of that anchor. Do not treat a hash delivered by the same untrusted source as independently trusted.
4. Verify the record set against the independently obtained anchor before relying on it as finalized. Verify every claimed continuation using the former trusted anchor and checkpoint. Retain previous checkpoints and the corresponding record-set snapshots. A successful local seal alone is not institutional finalization.

### Commands

Install the existing dependency first: `python -m pip install -r requirements.txt`.

```sh
python validate/prudence_validate_versioned.py recordset.json
python tools/prudence_integrity.py seal recordset.json checkpoint.json
# Record the returned digest in an independently controlled audit store.
python tools/prudence_integrity.py verify recordset.json checkpoint.json --anchor TRUSTED_DIGEST

# After new RecordEvents are appended (and applicable record snapshots updated):
python tools/prudence_integrity.py advance updated.json checkpoint-next.json \
  --previous checkpoint.json --previous-anchor TRUSTED_DIGEST
# Independently retain the new digest and verify both checkpoints.
python tools/prudence_integrity.py verify updated.json checkpoint-next.json \
  --anchor TRUSTED_NEXT_DIGEST --previous checkpoint.json --previous-anchor TRUSTED_DIGEST
```

Replace each symbolic digest with the corresponding 64-character SHA-256 hex value obtained from the trusted audit store. The CLI never writes over an existing checkpoint. A missing/mismatching anchor, changed source bytes, inconsistent structural record, or failed lineage check is an error. A change of JSON whitespace changes the full-file commitment; reformat only as a new checkpoint that verifies the prior history.

### Checkpoint format `prudence-integrity/1`

- `recordsetVersion`: declared PRUDENCE version.
- `recordsetSha256`: SHA-256 of the complete original UTF-8 file bytes.
- `previousAnchor`: independently verified preceding checkpoint digest (null for a new lineage).
- `records`: commitment for each record's ID, type, canonical contents and every individual field, and each Action's attempt ID, start-time hash and status.
- `events`: ordered commitments to each RecordEvent's ID and subject and its cumulative chain hash, in record-array order.
- `eventHead`: last event commitment, or genesis commitment if none exist.

Hashes are lowercase hex SHA-256. Canonical profile 1 uses sorted object keys by Unicode code point, no insignificant whitespace, JSON ASCII escaping (Python standard JSON string escape encoding, including lower-case Unicode escapes and surrogate pairs for supplementary characters), unmodified valid JSON numeric tokens, and unchanged array order. It rejects duplicate keys and nonfinite numbers. This deliberately preserves numeric lexemes rather than rounding precision and is **not** RFC 8785/JCS. A record or field commitment hashes its canonical bytes. The chain begins at SHA-256 of ASCII `PRUDENCE:event-chain:v1:genesis`; each following hash is SHA-256 of ASCII `PRUDENCE:event-chain:v1`, a single zero byte, the previous 32 raw digest bytes, then that event's canonical bytes. The independently retained anchor hashes the complete checkpoint file bytes.

A same-version continuation requires the exact old ordered event prefix, all prior record identities and types, unchanged immutable v0.2 records, and newly appended events for changes to existing Decision/Action snapshots. An amended field's before-value must match the preceding commitment and its final value the new snapshot; status-related approval/successor and attempt bookkeeping remains subject to the version-specific validator. A continuation can add new records/events and legitimately update mutable snapshots. Previously committed execution attempt IDs, start times and terminal outcomes are retained. Even a round-trip amendment returning to the same snapshot must start at the previous committed field value. Existing event order is not chronological proof and a checkpoint does not authenticate the underlying evidence.

**Trust boundary:** This detects modification of anchored records and omission/reordering of anchored events, subject to SHA-256 and a separately trusted anchor. It cannot prove that events were recorded in the first place, that claims or evidence are true, that timestamps are trusted, or that an actor authorized a change. A party controlling both the records and the independent anchor store can rewrite them. The core defines the commitment and verification protocol; signatures, trusted timestamping, key management, access controls and independent anchor storage are institution/implementation responsibilities. The reference CLI does not generate digital signatures or operate an anchor store.

## 3. Version migration protocol

Migration is an explicit, attributable transition between versions. A record set is never silently relabeled. Originals are preserved byte-for-byte; the new record set validates under the target version, has a separate target checkpoint, and is linked to the source by an independently anchored migration report. A migration is not a new substantive Decision, a contemporaneous approval, or evidence that missing historical facts were known.

The migration engine registers explicit source/target version adapters. The first adapter is 0.1 → 0.2; future 0.2 → 0.3 and subsequent adapters must preserve the same archive contract, verify the finalized source checkpoint, and add their own documented transformations. No future-version semantics are presumed by the current adapter. A migration starts a new version lineage linked through the verified migration archive, not by pretending changed-schema record events are byte-identical.

### Commands

```sh
python tools/prudence_migrate.py legacy.json --to 0.2 --actor "Responsible actor" --output migration-01
# Add actual source-supported fields if the report identifies gaps:
python tools/prudence_migrate.py legacy.json --to 0.2 --actor "Responsible actor" \
  --supplement historical-supplement.json --output migration-02
python tools/prudence_migrate.py verify migration-02 --anchor TRUSTED_MIGRATION_REPORT_DIGEST
```

The output directory must not exist. Each archive contains the exact `source.json`, any exact `supplement.json`, any verified `source-checkpoint.json`, and the `migration-report.json` with versions, source digest, responsible actor (self-reported), recording time (local system clock, not certified), source checkpoint anchor if available, option mapping, archived field paths, source references for supplements, and gaps. Only a successful target validation emits `migrated.json` and `target-checkpoint.json`; the report binds both digests. Independently retain the report and target-checkpoint anchors. Report verification checks the trusted digest and re-runs the registered transformation, verifying the archived source, supplements and output/checkpoint. A blocked report can itself be verified but contains no purported v0.2 target. Exit codes for migration: 0 migrated, 1 blocked, 2 invalid input or configuration. A later attempt creates a new archive; it does not overwrite the earlier one.

A supplement is explicitly bound to the SHA-256 of the exact source bytes:

```json
{
  "sourceSha256": "REPLACE_WITH_EXACT_SOURCE_SHA256",
  "records": {
    "DEC-EXAMPLE": {
      "sourceRef": "reference to actual historical documentation",
      "fields": {
        "objective": "An objective recorded in the source documentation",
        "criteria": ["A documented criterion"],
        "constraints": ["A documented constraint"],
        "openQuestions": []
      }
    }
  }
}
```

The sample field values are illustrative placeholders, not permission to infer facts. Supplement fields may only add supported absent fields; the converter will not overwrite original timestamps, statements, attribution, existing decision fields or mechanically mapped alternatives. It maps documented alternatives to stable decision-local `opt-001`, `opt-002`, etc. and retains the original chosen flags in the source archive. Ambiguous or conflicting historical choices are blocked. Narrative rejections remain in the archive; converting those into assessments requires source-supported additions. For approved Decisions, approval-time snapshots and actor-attributed assessments must be supplied from actual historical documentation if missing; never manufacture them from the present state. Historical amendments not representable under v0.2, ambiguous options, missing events, and incompatible authority histories are flagged for review; the original remains available. A source reference records the operator's assertion, not an independent authentication of the underlying document.

For a v0.1 source that already has an integrity checkpoint, supply `--source-checkpoint FILE --source-anchor TRUSTED_DIGEST`; the source is verified before transformation and its checkpoint is archived. A future migration FROM finalized v0.2 requires that source checkpoint and separate trusted anchor. Existing v0.1 records without adequate information remain v0.1; their integrity may still be anchored. No mass conversion of historical records is required.

## 4. Release acceptance

- Original v0.1 validator, schemas and artifacts remain unchanged.
- Both a successful evidence-supported migration and a blocked incomplete migration are tested. An archive can be verified and cannot silently replace originals.
- Finalization detects modification, re-sealing against the wrong anchor, precision-sensitive numerical changes, event omission/reordering, and unrecorded snapshot edits. Appended evidence and legitimate amendments are accepted.
- An institution must provide and protect the independent anchor store and operator role before claiming operational finalization. Neither a GitHub development approval nor a generated checkpoint alone proves real-world authority.
