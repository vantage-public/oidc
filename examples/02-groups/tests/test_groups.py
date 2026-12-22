"""What the example promises. Needs the app: ./start.sh."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from browser import Browser

DATABASE = Path(__file__).parent.parent / "data" / "app.db"
REFUSAL = "Ask the front office to add you to one"


def people() -> list[str]:
    """The names in `person`. The API doesn't serve that table."""
    with closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=ro", uri=True)) as db:
        return [name for (name,) in db.execute("SELECT name FROM person")]


def forget(name: str) -> None:
    """Delete a person and, by the foreign key, their sessions."""
    with closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("DELETE FROM person WHERE name = ?", (name,))


@pytest.fixture
def nobody_came(running_app):
    everyone = ["Maya Lind", "Omar Haddad"]
    for name in everyone:
        forget(name)
    yield
    for name in everyone:
        forget(name)


def assert_refused(browser: Browser, page) -> None:
    assert page.status_code == 403 and REFUSAL in page.text
    assert browser.session_cookie() is None


def test_the_first_sign_in_makes_the_person_and_later_ones_find_them(nobody_came, browser):
    assert "Maya Lind" not in people()
    assert browser.sign_in("maya").status_code == 200
    me = browser.api("/me").json()
    assert me["name"] == "Maya Lind"
    later = Browser()
    later.sign_in("maya")
    assert later.api("/me").json() == me and people().count("Maya Lind") == 1


def shifts(browser: Browser) -> set[str]:
    return {shift["work"] for shift in browser.api("/shifts").json()["data"]}


def test_each_crew_sees_its_own_shifts_and_both_in_both(nobody_came, browser, join_group):
    browser.sign_in("maya")
    omar = Browser()
    omar.sign_in("omar")
    assert "Hang and focus lights" in shifts(browser) and "Count the takings" in shifts(omar)
    assert not shifts(browser) & shifts(omar)
    join_group("maya", "box-office")
    later = Browser()
    later.sign_in("maya")
    assert shifts(later) == shifts(browser) | shifts(omar)


def test_without_a_crew_nobody_enters_and_no_person_is_made(browser):
    before = len(people())
    assert_refused(browser, browser.sign_in("noor"))
    assert len(people()) == before
    assert browser.api("/shifts").status_code == 401


def test_a_group_of_the_same_name_elsewhere_is_no_crew(browser, join_new_group):
    join_new_group("noor", parent="box-office", name="stage-crew")
    assert_refused(browser, browser.sign_in("noor"))


def test_leaving_the_group_ends_access_at_the_next_sign_in(nobody_came, browser, leave_group):
    assert browser.sign_in("maya").status_code == 200
    leave_group("maya", "stage-crew")
    later = Browser()
    assert_refused(later, later.sign_in("maya"))
    assert browser.api("/me").status_code == 200, "a session already open runs until it ends"
