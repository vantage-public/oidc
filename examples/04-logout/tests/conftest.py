import httpx
import pytest

from browser import APP, PROVIDER, Browser, pages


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


def end_at_provider(username: str, sid: str) -> None:
    """The provider signs a doctor out, as an administrator would. At Keycloak: their session,
    as "Sign out" beside it in the console. At the Vantage provider: every session of theirs,
    with the admin desk's `end_sessions` (idp/action/end_sessions.yaml)."""
    if pages.PROVIDER != "keycloak":
        with PROVIDER.idp_admin() as admin:
            ended = admin.post(f"/end-sessions/{username}").raise_for_status().json()
        assert ended["ended"] >= 1, ended
        return
    with PROVIDER.keycloak_admin() as admin:
        admin.delete(f"/sessions/{sid}").raise_for_status()
