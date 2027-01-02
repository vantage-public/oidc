"""What the example promises. Needs the app: ./start.sh."""

import sqlite3
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from browser import APP, PROVIDERS, Browser

DATABASE = Path(__file__).parent.parent / "data" / "app.db"


def database():
    return closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=rw", uri=True))


@pytest.fixture(autouse=True)
def as_found(running_app):
    """Put the equipment back after the test, and remove the people it signed in for the first time."""
    with database() as db:
        taken = db.execute("SELECT taken_by, id FROM equipment").fetchall()
        people = db.execute("SELECT id FROM person").fetchall()
        with db:
            db.execute("UPDATE equipment SET taken_by = NULL WHERE id IN ('e-1', 'a-1')")
    yield
    with database() as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executemany("UPDATE equipment SET taken_by = ? WHERE id = ?", taken)
        for person in set(db.execute("SELECT id FROM person").fetchall()) - set(people):
            db.execute("DELETE FROM person WHERE id = ?", person)


def equipment(browser: Browser) -> dict[str, dict]:
    return {item["id"]: item for item in browser.api("/equipment").json()["data"]}


def take(browser: Browser, item: str) -> httpx.Response:
    """The page's "Take" button."""
    headers = {"Accept": "application/json", "Origin": APP}
    return browser.post(f"/equipment/{item}/take", headers=headers)


def test_each_branch_has_its_own_sign_in(browser):
    for branch in ("emea", "america"):
        form = browser.follow(browser.get(f"/login/{branch}"))
        assert PROVIDERS[branch].at_sign_in(form), form.url
    unnamed = browser.get("/login")
    assert unnamed.status_code == 400 and "emea" in unnamed.text and "america" in unnamed.text


def test_people_see_and_take_only_what_is_at_their_branch(browser):
    browser.sign_in("noor", "emea")
    assert browser.api("/me").json()["branch"] == "emea"
    assert equipment(browser).keys() == {"e-1", "e-2", "e-3", "e-4"}
    assert take(browser, "e-1").json() == {"taken_by": "Noor Visser"}
    assert take(browser, "e-1").status_code == 422, "taken once"
    assert take(browser, "a-1").status_code == 404

    other = Browser()
    other.sign_in("omar", "america")
    assert equipment(other).keys() == {"a-1", "a-2", "a-3", "a-4"}
    assert equipment(other)["a-1"]["taken_by"] is None


def test_an_account_works_at_its_own_branch_only(browser):
    refused = browser.sign_in("maya", "america")
    # America's provider has no Maya: Keycloak and the Vantage provider both show their form
    # again, as for a wrong password.
    assert PROVIDERS["america"].at_sign_in(refused), "still at the provider"
    assert browser.api("/me").status_code == 401
    browser.sign_in("maya", "emea")
    assert browser.api("/me").json()["branch"] == "emea"


def test_an_answer_from_one_provider_is_refused_at_the_others_callback(browser):
    form = browser.follow(browser.get("/login/america"))
    back = browser.follow(browser.fill_in(form, "omar", "america"), stop_at=f"{APP}/callback/america")
    moved = back.headers["location"].replace("/callback/america", "/callback/emea")
    assert browser.get(moved).status_code == 400
    assert browser.api("/me").status_code == 401


def test_the_account_finds_the_person_not_the_email(browser):
    """The first sign-in makes a person and a row for the account (kind emea); the next finds
    the same person through that row."""
    browser.sign_in("noor", "emea")
    first = browser.api("/me").json()
    later = Browser()
    later.sign_in("noor", "emea")
    assert later.api("/me").json()["id"] == first["id"]
    with database() as db:
        rows = db.execute("SELECT kind, subject FROM auth_method WHERE person = ?",
                          (first["id"],)).fetchall()
    [(kind, subject)] = rows
    assert kind == "emea" and subject.startswith(f"{PROVIDERS['emea'].issuer}|")
