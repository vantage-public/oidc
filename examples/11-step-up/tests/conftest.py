from __future__ import annotations

import httpx
import pytest

from browser import PAYOUTS, REALM, pages

PRIYA = "6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a05"


@pytest.fixture(scope="session", autouse=True)
def running_app():
    try:
        problem = None if httpx.get(PAYOUTS, timeout=2).is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"nothing at {PAYOUTS}, start it with ./start.sh: {problem}", pytrace=False)


def administrator() -> httpx.Client:
    """Keycloak's administrator. The token lasts about a minute."""
    token = httpx.post(
        f"{pages.KEYCLOAK}/realms/master/protocol/openid-connect/token",
        data={"grant_type": "password", "client_id": "admin-cli",
              "username": "admin", "password": "demo-admin"},
    ).raise_for_status().json()["access_token"]
    return httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=4)


@pytest.fixture
def take_finance():
    """take_finance(): Priya loses the role `finance` in payouts, as an admin would take it.
    Given back after the test."""
    if pages.PROVIDER == "idp-mock":
        pytest.skip("idp-mock: its people's roles can't change while it runs (CONCERNS.md C5)")
    undo = []

    def take() -> None:
        if pages.PROVIDER == "idp":
            with pages.directory() as db, db:
                row = db.execute("SELECT id, client, person, role FROM vantage_oidc_grant "
                                 "WHERE client = 'payouts' AND person = ?", (PRIYA,)).fetchone()
                db.execute("DELETE FROM vantage_oidc_grant WHERE id = ?", (row[0],))

            def give_back() -> None:
                with pages.directory() as db, db:
                    db.execute("INSERT INTO vantage_oidc_grant (id, client, person, role) "
                               "VALUES (?, ?, ?, ?)", row)
            undo.append(give_back)
            return
        admin = administrator()
        base = f"{pages.KEYCLOAK}/admin/realms/{REALM}"
        [user] = admin.get(f"{base}/users", params={"username": "priya", "exact": "true"}).json()
        [client] = admin.get(f"{base}/clients", params={"clientId": "payouts"}).json()
        role = admin.get(f"{base}/clients/{client['id']}/roles/finance").raise_for_status().json()
        held = f"{base}/users/{user['id']}/role-mappings/clients/{client['id']}"
        admin.request("DELETE", held, json=[role]).raise_for_status()
        undo.append(lambda: administrator().post(held, json=[role]).raise_for_status())

    yield take
    for step in undo:
        step()
