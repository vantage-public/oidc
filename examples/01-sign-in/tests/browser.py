"""A browser as far as signing in needs one: cookies, redirects one at a time, the provider's
pages (Keycloak's form, or the Vantage provider's: see provider/pages.py)."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import httpx

EXAMPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXAMPLE.parents[1] / "provider"))
import pages  # noqa: E402

APP = "http://localhost:8101"
PROVIDER = pages.Provider(EXAMPLE, 1)
SESSION_COOKIE = "vantage_session"


class Browser:
    def __init__(self) -> None:
        self.http = httpx.Client(timeout=4, headers={"Accept": "text/html"})

    def get(self, url: str, **kw) -> httpx.Response:
        return self._send("GET", url, **kw)

    def post(self, url: str, **kw) -> httpx.Response:
        return self._send("POST", url, **kw)

    def _send(self, method: str, url: str, **kw) -> httpx.Response:
        """One request, no redirect followed. The app limits sign-in requests per address (ten,
        then one a second), and a run of these tests can reach that: wait as long as it says."""
        for _ in range(4):
            answer = self.http.request(method, urljoin(APP, url), **kw)
            if answer.status_code != 429:
                break
            time.sleep(float(answer.headers.get("retry-after", "1")))
        # Keycloak marks its cookies `Secure`. A browser sends those to http://localhost too;
        # Python's cookie jar wouldn't.
        for cookie in self.http.cookies.jar:
            cookie.secure = False
        return answer

    def follow(self, answer: httpx.Response, stop_at: str | None = None) -> httpx.Response:
        """Follow redirects to a page, or to the redirect that points at `stop_at`."""
        for _ in range(10):
            if not answer.is_redirect:
                return answer
            target = urljoin(str(answer.url), answer.headers["location"])
            if stop_at and target.startswith(stop_at):
                return answer
            answer = self.get(target)
        raise AssertionError(f"too many redirects, the last to {target}")

    def fill_in(self, form_page: httpx.Response, username: str) -> httpx.Response:
        """Sign in on the provider's page as `username`, up to its redirect back to the app."""
        return PROVIDER.fill_in(self, form_page, username)

    def sign_in(self, username: str) -> httpx.Response:
        """The whole way: the app's /login, the provider's page, and back to the app."""
        return self.follow(self.fill_in(self.follow(self.get("/login")), username))

    def api(self, path: str) -> httpx.Response:
        """A read as the page's script makes it."""
        return self.get(path, headers={"Accept": "application/json"})

    def session_cookie(self) -> str | None:
        return next((c.value for c in self.http.cookies.jar if c.name == SESSION_COOKIE), None)
