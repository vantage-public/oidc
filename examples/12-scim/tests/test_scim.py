"""What the example promises. Needs the apps: PROVIDER=idp ./start.sh.

HR's changes stay at the provider until it restarts, so each test first puts the people it needs
as it wants them: hired or fired, in the Kitchen team or not."""

from __future__ import annotations

import time

import httpx
import pytest

from browser import PROVIDER, Browser, admin, hr, run_hr

LUCAS = "lucas@example.com"           # a hire's login is their email
PASSWORD = "lucas-own-password"       # the one he sets from his invite
KITCHEN_ONLY = "The rota is for the kitchen team."


def person(external_id: str) -> dict:
    with admin() as desk:
        [found] = [p for p in desk.get("/people").raise_for_status().json()["data"]
                   if p.get("external_id") == external_id]
    return found


def methods(person_id: str) -> list[dict]:
    with admin() as desk:
        return desk.get("/methods", params={"person": person_id}).raise_for_status().json()["data"]


def invite(person_id: str) -> dict:
    """The admin's button: invite the hire. The mail a mailer would send."""
    with admin() as desk:
        desk.post("/invite", json={"person": person_id}).raise_for_status()
        return desk.get("/mail", params={"person": person_id}).raise_for_status().json()["data"][-1]


@pytest.fixture
def lucas() -> str:
    """Lucas, hired into the Kitchen team, with a password of his own: his person id."""
    run_hr("hire", "lucas")
    found = person("hr-1042")["id"]
    if not any(m["kind"] == "password" and m.get("subject") for m in methods(found)):
        assert Browser().accept_invite(invite(found), PASSWORD).status_code == 200
    return found


def signed_out_within(browser: Browser, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if browser.me().status_code == 401:
            return True
        time.sleep(0.2)
    return False


def test_a_hire_sets_a_password_from_the_invite_and_sees_the_rota():
    assert run_hr("hire", "lucas").endswith("into Kitchen")
    hired = person("hr-1042")
    assert hired["groups"] == ["Kitchen"] and hired["email"] == LUCAS
    mail = invite(hired["id"])
    assert mail["to"] == LUCAS

    done = Browser().accept_invite(mail, PASSWORD)
    assert done.status_code == 200, done.text[:300]
    lucas = Browser()
    page = lucas.sign_in(LUCAS, PASSWORD)
    assert page.status_code == 200, page.text[:300]
    assert lucas.me().json()["name"] == "Lucas Ferreira"
    shifts = lucas.get("/shifts", headers={"Accept": "application/json"}).json()
    assert sorted(s["station"] for s in shifts if s["mine"]) == ["Breakfast line", "Grill", "Prep"]

    # His first password sign-in switched the invite off: the link is no good any more.
    invites = [m for m in methods(hired["id"]) if m["kind"] == "invite"]
    assert invites and not any(m["enabled"] for m in invites)
    again = Browser().get(f"{PROVIDER.issuer}/setup", params={"code": mail["code"]})
    assert again.status_code in (403, 404), again.text[:300]


def test_out_of_the_team_the_rota_turns_them_away_at_the_next_sign_in(lucas):
    run_hr("team", "lucas", "none")
    try:
        page = Browser().sign_in(LUCAS, PASSWORD)
        assert page.status_code == 403 and KITCHEN_ONLY in page.text, page.text[:300]
    finally:
        run_hr("team", "lucas", "Kitchen")
    back = Browser()
    back.sign_in(LUCAS, PASSWORD)
    assert back.me().json()["name"] == "Lucas Ferreira"


def test_firing_someone_ends_their_open_session_at_once(lucas):
    browser = Browser()
    browser.sign_in(LUCAS, PASSWORD)
    assert browser.me().status_code == 200
    run_hr("fire", "lucas")
    try:
        # The provider ends his sessions at the write, and its back-channel logout reaches the
        # rota, which ends the session there: nobody else has to sign in anywhere first.
        assert signed_out_within(browser, 3), "the rota still has Lucas signed in"
        # His password still checks out, but the provider sends the rota its refusal.
        refused = Browser().sign_in(LUCAS, PASSWORD)
        assert refused.status_code == 400 and "/callback" in str(refused.url)
        assert refused.url.params["error_description"] == "this account is switched off"
    finally:
        run_hr("hire", "lucas")
    # Hired again, he signs in again: the old session stays ended.
    assert browser.me().status_code == 401
    browser.sign_in(LUCAS, PASSWORD)
    assert browser.me().status_code == 200


def test_scim_sees_only_the_people_it_made(hr_system, lucas):
    with hr_system.scim() as api:
        listed = api.get("/Users").json()["Resources"]
        assert {u["externalId"] for u in listed} == {"hr-1042"}
        # Maya was here before HR: SCIM can't see her, or switch her off.
        assert api.get("/Users/maya").status_code == 404
        off = {"schemas": [hr_system.PATCH],
               "Operations": [{"op": "replace", "value": {"active": False}}]}
        assert api.patch("/Users/maya", json=off).status_code == 404
    # Nor take Sara over: she has the email HR's record has, and is in a team already.
    taken = hr("hire", "sara", check=False)
    assert taken.returncode != 0 and "409" in taken.stdout + taken.stderr

    # Maya still signs in: the rota turns her away as no cook, not the provider.
    page = Browser().sign_in("maya")
    assert page.status_code == 403 and KITCHEN_ONLY in page.text, page.text[:300]
    # Sara was in the Kitchen team before HR: a cook.
    sara = Browser()
    sara.sign_in("sara")
    assert sara.me().json()["name"] == "Sara Nyberg"


def test_scim_takes_only_a_token_made_for_it(hr_system):
    scim = hr_system.SCIM
    assert httpx.get(f"{scim}/Users").status_code == 401
    assert httpx.get(f"{scim}/Users", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    def as_itself(account: str, **extra) -> httpx.Response:
        return httpx.post(PROVIDER.endpoints["token_endpoint"], data={
            "grant_type": "client_credentials", "client_id": account,
            "client_assertion_type": hr_system.JWT_BEARER,
            "client_assertion": (hr_system.TOKEN_FILE.parent / account).read_text().strip(),
            **extra})

    assert as_itself("hr", resource=scim).status_code == 200
    # HR's own proof, but for the provider in general rather than for SCIM: the `allow` hook
    # gives HR a token for SCIM and nothing else.
    token = as_itself("hr")
    assert token.status_code == 400 and token.json()["error"] == "invalid_target", token.text
    # Timesheets proves itself and may ask for tokens as itself, but the `allow` hook gives
    # SCIM tokens to HR alone.
    token = as_itself("timesheets", resource=scim)
    assert token.status_code == 400 and token.json()["error"] == "invalid_target", token.text
    assert as_itself("timesheets").status_code == 400
    # The rota has a secret, but no client_credentials grant: refused before the hook.
    token = httpx.post(PROVIDER.endpoints["token_endpoint"], data={
        "grant_type": "client_credentials", "client_id": "rota", "resource": scim,
        "client_secret": "demo-only-rota-client-secret-never-reuse"})
    assert token.json()["error"] == "unauthorized_client", token.text
