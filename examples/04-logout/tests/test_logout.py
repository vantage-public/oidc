"""The four ways a session ends, and who can sign in next. Needs the app: ./start.sh.

No test waits for a session to grow old. They write older times into the session's row in this
example's own data/app.db, as if it had been opened that long ago."""

import base64
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

import pytest

from browser import APP, REALM, Browser, Socket, asks_for, pages
from conftest import end_at_provider

DATABASE = Path(__file__).parent.parent / "data" / "app.db"
SIGNED_OUT = (1008, "signed out")


def database():
    return closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=rw", uri=True))


@pytest.fixture(autouse=True)
def as_found(running_app):
    """Remove the sessions a test opened, and the people it signed in for the first time."""
    with database() as db:
        found = {table: ids(db, table) for table in ("session", "person")}
    yield
    with database() as db, db:
        for table, before in found.items():
            db.executemany(f"DELETE FROM {table} WHERE id = ?", ids(db, table) - before)


def ids(db: sqlite3.Connection, table: str) -> set[tuple]:
    return set(db.execute(f"SELECT id FROM {table}"))


def row_id(browser: Browser) -> str:
    """The id of the browser's row in `session`: the hash of its cookie."""
    return sha256(browser.session_cookie().encode()).hexdigest()


def stored(browser: Browser, column: str) -> str:
    with database() as db:
        query = f"SELECT {column} FROM session WHERE id = ?"
        return db.execute(query, (row_id(browser),)).fetchone()[0]


def time_of(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def make_older(browser: Browser, **ages: timedelta) -> None:
    """make_older(browser, created_at=...): that column says it was this long ago."""
    with database() as db, db:
        for column, age in ages.items():
            then = (datetime.now(timezone.utc) - age).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            update = f"UPDATE session SET {column} = ? WHERE id = ?"
            assert db.execute(update, (then, row_id(browser))).rowcount == 1


def test_the_server_closes_an_open_page_20_seconds_after_sign_in(browser):
    browser.sign_in("maya")
    page, cookie = browser.open_page(), browser.session_cookie()
    visit = page.run("my_visit")
    assert time_of(visit["ends"]) - time_of(stored(browser, "created_at")) == timedelta(seconds=20)
    make_older(browser, created_at=timedelta(seconds=15))
    assert Socket(cookie).signed_in(), "the countdown and `max_age` say the same"
    make_older(browser, created_at=timedelta(seconds=21))
    # From here on the page sends nothing.
    assert page.closed_with() == SIGNED_OUT
    assert not Socket(cookie).signed_in(), "a copy of the cookie is no use either"


def test_another_doctor_signs_in_after_one_who_walked_away(browser):
    browser.sign_in("maya")
    page = browser.open_page()
    assert page.run("my_visit")["name"] == "Maya Lind"
    make_older(browser, created_at=timedelta(seconds=21))
    assert page.closed_with() == SIGNED_OUT
    form = browser.follow(browser.get("/v1/login"))
    if pages.PROVIDER == "keycloak":
        assert asks_for(form) == {"password"}, "the provider still has Maya signed in"
        form = browser.restart_login(form)
        assert asks_for(form) == {"username", "password"}
    else:
        # `prompt: login`: the provider asks who signs in each time, even with Maya's session
        # still there. It ends hers when Omar's begins.
        assert pages.signed_in_at_provider(browser.http.cookies, "vantage-oidc")
        assert pages.at_sign_in(form)
    browser.follow(browser.fill_in(form, "omar"))
    assert browser.open_page().run("my_visit")["name"] == "Omar Haddad"


def test_signing_out_here_signs_out_at_the_provider(browser):
    browser.sign_in("maya")
    page = browser.open_page()
    assert str(browser.follow(browser.sign_out()).url).startswith(f"{APP}/?")
    assert page.closed_with() == SIGNED_OUT
    if pages.PROVIDER != "keycloak":
        assert not pages.signed_in_at_provider(browser.http.cookies, "vantage-oidc")
    form = browser.follow(browser.get("/v1/login"))
    if pages.PROVIDER == "keycloak":
        assert asks_for(form) == {"username", "password"}, "nobody is signed in there"
    else:
        assert pages.at_sign_in(form), "nobody is signed in there"


def test_signing_in_at_another_console_closes_the_first(browser):
    another, someone_else = Browser(), Browser()
    browser.sign_in("maya")
    someone_else.sign_in("omar")
    page, other = browser.open_page(), someone_else.open_page()
    another.sign_in("maya")
    assert page.closed_with() == SIGNED_OUT
    assert another.open_page().signed_in()
    assert other.run("my_visit")


@pages.runs_on("keycloak", "idp",
               why="an idp-mock sends no back-channel logout: its clients have no "
                   "backchannel_logout_uri (CONCERNS.md C11)")
def test_a_sign_out_at_the_provider_closes_the_open_page(browser):
    someone_else = Browser()
    browser.sign_in("maya")
    someone_else.sign_in("omar")
    page, other = browser.open_page(), someone_else.open_page()
    end_at_provider(stored(browser, "sid"), stored(browser, "id_token"))
    assert page.closed_with() == SIGNED_OUT
    assert not browser.open_page().signed_in()
    assert other.run("my_visit")


def test_a_forged_logout_token_ends_nothing(browser):
    browser.sign_in("maya")
    page = browser.open_page()
    id_token = stored(browser, "id_token")
    header, _, signature = id_token.split(".")
    now = int(datetime.now(timezone.utc).timestamp())
    claims = {
        "iss": REALM, "aud": "front-desk", "sid": stored(browser, "sid"),
        "iat": now, "exp": now + 60, "jti": "forged",
        "events": {"http://schemas.openid.net/event/backchannel-logout": {}},
    }
    unsigned = encode({"alg": "none", "typ": "logout+jwt"})
    forged = [
        f"{header}.{encode(claims)}.{signature}",     # the provider's signature, of another token
        f"{unsigned}.{encode(claims)}.",
        id_token,                                     # signed by the provider, but no logout token
    ]
    for token in forged:
        answer = Browser().post("/v1/backchannel-logout", data={"logout_token": token})
        assert answer.status_code == 400
    assert page.run("my_visit")
    assert browser.open_page().signed_in()


def encode(part: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(part).encode()).rstrip(b"=").decode()
