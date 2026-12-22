"""A browser as far as signing in needs one: cookies, redirects one at a time, Keycloak's form."""

from __future__ import annotations

import os
import time
from html.parser import HTMLParser
from urllib.parse import urljoin

import httpx

APP = os.environ.get("APP_URL", "http://localhost:8101")
PROVIDER = os.environ.get("PROVIDER_URL", "http://localhost:8180")
REALM = f"{PROVIDER}/realms/vantage-oidc"
SESSION_COOKIE = "vantage_session"
PASSWORD = "demo"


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
            time.sleep(float(answer.headers["retry-after"]))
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
        """Send Keycloak's sign-in form as `username`."""
        assert str(form_page.url).startswith(REALM), f"not the provider's form: {form_page.url}"
        action = form_action(form_page.text)
        return self.post(action, data={"username": username, "password": PASSWORD})

    def sign_in(self, username: str) -> httpx.Response:
        """The whole way: the app's /login, the provider's form, and back to the app."""
        return self.follow(self.fill_in(self.follow(self.get("/login")), username))

    def api(self, path: str) -> httpx.Response:
        """A read as the page's script makes it."""
        return self.get(path, headers={"Accept": "application/json"})

    def session_cookie(self) -> str | None:
        return next((c.value for c in self.http.cookies.jar if c.name == SESSION_COOKIE), None)


def form_action(page: str) -> str:
    """Where Keycloak's sign-in form posts to."""
    found: list[str] = []

    class Forms(HTMLParser):
        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "form" and attrs.get("id") == "kc-form-login":
                found.append(attrs["action"])

    Forms().feed(page)
    assert found, f"no sign-in form in: {page[:300]}"
    return found[0]
