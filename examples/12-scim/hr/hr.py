"""The HR system, as far as the provider sees it: it hires, moves and fires people, and tells
the provider over SCIM 2.0 each time. Its records are hr/staff.json; the employee number is the
SCIM `externalId`.

    python3 hr/hr.py hire lucas        # a person at the provider, in their team
    python3 hr/hr.py team lucas none   # out of the Kitchen team (or: team lucas Kitchen)
    python3 hr/hr.py fire lucas        # switched off: every session of theirs ends
    python3 hr/hr.py list              # the people SCIM sees

It proves who it is with its platform's token (workload/issuer.py writes it to
data/tokens/hr): `client_credentials` for `resource={issuer}/scim/v2`. No secret. ISSUER names
the provider (http://127.0.0.1:8212)."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import httpx

ISSUER = os.environ.get("ISSUER", "http://127.0.0.1:8212")
SCIM = f"{ISSUER}/scim/v2"
HERE = Path(__file__).parent
TOKEN_FILE = Path(os.environ.get("HR_TOKEN", HERE.parent / "data" / "tokens" / "hr"))
STAFF = json.loads((HERE / "staff.json").read_text())
USER = "urn:ietf:params:scim:schemas:core:2.0:User"
PATCH = "urn:ietf:params:scim:api:messages:2.0:PatchOp"
JWT_BEARER = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
TEAMS = ["Kitchen"]                 # HR's teams: group names at the provider


def scim() -> httpx.Client:
    """A client for the provider's SCIM API, with a token made for it alone."""
    found = httpx.get(f"{ISSUER}/.well-known/openid-configuration", timeout=10).json()
    token = httpx.post(found["token_endpoint"], timeout=10, data={
        "grant_type": "client_credentials", "client_id": "hr", "resource": SCIM,
        "client_assertion_type": JWT_BEARER,
        "client_assertion": TOKEN_FILE.read_text().strip()})
    if token.is_error:
        raise SystemExit(f"the provider gave no token: {token.text}")
    return httpx.Client(base_url=SCIM, timeout=10, headers={
        "Authorization": f"Bearer {token.json()['access_token']}",
        "Content-Type": "application/scim+json", "Accept": "application/scim+json"})


def checked(answer: httpx.Response) -> dict:
    if answer.is_error:
        raise SystemExit(f"{answer.request.method} {answer.request.url.path}: "
                         f"{answer.status_code} {answer.text}")
    return answer.json() if answer.content else {}


def find(api: httpx.Client, employee: str) -> dict | None:
    """The provider's user for an employee number, if SCIM made one."""
    found = checked(api.get("/Users", params={"filter": f'externalId eq "{employee}"'}))
    return (found.get("Resources") or [None])[0]


def patch(api: httpx.Client, path: str, *operations: dict) -> dict:
    return checked(api.patch(path, json={"schemas": [PATCH], "Operations": list(operations)}))


def join(api: httpx.Client, user: str, team: str | None) -> None:
    """In `team` and no other (None: in none). A group is the people SCIM sees whose `groups`
    list has its name: one nobody HR made is in yet isn't there (404), and adding a member to
    it makes it."""
    for group in TEAMS:
        found = api.get(f"/Groups/{group}")
        members = set() if found.status_code == 404 else \
            {m["value"] for m in checked(found).get("members", [])}
        if group == team and user not in members:
            patch(api, f"/Groups/{group}", {"op": "add", "path": "members", "value": [{"value": user}]})
        elif group != team and user in members:
            patch(api, f"/Groups/{group}", {"op": "remove", "path": f'members[value eq "{user}"]'})


def hire(api: httpx.Client, who: str) -> str:
    person = STAFF[who]
    user = find(api, person["employee"])
    if user is None:
        user = checked(api.post("/Users", json={
            "schemas": [USER], "externalId": person["employee"], "userName": person["email"],
            "name": {"givenName": person["given"], "familyName": person["family"]},
            "active": True}))
    elif not user.get("active"):
        user = patch(api, f"/Users/{user['id']}", {"op": "replace", "value": {"active": True}})
    join(api, user["id"], person["team"])
    return f"hired {who} ({user['id']}) into {person['team']}"


def fire(api: httpx.Client, who: str) -> str:
    user = find(api, STAFF[who]["employee"])
    if user is None:
        return f"{who} was never hired"
    # The provider ends every session of theirs before it answers, and tells the apps.
    patch(api, f"/Users/{user['id']}", {"op": "replace", "value": {"active": False}})
    return f"fired {who}: switched off, every session ended"


def team(api: httpx.Client, who: str, name: str) -> str:
    user = find(api, STAFF[who]["employee"])
    if user is None:
        return f"{who} was never hired"
    join(api, user["id"], None if name == "none" else name)
    return f"{who} is in {name}"


def listed(api: httpx.Client) -> str:
    found = checked(api.get("/Users")).get("Resources", [])
    return "\n".join(f"{u['externalId']}  {u['userName']:<20} {'on' if u['active'] else 'off'}"
                     for u in found) or "nobody"


def main(argv: list[str]) -> int:
    commands = {"hire": hire, "fire": fire, "team": team, "list": listed}
    if not argv or argv[0] not in commands:
        print(__doc__)
        return 2
    for _ in range(20):           # the platform writes the token at its first start
        if TOKEN_FILE.exists():
            break
        time.sleep(0.5)
    with scim() as api:
        print(commands[argv[0]](api, *argv[1:]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
