"""What the example promises. Needs the app: ./start.sh, with the same PROVIDER.

Each test starts with every payout waiting (conftest.py). Approvals from a step-up stay in the
app's memory for 5 minutes, or until used."""

from __future__ import annotations

import html
import json
import re
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx
import pytest

from browser import APP, PROVIDER, Browser, asks_for_a_code, pages, phone_code

SMALL, BIG, HUGE = "p-1", "p-2", "p-4"      # 4,200, 18,500 and 26,000 euros
OTHER_BIG = "p-6"                            # 41,000
IDP = pages.PROVIDER == "idp"


@pytest.fixture
def priya() -> Browser:
    browser = Browser()
    page = browser.sign_in("priya")
    assert str(page.url) == f"{APP}/" and page.status_code == 200, page.url
    assert browser.api("/me").json()["name"] == "Priya Shah"
    return browser


def refused(browser: Browser, payout: str) -> dict:
    """Approve, and be told to sign in again first."""
    answer = browser.approve(payout)
    assert answer.status_code == 403, answer.text
    problem = answer.json()
    assert problem["type"] == "step_up_needed", problem
    return problem


def ask_again(browser: Browser, payout: str) -> httpx.Response:
    """Approve a big payout, open the sign-in address it gives, and get the provider's page."""
    problem = refused(browser, payout)
    assert problem["sign_in"].startswith("/api/step-up/")
    sent = browser.get(f"{problem['sign_in']}?return_to=/")
    assert sent.status_code == 302 and PROVIDER.at_provider(sent.headers["location"]), sent.text
    return PROVIDER.through(browser, sent)


def sign_in_again(browser: Browser, page: httpx.Response, username: str = "priya",
                  code: str | None = None) -> httpx.Response:
    """On the provider's pages: the password where it asks for it (this provider always does;
    Keycloak too, after max_age=0), then the code on their phone. The redirect back, after."""
    if PROVIDER.at_sign_in(page):
        page = PROVIDER.fill_in(browser, page, username)
    if asks_for_a_code(page):
        page = browser.enter_code(page, code or phone_code(username))
    return page


def test_only_finance_sees_the_payouts():
    maya = Browser()
    maya.sign_in("maya")
    answer = maya.api("/payouts")
    assert answer.status_code == 403 and "You have no grant for payouts." in answer.text
    assert Browser().api("/payouts").status_code == 401


def test_a_small_payout_needs_only_the_sign_in_she_has(priya):
    answer = priya.approve(SMALL)
    assert answer.status_code == 200, answer.text
    assert answer.json()["approved_acr"] == "pwd"
    assert priya.payouts()[SMALL]["approved_acr"] == "pwd"


def test_a_big_payout_asks_for_a_fresh_sign_in_with_the_code_for_that_payout(priya):
    problem = refused(priya, BIG)
    assert problem["detail"] == "step-up needed: sign in again to approve this"
    sent = priya.get(f"{problem['sign_in']}?return_to=/")
    asked = parse_qs(urlsplit(sent.headers["location"]).query)
    assert asked["max_age"] == ["0"] and asked["acr_values"] == ["mfa"]
    assert asked["login_hint"] == ["priya@example.com"]
    if IDP:
        # This provider lists vantage_step_up in its discovery, so the payout goes with it.
        assert json.loads(asked["authorization_details"][0]) == [{
            "type": "vantage_step_up", "action": "approve",
            "details": {"type": "payout", "payee": "Roastworks GmbH", "amount": 18500,
                        "currency": "EUR"}}]
    else:
        # Keycloak lists no types and refuses the ones it doesn't know: none are sent.
        assert "authorization_details" not in asked, asked
    # Her session at the provider doesn't do: it asks again, and for the code.
    page = PROVIDER.through(priya, sent)
    assert not page.is_redirect, page.headers.get("location")
    if IDP:
        # max_age=0: this provider asks for the password again before the code, whatever
        # session she has there.
        assert PROVIDER.at_sign_in(page), page.text[:300]
    if PROVIDER.at_sign_in(page):
        page = PROVIDER.fill_in(priya, page, "priya")
    assert asks_for_a_code(page), page.text[:300]
    assert priya.payouts()[BIG]["approved_by"] is None


def test_a_big_payout_is_approved_after_the_step_up_once(priya):
    back = sign_in_again(priya, ask_again(priya, BIG))
    page = priya.follow(back)
    assert str(page.url) == f"{APP}/" and page.status_code == 200, page.text[:300]
    # Her session is as it was; the approval waits for the run it was for.
    assert priya.payouts()[BIG]["approved_by"] is None
    # Not another payout's.
    refused(priya, OTHER_BIG)
    answer = priya.approve(BIG)
    assert answer.status_code == 200, answer.text
    assert answer.json()["approved_acr"] == "mfa"
    assert priya.payouts()[BIG]["approved_acr"] == "mfa"
    # Used: the next run asks again, even for the same payout.
    refused(priya, BIG)


def test_a_payout_changed_after_the_approval_needs_a_new_one(priya, change_amount):
    priya.follow(sign_in_again(priya, ask_again(priya, BIG)))
    change_amount(BIG, 19500)
    answer = priya.approve(BIG)
    # A failed run (422), not a new step_up_needed: the page shows the words.
    assert answer.status_code == 422, answer.text
    assert answer.json()["detail"] == "This changed after you approved it. Approve it again."
    assert priya.payouts()[BIG]["approved_by"] is None
    # The approval is gone, not kept for the old amount.
    change_amount(BIG, 18500)
    refused(priya, BIG)


def test_a_wrong_code_approves_nothing(priya):
    """One wrong code. Five in 15 minutes lock Priya out at either provider: run the tests
    again within that and restart the provider first (README, Reset)."""
    page = sign_in_again(priya, ask_again(priya, BIG), code="000000")   # 1 in a million it's right
    assert asks_for_a_code(page), "the provider should ask for the code again"
    refused(priya, BIG)
    assert priya.payouts()[BIG]["approved_by"] is None


def restart_sign_in(browser: Browser, page: httpx.Response) -> httpx.Response:
    """Keycloak keeps who is signed in and asks only for her code, with a "Restart login"
    button beside her name. Someone else presses it first, then signs in as themselves."""
    if PROVIDER.at_sign_in(page):
        return page
    [restart] = re.findall(r'id="reset-login"[^>]*location\.href=\'([^\']+)\'', page.text)
    return PROVIDER.through(browser, browser.get(urljoin(str(page.url), html.unescape(restart))))


def test_someone_else_signing_in_approves_nothing(priya):
    """Omar, in finance with a phone of his own, signs in on Priya's step-up."""
    page = restart_sign_in(priya, ask_again(priya, BIG))
    back = priya.follow(sign_in_again(priya, page, "omar"))
    assert back.status_code == 403, back.text[:300]
    assert "That sign-in is someone else's; nothing was approved." in back.text
    refused(priya, BIG)
    assert priya.payouts()[BIG]["approved_by"] is None


@pytest.mark.skipif(not IDP, reason="Keycloak gets no authorization_details (RFC 9396): "
                                    "it can't refuse on them")
def test_the_provider_refuses_a_payout_over_its_own_limit(priya):
    """The provider reads the payout from authorization_details and says no over 20,000."""
    back = sign_in_again(priya, ask_again(priya, HUGE))
    target = urljoin(str(back.url), back.headers.get("location", ""))
    assert back.is_redirect and target.startswith(f"{APP}/api/callback"), back.text[:300]
    said = parse_qs(urlsplit(target).query)
    assert said["error"] == ["access_denied"], said
    assert "Payouts over 20,000 need two approvers." in said["error_description"][0]
    priya.follow(back)
    refused(priya, HUGE)


def test_only_her_sign_in_approves_on_her_address(priya):
    """The sign-in address opens in any browser (it is hers to finish on another device), but
    only her own sign-in there approves, and only for her session."""
    problem = refused(priya, BIG)
    omar = Browser()
    page = PROVIDER.through(omar, omar.get(f"{problem['sign_in']}?return_to=/"))
    back = omar.follow(sign_in_again(omar, page, "omar"))
    assert back.status_code == 403 and "someone else's" in back.text, back.text[:300]
    refused(priya, BIG)


def test_a_sign_in_finishes_only_in_the_browser_that_started_it(priya):
    """Login CSRF: someone lures Priya's browser to the end of a sign-in they started."""
    sent = Browser().get("/api/login")
    stranger_state = parse_qs(urlsplit(sent.headers["location"]).query)["state"][0]
    answer = priya.get(f"/api/callback?code=whatever&state={stranger_state}")
    assert answer.status_code == 400, answer.text[:200]


@pytest.mark.skipif(not IDP, reason="Keycloak lists its realm's levels (0, 1); the client's "
                                    "acr.loa.map names aren't in discovery")
def test_the_provider_lists_mfa():
    assert PROVIDER.endpoints["acr_values_supported"] == ["pwd", "mfa"]
