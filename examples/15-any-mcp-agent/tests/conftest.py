from __future__ import annotations

import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from urllib.parse import urljoin

import httpx
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "agent"))
sys.path.insert(0, str(HERE.parents[1] / "provider"))
import pages  # noqa: E402
from agent import CALLBACK, Agent, Home  # noqa: E402

DESK = "http://127.0.0.1:8115"


@pytest.fixture(scope="session")
def provider() -> pages.Provider:
    """Vantage's provider of this example. With PROVIDER=keycloak this skips: there is no
    keycloak/realm.json (Keycloak's metadata-document clients are off in this setup)."""
    return pages.Provider(HERE, 15)


@pytest.fixture(scope="session", autouse=True)
def running_app(provider):
    try:
        answer = httpx.get(f"{DESK}/v1/ready", timeout=2)
        problem = None if answer.is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"no on-call desk at {DESK}, start it with PROVIDER=idp ./start.sh: {problem}",
                    pytrace=False)


@pytest.fixture(scope="session")
def home():
    """The agent's own address, serving its document, as it does while it runs."""
    served = Home()
    yield served
    served.close()


class Browser:
    """The engineer's browser, as provider/pages.py drives it."""

    def __init__(self, provider: pages.Provider) -> None:
        self.provider = provider
        self.http = httpx.Client(timeout=5)

    def get(self, url: str, **kw) -> httpx.Response:
        return self.http.get(url, **kw)

    def post(self, url: str, **kw) -> httpx.Response:
        return self.http.post(url, **kw)

    def sign_in(self, url: str, username: str) -> httpx.Response:
        """From the agent's sign-in address to the provider's redirect back to the agent."""
        answer = self.provider.through(self, self.get(url))
        if not answer.is_redirect:
            answer = self.provider.fill_in(self, answer, username)
        return answer


@pytest.fixture
def sign_in(home, provider):
    """sign_in(username): Night Owl, signed in as them, and connected to the desk."""
    def run(username: str, agent: Agent | None = None) -> Agent:
        agent = agent or Agent()
        back = Browser(provider).sign_in(agent.begin(), username)
        target = urljoin(str(back.url), back.headers["location"])
        assert target.startswith(CALLBACK), target
        assert httpx.get(target, timeout=5).status_code == 200      # the browser, back home
        agent.finish(home.returned[-1])
        return agent
    return run


@pytest.fixture
def incidents():
    """The desk's data/app.db; acknowledgements made in a test are taken back after it."""
    db = HERE / "data" / "app.db"
    yield db
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE incident SET acknowledged_by = NULL WHERE id IN ('inc-41', 'inc-42')")
