"""A browser as far as the payouts app needs one (see provider/pages.py), and Priya's phone."""

from __future__ import annotations

import hashlib
import hmac
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "provider"))
import pages  # noqa: E402

PAYOUTS = "http://127.0.0.1:8112"
REALM = "vantage-oidc"
PHONE_KEY = b"demo-only-priya-phone-key"   # as in provider/realm/vantage-oidc.json


_used: set[int] = set()


def phone_code() -> str:
    """The code on Priya's phone (RFC 6238). Keycloak takes each code once, so a second one
    in the same 30 seconds waits for the next."""
    step = int(time.time()) // 30
    if step in _used:
        time.sleep(30 - time.time() % 30 + 0.5)
        step = int(time.time()) // 30
    _used.add(step)
    digest = hmac.new(PHONE_KEY, step.to_bytes(8, "big"), hashlib.sha1).digest()
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start:start + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


def asks_for_a_code(page: httpx.Response) -> bool:
    return pages.at_provider(page.url, REALM) and 'name="otp"' in page.text


class Browser:
    def __init__(self) -> None:
        self.http = httpx.Client(timeout=10, headers={"Accept": "text/html"})

    def get(self, url: str, **kw) -> httpx.Response:
        return self._send("GET", url, **kw)

    def post(self, url: str, **kw) -> httpx.Response:
        return self._send("POST", url, **kw)

    def _send(self, method: str, url: str, **kw) -> httpx.Response:
        answer = self.http.request(method, urljoin(PAYOUTS, url), **kw)
        # Keycloak marks its cookies `Secure`. A browser sends those to http://localhost too;
        # Python's cookie jar wouldn't.
        for cookie in self.http.cookies.jar:
            cookie.secure = False
        return answer

    def follow(self, answer: httpx.Response) -> httpx.Response:
        for _ in range(10):
            if not answer.is_redirect:
                return answer
            answer = self.get(urljoin(str(answer.url), answer.headers["location"]))
        raise AssertionError(f"too many redirects, the last to {answer.url}")

    def sign_in(self, username: str) -> httpx.Response:
        """The app's /login, the provider's pages, and back."""
        return self.at_provider(self.get("/login"), username)

    def at_provider(self, answer: httpx.Response, username: str) -> httpx.Response:
        """From a redirect to the provider to the app's page after it: the provider's session
        if it takes that, else `username` signs in. Keycloak's code page is the answer."""
        page = pages.through(self, answer)
        if not page.is_redirect:
            page = pages.fill_in(self, page, username, REALM)
        return self.follow(page)

    def enter_code(self, page: httpx.Response, code: str) -> httpx.Response:
        [action] = [a for a, _ in pages.forms(page.text, form_id="kc-otp-login-form")]
        return self.follow(self.post(action, data={"otp": code}))

    def approve(self, payout: str) -> httpx.Response:
        return self.post(f"/payouts/{payout}/approve", headers={"Origin": PAYOUTS})

    def payouts(self) -> dict:
        return self.get("/payouts", headers={"Accept": "application/json"}).raise_for_status().json()
