"""A phone's passkeys, in software: discoverable P-256 credentials that verify their user, as a
platform passkey does. What `navigator.credentials.create()` and `.get()` return to a page,
for the options the provider gives. CBOR is written out by hand: only the few shapes WebAuthn
needs. The shape of vantage-lib/vantage-idp/tests/support/passkey.rs, in Python."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _head(major: int, length: int) -> bytes:
    if length < 24:
        return bytes([major << 5 | length])
    if length < 256:
        return bytes([major << 5 | 24, length])
    return bytes([major << 5 | 25]) + length.to_bytes(2, "big")


def _bytes(data: bytes) -> bytes:
    return _head(2, len(data)) + data


def _text(text: str) -> bytes:
    data = text.encode()
    return _head(3, len(data)) + data


def _cose_key(key: ec.EllipticCurvePrivateKey) -> bytes:
    """The COSE form of the public key: EC2, ES256, P-256, x, y."""
    numbers = key.public_key().public_numbers()
    return (_head(5, 5) + b"\x01\x02" + b"\x03\x26" + b"\x20\x01"
            + b"\x21" + _bytes(numbers.x.to_bytes(32, "big"))
            + b"\x22" + _bytes(numbers.y.to_bytes(32, "big")))


@dataclass
class Credential:
    id: bytes
    key: ec.EllipticCurvePrivateKey
    user: bytes
    rp_id: str


class Phone:
    """One person's phone. `origin` is the page's origin, the provider's address."""

    def __init__(self, origin: str) -> None:
        self.origin = origin
        self.credentials: list[Credential] = []
        self.counter = 0
        self.break_next = False      # the next assertion signs the wrong bytes

    def _client_data(self, kind: str, options: dict) -> bytes:
        return json.dumps({"type": kind, "challenge": options["challenge"],
                           "origin": self.origin, "crossOrigin": False}).encode()

    def create(self, options: dict) -> dict:
        """`navigator.credentials.create({publicKey: options})`."""
        excluded = {unb64(c["id"]) for c in options.get("excludeCredentials") or []}
        assert not any(c.id in excluded for c in self.credentials), "already holds that one"
        key = ec.generate_private_key(ec.SECP256R1())
        credential_id = os.urandom(32)
        rp_id = options["rp"]["id"]
        auth_data = (hashlib.sha256(rp_id.encode()).digest() + b"\x45"   # UP, UV, attested data
                     + (0).to_bytes(4, "big") + bytes(16)                  # counter, aaguid
                     + len(credential_id).to_bytes(2, "big") + credential_id + _cose_key(key))
        attestation = (_head(5, 3) + _text("fmt") + _text("none") + _text("attStmt") + _head(5, 0)
                       + _text("authData") + _bytes(auth_data))
        self.credentials.append(Credential(credential_id, key, unb64(options["user"]["id"]), rp_id))
        return {"id": b64(credential_id), "rawId": b64(credential_id), "type": "public-key",
                "response": {"attestationObject": b64(attestation),
                             "clientDataJSON": b64(self._client_data("webauthn.create", options))},
                "extensions": {"credProps": {"rk": True}}}

    def get(self, options: dict) -> dict:
        """`navigator.credentials.get({publicKey: options})`: one of `allowCredentials`, or with
        none listed (a sign-in without a name), the newest passkey for this site."""
        allowed = {unb64(c["id"]) for c in options.get("allowCredentials") or []}
        mine = [c for c in self.credentials if c.rp_id == options["rpId"]
                and (not allowed or c.id in allowed)]
        assert mine, "this phone has no passkey for that site"
        credential = mine[-1]
        self.counter += 1
        auth_data = (hashlib.sha256(options["rpId"].encode()).digest() + b"\x05"   # UP, UV
                     + self.counter.to_bytes(4, "big"))
        client_data = self._client_data("webauthn.get", options)
        signed = auth_data + hashlib.sha256(client_data).digest()
        if self.break_next:
            self.break_next, signed = False, signed + b"\x00"
        signature = credential.key.sign(signed, ec.ECDSA(hashes.SHA256()))
        return {"id": b64(credential.id), "rawId": b64(credential.id), "type": "public-key",
                "response": {"authenticatorData": b64(auth_data),
                             "clientDataJSON": b64(client_data),
                             "signature": b64(signature), "userHandle": b64(credential.user)},
                "extensions": {}}

    def copy(self) -> "Phone":
        """A clone of this phone's keys (a passkey copied off it), with its counter as it was."""
        twin = Phone(self.origin)
        twin.credentials = [Credential(c.id, serialization.load_der_private_key(
            c.key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()), None), c.user, c.rp_id)
            for c in self.credentials]
        twin.counter = self.counter
        return twin
