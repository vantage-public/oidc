"""A picker's phone, as far as approving a printer's code needs one: it scans the code (opens
`verification_uri_complete`), signs its person in at the provider, and approves or denies. See
provider/pages.py for the provider's pages."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import httpx

EXAMPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXAMPLE.parents[1] / "provider"))
sys.path.insert(0, str(EXAMPLE))
import pages  # noqa: E402

PROVIDER = pages.Provider(EXAMPLE, 9)
USER_AGENT = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) Safari/604.1"


class Phone:
    def __init__(self, username: str) -> None:
        self.username = username
        self.http = httpx.Client(timeout=10, headers={"User-Agent": USER_AGENT})

    def get(self, url: str, **kw) -> httpx.Response:
        return self._send("GET", url, **kw)

    def post(self, url: str, **kw) -> httpx.Response:
        return self._send("POST", url, **kw)

    def _send(self, method: str, url: str, **kw) -> httpx.Response:
        """One request, no redirect followed. The Vantage provider limits failed sign-in steps
        per address, and the tests' wrong codes and polls all come from this one: wait as long
        as it says. A locked person's 429 has no Retry-After, and is the answer."""
        for _ in range(5):
            answer = self.http.request(method, url, **kw)
            if answer.status_code != 429 or "retry-after" not in answer.headers:
                break
            time.sleep(float(answer.headers.get("retry-after", "1")))
        for cookie in self.http.cookies.jar:   # Keycloak's are `Secure`, as in 01
            cookie.secure = False
        return answer

    def open(self, url: str) -> httpx.Response:
        """Open `url` at the provider, signing in on the way if asked: the page that asks
        whether to let the device in (Keycloak), or the code page (Vantage's provider)."""
        page = self._follow(self.get(url))
        if PROVIDER.at_sign_in(page):
            page = self._follow(PROVIDER.fill_in(self, page, self.username))
        return page

    def _follow(self, answer: httpx.Response) -> httpx.Response:
        """Redirects, and the Vantage provider's own buttons (Provider.through), to a page."""
        for _ in range(10):
            if pages.PROVIDER != "keycloak":
                answer = PROVIDER.through(self, answer)
            if not answer.is_redirect:
                return answer
            answer = self.get(urljoin(str(answer.url), answer.headers["location"]))
        raise AssertionError(f"too many redirects, the last at {answer.url}")

    def approve(self, code: dict, approve: bool = True) -> httpx.Response:
        """What the picker does with the printer's code: scan it, sign in, say yes (or no)."""
        page = self.open(code["verification_uri_complete"])
        if pages.PROVIDER == "keycloak":   # Keycloak asks for its grant page's yes or no
            [(action, hidden)] = pages.forms(page.text)
            press = {"accept": "Yes"} if approve else {"cancel": "No"}
            return self._follow(self.post(urljoin(str(page.url), action), data=hidden | press))
        return self.enter(page, code["user_code"], approve)

    def enter(self, page: httpx.Response, user_code: str, approve: bool = True) -> httpx.Response:
        """On the Vantage provider's code page: type the code, press approve (or deny), and
        confirm on the page that warns about codes someone else sent."""
        action = urljoin(str(page.url), pages.forms(page.text)[0][0])
        decision = {"user_code": user_code, "action": "approve" if approve else "deny"}
        answer = self.post(action, data=decision)
        if answer.status_code == 200 and "Only approve if you started" in answer.text:
            answer = self.post(action, data=decision | {"confirm": "1"})
        return answer
