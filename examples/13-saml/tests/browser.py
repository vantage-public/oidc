"""A browser as far as signing in to the two SAML services needs one: redirects one at a time,
the provider's pages (Keycloak's form, or the Vantage provider's: see provider/pages.py), and the
form it posts the Response with."""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urljoin

import httpx

EXAMPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXAMPLE.parents[1] / "provider"))
import pages  # noqa: E402

WIKI = "http://127.0.0.1:8113"
HANDBOOK = "http://127.0.0.1:8413"
PROVIDER = pages.Provider(EXAMPLE, 13)


class Browser:
    def __init__(self) -> None:
        self.http = httpx.Client(timeout=10, headers={"Accept": "text/html"})

    def get(self, url: str, **kw) -> httpx.Response:
        return self._send("GET", url, **kw)

    def post(self, url: str, **kw) -> httpx.Response:
        return self._send("POST", url, **kw)

    def _send(self, method: str, url: str, **kw) -> httpx.Response:
        answer = self.http.request(method, url, **kw)
        # The services' login cookie and Keycloak's are `Secure`. A browser sends those to
        # http://127.0.0.1 and http://localhost too; Python's cookie jar wouldn't.
        for cookie in self.http.cookies.jar:
            cookie.secure = False
        return answer

    def follow(self, answer: httpx.Response) -> httpx.Response:
        for _ in range(10):
            if not answer.is_redirect:
                return answer
            answer = self.get(urljoin(str(answer.url), answer.headers["location"]))
        raise AssertionError(f"too many redirects, the last to {answer.url}")

    def to_provider(self, service: str, binding: str = "redirect") -> httpx.Response:
        """The service's sign-in, up to the provider's first page. With the POST binding, the
        service's page posts the AuthnRequest, as its script would."""
        answer = self.get(f"{service}/saml/login?binding={binding}")
        if binding == "post":
            [(action, fields)] = pages.forms(answer.text)
            answer = self.post(action, data=fields)
        return PROVIDER.through(self, answer)

    def response_for(self, service: str, username: str, binding: str = "redirect") -> tuple[str, dict]:
        """Sign in at the provider for `service`: where its page posts, and what (SAMLResponse,
        RelayState). Nothing is posted yet."""
        page = self.to_provider(service, binding)
        if PROVIDER.at_sign_in(page):
            page = PROVIDER.through(self, PROVIDER.fill_in(self, page, username))
        page = self.follow(page)
        found = [(a, f) for a, f in pages.forms(page.text) if "SAMLResponse" in f]
        assert found, f"no Response to post at {page.url}: {page.text[:300]}"
        return found[0]

    def sign_in(self, service: str, username: str, binding: str = "redirect") -> httpx.Response:
        action, fields = self.response_for(service, username, binding)
        return self.follow(self.post(action, data=fields))

    def me(self, service: str) -> httpx.Response:
        return self.get(f"{service}/me")
