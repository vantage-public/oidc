"""What the example promises. Needs the app: ./start.sh."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from browser import APP, Browser, pages

DATABASE = Path(__file__).parent.parent / "data" / "app.db"
COFFEE = "finca-el-roble"


def database():
    return closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=rw", uri=True))


def set_bags(bags: int, coffee: str = COFFEE) -> None:
    with database() as db, db:
        db.execute("UPDATE coffee SET bags = ? WHERE id = ?", (bags, coffee))


@pytest.fixture(autouse=True)
def as_found(running_app):
    """Put the stock back after the test, and remove the people it signed in for the first time."""
    with database() as db:
        stock = db.execute("SELECT bags, id FROM coffee").fetchall()
        people = db.execute("SELECT id FROM person").fetchall()
    yield
    with database() as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executemany("UPDATE coffee SET bags = ? WHERE id = ?", stock)
        for person in set(db.execute("SELECT id FROM person").fetchall()) - set(people):
            db.execute("DELETE FROM person WHERE id = ?", person)


def coffees(browser: Browser) -> dict[str, dict]:
    return {coffee["id"]: coffee for coffee in browser.api("/coffees").json()["data"]}


def take(browser: Browser, coffee: str = COFFEE) -> httpx.Response:
    """The page's "Take a bag" button."""
    headers = {"Accept": "application/json", "Origin": APP}
    return browser.post(f"/coffees/{coffee}/take", headers=headers)


def assert_not_allowed(browser: Browser) -> None:
    before = coffees(browser)[COFFEE]["bags"]
    assert take(browser).status_code == 403
    assert coffees(browser)[COFFEE]["bags"] == before


def test_without_a_role_the_stock_is_there_and_its_price_is_not(browser):
    browser.sign_in("noor")
    # Vantage's provider gives everyone one role: Noor, who has none at Keycloak, is a `member`.
    no_role = [] if pages.PROVIDER == "keycloak" else ["member"]
    assert browser.api("/me").json()["roles"] == no_role
    stock = coffees(browser)
    assert len(stock) == 6 and all("cost_price" not in coffee for coffee in stock.values())
    assert_not_allowed(browser)


def test_a_buyer_sees_the_price_and_takes_nothing(browser):
    browser.sign_in("omar")
    assert browser.api("/me").json()["roles"] == ["buyer"]
    assert float(coffees(browser)[COFFEE]["cost_price"]) == 7.45
    assert_not_allowed(browser)


def test_a_roaster_takes_a_bag_and_sees_no_price(browser):
    set_bags(6)
    browser.sign_in("maya")
    assert browser.api("/me").json()["roles"] == ["roaster"]
    taken = take(browser)
    assert taken.status_code == 200 and taken.json() == {"bags": 5}
    assert coffees(browser)[COFFEE]["bags"] == 5
    assert "cost_price" not in coffees(browser)[COFFEE]


def test_the_last_bag_is_taken_once(browser):
    set_bags(1)
    browser.sign_in("maya")
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda _: take(browser), range(4)))
    assert sorted(answer.status_code for answer in answers) == [200, 422, 422, 422]
    refused = next(answer for answer in answers if answer.status_code == 422)
    assert "no bags of this coffee left" in refused.json()["detail"]
    assert coffees(browser)[COFFEE]["bags"] == 0


def test_a_second_role_adds_to_the_first_at_the_next_sign_in(browser, give_role):
    set_bags(6)
    browser.sign_in("maya")
    give_role("maya", "buyer")
    assert "cost_price" not in coffees(browser)[COFFEE], "an open session keeps its roles"
    later = Browser()
    later.sign_in("maya")
    assert sorted(later.api("/me").json()["roles"]) == ["buyer", "roaster"]
    assert "cost_price" in coffees(later)[COFFEE] and take(later).status_code == 200
