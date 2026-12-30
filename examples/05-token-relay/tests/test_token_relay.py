"""What the example promises. Needs both apps: ./start.sh."""

from __future__ import annotations

import sqlite3
from base64 import urlsafe_b64encode
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

import httpx
import pytest

from browser import Browser, pages
from conftest import METERS

DATABASE = Path(__file__).parent.parent / "portal" / "data" / "app.db"
VERIFIER = "a" * 43
CHALLENGE = urlsafe_b64encode(sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
MAYAS = {"E-20418", "G-77310"}


def database():
    return closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=rw", uri=True))


def last_session(*columns: str) -> tuple:
    """What the portal's database holds of the newest session: no request shows its tokens."""
    with database() as db:
        newest = "SELECT {} FROM session ORDER BY created_at DESC LIMIT 1"
        return db.execute(newest.format(", ".join(columns))).fetchone()


def meters_api(token: str | None) -> httpx.Response:
    """Straight to the Meter API, past the portal."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.get(f"{METERS}/meters", headers=headers, timeout=4)


def ask_for_token(**form) -> dict:
    """What the provider's token endpoint answers. Keycloak wants the client's secret; Vantage's
    provider has none, and takes these clients as public ones."""
    endpoint = pages.endpoints("vantage-oidc")["token_endpoint"]
    client, secret = form.pop("client"), form.pop("secret")
    if pages.PROVIDER == "keycloak":
        answer = httpx.post(endpoint, auth=(client, secret), data=form)
    else:
        answer = httpx.post(endpoint, data={**form, "client_id": client})
    return answer.raise_for_status().json()


def token_for_another_app(browser: Browser) -> str:
    """An access token of the same person at the same provider, for 01's client."""
    back = "http://127.0.0.1:8101/callback"
    ask = {"client_id": "sign-in", "redirect_uri": back, "response_type": "code", "scope": "openid",
           "code_challenge": CHALLENGE, "code_challenge_method": "S256",
           "state": "s" * 16, "nonce": "n" * 16}
    answer = browser.get(pages.endpoints("vantage-oidc")["authorization_endpoint"], params=ask)
    # The Vantage provider asks "Continue as" first: 01 is a public client.
    answer = pages.through(browser, answer, stop_at=back)
    code = httpx.URL(browser.follow(answer, stop_at=back).headers["location"]).params["code"]
    return ask_for_token(client="sign-in", secret="demo-only-sign-in-client-secret-never-reuse",
                         grant_type="authorization_code", code=code, redirect_uri=back,
                         code_verifier=VERIFIER)["access_token"]


def ids(meters: list[dict]) -> set[str]:
    return {meter["id"] for meter in meters}


@pytest.fixture(autouse=True)
def as_found(running_apps):
    """Remove the sessions a test opened, and the people it signed in for the first time."""
    with database() as db:
        found = {table: rows(db, table) for table in ("session", "person")}
    yield
    with database() as db, db:
        for table, before in found.items():
            db.executemany(f"DELETE FROM {table} WHERE id = ?", rows(db, table) - before)


def rows(db: sqlite3.Connection, table: str) -> set[tuple]:
    return set(db.execute(f"SELECT id FROM {table}"))


def test_each_customer_gets_their_own_meters(browser):
    browser.sign_in("maya")
    assert ids(browser.api("/meters").json()["data"]) == MAYAS
    other = Browser()
    other.sign_in("omar")
    assert ids(other.api("/meters").json()["data"]) == {"E-20655", "E-20656"}


def test_the_api_refuses_someone_who_is_no_customer(browser):
    browser.sign_in("noor")
    assert browser.api("/me").json() == {"name": "Noor Visser"}
    assert not browser.api("/meters").is_success
    [token] = last_session("access_token")
    assert meters_api(token).status_code == 401


def test_the_api_takes_an_access_token_and_nothing_else(browser):
    landed = browser.sign_in("maya")
    [token, refresh_token] = last_session("access_token", "refresh_token")
    assert ids(meters_api(token).json()["data"]) == MAYAS
    renewed = ask_for_token(client="energy-portal",
                            secret="demo-only-energy-portal-client-secret-never-reuse",
                            grant_type="refresh_token", refresh_token=refresh_token)
    forged = token[:-8] + ("A" * 8 if token[-8:] != "A" * 8 else "B" * 8)
    elsewhere = token_for_another_app(browser)
    for wrong in (None, forged, renewed.get("id_token"), elsewhere, browser.session_cookie()):
        assert meters_api(wrong).status_code == 401
    # The page never has the token.
    for answer in (landed, browser.api("/me"), browser.api("/meters")):
        assert token not in answer.text and token not in str(answer.headers)


def test_a_token_about_to_run_out_is_renewed(browser):
    browser.sign_in("maya")
    [before] = last_session("access_token")
    soon = datetime.now(timezone.utc) + timedelta(seconds=30)
    with database() as db, db:
        db.execute("UPDATE session SET token_expires_at = ? WHERE access_token = ?",
                   (soon.strftime("%Y-%m-%dT%H:%M:%S.%fZ"), before))
    assert ids(browser.api("/meters").json()["data"]) == MAYAS
    [after, expires_at] = last_session("access_token", "token_expires_at")
    assert after != before
    assert datetime.fromisoformat(expires_at.replace("Z", "+00:00")) > soon
