#!/usr/bin/env python3
"""Open reference PRUDENCE integrity registry: loopback service and pinned-key client."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from record_artifact import canonical, decode, digest, write_new
from prudence_integrity import continuation, verify
from prudence_migrate import verify_archive
from registry_receipts import (KINDS, MAX_SEQUENCE, key_id, load_receipt, read_private, read_public,
                               receipt_hash, request_for, require_id, validate_request,
                               verify_chain, verify_receipt)
from registry_store import Access, Conflict, Forbidden, Missing, Registry, initialize


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self, *args):
        # No access logging of identifiers, credentials or payloads.
        pass

    def respond(self, status, data):
        raw = canonical(data)
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def route(self, method):
        access = self.server.access
        store = self.server.registry
        headers = self.headers.get_all("Authorization", [])
        token = headers[0][7:] if len(headers) == 1 and headers[0].startswith("Bearer ") else None
        credential = access.authenticate(token)
        if credential is None:
            return 401, {"error": "authentication required"}
        match = re.fullmatch(r"/v1/lineages/([0-9a-f-]+)/(head|receipts(?:/([1-9][0-9]{0,18}))?)", self.path)
        if not match:
            raise Missing("unknown registry route")
        lineage, endpoint, sequence = match.groups()
        require_id(lineage)
        if method == "GET" and (endpoint == "head" or sequence is not None):
            access.authorize(credential, lineage, "read")
            if sequence and int(sequence) > MAX_SEQUENCE:
                raise ValueError("invalid sequence")
            receipt = store.get(lineage, int(sequence) if sequence else None)
            verify_receipt(receipt, store.public, store.id, lineage, access.lineages[lineage])
            return 200, receipt
        if method == "POST" and endpoint == "receipts":
            subject = access.authorize(credential, lineage, "append")
            lengths = self.headers.get_all("Content-Length", [])
            if (self.headers.get_all("Transfer-Encoding") or len(lengths) != 1
                    or not re.fullmatch(r"[0-9]{1,4}", lengths[0])
                    or not 0 < int(lengths[0]) <= 4096
                    or self.headers.get_content_type() != "application/json"):
                raise ValueError("invalid commitment content type or length")
            raw = self.rfile.read(int(lengths[0]))
            if len(raw) != int(lengths[0]):
                raise ValueError("incomplete commitment")
            request = validate_request(decode(raw))
            access.authorize(credential, lineage, "append", request["artifactKind"])
            receipt, created = store.append(lineage, subject, request)
            return (201 if created else 200), receipt
        raise Missing("unknown registry route")

    def dispatch(self, method):
        try:
            status, data = self.route(method)
        except Forbidden:
            status, data = 403, {"error": "scope denied"}
        except Missing:
            status, data = 404, {"error": "not found"}
        except Conflict:
            status, data = 409, {"error": "conflicting lineage commitment"}
        except (ValueError, UnicodeError, RecursionError):
            status, data = 400, {"error": "invalid request or failed integrity check"}
        except Exception:
            status, data = 500, {"error": "registry unavailable"}
        try:
            self.respond(status, data)
        except (OSError, TimeoutError):
            pass

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")


def make_server(registry, access, host="127.0.0.1", port=8765):
    if host != "127.0.0.1":
        raise ValueError("reference server binds IPv4 loopback only; use an authenticated TLS gateway")
    # Fail closed if configured kinds disagree with previously registered history.
    conn = registry.connect()
    try:
        for lineage, kind in conn.execute("SELECT DISTINCT lineage,kind FROM receipts"):
            if access.lineages.get(lineage) != kind:
                raise ValueError("access configuration must retain existing lineage kinds")
    finally:
        conn.close()
    server = ThreadingHTTPServer((host, port), Handler)
    server.registry, server.access = registry, access
    return server


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http_json(base_url, method, path, token, data=None):
    url = urlsplit(base_url)
    if (url.scheme not in ("https", "http") or not url.hostname or url.username is not None
            or url.password is not None or url.query or url.fragment or url.path not in ("", "/")
            or (url.scheme == "http" and url.hostname != "127.0.0.1")):
        raise ValueError("registry URL must use HTTPS or explicit IPv4 loopback HTTP")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", token):
        raise ValueError("set PRUDENCE_REGISTRY_TOKEN to a high-entropy URL-safe bearer credential")
    # Disable environment proxies and redirects, never forward authorization elsewhere.
    opener = build_opener(ProxyHandler({}), NoRedirect())
    request = Request(base_url.rstrip("/") + path, data=canonical(data) if data is not None else None,
                      headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                               "Accept": "application/json"}, method=method)
    try:
        with opener.open(request, timeout=15) as response:
            raw = response.read(65537)
            if len(raw) > 65536 or response.headers.get_content_type() != "application/json":
                raise ValueError("invalid registry response")
            return decode(raw)
    except HTTPError as error:
        raise ValueError(f"registry returned HTTP {error.code}") from None


def checkpoint_commitment(recordset, manifest, public, registry_id, lineage_id,
                          prior_manifest=None, prior_receipt=None):
    anchor = digest(manifest)
    content = verify(recordset, manifest, anchor)
    if (prior_manifest is None) != (prior_receipt is None):
        raise ValueError("a continuation requires both previous checkpoint and signed receipt")
    if prior_receipt is not None:
        prev = verify_receipt(prior_receipt, public, registry_id, lineage_id, "checkpoint",
                              digest(prior_manifest))
        if content != continuation(recordset, prior_manifest, prev["anchor"]):
            raise ValueError("checkpoint is not a valid continuation of the previous commitment")
    elif content["previousAnchor"] is not None:
        raise ValueError("non-genesis checkpoint requires its previous checkpoint and receipt")
    return request_for(anchor, "checkpoint", prior_receipt)


def migration_commitment(directory, public, registry_id, lineage_id, prior_receipt=None):
    anchor = digest((Path(directory) / "migration-report.json").read_bytes())
    verify_archive(directory, anchor)
    if prior_receipt is not None:
        verify_receipt(prior_receipt, public, registry_id, lineage_id, "migration-report")
    return request_for(anchor, "migration-report", prior_receipt)


def verify_commitment(receipt, request, public, registry_id, lineage_id, prior=None, latest=None):
    kind = request["artifactKind"]
    payload = verify_receipt(receipt, public, registry_id, lineage_id, kind, request["anchor"])
    if any(payload[k] != v for k, v in request.items()):
        raise ValueError("signed receipt does not match requested commitment")
    verify_chain([receipt], public, registry_id, lineage_id, kind, prior)
    if latest is not None:
        verify_receipt(latest, public, registry_id, lineage_id, kind)
        if receipt_hash(latest) != receipt_hash(receipt):
            raise ValueError("receipt differs from independently retained expected head")
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    keygen = sub.add_parser("keygen")
    keygen.add_argument("--private-key", required=True)
    keygen.add_argument("--public-key", required=True)
    for name in ("init", "serve", "audit"):
        p = sub.add_parser(name)
        p.add_argument("--db", required=True)
        p.add_argument("--registry-id", required=True)
        p.add_argument("--public-key" if name == "init" else "--private-key", required=True)
        if name == "serve":
            p.add_argument("--access-config", required=True)
            p.add_argument("--port", type=int, default=8765)
    for name in ("register-checkpoint", "verify-checkpoint", "register-migration", "verify-migration",
                 "fetch", "verify-chain"):
        p = sub.add_parser(name)
        p.add_argument("--public-key", required=True)
        p.add_argument("--registry-id", required=True)
        p.add_argument("--lineage-id", required=True)
        if name.endswith("checkpoint"):
            p.add_argument("recordset")
            p.add_argument("checkpoint")
            p.add_argument("--previous-checkpoint")
        if name.endswith("migration"):
            p.add_argument("archive")
        if name.startswith(("register-", "verify-")) and name != "verify-chain":
            p.add_argument("--previous-receipt")
        if name.startswith("register-") or name == "fetch":
            p.add_argument("--url", required=True)
            p.add_argument("--output", required=True)
        if name.startswith("verify-"):
            p.add_argument("--latest-receipt", help="independently retained expected head")
            if name != "verify-chain":
                p.add_argument("--receipt", required=True)
        if name in ("fetch", "verify-chain"):
            p.add_argument("--kind", choices=sorted(KINDS), required=True)
        if name == "fetch":
            p.add_argument("--sequence", type=int)
        if name == "verify-chain":
            p.add_argument("receipts", nargs="+")
            p.add_argument("--known-prior")
    a = parser.parse_args(argv)
    try:
        if a.command == "keygen":
            if Path(a.private_key).resolve() == Path(a.public_key).resolve() or any(
                    os.path.lexists(p) for p in (a.private_key, a.public_key)):
                raise ValueError("use distinct, new key paths")
            key = Ed25519PrivateKey.generate()
            with os.fdopen(os.open(a.private_key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
            write_new(a.public_key, key.public_key().public_bytes(serialization.Encoding.PEM,
                                                                  serialization.PublicFormat.SubjectPublicKeyInfo))
            print(key_id(key.public_key()))
            return 0
        require_id(a.registry_id)
        if a.command == "init":
            initialize(a.db, a.registry_id, read_public(a.public_key))
            return 0
        if a.command in ("serve", "audit"):
            registry = Registry(a.db, a.registry_id, read_private(a.private_key))
            if a.command == "audit":
                print(f"Verified {registry.audit()} stored receipts; external head comparison still required.")
            else:
                access = Access(decode(Path(a.access_config).read_bytes()), a.registry_id)
                with make_server(registry, access, port=a.port) as server:
                    print(f"Reference registry on 127.0.0.1:{server.server_port}", flush=True)
                    server.serve_forever()
            return 0
        require_id(a.lineage_id)
        public = read_public(a.public_key)
        base = f"/v1/lineages/{a.lineage_id}/"
        if a.command == "fetch":
            if a.sequence is not None and not 1 <= a.sequence <= MAX_SEQUENCE:
                raise ValueError("invalid requested sequence")
            receipt = http_json(a.url, "GET", base + ("head" if a.sequence is None else f"receipts/{a.sequence}"),
                                os.getenv("PRUDENCE_REGISTRY_TOKEN"))
            payload = verify_receipt(receipt, public, a.registry_id, a.lineage_id, a.kind)
            if a.sequence is not None and payload["sequence"] != a.sequence:
                raise ValueError("registry returned wrong sequence")
            write_new(a.output, canonical(receipt) + b"\n")
            print("Signature verified; compare against independently retained history/head.")
            return 0
        latest = load_receipt(a.latest_receipt) if getattr(a, "latest_receipt", None) else None
        if a.command == "verify-chain":
            last = verify_chain([load_receipt(p) for p in a.receipts], public, a.registry_id,
                                a.lineage_id, a.kind, load_receipt(a.known_prior) if a.known_prior else None)
            if latest is not None:
                verify_receipt(latest, public, a.registry_id, a.lineage_id, a.kind)
                if receipt_hash(latest) != receipt_hash(last):
                    raise ValueError("chain does not reach independently retained expected head")
            print("Verified receipt chain; " + ("matches retained head." if latest else "latest head not independently established."))
            return 0
        prior = load_receipt(a.previous_receipt) if a.previous_receipt else None
        if a.command.endswith("checkpoint"):
            commitment = checkpoint_commitment(Path(a.recordset).read_bytes(), Path(a.checkpoint).read_bytes(),
                                              public, a.registry_id, a.lineage_id,
                                              Path(a.previous_checkpoint).read_bytes() if a.previous_checkpoint else None,
                                              prior)
        else:
            commitment = migration_commitment(a.archive, public, a.registry_id, a.lineage_id, prior)
        if a.command.startswith("register-"):
            if os.path.lexists(a.output):
                raise ValueError("receipt output already exists")
            receipt = http_json(a.url, "POST", base + "receipts", os.getenv("PRUDENCE_REGISTRY_TOKEN"), commitment)
            verify_commitment(receipt, commitment, public, a.registry_id, a.lineage_id, prior)
            write_new(a.output, canonical(receipt) + b"\n")
        else:
            verify_commitment(load_receipt(a.receipt), commitment, public, a.registry_id, a.lineage_id, prior, latest)
        print("Verified anchored artifact; " + ("matches retained head." if latest else "freshness requires independent head comparison."))
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        print(f"Registry operation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
