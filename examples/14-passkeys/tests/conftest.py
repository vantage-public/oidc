from __future__ import annotations

import httpx
import pytest

from browser import KIOSK, Browser, pages, phone

ONLY_IDP = "passkeys are Vantage's full provider's only: the idp-mock has none, and Keycloak's " \
           "aren't part of this demo (CONCERNS.md C33)"


@pytest.fixture(scope="session", autouse=True)
def running_app():
    if pages.PROVIDER != "idp":
        pytest.skip(f"{pages.PROVIDER}: {ONLY_IDP}")
    try:
        problem = None if httpx.get(KIOSK, timeout=2).is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"nothing at {KIOSK}, start it with ./start.sh: {problem}", pytrace=False)
    if Browser().locked_out():
        pytest.fail("passkey sign-in from here is locked from the last run: wait 15 minutes, or "
                    "restart the provider (../../provider/stop.sh, then ./start.sh)", pytrace=False)


@pytest.fixture
def manager() -> Browser:
    """Dana, the night manager, signed in at the kiosk's /manager."""
    dana = Browser()
    page = dana.manager_sign_in("dana")
    assert page.status_code == 200 and "Signed in as Dana Okoye" in page.text, page.text[:300]
    return dana


@pytest.fixture
def enrolled(manager):
    """enrolled(username): a phone with a new passkey of theirs, from the manager's link, made
    in a browser of its own (the phone's: it has never signed in)."""
    def enrol(username: str):
        link = manager.enrolment_link(username)
        assert link.status_code == 200, link.text
        held = phone()
        saved = Browser().enrol(link.json()["link"], held)
        assert saved.status_code == 200, saved.text
        return held
    return enrol
