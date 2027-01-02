"""What the example promises. Needs the app: ./start.sh."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from browser import PROVIDER, asks_for_a_code, pages, phone_code

DATABASE = Path(__file__).parent.parent / "data" / "app.db"


@pytest.fixture(autouse=True)
def as_found(running_app):
    """Remove the sessions a test leaves behind."""
    with closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=rw", uri=True)) as db, db:
        before = {id for id, in db.execute("SELECT id FROM session")}
        yield
        new = {id for id, in db.execute("SELECT id FROM session")} - before
        db.executemany("DELETE FROM session WHERE id = ?", [(id,) for id in new])


@pytest.fixture
def letter(running_app):
    """One more item in the safe, so that a test can take it out."""
    with closing(sqlite3.connect(DATABASE)) as db:
        with db:
            db.execute("INSERT OR REPLACE INTO item (id, icon, name) VALUES ('i-test', '✉️', 'A letter')")
        yield lambda: db.execute("SELECT count(*) FROM item WHERE id = 'i-test'").fetchone() == (1,)
        with db:
            db.execute("DELETE FROM item WHERE id = 'i-test'")


def test_a_password_and_a_code_open_the_safe(browser, letter):
    form = browser.enter_password("maya")
    assert asks_for_a_code(form)

    form = browser.enter_code(form, "000000")
    assert asks_for_a_code(form), "a wrong code: the provider asks again"
    assert browser.api("/contents").status_code == 401

    # The provider takes a code once, and the ones just before and after it: this many runs of the
    # test fit into 30 seconds.
    for steps_ahead in (0, 1, -1):
        page = browser.enter_code(form, phone_code(steps_ahead))
        if not asks_for_a_code(page):
            break
        form = page
    else:
        raise AssertionError("these codes are used up, try again in 30 seconds")

    assert browser.api("/me").json() == {"name": "Maya Lind", "code_used": True}
    assert "A letter" in [item["name"] for item in browser.api("/contents").json()["data"]]
    assert browser.delete("/contents/i-test").is_success and not letter()


def test_a_password_alone_does_not(browser, letter):
    assert not asks_for_a_code(browser.enter_password("omar"))
    assert browser.api("/me").json() == {"name": "Omar Haddad", "code_used": False}
    refused = browser.api("/contents")
    assert refused.status_code == 403 and "letter" not in refused.text
    assert browser.delete("/contents/i-test").status_code == 403 and letter()


def test_each_sign_in_asks_again(browser):
    """`prompt: login`: a session at the provider doesn't skip the password, nor the code."""
    assert not asks_for_a_code(browser.enter_password("omar"))
    assert browser.api("/me").status_code == 200
    again = browser.follow(browser.get("/api/login"))
    assert PROVIDER.at_sign_in(again), again.url


@pytest.mark.skipif(pages.PROVIDER != "keycloak", reason=(
    "Keycloak's own page (`kc_action`). The Vantage provider has no page to add a phone on one's "
    "own: an otp method is a pending row someone else adds, set up at /setup/<id>"))
def test_a_password_alone_cannot_add_a_phone(browser):
    """Else whoever has Omar's password could set up a phone of their own and open the safe."""
    provider = browser.get("/api/login").headers["location"]
    form = browser.get(f"{provider}&kc_action=CONFIGURE_TOTP")
    page = browser.send_password(form, "omar")
    assert not PROVIDER.at_provider(page.url), "no phone to set up, back at the app"
    assert browser.api("/me").json()["code_used"] is False
