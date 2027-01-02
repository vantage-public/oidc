import httpx
import pytest

from browser import APP, PROVIDER, Browser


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


@pytest.fixture
def change_email():
    """change_email(username, new) at the provider: Keycloak's admin API, or the Vantage
    provider's admin desk. Undone after the test."""
    undo = []
    yield lambda username, new: undo.append(PROVIDER.change_person(username, email=new))
    for step in reversed(undo):
        step()
