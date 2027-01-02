"""The nightly reconciliation: payroll's totals, read by the job as itself. No person is
signed in at night, so it asks for its own token (`client_credentials`), for payroll only
(`resource`), and proves who it is with its service account token, as expenses does.

    python3 reconcile.py

ISSUER names the provider, PAYROLL_URL payroll."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

ISSUER = os.environ.get("ISSUER", "http://127.0.0.1:8210")
PAYROLL = os.environ.get("PAYROLL_URL", "http://127.0.0.1:8410/payroll")
TOKEN_FILE = Path(os.environ.get("RECONCILE_TOKEN", Path(__file__).parent / "data" / "tokens" / "reconcile"))
JWT_BEARER = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"


def own_token() -> httpx.Response:
    provider = httpx.get(f"{ISSUER}/.well-known/openid-configuration", timeout=10).json()
    return httpx.post(provider["token_endpoint"], timeout=10, data={
        "grant_type": "client_credentials", "client_id": "reconcile", "resource": PAYROLL,
        "client_assertion_type": JWT_BEARER, "client_assertion": TOKEN_FILE.read_text().strip()})


def totals(token: str) -> httpx.Response:
    return httpx.get(f"{PAYROLL}/totals", timeout=10, headers={"Authorization": f"Bearer {token}"})


def main() -> int:
    got = own_token()
    if got.is_error:
        print(f"the provider refused: {got.text}", file=sys.stderr)
        return 1
    answer = totals(got.json()["access_token"])
    if answer.is_error:
        print(answer.json().get("detail", answer.text), file=sys.stderr)
        return 1
    found = answer.json()
    print(f"{found['reimbursements']} reimbursements, {found['total'] / 100:.2f} in all")
    return 0


if __name__ == "__main__":
    sys.exit(main())
