"""Transactional reference registry storage and scoped bearer authorization.

The store is append-only through the API and guards UPDATE/DELETE via triggers.
Its operator/OS administrator can still change or delete database files. Retain
signed receipts and independent head witnesses outside this process.
"""
from __future__ import annotations

import hmac
import os
from pathlib import Path
import sqlite3

from record_artifact import canonical, decode, digest
from registry_receipts import (KINDS, REQUEST_FIELDS, key_id, require_digest, require_id,
                               require_subject, request_for, sign_receipt, validate_request,
                               verify_chain, verify_receipt)


class Conflict(ValueError):
    pass


class Missing(ValueError):
    pass


class Forbidden(ValueError):
    pass


DDL = """
CREATE TABLE identity (singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    registry_id TEXT NOT NULL, key_id TEXT NOT NULL);
CREATE TABLE receipts (
    lineage TEXT NOT NULL, sequence INTEGER NOT NULL CHECK(sequence>0),
    kind TEXT NOT NULL, anchor TEXT NOT NULL,
    receipt BLOB NOT NULL,
    PRIMARY KEY(lineage,sequence), UNIQUE(lineage,anchor));
CREATE TRIGGER receipt_no_update BEFORE UPDATE ON receipts BEGIN
    SELECT RAISE(ABORT, 'receipt is append-only'); END;
CREATE TRIGGER receipt_no_delete BEFORE DELETE ON receipts BEGIN
    SELECT RAISE(ABORT, 'receipt is append-only'); END;
CREATE TRIGGER identity_no_update BEFORE UPDATE ON identity BEGIN
    SELECT RAISE(ABORT, 'registry identity is immutable'); END;
CREATE TRIGGER identity_no_delete BEFORE DELETE ON identity BEGIN
    SELECT RAISE(ABORT, 'registry identity is immutable'); END;
"""


def initialize(path, registry_id, public):
    require_id(registry_id)
    path = Path(path)
    # Explicit initialization, never an automatic reset if the file disappears.
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        conn.executescript(DDL)
        conn.execute("INSERT INTO identity VALUES(1, ?, ?)", (registry_id, key_id(public)))


class Registry:
    def __init__(self, path, registry_id, private):
        self.path = Path(path)
        self.id = require_id(registry_id)
        self.private = private
        self.public = private.public_key()
        self.audit()

    def connect(self):
        if not self.path.is_file() or self.path.is_symlink() or self.path.stat().st_mode & 0o077:
            raise ValueError("registry database must already exist and be owner-only; never reinitialize on loss")
        conn = sqlite3.connect(self.path.resolve().as_uri() + "?mode=rw", uri=True, timeout=10)
        try:
            conn.execute("PRAGMA synchronous=FULL")
            identity = conn.execute("SELECT registry_id,key_id FROM identity WHERE singleton=1").fetchone()
            if identity != (self.id, key_id(self.public)):
                raise ValueError("registry identity or signing key differs from initialized database")
            return conn
        except Exception:
            conn.close()
            raise

    def read_row(self, row):
        if row is None:
            raise Missing("no such receipt")
        lineage, sequence, kind, anchor, raw = row
        receipt = decode(raw)
        p = verify_receipt(receipt, self.public, self.id, lineage, kind, anchor=anchor)
        if p["sequence"] != sequence or canonical(receipt) != raw:
            raise ValueError("database row differs from signed canonical receipt")
        return receipt

    def audit(self):
        conn = self.connect()
        try:
            # Detect missing schema protection (not a security boundary against
            # the database administrator) and inconsistent signatures/history.
            triggers = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
            if not {"receipt_no_update","receipt_no_delete","identity_no_update","identity_no_delete"} <= triggers:
                raise ValueError("registry append-only triggers missing")
            rows = conn.execute("SELECT lineage,sequence,kind,anchor,receipt FROM receipts ORDER BY lineage,sequence")
            prior = None
            last_lineage = None
            count = 0
            for row in rows:
                lineage, _, kind, _, _ = row
                if lineage != last_lineage:
                    prior = None
                    last_lineage = lineage
                receipt = self.read_row(row)
                verify_chain([receipt], self.public, self.id, lineage, kind, prior)
                prior = receipt
                count += 1
            return count
        finally:
            conn.close()

    def get(self, lineage, sequence=None):
        require_id(lineage)
        conn = self.connect()
        try:
            if sequence is None:
                row = conn.execute("SELECT lineage,sequence,kind,anchor,receipt FROM receipts "
                                   "WHERE lineage=? ORDER BY sequence DESC LIMIT 1", (lineage,)).fetchone()
            else:
                row = conn.execute("SELECT lineage,sequence,kind,anchor,receipt FROM receipts "
                                   "WHERE lineage=? AND sequence=?", (lineage, sequence)).fetchone()
            return self.read_row(row)
        finally:
            conn.close()

    def append(self, lineage, subject, request):
        require_id(lineage)
        require_subject(subject)
        validate_request(request)
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            # A retry of the same commitment by the same authenticated subject
            # returns the original signed receipt, never creates another entry.
            already = conn.execute("SELECT lineage,sequence,kind,anchor,receipt FROM receipts "
                                   "WHERE lineage=? AND anchor=?", (lineage, request["anchor"])).fetchone()
            if already is not None:
                receipt = self.read_row(already)
                payload = receipt["payload"]
                if payload["submittedBy"] != subject or any(payload[k] != v for k, v in request.items()):
                    raise Conflict("anchor already registered with different lineage commitment or identity")
                conn.commit()
                return receipt, False
            row = conn.execute("SELECT lineage,sequence,kind,anchor,receipt FROM receipts "
                               "WHERE lineage=? ORDER BY sequence DESC LIMIT 1", (lineage,)).fetchone()
            prior = self.read_row(row) if row is not None else None
            if prior and prior["payload"]["artifactKind"] != request["artifactKind"]:
                raise Conflict("artifact kind is immutable within a lineage")
            if request != request_for(request["anchor"], request["artifactKind"], prior):
                raise Conflict("stale, forked or non-contiguous lineage commitment")
            receipt = sign_receipt(self.private, self.id, lineage, subject, request)
            conn.execute("INSERT INTO receipts VALUES(?,?,?,?,?)",
                         (lineage, request["sequence"], request["artifactKind"], request["anchor"], canonical(receipt)))
            conn.commit()
            return receipt, True
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


class Access:
    """Configuration is assigned by registry custodians, not by record writers."""
    def __init__(self, config, registry_id):
        if not isinstance(config, dict) or set(config) != {"registryId", "lineages", "credentials"}:
            raise ValueError("invalid authorization configuration")
        if config["registryId"] != require_id(registry_id):
            raise ValueError("authorization configuration belongs to another registry")
        self.lineages = config["lineages"]
        if not isinstance(self.lineages, dict) or not isinstance(config["credentials"], list):
            raise ValueError("invalid lineage or credential configuration")
        for lineage, kind in self.lineages.items():
            require_id(lineage)
            if not isinstance(kind, str) or kind not in KINDS:
                raise ValueError("invalid configured artifact kind")
        self.credentials = []
        seen = set()
        for entry in config["credentials"]:
            if not isinstance(entry, dict) or set(entry) != {"tokenSha256", "subject", "read", "append"}:
                raise ValueError("invalid credential entry")
            token_hash = require_digest(entry["tokenSha256"])
            require_subject(entry["subject"])
            if token_hash in seen:
                raise ValueError("duplicate credential digest")
            seen.add(token_hash)
            for role in ("read", "append"):
                values = entry[role]
                if (not isinstance(values, list) or any(not isinstance(v, str) or v not in self.lineages for v in values)
                        or len(values) != len(set(values))):
                    raise ValueError("credential scope references unconfigured or duplicate lineage")
            self.credentials.append(entry)

    def authenticate(self, token):
        if not isinstance(token, str) or not 32 <= len(token) <= 256 or not token.isascii():
            return None
        token_hash = digest(token.encode("ascii"))
        match = None
        for entry in self.credentials:
            if hmac.compare_digest(token_hash, entry["tokenSha256"]):
                match = entry
        return match

    def authorize(self, credential, lineage, role, kind=None):
        if credential is None or lineage not in credential[role]:
            raise Forbidden("credential not authorized for lineage")
        allowed_kind = self.lineages[lineage]
        if kind is not None and kind != allowed_kind:
            raise Forbidden("credential not authorized for artifact kind")
        return credential["subject"]
