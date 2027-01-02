"""What the example promises. Needs the apps: PROVIDER=idp ./start.sh."""

from __future__ import annotations

import base64
import json
import sqlite3
import subprocess
import sys
from base64 import urlsafe_b64encode
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe

import httpx
import pytest

from browser import EXPENSES, PAYROLL, PROVIDER, Browser

HERE = Path(__file__).parent.parent
DATABASE = HERE / "payroll" / "data" / "app.db"
TOKENS = HERE / "data" / "tokens"
JWT_BEARER = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
ACCESS = "urn:ietf:params:oauth:token-type:access_token"
MAYA = "maya"                    # her row id at the provider: the `sub` apps see


def claims(jwt: str) -> dict:
    body = jwt.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def database():
    return closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=ro", uri=True))


def token_endpoint() -> str:
    return PROVIDER.endpoints["token_endpoint"]


def proof(account: str, client: str | None = None) -> dict:
    """`client`'s proof at /token: the service account token of `account`."""
    return {"client_id": client or account, "client_assertion_type": JWT_BEARER,
            "client_assertion": (TOKENS / account).read_text().strip()}


def employee_token(username: str) -> str:
    """`username`'s access token as the expense app gets it: signed in at the provider, the
    code traded with the app's proof. The redirect back is caught before the app sees it."""
    verifier = token_urlsafe(32)
    challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    callback = f"{EXPENSES}/callback"
    browser = Browser()
    ask = {"response_type": "code", "client_id": "expenses", "redirect_uri": callback,
           "scope": "openid profile", "state": "s", "nonce": "n",
           "code_challenge": challenge, "code_challenge_method": "S256"}
    page = browser.at_provider(browser.get(PROVIDER.endpoints["authorization_endpoint"],
                                           params=ask), username)
    code = httpx.URL(page.headers["location"]).params["code"]
    tokens = httpx.post(token_endpoint(), timeout=10, data={
        **proof("expenses"), "grant_type": "authorization_code", "code": code,
        "redirect_uri": callback, "code_verifier": verifier})
    return tokens.raise_for_status().json()["access_token"]


def exchange(subject: str, client: str = "expenses", **extra) -> httpx.Response:
    return httpx.post(token_endpoint(), timeout=10, data={
        **(proof(client) if client in ("expenses", "reconcile") else {"client_id": client}),
        "grant_type": EXCHANGE, "subject_token": subject, "subject_token_type": ACCESS,
        "resource": PAYROLL, **extra})


def as_itself(client: str) -> str:
    answer = httpx.post(token_endpoint(), timeout=10, data={
        **proof(client), "grant_type": "client_credentials", "resource": PAYROLL})
    return answer.raise_for_status().json()["access_token"]


def payroll(method: str, path: str, token: str, **kw) -> httpx.Response:
    return httpx.request(method, f"{PAYROLL}{path}", timeout=10, **kw,
                         headers={"Authorization": f"Bearer {token}"})


def test_an_expense_is_paid_back_by_payroll_for_the_employee():
    maya = Browser()
    assert "Signed in as Maya Lind." in maya.sign_in("maya").text
    filed = maya.file(4250, "Train to the supplier in Utrecht")
    assert filed.status_code == 200, filed.text
    paid = filed.json()["id"]
    with database() as db:
        assert db.execute("SELECT employee_id, amount FROM reimbursement WHERE id = ?",
                          (paid,)).fetchone() == ("e-118", 4250)
        # Payroll's log says who it was for, and which app asked.
        assert db.execute("SELECT employee_id, act FROM audit WHERE target = ?",
                          (paid,)).fetchone() == ("e-118", "app:expenses")


def test_the_exchanged_token_is_the_employee_with_the_app_acting():
    subject = employee_token("maya")
    assert claims(subject)["aud"] == "expenses"
    traded = exchange(subject)
    assert traded.status_code == 200, traded.text
    assert traded.json()["issued_token_type"] == ACCESS
    assert "refresh_token" not in traded.json()
    token = claims(traded.json()["access_token"])
    assert token["sub"] == MAYA
    assert token["aud"] == PAYROLL                  # RFC 8707: for payroll, nothing else
    assert token["act"] == {"sub": "app:expenses"}  # RFC 8693: who acts for Maya
    assert token["client_id"] == "expenses"
    assert token["sid"] == claims(subject)["sid"]   # it ends with Maya's sign-in


def test_the_employees_own_token_doesnt_open_payroll():
    subject = employee_token("maya")
    assert payroll("POST", "/reimburse", subject, json={"amount": 100, "note": "x"}).status_code == 401


def test_someone_not_on_the_payroll_is_turned_away():
    noor = Browser()
    assert "Signed in as Noor Visser." in noor.sign_in("noor").text
    # The provider's `allow` hook gives no token for payroll for her (`invalid_target`, RFC
    # 8707: not for that resource), so the app can't ask.
    answer = noor.file(1200, "Lunch")
    assert answer.status_code == 502 and answer.json()["provider"]["error"] == "invalid_target"
    refused = exchange(employee_token("noor"))
    assert refused.status_code == 400 and refused.json()["error"] == "invalid_target"


def test_the_reconciliation_reads_the_totals_as_itself():
    run = subprocess.run([sys.executable, str(HERE / "reconcile.py")], capture_output=True,
                         text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    assert run.stdout.endswith(" in all\n") and "reimbursements" in run.stdout
    token = claims(as_itself("reconcile"))
    assert token["sub"] == "app:reconcile" and "act" not in token
    assert token["aud"] == PAYROLL
    with database() as db:
        assert db.execute("SELECT act FROM audit WHERE action = 'totals' "
                          "ORDER BY at DESC LIMIT 1").fetchone() == ("app:reconcile",)


def test_each_app_may_do_only_its_own_part():
    # The reconciliation files nothing, and the expense app, as itself, reads no totals.
    reconcile = payroll("POST", "/reimburse", as_itself("reconcile"), json={"amount": 1, "note": "x"})
    assert reconcile.status_code == 422
    assert reconcile.json()["detail"] == "Only the expenses app files reimbursements."
    # The expense app may not even get a token as itself: no `client_credentials` in its
    # grant_types.
    itself = httpx.post(token_endpoint(), timeout=10, data={
        **proof("expenses"), "grant_type": "client_credentials", "resource": PAYROLL})
    assert itself.status_code == 400 and itself.json()["error"] == "unauthorized_client"
    # The reconciliation can't act for Maya: it may not trade tokens at all (no `token_exchange`
    # in its grant_types), and her token wasn't made for it anyway.
    assert exchange(employee_token("maya"), client="reconcile").json()["error"] == "unauthorized_client"


def test_an_app_proves_itself_with_its_own_platform_token():
    subject = employee_token("maya")
    # The reconciliation's token, shown as the expense app's: refused, and nothing said why.
    wrong = httpx.post(token_endpoint(), timeout=10, data={
        **proof("reconcile", client="expenses"), "grant_type": EXCHANGE,
        "subject_token": subject, "subject_token_type": ACCESS, "resource": PAYROLL})
    assert wrong.status_code == 401
    assert wrong.json() == {"error": "invalid_client", "error_description": "client proof refused"}
    # No proof at all.
    bare = exchange(subject, client="intranet")   # a public app of idp/: no proof to give
    assert bare.status_code == 400 and bare.json()["error"] == "unauthorized_client"


def test_a_sign_in_finishes_only_in_the_browser_that_started_it():
    # Login CSRF: an attacker signs in as themselves and gets a victim to open the callback.
    attacker = Browser()
    page = attacker.at_provider(attacker.get("/login"), "omar")
    callback = page.headers["location"]
    assert callback.startswith(f"{EXPENSES}/callback?")
    victim = Browser()
    refused = victim.get(callback)
    assert refused.status_code == 400 and "wasn't started in this browser" in refused.text
    assert "Sign in" in victim.get("/").text            # the victim isn't signed in as Omar
    # The code is spent with the state: the attacker can't finish either.
    assert attacker.get(callback).status_code == 400


@pytest.mark.parametrize("amount", [0, 500001])
def test_payroll_keeps_its_own_limits(amount):
    maya = Browser()
    maya.sign_in("maya")
    answer = maya.file(amount, "Too much, or nothing")
    assert answer.status_code == 422
    assert answer.json()["detail"] == "An expense is between 0.01 and 5000.00."
