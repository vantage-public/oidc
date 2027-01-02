"""A browser as far as signing in needs one: cookies, redirects one at a time, the provider's
pages (Keycloak's forms, or the Vantage provider's: see provider/pages.py). And Maya's phone."""

from __future__ import annotations

import hashlib
import hmac
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import httpx

EXAMPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXAMPLE.parents[1] / "provider"))
import pages  # noqa: E402

APP = "http://localhost:8108"
PROVIDER = pages.Provider(EXAMPLE, 8)
PHONE_KEY = b"demo-only-phone-key"      # as in web/phone.html


def phone_code(steps_ahead: int = 0) -> str:
    """The code on the phone (RFC 6238), or the one that many steps of 30 seconds later."""
    step = int(time.time()) // 30 + steps_ahead
    digest = hmac.new(PHONE_KEY, step.to_bytes(8, "big"), hashlib.sha1).digest()
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start:start + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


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

    def follow(self, answer: httpx.Response) -> httpx.Response:
        """Follow redirects to a page."""
        for _ in range(10):
            if not answer.is_redirect:
                return answer
            answer = self.get(urljoin(str(answer.url), answer.headers["location"]))
        raise AssertionError(f"too many redirects, the last to {answer.url}")

    def enter_password(self, username: str) -> httpx.Response:
        """The page after the password: the app's, or the provider's form for the code."""
        return self.send_password(self.follow(self.get("/api/login")), username)

    def send_password(self, form: httpx.Response, username: str) -> httpx.Response:
        return self.follow(PROVIDER.fill_in(self, form, username))

    def enter_code(self, form: httpx.Response, code: str) -> httpx.Response:
        """The code on the provider's form: the app's page after it, or the form again."""
        if pages.PROVIDER == "keycloak":
            return self.follow(self.post(form_action(form.text), data={"otp": code}))
        [(action, hidden)] = [(a, h) for a, h in pages.forms(form.text)
                              if a.endswith("/authorize/require")]
        answer = self.post(urljoin(str(form.url), action), data={**hidden, "code": code},
                           headers={"Origin": PROVIDER.issuer})
        return self.follow(PROVIDER.through(self, answer))

    def api(self, path: str) -> httpx.Response:
        """A read as the page's script makes it."""
        return self.get(f"/api{path}", headers={"Accept": "application/json"})

    def delete(self, path: str) -> httpx.Response:
        return self._send("DELETE", f"/api{path}", headers={"Accept": "application/json", "Origin": APP})


def asks_for_a_code(page: httpx.Response) -> bool:
    """Whether `page` is the provider's form for the code: Keycloak's, or the step the Vantage
    provider's `sign_in` hook asked for with require("otp")."""
    if not PROVIDER.at_provider(page.url):
        return False
    if pages.PROVIDER == "keycloak":
        return 'name="otp"' in page.text
    return 'name="code"' in page.text and any(
        a.endswith("/authorize/require") for a, _ in pages.forms(page.text))


def form_action(page: str) -> str:
    """Where Keycloak's form posts to: the one for the password, or the one for the code."""
    found: list[str] = []

    class Forms(HTMLParser):
        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "form" and attrs.get("id") in ("kc-form-login", "kc-otp-login-form"):
                found.append(attrs["action"])

    Forms().feed(page)
    assert found, f"no form in: {page[:300]}"
    return found[0]
