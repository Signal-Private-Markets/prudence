"""Reference registry contract; synthetic credentials and artifacts only."""
import copy
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from test_v02_continuity import ROOT, EXAMPLE, LEGACY, seal
sys.path.insert(0, str(ROOT / "tools"))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from record_artifact import canonical, digest
from prudence_migrate import migrate
from registry_receipts import request_for, sign_receipt, verify_chain, verify_receipt
from registry_store import Access, Conflict, Registry, initialize
from prudence_registry import (checkpoint_commitment, migration_commitment, verify_commitment,
                               make_server, http_json)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "registry.db"
        self.rid, self.lid, self.other = (str(uuid4()) for _ in range(3))
        self.key = Ed25519PrivateKey.generate()
        self.pub = self.key.public_key()
        initialize(self.path, self.rid, self.pub)
        self.store = Registry(self.path, self.rid, self.key)
        self.a, self.b, self.c = (digest(bytes([i])) for i in range(3))

    def sign(self, anchor, prior=None):
        return sign_receipt(self.key, self.rid, self.lid, "writer", request_for(anchor, "checkpoint", prior))

    def append(self, anchor, prior=None):
        return self.store.append(self.lid, "writer", request_for(anchor, "checkpoint", prior))[0]

    def verify(self, receipt, **kwargs):
        return verify_receipt(receipt, kwargs.get("public", self.pub), kwargs.get("rid", self.rid),
                              kwargs.get("lid", self.lid), kwargs.get("kind", "checkpoint"),
                              kwargs.get("anchor", self.a))

    def test_signed_binding(self):
        r = self.sign(self.a)
        self.assertEqual(self.a, self.verify(r)["anchor"])
        for override in ({"public": Ed25519PrivateKey.generate().public_key()}, {"rid": self.other},
                         {"lid": self.other}, {"kind": "migration-report"}, {"anchor": self.b}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.verify(r, **override)

    def test_tamper_all_fields(self):
        r = self.sign(self.a)
        for field, value in (("anchor", self.b), ("submittedBy", "other"),
                             ("receivedAt", "2026-01-01T00:00:00.000000Z"),
                             ("previousAnchor", self.b), ("sequence", True)):
            altered = copy.deepcopy(r)
            altered["payload"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify(altered)
        r["signature"] = "0" * 128
        with self.assertRaises(ValueError):
            self.verify(r)

    def test_exact_retry(self):
        request = request_for(self.a, "checkpoint")
        first, created = self.store.append(self.lid, "writer", request)
        self.assertTrue(created)
        self.append(self.b, first)
        retry, created = self.store.append(self.lid, "writer", request)
        self.assertFalse(created)
        self.assertEqual(first, retry)
        self.assertEqual(2, self.store.audit())

    def test_fork_and_genesis_reset(self):
        first = self.append(self.a)
        self.append(self.b, first)
        for prior in (None, first):
            with self.assertRaises(Conflict):
                self.append(self.c, prior)

    def test_subject_cannot_claim_retry(self):
        self.append(self.a)
        with self.assertRaises(Conflict):
            self.store.append(self.lid, "other", request_for(self.a, "checkpoint"))

    def test_kind_immutable(self):
        first = self.append(self.a)
        with self.assertRaises(Conflict):
            self.store.append(self.lid, "writer", request_for(self.b, "migration-report", first))

    def test_contiguous_chain_and_rollback(self):
        first, second = self.sign(self.a), None
        second = self.sign(self.b, first)
        third = self.sign(self.c, second)
        self.assertEqual(third, verify_chain([first, second, third], self.pub, self.rid, self.lid, "checkpoint"))
        self.assertEqual(third, verify_chain([third], self.pub, self.rid, self.lid, "checkpoint", second))
        for history in ([first, third], [second, first], [first, first]):
            with self.assertRaises(ValueError):
                verify_chain(history, self.pub, self.rid, self.lid, "checkpoint")
        with self.assertRaisesRegex(ValueError, "retained expected head"):
            verify_commitment(first, request_for(self.a, "checkpoint"), self.pub, self.rid, self.lid, latest=third)

    def test_concurrent_compare_and_swap(self):
        first = self.append(self.a)
        def attempt(anchor):
            try:
                self.append(anchor, first)
                return True
            except Conflict:
                return False
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(attempt, (self.b, self.c)))
        self.assertEqual(1, sum(results))
        self.assertEqual(2, self.store.audit())

    def test_sql_guards_and_reopen(self):
        r = self.append(self.a)
        with sqlite3.connect(self.path) as conn:
            for sql in ("DELETE FROM receipts", "UPDATE receipts SET anchor='bad'", "DELETE FROM identity"):
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute(sql)
        self.assertEqual(r, Registry(self.path, self.rid, self.key).get(self.lid))
        with self.assertRaises(ValueError):
            Registry(self.path, self.rid, Ed25519PrivateKey.generate())
        with self.assertRaises(FileExistsError):
            initialize(self.path, self.rid, self.pub)

    def test_audit_rejects_modified_row(self):
        self.append(self.a)
        with sqlite3.connect(self.path) as conn:
            trigger = conn.execute("SELECT sql FROM sqlite_master WHERE name='receipt_no_update'").fetchone()[0]
            conn.execute("DROP TRIGGER receipt_no_update")
            conn.execute("UPDATE receipts SET anchor=?", (self.b,))
            conn.execute(trigger)
        with self.assertRaises(ValueError):
            Registry(self.path, self.rid, self.key)

    def test_restored_database_is_detected_against_external_head(self):
        first = self.append(self.a)
        backup = Path(self.tmp.name) / "backup.db"
        with sqlite3.connect(self.path) as current, sqlite3.connect(backup) as snapshot:
            current.backup(snapshot)
        second = self.append(self.b, first)
        # A privileged operator can restore a valid older snapshot. Audit alone
        # cannot notice; the independently retained receipt catches the rollback.
        backup.chmod(0o600)
        restored = Registry(backup, self.rid, self.key)
        self.assertEqual(1, restored.audit())
        old = restored.get(self.lid)
        with self.assertRaisesRegex(ValueError, "retained expected head"):
            verify_commitment(old, request_for(self.a, "checkpoint"), self.pub,
                              self.rid, self.lid, latest=second)

    def test_missing_database_fails_closed(self):
        self.path.unlink()
        with self.assertRaises(ValueError):
            Registry(self.path, self.rid, self.key)
        self.assertFalse(self.path.exists())

    def test_checkpoint_receipt_verifies_actual_bytes(self):
        raw = EXAMPLE.read_bytes()
        manifest, anchor = seal(raw)
        req = checkpoint_commitment(raw, manifest, self.pub, self.rid, self.lid)
        receipt = self.store.append(self.lid, "writer", req)[0]
        self.assertEqual(anchor, verify_commitment(receipt, req, self.pub, self.rid, self.lid)["anchor"])
        with self.assertRaises(ValueError):
            checkpoint_commitment(raw + b" ", manifest, self.pub, self.rid, self.lid)
        from prudence_integrity import continuation
        newraw = raw + b" "
        newmanifest = canonical(continuation(newraw, manifest, anchor)) + b"\n"
        with self.assertRaises(ValueError):
            checkpoint_commitment(newraw, newmanifest, self.pub, self.rid, self.lid)
        req2 = checkpoint_commitment(newraw, newmanifest, self.pub, self.rid, self.lid, manifest, receipt)
        r2 = self.store.append(self.lid, "writer", req2)[0]
        self.assertEqual(2, verify_commitment(r2, req2, self.pub, self.rid, self.lid, receipt)["sequence"])

    def test_migration_report_receipt_verified_and_blocked(self):
        source = LEGACY.read_bytes()
        report, _, _ = migrate(source, "0.2", "synthetic-reviewer")
        archive = Path(self.tmp.name) / "archive"
        archive.mkdir()
        (archive / "source.json").write_bytes(source)
        (archive / "migration-report.json").write_bytes(canonical(report))
        req = migration_commitment(archive, self.pub, self.rid, self.other)
        receipt = self.store.append(self.other, "writer", req)[0]
        self.assertEqual("migration-report", verify_commitment(receipt, req, self.pub, self.rid, self.other)["artifactKind"])
        self.assertEqual("blocked", report["status"])
        (archive / "source.json").write_bytes(source + b" ")
        with self.assertRaises(ValueError):
            migration_commitment(archive, self.pub, self.rid, self.other)

    def test_http_scopes_and_commitments(self):
        writer, reader = "A" * 48, "B" * 48  # test-only credentials
        access = Access({"registryId": self.rid, "lineages": {self.lid: "checkpoint", self.other: "migration-report"},
                         "credentials": [{"tokenSha256": digest(writer.encode()), "subject": "writer",
                                          "read": [self.lid], "append": [self.lid]},
                                         {"tokenSha256": digest(reader.encode()), "subject": "reader",
                                          "read": [self.lid], "append": []}]}, self.rid)
        with self.assertRaises(ValueError):
            make_server(self.store, access, "0.0.0.0", 0)
        server = make_server(self.store, access, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        endpoint = f"/v1/lineages/{self.lid}/receipts"
        req = request_for(self.a, "checkpoint")
        for token, expected, body, path in (("C"*48, 401, req, endpoint), (reader, 403, req, endpoint),
                (writer, 403, req, f"/v1/lineages/{self.other}/receipts"),
                (writer, 400, dict(req, records=[]), endpoint),
                (writer, 403, request_for(self.a, "migration-report"), endpoint)):
            with self.subTest(expected=expected), self.assertRaisesRegex(ValueError, f"HTTP {expected}"):
                http_json(url, "POST", path, token, body)
        r = http_json(url, "POST", endpoint, writer, req)
        self.assertEqual("writer", self.verify(r)["submittedBy"])
        self.assertEqual(r, http_json(url, "POST", endpoint, writer, req))
        self.assertEqual(r, http_json(url, "GET", f"/v1/lineages/{self.lid}/head", reader))
        self.assertEqual(r, http_json(url, "GET", endpoint + "/1", reader))
        with self.assertRaisesRegex(ValueError, "HTTP 409"):
            http_json(url, "POST", endpoint, writer, request_for(self.b, "checkpoint"))
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            http_json("http://example.com", "POST", endpoint, writer, req)


if __name__ == "__main__":
    unittest.main()
