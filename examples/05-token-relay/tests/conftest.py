import httpx
import pytest

from browser import APP, Browser

METERS = "http://127.0.0.1:8115"


@pytest.fixture(scope="session")
def running_apps():
    for name, url in (("portal", APP), ("Meter API", METERS)):
        try:
            answer = httpx.get(f"{url}/v1/ready", timeout=2)
            problem = None if answer.is_success else "it isn't ready"
        except httpx.HTTPError as error:
            problem = error
        if problem:
            pytest.fail(f"no {name} at {url}, start it with ./start.sh: {problem}", pytrace=False)


@pytest.fixture
def browser(running_apps) -> Browser:
    return Browser()
