"""Application-level key envelope shared by the two demo apps.

Wire format (JSON object):
    {"v": 1, "alg": "hmac-sha256-ctr-etm",
     "nonce": "<b64 16 bytes>", "ciphertext": "<b64>", "tag": "<b64>"}

This is the demo layer where the server side holds a key set from its
UI: it encrypts the client's plain request, the target API server
(which holds the same key) decrypts it and returns an encrypted
respond, and the server side decrypts that respond for the client.

Stdlib-only construction so the demo runs anywhere with no installs:
key material is derived from the UI key with SHA-256 + HMAC domain
separation, the keystream is HMAC-SHA256 in counter mode, and the
tag is encrypt-then-MAC over version + nonce + ciphertext, verified
in constant time before any decryption. This is demo-grade glue, not
the SDK session crypto (the SDK core uses X25519 + HKDF +
ChaCha20-Poly1305 internally); swap this module for that primitive
before any production use. The key itself is never stored in the
repo, never returned by any endpoint, and never logged.
"""
import base64
import hashlib
import hmac
import os

ALG = "hmac-sha256-ctr-etm"
_VERSION = 1


class EnvelopeError(ValueError):
    """Malformed envelope or authentication failure (wrong key/tamper)."""


def _b64e(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64d(text) -> bytes:
    if not isinstance(text, str):
        raise EnvelopeError("envelope field is not a string")
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except Exception as exc:
        raise EnvelopeError("envelope field is not valid base64") from exc


def _derive(key: str):
    if not key:
        raise EnvelopeError("key is empty")
    master = hashlib.sha256(b"relay-demo-key-v1\x00" + key.encode("utf-8")).digest()
    enc_key = hmac.new(master, b"enc", hashlib.sha256).digest()
    mac_key = hmac.new(master, b"mac", hashlib.sha256).digest()
    return enc_key, mac_key


def key_fingerprint(key: str) -> str:
    """Short non-reversible tag so both UIs can confirm the same key."""
    return hashlib.sha256(b"relay-demo-fp-v1\x00" + key.encode("utf-8")).hexdigest()[:8]


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hmac.new(enc_key, nonce + counter.to_bytes(4, "big"),
                        hashlib.sha256).digest()
        counter += 1
    return bytes(out[:length])


def encrypt_text(key: str, plain: str) -> dict:
    enc_key, mac_key = _derive(key)
    nonce = os.urandom(16)
    data = plain.encode("utf-8")
    stream = _keystream(enc_key, nonce, len(data))
    ciphertext = bytes(a ^ b for a, b in zip(data, stream))
    tag = hmac.new(mac_key, b"v1\x00" + nonce + ciphertext,
                   hashlib.sha256).digest()
    return {"v": _VERSION, "alg": ALG, "nonce": _b64e(nonce),
            "ciphertext": _b64e(ciphertext), "tag": _b64e(tag)}


def is_envelope(obj) -> bool:
    return (isinstance(obj, dict)
            and isinstance(obj.get("nonce"), str)
            and isinstance(obj.get("ciphertext"), str)
            and isinstance(obj.get("tag"), str))


def unwrap_envelope(obj):
    """Accept a bare envelope or {"envelope": {...}}; return envelope or None."""
    if is_envelope(obj):
        return obj
    if isinstance(obj, dict) and is_envelope(obj.get("envelope")):
        return obj["envelope"]
    return None


def decrypt_text(key: str, envelope) -> str:
    env = unwrap_envelope(envelope)
    if env is None:
        raise EnvelopeError("not an envelope object")
    if env.get("v") != _VERSION or env.get("alg") != ALG:
        raise EnvelopeError("unsupported envelope version/alg")
    enc_key, mac_key = _derive(key)
    nonce = _b64d(env["nonce"])
    ciphertext = _b64d(env["ciphertext"])
    tag = _b64d(env["tag"])
    expected = hmac.new(mac_key, b"v1\x00" + nonce + ciphertext,
                        hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise EnvelopeError("authentication failed (wrong key or tampered data)")
    stream = _keystream(enc_key, nonce, len(ciphertext))
    data = bytes(a ^ b for a, b in zip(ciphertext, stream))
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise EnvelopeError("decrypted payload is not UTF-8 text") from exc
