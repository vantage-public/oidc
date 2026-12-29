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


def end_at_provider(sid: str, id_token: str) -> None:
    """The provider ends one session. At Keycloak an administrator does, as with "Sign out"
    beside it in the console. The Vantage provider has no such page or API outside its own
    process (CONCERNS.md C10): a logout with the session's ID token as the hint ends it there."""
    if pages.PROVIDER != "keycloak":
        pages.end_session("vantage-oidc", id_token)
        return
    token = httpx.post(
        f"{pages.KEYCLOAK}/realms/master/protocol/openid-connect/token",
        data={"grant_type": "password", "client_id": "admin-cli",
              "username": "admin", "password": "demo-admin"},
    ).raise_for_status().json()["access_token"]
    sessions = REALM.replace("/realms/", "/admin/realms/") + "/sessions"
    headers = {"Authorization": f"Bearer {token}"}
    httpx.delete(f"{sessions}/{sid}", headers=headers, timeout=4).raise_for_status()
