from __future__ import annotations

import httpx
import pytest

# browser.py is imported in the fixtures, not here: with PROVIDER=keycloak, pages.Provider skips
# the test module (this example has no Keycloak realm), and a skip while conftest.py loads would
# stop pytest instead.


@pytest.fixture(scope="session", autouse=True)
def running_app():
    from browser import KIOSK, Browser
    try:
        problem = None if httpx.get(KIOSK, timeout=2).is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"nothing at {KIOSK}, start it with PROVIDER=idp ./start.sh: {problem}",
                    pytrace=False)
    if Browser().locked_out():
        pytest.fail("passkey sign-in from here is locked from the last run: wait 15 minutes, or "
                    "restart ./start.sh (the provider keeps its locks in memory)", pytrace=False)


@pytest.fixture
def manager():
    """Dana, the night manager, signed in at the kiosk's /manager with her password."""
    from browser import Browser
    dana = Browser()
    page = dana.manager_sign_in("dana")
    assert page.status_code == 200 and "Signed in as Dana Okoye" in page.text, page.text[:300]
    return dana


@pytest.fixture
def enrolled(manager):
    """enrolled(username): a phone with a new passkey of theirs, from the manager's link, made
    in a browser of its own (the phone's: it has never signed in)."""
    from browser import Browser, phone

    def enrol(username: str):
        link = manager.enrolment_link(username)
        assert link.status_code == 200, link.text
        held = phone()
        saved = Browser().enrol(link.json()["link"], held)
        assert saved.status_code == 200, saved.text
        return held
    return enrol
