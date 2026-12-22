"""The provider alone, without the app: its form, a code, and an ID token with the claims
`action/sign_in.yaml` reads. When these fail, look at provider/ before the app."""

import base64
import hashlib
import json
import secrets
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from browser import APP, REALM, Browser

CLIENT = ("sign-in", "demo-only-sign-in-client-secret-never-reuse")
CALLBACK = f"{APP}/callback"


def authorize(browser: Browser, **changes) -> httpx.Response:
    params = {
        "response_type": "code", "client_id": CLIENT[0], "redirect_uri": CALLBACK,
        "scope": "openid email profile", "state": "s" * 22, "nonce": "n" * 22,
        "code_challenge": "c" * 43, "code_challenge_method": "S256", **changes,
    }
    return browser.get(f"{REALM}/protocol/openid-connect/auth", params=params)


@pytest.mark.parametrize("username, email, verified", [
    ("maya", "maya@example.com", True),
    ("omar", "omar@example.com", True),
    ("noor", "noor@example.com", False),
])
def test_the_id_token_has_the_claims_sign_in_reads(username, email, verified):
    browser, verifier = Browser(), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    form = authorize(browser, code_challenge=challenge.decode())
    back = browser.follow(browser.fill_in(form, username), stop_at=CALLBACK)
    assert back.is_redirect, "no question between the form and the app"
    answer = {k: v[0] for k, v in parse_qs(urlsplit(back.headers["location"]).query).items()}
    assert answer["state"] == "s" * 22 and answer["iss"] == REALM

    tokens = httpx.post(
        f"{REALM}/protocol/openid-connect/token", auth=CLIENT,
        data={"grant_type": "authorization_code", "code": answer["code"],
              "redirect_uri": CALLBACK, "code_verifier": verifier},
    ).raise_for_status().json()
    payload = tokens["id_token"].split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    assert claims["iss"] == REALM and claims["aud"] == CLIENT[0] and claims["nonce"] == "n" * 22
    assert claims["sub"]
    assert (claims["email"], claims["email_verified"]) == (email, verified)


def test_only_the_registered_address_gets_a_code():
    answer = authorize(Browser(), redirect_uri=f"{APP}/elsewhere")
    assert answer.status_code == 400 and "location" not in answer.headers
