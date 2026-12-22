import httpx
import pytest

from browser import APP, PROVIDER, REALM, Browser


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


def end_at_provider(sid: str) -> None:
    """An administrator ends one session, as with "Sign out" beside it in the Keycloak console."""
    token = httpx.post(
        f"{PROVIDER}/realms/master/protocol/openid-connect/token",
        data={"grant_type": "password", "client_id": "admin-cli",
              "username": "admin", "password": "demo-admin"},
    ).raise_for_status().json()["access_token"]
    sessions = REALM.replace("/realms/", "/admin/realms/") + "/sessions"
    headers = {"Authorization": f"Bearer {token}"}
    httpx.delete(f"{sessions}/{sid}", headers=headers, timeout=4).raise_for_status()
