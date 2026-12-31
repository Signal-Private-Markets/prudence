"""Shared strict, lossless JSON and version-aware validation for continuity tools."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validate"))
import prudence_validate_versioned as validator


@dataclass(frozen=True)
class Number:
    """Preserve the exact JSON number token, including precision and exponent."""
    token: str


def digest(raw):
    return sha256(raw).hexdigest()


def decode(raw, *, lossless=False):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=validator.unique_pairs,
                      parse_constant=validator.reject_constant,
                      parse_float=Number if lossless else validator.finite_float,
                      parse_int=Number if lossless else int)


def encode(value):
    """Canonical profile v1: ordered keys, ASCII escaping, original numeric tokens.

    This is NOT RFC 8785/JCS. Only JSON values and generated integer metadata are
    supported; keeping numeric lexemes avoids rounding high-precision evidence.
    """
    if isinstance(value, Number):
        return value.token
    if value is None or isinstance(value, (bool, int, str)):
        return json.dumps(value, ensure_ascii=True, allow_nan=False)
    if isinstance(value, list):
        return "[" + ",".join(encode(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ",".join(encode(k) + ":" + encode(value[k])
                              for k in sorted(value)) + "}"
    raise ValueError("unsupported JSON value in artifact")


def canonical(value):
    return encode(value).encode("ascii")


def document(raw):
    """Validate using declared version, then parse without changing numeric tokens."""
    data = decode(raw)
    report = validator.validate_data(data)
    if report.errors:
        details = "; ".join(f"{code} {rid}: {msg}" for code, rid, msg in report.errors)
        raise ValueError("invalid record set: " + details)
    return decode(raw, lossless=True)


def write_new(path, raw):
    # Never overwrite an original, checkpoint, or previously created archive.
    with Path(path).open("xb") as handle:
        handle.write(raw)
