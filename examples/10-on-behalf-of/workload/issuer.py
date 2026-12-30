"""A stand-in for the platform the apps run on, as a Kubernetes cluster is: it gives each
service account a short-lived signed token in a file (a "projected" token), and publishes the
key that checks them. Vantage's provider trusts it as `workload_issuers.cluster`
(provider/idp/api/vantage_oidc.yaml), so an app proves who it is with its token, and keeps no
client secret.

    python3 workload/issuer.py      # http://127.0.0.1:8198, tokens in data/tokens/

Each token names its service account in `sub` (`system:serviceaccount:finance:expenses`), the
provider in `aud`, and lasts an hour. They are written again every 10 minutes, as the kubelet
renews them. The signing key is made on the first start and kept in data/workload-key.pem.
Demo only: anyone who can read data/ is either app. It signs with ES256, which the provider
takes along with RS256, PS256 and EdDSA."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

ISSUER = os.environ.get("WORKLOAD_ISSUER", "http://127.0.0.1:8198")
AUDIENCE = os.environ.get("WORKLOAD_AUDIENCE", "http://127.0.0.1:8191")   # the provider
TOKENS = Path(os.environ.get("WORKLOAD_TOKENS", Path(__file__).parent.parent / "data" / "tokens"))
ACCOUNTS = ["expenses", "reconcile"]          # namespace `finance`
LIFETIME, RENEW = 3600, 600

KEY_FILE = TOKENS.parent / "workload-key.pem"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def signing_key() -> ec.EllipticCurvePrivateKey:
    """The cluster's key, kept across restarts as a cluster keeps its own: the provider caches
    the published key, and a new one would be refused for a while (README)."""
    if KEY_FILE.exists():
        return serialization.load_pem_private_key(KEY_FILE.read_bytes(), password=None)
    key = ec.generate_private_key(ec.SECP256R1())
    KEY_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as file:
        file.write(key.private_bytes(serialization.Encoding.PEM,
                                     serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()))
    return key


KEY = signing_key()
KID = "cluster-" + b64(hashlib.sha256(KEY.public_key().public_bytes(
    serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).digest())[:12]


def jwks() -> dict:
    numbers = KEY.public_key().public_numbers()
    return {"keys": [{"kty": "EC", "crv": "P-256", "alg": "ES256", "use": "sig", "kid": KID,
                      "x": b64(numbers.x.to_bytes(32, "big")),
                      "y": b64(numbers.y.to_bytes(32, "big"))}]}


def token(account: str) -> str:
    now = int(time.time())
    header = {"alg": "ES256", "typ": "JWT", "kid": KID}
    claims = {"iss": ISSUER, "sub": f"system:serviceaccount:finance:{account}", "aud": AUDIENCE,
              "iat": now, "nbf": now, "exp": now + LIFETIME}
    signed = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(claims).encode())}"
    r, s = decode_dss_signature(KEY.sign(signed.encode(), ec.ECDSA(hashes.SHA256())))
    return f"{signed}.{b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def project() -> None:
    """Write each account's token, readable by this account only, replacing the old one."""
    TOKENS.mkdir(mode=0o700, parents=True, exist_ok=True)
    for account in ACCOUNTS:
        fd, temporary = tempfile.mkstemp(dir=TOKENS, prefix=f".{account}-")
        with os.fdopen(fd, "w") as file:
            file.write(token(account))
        os.replace(temporary, TOKENS / account)


class Published(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        documents = {"/.well-known/openid-configuration": {"issuer": ISSUER,
                                                           "jwks_uri": f"{ISSUER}/jwks"},
                     "/jwks": jwks()}
        found = documents.get(self.path)
        body = json.dumps(found or {"error": "not found"}).encode()
        self.send_response(200 if found else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_) -> None:
        pass


def main() -> int:
    project()

    def renew() -> None:
        while True:
            time.sleep(RENEW)
            project()
    threading.Thread(target=renew, daemon=True).start()
    host, port = ISSUER.removeprefix("http://").split(":")
    print(f"workload issuer at {ISSUER}, tokens in {TOKENS}", flush=True)
    ThreadingHTTPServer((host, int(port)), Published).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
