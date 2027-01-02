"""A browser as far as signing in to the expense app needs one (see provider/pages.py)."""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urljoin

import httpx

EXAMPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXAMPLE.parents[1] / "provider"))
sys.path.insert(0, str(EXAMPLE))
import pages  # noqa: E402

EXPENSES = "http://127.0.0.1:8110"
PAYROLL = "http://127.0.0.1:8410/payroll"
# Only Vantage's provider: with PROVIDER=keycloak this skips the tests, there being no realm.
PROVIDER = pages.Provider(EXAMPLE, 10)


class Browser:
    def __init__(self) -> None:
        self.http = httpx.Client(timeout=10)

    def get(self, url: str, **kw) -> httpx.Response:
        return self.http.get(urljoin(EXPENSES, url), **kw)

    def post(self, url: str, **kw) -> httpx.Response:
        return self.http.post(urljoin(EXPENSES, url), **kw)

    def follow(self, answer: httpx.Response) -> httpx.Response:
        for _ in range(10):
            if not answer.is_redirect:
                return answer
            answer = self.get(urljoin(str(answer.url), answer.headers["location"]))
        raise AssertionError("too many redirects")

    def at_provider(self, answer: httpx.Response, username: str) -> httpx.Response:
        """The provider's pages from `answer` on, signing in as `username`, up to the redirect
        that leaves it."""
        page = PROVIDER.through(self, answer)
        if not page.is_redirect:
            page = PROVIDER.fill_in(self, page, username)
        return page

    def sign_in(self, username: str) -> httpx.Response:
        """The expense app's /login, the provider's pages, and back."""
        return self.follow(self.at_provider(self.get("/login"), username))

    def file(self, amount: int, note: str) -> httpx.Response:
        return self.post("/expenses", data={"amount": str(amount), "note": note})
