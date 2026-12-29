"""What the example promises. Needs the app: ./start.sh."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from agent import MCP, Agent, hello, pages, sign_in, where_to_sign_in

DATABASE = Path(__file__).parent.parent / "data" / "app.db"


def database():
    return closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=rw", uri=True))


@pytest.fixture(autouse=True)
def loans(running_app):
    """Three loans of Maya's and one of Omar's, whatever was renewed before. Put back afterwards."""
    with database() as db, db:
        before = db.execute("SELECT due_on, id FROM loan").fetchall()
        db.execute("UPDATE loan SET due_on = '2030-01-01'")
    yield
    with database() as db, db:
        db.executemany("UPDATE loan SET due_on = ? WHERE id = ?", before)


def due_on(loan: str) -> str:
    with database() as db:
        return db.execute("SELECT due_on FROM loan WHERE id = ?", (loan,)).fetchone()[0]


def test_a_new_agent_learns_where_to_sign_in():
    assert where_to_sign_in() == {
        "resource": MCP,
        "authorization_servers": [pages.issuer("vantage-oidc")],
    }


def test_a_token_for_another_app_is_refused():
    token, _ = sign_in("maya", "sign-in", "http://127.0.0.1:8101/callback",
                       "demo-only-sign-in-client-secret-never-reuse")     # 01's
    if pages.PROVIDER == "idp":
        # The full provider doesn't make it: 01 has no grant to call the library.
        assert token is None
    else:
        assert hello(token).status_code == 401


def test_an_agent_sees_and_renews_its_members_loans():
    token, consent = sign_in("maya")
    if pages.PROVIDER == "keycloak":
        assert "See and renew your library loans" in consent
    elif pages.PROVIDER == "idp":
        # No consent page, only "Continue as", which names the agent's client.
        assert "Continue as Maya Lind" in consent and "library-agent" in consent
    maya = Agent(token)
    assert {tool["name"] for tool in maya.request("tools/list")["tools"]} == {"list_loans", "renew"}
    listed = maya.call("list_loans")["rows"]
    assert {loan["id"] for loan in listed} == {"l-7001", "l-7002", "l-7003"}
    maya.call("renew", loan_id="l-7001")
    today = datetime.now(timezone.utc).date()
    renewed = date.fromisoformat(due_on("l-7001"))
    assert timedelta(days=20) <= renewed - today <= timedelta(days=22)   # around midnight


def test_a_reserved_book_and_someone_elses_are_not_renewed():
    token, _ = sign_in("maya")
    maya = Agent(token)
    assert maya.call("renew", loan_id="l-7002")["detail"] == \
        "Someone is waiting for this book. Please bring it back by 2030-01-01."
    assert maya.call("renew", loan_id="l-7004")["detail"] == "You have no such loan."
    assert due_on("l-7002") == due_on("l-7004") == "2030-01-01"


def test_someone_without_a_library_card_is_told_so():
    token, _ = sign_in("noor")
    refused = hello(token)
    assert refused.status_code == 403
    assert refused.json()["detail"] == "You need a library card. Ask for one at the desk."
