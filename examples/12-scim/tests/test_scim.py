"""What the example promises. Needs the apps: PROVIDER=idp ./start.sh.

HR's changes stay at the provider, so each test first puts the people it needs as it wants
them: hired or fired, in the Kitchen team or not."""

from __future__ import annotations

import time
from urllib.parse import parse_qs, urlsplit

import httpx

from browser import REALM, Browser, pages, run_hr

MAYA = "6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a01"   # in the directory from the start, not from HR


def refused(page: httpx.Response) -> str:
    """Why the provider sent the browser back without a sign-in."""
    assert page.status_code == 400 and "/callback" in str(page.url), page.text[:300]
    return parse_qs(urlsplit(str(page.url)).query)["error_description"][0]


def signed_out_within(browser: Browser, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if browser.me().status_code == 401:
            return True
        time.sleep(0.2)
    return False


def test_nobody_hr_hasnt_hired_gets_in():
    run_hr("fire", "sara")      # never hired on a fresh directory; fired after an earlier run
    reason = refused(Browser().sign_in("sara"))
    assert reason in ("nobody here has that email", "this account is switched off")


def test_a_hire_in_the_kitchen_team_sees_the_rota():
    assert run_hr("hire", "lucas").endswith("into Kitchen")
    lucas = Browser()
    lucas.sign_in("lucas")
    assert lucas.me().json()["name"] == "Lucas Ferreira"
    shifts = lucas.get("/shifts", headers={"Accept": "application/json"}).json()
    assert sorted(s["station"] for s in shifts if s["mine"]) == ["Breakfast line", "Grill", "Prep"]


def test_out_of_the_team_the_rota_turns_them_away_at_the_next_sign_in():
    run_hr("hire", "sara")
    run_hr("team", "sara", "none")
    try:
        page = Browser().sign_in("sara")
        assert page.status_code != 200 and "kitchen team" in page.text, page.text[:300]
    finally:
        run_hr("team", "sara", "Kitchen")
    sara = Browser()
    sara.sign_in("sara")
    assert sara.me().json()["name"] == "Sara Nyberg"


def test_firing_someone_ends_their_open_session_at_once():
    run_hr("hire", "lucas")
    lucas = Browser()
    lucas.sign_in("lucas")
    assert lucas.me().status_code == 200
    run_hr("fire", "lucas")
    # The provider's back-channel logout reaches the rota, which ends the session there.
    assert signed_out_within(lucas, 3), "the rota still has Lucas signed in"
    assert refused(Browser().sign_in("lucas")) == "this account is switched off"
    # Hired again, he signs in again: the old session stays ended.
    run_hr("hire", "lucas")
    assert lucas.me().status_code == 401
    lucas.sign_in("lucas")
    assert lucas.me().status_code == 200


def test_scim_sees_only_the_people_it_made(hr_system):
    run_hr("hire", "lucas")
    with hr_system.scim() as api:
        listed = api.get("/Users").json()["Resources"]
        assert {u["externalId"] for u in listed} <= {"hr-1042", "hr-1043"}
        assert "lucas@example.com" in {u["userName"] for u in listed}
        # Maya was in the directory before HR: SCIM can't see her, or switch her off.
        assert api.get(f"/Users/{MAYA}").status_code == 404
        off = {"schemas": [hr_system.PATCH],
               "Operations": [{"op": "replace", "value": {"active": False}}]}
        assert api.patch(f"/Users/{MAYA}", json=off).status_code == 404
    # She still signs in: the rota turns her away as no cook, not the provider as switched off.
    page = Browser().sign_in("maya")
    assert "kitchen team" in page.text, page.text[:300]


def test_scim_takes_only_a_token_made_for_it(hr_system):
    scim = hr_system.SCIM
    assert httpx.get(f"{scim}/Users").status_code == 401
    assert httpx.get(f"{scim}/Users", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    # HR's own token, but for the provider in general rather than for SCIM.
    found = pages.endpoints(REALM)
    token = httpx.post(found["token_endpoint"], data={
        "grant_type": "client_credentials", "client_id": "hr",
        "client_assertion_type": hr_system.JWT_BEARER,
        "client_assertion": hr_system.TOKEN_FILE.read_text().strip()})
    if token.is_success:
        bearer = {"Authorization": f"Bearer {token.json()['access_token']}"}
        assert httpx.get(f"{scim}/Users", headers=bearer).status_code == 401
