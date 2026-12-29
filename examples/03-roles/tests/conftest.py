import httpx
import pytest

from browser import APP, REALM, Browser, pages


@pytest.fixture(scope="session")
def running_app():
    try:
        problem = None if httpx.get(f"{APP}/v1/ready", timeout=2).is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"no app at {APP}, start it with ./start.sh: {problem}", pytrace=False)


@pytest.fixture
def browser(running_app) -> Browser:
    return Browser()


def administrator() -> httpx.Client:
    """Keycloak's administrator. The token lasts about a minute."""
    token = httpx.post(
        f"{pages.KEYCLOAK}/realms/master/protocol/openid-connect/token",
        data={"grant_type": "password", "client_id": "admin-cli",
              "username": "admin", "password": "demo-admin"},
    ).raise_for_status().json()["access_token"]
    return httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=4)


@pytest.fixture
def give_role():
    """give_role(username, role): undone after the test."""
    if pages.PROVIDER != "keycloak":
        pytest.skip(f"{pages.PROVIDER}: a person has one role in a client, so a second can't be "
                    "added to the first (CONCERNS.md C6)")
    admin = administrator()
    base = REALM.replace("/realms/", "/admin/realms/")
    given = []

    def give(username: str, role: str) -> None:
        [user] = admin.get(f"{base}/users", params={"username": username, "exact": "true"}).json()
        [client] = admin.get(f"{base}/clients", params={"clientId": "roastery"}).json()
        found = admin.get(f"{base}/clients/{client['id']}/roles/{role}").raise_for_status().json()
        held = f"{base}/users/{user['id']}/role-mappings/clients/{client['id']}"
        given.append((held, [found]))
        admin.post(held, json=[found]).raise_for_status()

    yield give
    for held, roles in given:
        administrator().request("DELETE", held, json=roles).raise_for_status()
