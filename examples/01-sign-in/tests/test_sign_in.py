"""What the example promises. Needs the app: ./start.sh."""

import re

from browser import APP, SESSION_COOKIE, Browser, pages


def assert_signed_out(browser: Browser) -> None:
    assert browser.session_cookie() is None
    assert browser.api("/me").status_code == 401


def test_signed_out_goes_to_the_provider(browser):
    assert browser.api("/tools").status_code == 401, "a script is told, not redirected"
    form = browser.follow(browser.get("/tools"))
    assert pages.at_sign_in(form, "vantage-oidc"), form.url
    assert_signed_out(browser)


def test_the_invited_person_sees_the_table(browser):
    page = browser.sign_in("maya")
    assert page.status_code == 200 and str(page.url) == f"{APP}/"
    assert browser.api("/me").json() == {
        "id": "p-maya", "name": "Maya Lind", "email": "maya@example.com", "role": "admin",
    }
    tools = browser.api("/tools").json()["data"]
    assert {"id": "t-3", "name": "Label printer", "shelf": "C2", "borrowed_by": "Theo Marsh"} in tools


@pages.runs_on("keycloak", "idp", why="an idp-mock's people are fixed in its API file (CONCERNS.md C5)")
def test_a_changed_email_is_still_the_same_person(browser, change_email):
    browser.sign_in("maya")
    change_email("maya", "maya.lind@example.org")   # an address with no invite
    later = Browser()
    assert later.sign_in("maya").status_code == 200
    assert later.api("/me").json()["id"] == browser.api("/me").json()["id"] == "p-maya"


def test_without_an_invite_there_is_no_access(browser):
    page = browser.sign_in("omar")
    assert page.status_code == 403 and "omar@example.com has no access" in page.text
    assert_signed_out(browser)


@pages.runs_on("keycloak", "idp",
               why="every email of an idp-mock counts as verified (CONCERNS.md C4)")
def test_an_unverified_email_is_refused_even_when_invited(browser):
    assert browser.sign_in("noor").status_code == 403
    assert_signed_out(browser)


def test_a_changed_state_makes_no_session(browser):
    form = browser.follow(browser.get("/login"))
    back = browser.follow(browser.fill_in(form, "maya"), stop_at=f"{APP}/callback")
    tampered, count = re.subn(r"([?&]state=)[^&]+", r"\1made-up", back.headers["location"])
    assert count == 1
    assert browser.get(tampered).status_code == 400
    assert_signed_out(browser)


def test_signing_out_ends_the_session(browser):
    browser.sign_in("maya")
    cookie = browser.session_cookie()
    assert cookie and browser.api("/me").status_code == 200
    answer = browser.post("/logout", headers={"Origin": APP})
    assert answer.status_code == 303 and answer.headers["location"] == "/"
    assert_signed_out(browser)
    kept = browser.get("/me", headers={"Accept": "application/json", "Cookie": f"{SESSION_COOKIE}={cookie}"})
    assert kept.status_code == 401, "the server ended it, not only the browser"
