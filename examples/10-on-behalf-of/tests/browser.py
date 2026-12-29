"""A browser as far as signing in to the expense app needs one (see provider/pages.py)."""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urljoin

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "provider"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pages  # noqa: E402

EXPENSES = "http://127.0.0.1:8110"
PAYROLL = "http://127.0.0.1:8111/payroll"
REALM = "vantage-oidc"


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

    def sign_in(self, username: str) -> httpx.Response:
        """The expense app's /login, the provider's pages, and back."""
        page = pages.through(self, self.get("/login"))
        if not page.is_redirect:
            page = pages.fill_in(self, page, username, REALM)
        return self.follow(page)

    def file(self, amount: int, note: str) -> httpx.Response:
        return self.post("/expenses", data={"amount": str(amount), "note": note})
