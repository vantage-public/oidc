import httpx
import pytest


@pytest.fixture(scope="session")
def running_app():
    url = "http://127.0.0.1:8106"
    try:
        answer = httpx.get(f"{url}/v1/ready", timeout=2)
        problem = None if answer.is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"no library at {url}, start it with ./start.sh: {problem}", pytrace=False)
