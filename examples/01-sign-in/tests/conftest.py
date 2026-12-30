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
def change_email():
    """change_email(username, new): undone after the test. At Keycloak through its admin API, at
    the Vantage provider in its people table."""
    if pages.PROVIDER == "idp":
        undo = []
        yield lambda username, new: undo.append(pages.change_email("vantage-oidc", username, new))
        for step in undo:
            step()
        return
    admin = administrator()
    users = REALM.replace("/realms/", "/admin/realms/") + "/users"
    before = []

    def change(username: str, new: str) -> None:
        [user] = admin.get(users, params={"username": username, "exact": "true"}).json()
        before.append(user)
        admin.put(f"{users}/{user['id']}", json={**user, "email": new}).raise_for_status()

    yield change
    for user in before:
        administrator().put(f"{users}/{user['id']}", json=user).raise_for_status()
