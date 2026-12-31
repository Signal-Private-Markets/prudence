"""PRUDENCE Integrity Registry receipt protocol v1 (Ed25519 + SHA-256)."""
from __future__ import annotations

import datetime as dt
import re
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from record_artifact import canonical, decode, digest

PROFILE = "prudence-registry-receipt/1"
DOMAIN = b"PRUDENCE:registry-receipt:v1\x00"
KINDS = frozenset(("checkpoint", "migration-report"))
HEX = re.compile(r"^[0-9a-f]{64}$")
SIGNATURE = re.compile(r"^[0-9a-f]{128}$")
SUBJECT = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
PAYLOAD_FIELDS = frozenset(("profile", "registryId", "lineageId", "artifactKind", "sequence",
                            "anchor", "previousAnchor", "previousReceiptSha256",
                            "submittedBy", "receivedAt", "keyId"))
REQUEST_FIELDS = frozenset(("artifactKind", "sequence", "anchor", "previousAnchor",
                            "previousReceiptSha256"))
MAX_SEQUENCE = 2**63 - 1


def require_id(value):
    """Opaque canonical UUIDv4; do not use business identifiers as lineage IDs."""
    if not isinstance(value, str):
        raise ValueError("expected opaque UUIDv4")
    try:
        parsed = uuid.UUID(value)
    except ValueError as error:
        raise ValueError("expected opaque UUIDv4") from error
    if str(parsed) != value or parsed.version != 4:
        raise ValueError("expected canonical lowercase UUIDv4")
    return value


def require_digest(value):
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise ValueError("expected lowercase SHA-256 digest")
    return value


def require_subject(value):
    if not isinstance(value, str) or not SUBJECT.fullmatch(value):
        raise ValueError("expected opaque credential subject")
    return value


def validate_request(request):
    if not isinstance(request, dict) or set(request) != REQUEST_FIELDS:
        raise ValueError("request must contain exactly the registry commitment fields")
    if not isinstance(request["artifactKind"], str) or request["artifactKind"] not in KINDS:
        raise ValueError("unsupported artifact kind")
    sequence = request["sequence"]
    if type(sequence) is not int or not 1 <= sequence <= MAX_SEQUENCE:
        raise ValueError("sequence must be a positive signed 64-bit integer")
    require_digest(request["anchor"])
    previous = request["previousAnchor"]
    prior_receipt = request["previousReceiptSha256"]
    if sequence == 1:
        if previous is not None or prior_receipt is not None:
            raise ValueError("genesis must not claim a predecessor")
    else:
        require_digest(previous)
        require_digest(prior_receipt)
        if previous == request["anchor"]:
            raise ValueError("continuation may not repeat its predecessor anchor")
    return request


def key_id(key: Ed25519PublicKey):
    return digest(key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def read_public(path):
    key = serialization.load_pem_public_key(Path(path).read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("expected Ed25519 public key")
    return key


def read_private(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError("private key must be a regular non-symlink with owner-only permissions")
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("expected Ed25519 private key")
    return key


def sign_receipt(private, registry_id, lineage_id, subject, request, received_at=None):
    validate_request(request)
    require_id(registry_id)
    require_id(lineage_id)
    require_subject(subject)
    payload = {"profile": PROFILE, "registryId": registry_id, "lineageId": lineage_id,
               "submittedBy": subject, "receivedAt": received_at or
               dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z"),
               "keyId": key_id(private.public_key()), **request}
    signature = private.sign(DOMAIN + canonical(payload)).hex()
    receipt = {"payload": payload, "signature": signature}
    verify_receipt(receipt, private.public_key(), registry_id, lineage_id, request["artifactKind"])
    return receipt


def verify_receipt(receipt, public, registry_id, lineage_id, artifact_kind, anchor=None):
    """Verify using independently pinned key, registry, lineage and artifact kind."""
    require_id(registry_id)
    require_id(lineage_id)
    if not isinstance(artifact_kind, str) or artifact_kind not in KINDS:
        raise ValueError("unsupported expected artifact kind")
    if not isinstance(receipt, dict) or set(receipt) != {"payload", "signature"}:
        raise ValueError("invalid receipt envelope")
    payload = receipt["payload"]
    signature = receipt["signature"]
    if not isinstance(payload, dict) or set(payload) != PAYLOAD_FIELDS or payload.get("profile") != PROFILE:
        raise ValueError("invalid receipt payload or profile")
    validate_request({k: payload[k] for k in REQUEST_FIELDS})
    if (payload["registryId"] != registry_id or payload["lineageId"] != lineage_id
            or payload["artifactKind"] != artifact_kind):
        raise ValueError("receipt does not match expected registry, lineage and kind")
    if payload["keyId"] != key_id(public):
        raise ValueError("receipt signing key does not match pinned public key")
    if anchor is not None and payload["anchor"] != require_digest(anchor):
        raise ValueError("receipt does not match expected anchor")
    require_subject(payload["submittedBy"])
    time = payload["receivedAt"]
    if not isinstance(time, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z", time):
        raise ValueError("receipt has invalid receivedAt")
    dt.datetime.fromisoformat(time.replace("Z", "+00:00"))
    if not isinstance(signature, str) or not SIGNATURE.fullmatch(signature):
        raise ValueError("invalid signature encoding")
    try:
        public.verify(bytes.fromhex(signature), DOMAIN + canonical(payload))
    except InvalidSignature as error:
        raise ValueError("invalid receipt signature") from error
    return payload


def receipt_hash(receipt):
    return digest(canonical(receipt))


def request_for(anchor, kind, prior=None):
    p = prior["payload"] if prior is not None else None
    request = {"artifactKind": kind, "sequence": p["sequence"] + 1 if p else 1,
               "anchor": anchor, "previousAnchor": p["anchor"] if p else None,
               "previousReceiptSha256": receipt_hash(prior) if p else None}
    return validate_request(request)


def verify_chain(receipts, public, registry_id, lineage_id, kind, known_prior=None):
    """Verify a contiguous receipt sequence from genesis or a retained prior receipt."""
    prior = known_prior
    if prior is not None:
        verify_receipt(prior, public, registry_id, lineage_id, kind)
    seen = {prior["payload"]["anchor"]} if prior else set()
    for receipt in receipts:
        payload = verify_receipt(receipt, public, registry_id, lineage_id, kind)
        if payload["anchor"] in seen:
            raise ValueError("repeated anchor in receipt chain")
        request = request_for(payload["anchor"], kind, prior)
        if any(payload[k] != v for k, v in request.items()):
            raise ValueError("receipt sequence or predecessor does not continue trusted history")
        seen.add(payload["anchor"])
        prior = receipt
    if prior is None:
        raise ValueError("at least one verified receipt is required")
    return prior


def load_receipt(path):
    return decode(Path(path).read_bytes())
