"""A browser as far as the payouts app needs one: cookies, redirects one at a time, the
provider's pages (Keycloak's forms, or the Vantage provider's: see provider/pages.py). And
Priya's phone."""

from __future__ import annotations

import hashlib
import hmac
import json
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import httpx

EXAMPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXAMPLE.parents[1] / "provider"))
import pages  # noqa: E402

APP = "http://localhost:8111"
PROVIDER = pages.Provider(EXAMPLE, 11)
# As in keycloak/realm.json and idp/seeds/auth_method.yaml.
PHONE_KEYS = {"priya": b"demo-only-priya-phone-key", "omar": b"demo-only-omar-phone-key"}

# The last 30-second step each phone's code was used in, across test runs: a provider takes a
# code once, and counts a second try as a wrong code (five in 15 minutes lock the person out).
USED = EXAMPLE / "data" / "phone-steps.json"


def phone_code(username: str = "priya") -> str:
    """The code on that person's phone (RFC 6238). A second one in the same 30 seconds waits
    for the next."""
    used = json.loads(USED.read_text()) if USED.exists() else {}
    step = int(time.time()) // 30
    if used.get(username, 0) >= step:
        time.sleep(30 - time.time() % 30 + 0.5)
        step = int(time.time()) // 30
    used[username] = step
    USED.write_text(json.dumps(used))
    digest = hmac.new(PHONE_KEYS[username], step.to_bytes(8, "big"), hashlib.sha1).digest()
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start:start + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


def asks_for_a_code(page: httpx.Response) -> bool:
    """Whether `page` is the provider's form for the code: Keycloak's, or the step the Vantage
    provider's `sign_in` hook asked for with require("otp")."""
    if not PROVIDER.at_provider(page.url):
        return False
    if pages.PROVIDER == "keycloak":
        return 'name="otp"' in page.text
    return 'name="code"' in page.text and any(
        a.endswith("/authorize/require") for a, _ in pages.forms(page.text))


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

    def sign_in(self, username: str) -> httpx.Response:
        """The page's Sign in link, the provider's sign-in page, and back to the app's page."""
        page = PROVIDER.through(self, self.get("/api/login?return_to=/"))
        if not page.is_redirect:
            page = PROVIDER.fill_in(self, page, username)
        return self.follow(page)

    def enter_code(self, form: httpx.Response, code: str) -> httpx.Response:
        """The code on the provider's form: the redirect back to the app, or the form again."""
        if pages.PROVIDER == "keycloak":
            [action] = [a for a, _ in pages.forms(form.text, form_id="kc-otp-login-form")]
            return PROVIDER.through(self, self.post(action, data={"otp": code}))
        [(action, hidden)] = [(a, h) for a, h in pages.forms(form.text)
                              if a.endswith("/authorize/require")]
        answer = self.post(urljoin(str(form.url), action), data={**hidden, "code": code},
                           headers={"Origin": PROVIDER.issuer})
        return PROVIDER.through(self, answer)

    def api(self, path: str) -> httpx.Response:
        """A read as the page's script makes it."""
        return self.get(f"/api{path}", headers={"Accept": "application/json"})

    def approve(self, payout: str) -> httpx.Response:
        """Press Approve: the page's script POSTs the action."""
        return self.post(f"/api/payouts/{payout}/approve", json={},
                         headers={"Accept": "application/json", "Origin": APP})

    def payouts(self) -> dict:
        return {row["id"]: row for row in self.api("/payouts").raise_for_status().json()["data"]}
