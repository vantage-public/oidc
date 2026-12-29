"""What the example promises. Needs the app: ./start.sh, with the same PROVIDER.

Approvals stay until the app restarts, so each test takes a payout nobody has approved yet."""

from __future__ import annotations

from urllib.parse import parse_qs, urljoin, urlsplit

import httpx
import pytest

from browser import PAYOUTS, REALM, Browser, asks_for_a_code, pages, phone_code

LIMIT = 10_000
KEYCLOAK = pages.PROVIDER == "keycloak"


def waiting(browser: Browser, big: bool) -> str:
    """A payout over the limit (or not) that nobody has approved yet."""
    found = [k for k, p in browser.payouts().items()
             if not p["approved_by"] and (p["amount"] > LIMIT) == big]
    if not found:
        pytest.skip("every payout of that size is approved: restart the app (README, Reset)")
    return found[0]


@pytest.fixture
def priya() -> Browser:
    browser = Browser()
    page = browser.sign_in("priya")
    assert "Signed in as Priya Shah" in page.text, page.text[:300]
    return browser


def ask_again(browser: Browser, payout: str) -> httpx.Response:
    """Approve a big payout: the app sends the browser to the provider, which asks again."""
    sent = browser.approve(payout)
    assert sent.status_code == 302 and pages.at_provider(sent.headers["location"], REALM)
    asked = parse_qs(urlsplit(sent.headers["location"]).query)
    assert asked["max_age"] == ["0"]
    assert asked.get("acr_values") == (["mfa"] if KEYCLOAK else None)
    page = pages.through(browser, sent)
    # Her session at the provider doesn't do. Keycloak keeps her password (level 1 of the
    # payouts flow) and asks for the code; the others sign her in again from the start.
    assert not page.is_redirect, page.headers.get("location")
    assert asks_for_a_code(page) if KEYCLOAK else pages.at_sign_in(page, REALM), page.text[:300]
    return page


def step_up(browser: Browser, payout: str) -> httpx.Response:
    """The whole step-up, as Priya: the code from her phone, or a new pick."""
    page = ask_again(browser, payout)
    if KEYCLOAK:
        return browser.enter_code(page, phone_code())
    return browser.follow(pages.fill_in(browser, page, "priya", REALM))


def test_only_someone_with_a_grant_sees_the_payouts():
    maya = Browser()
    page = maya.sign_in("maya")
    assert page.status_code == 403 and "no grant for payouts" in page.text
    assert maya.get("/payouts").status_code == 403
    assert Browser().get("/payouts").status_code == 401


def test_a_small_payout_needs_only_the_sign_in_she_has(priya):
    payout = waiting(priya, big=False)
    answer = priya.approve(payout)
    assert answer.status_code == 303 and answer.headers["location"] == "/"
    assert priya.payouts()[payout]["approved_by"] == "Priya Shah"


def test_a_big_payout_needs_a_new_sign_in_and_is_approved_after_it(priya):
    payout = waiting(priya, big=True)
    page = step_up(priya, payout)
    assert str(page.url) == f"{PAYOUTS}/" and page.status_code == 200, page.text[:300]
    assert priya.payouts()[payout]["approved_by"] == "Priya Shah"
    # The step-up was for that payout: the next big one asks again.
    ask_again(priya, waiting(priya, big=True))


@pytest.mark.skipif(not KEYCLOAK, reason=f"{pages.PROVIDER}: nobody here signs in with a code "
                                         "(CONCERNS.md C8, C27)")
def test_a_wrong_code_approves_nothing(priya):
    payout = waiting(priya, big=True)
    page = priya.enter_code(ask_again(priya, payout),
                            "000000" if phone_code() != "000000" else "111111")
    assert asks_for_a_code(page), "Keycloak should ask for the code again"
    assert priya.payouts()[payout]["approved_by"] is None


def test_a_grant_taken_away_before_the_step_up_approves_nothing(priya, take_finance):
    """Her session still says `finance`; the step-up's new token doesn't, and that counts."""
    payout = waiting(priya, big=True)
    take_finance()
    page = step_up(priya, payout)
    assert page.status_code == 403 and "no grant for payouts any more" in page.text
    # Her session now has the roles of the new token.
    assert priya.get("/payouts").status_code == 403


def test_someone_else_signing_in_approves_nothing(priya):
    payout = waiting(priya, big=True)
    page = ask_again(priya, payout)
    if KEYCLOAK:
        # Keycloak asks Priya's code: there is no one else to be on that page.
        assert 'id="kc-attempted-username" value="priya" readonly' in page.text
    else:
        page = priya.follow(pages.fill_in(priya, page, "omar", REALM))
        assert page.status_code == 403 and "someone else's" in page.text
    assert priya.payouts()[payout]["approved_by"] is None


def test_a_step_up_finishes_only_in_the_browser_that_started_it(priya):
    """Login CSRF: someone lures Priya's browser to the end of a sign-in they started. The
    state isn't bound to her browser, so the app refuses it."""
    sent = Browser().get("/login")
    stranger_state = parse_qs(urlsplit(sent.headers["location"]).query)["state"][0]
    answer = priya.get(f"/callback?code=whatever&state={stranger_state}")
    assert answer.status_code == 400 and "wasn't started in this browser" in answer.text


@pages.runs_on("idp", why="the full provider's refusal: Keycloak says `mfa` after the code, "
                          "the mock nothing (CONCERNS.md C27)")
def test_the_provider_refuses_a_second_factor_its_upstream_cant_vouch_for(priya):
    """`acr_values=mfa`: lib/realm.rhai lists the level, but the idp-mock upstream sends no acr
    for the `acr_map` to count, so the provider says no rather than pass a weaker sign-in."""
    found = pages.endpoints(REALM)
    assert found["acr_values_supported"] == ["pwd", "mfa"]
    ask = {"response_type": "code", "client_id": "payouts", "redirect_uri": f"{PAYOUTS}/callback",
           "scope": "openid", "state": "s", "nonce": "n", "code_challenge": "x" * 43,
           "code_challenge_method": "S256", "acr_values": "mfa"}
    page = pages.through(priya, priya.get(found["authorization_endpoint"], params=ask))
    if not page.is_redirect:
        page = pages.fill_in(priya, page, "priya", REALM)
    back = parse_qs(urlsplit(urljoin(str(page.url), page.headers["location"])).query)
    assert back["error"] == ["access_denied"]
    assert "not strong enough" in back["error_description"][0]
