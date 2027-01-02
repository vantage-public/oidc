"""A browser as far as the kiosk needs one (the provider's pages: see provider/pages.py), and what
the provider's page script does with a phone's passkeys (tests/authenticator.py)."""

from __future__ import annotations

import re
import secrets
import sys
from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
from urllib.parse import urljoin

import httpx

EXAMPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXAMPLE.parents[1] / "provider"))
import pages  # noqa: E402
from authenticator import Phone  # noqa: E402

KIOSK = "http://127.0.0.1:8114"
DESK = "http://127.0.0.1:8414/desk"
# Passkeys need a host name: the provider is on `localhost` (start.sh's IDP_ISSUER).
PROVIDER = pages.Provider(EXAMPLE, 14, host="localhost")
ISSUER = PROVIDER.issuer


def phone() -> Phone:
    return Phone(ISSUER)


def data(page: str, name: str) -> str:
    """A `data-<name>` of the page's passkey button."""
    [found] = re.findall(rf'data-{name}="([^"]+)"', page)
    return found.replace("&amp;", "&")


class Browser:
    def __init__(self) -> None:
        self.http = httpx.Client(timeout=10, headers={"Accept": "text/html"})

    def get(self, url: str, **kw) -> httpx.Response:
        return self.http.get(urljoin(KIOSK, url), **kw)

    def post(self, url: str, **kw) -> httpx.Response:
        return self.http.post(urljoin(KIOSK, url), **kw)

    def script(self, path: str, body: dict) -> httpx.Response:
        """What the provider's page script posts: JSON, from the page's own origin."""
        return self.post(urljoin(ISSUER, path), json=body, headers={"Origin": ISSUER})

    def follow(self, answer: httpx.Response) -> httpx.Response:
        for _ in range(10):
            if not answer.is_redirect:
                return answer
            answer = self.get(urljoin(str(answer.url), answer.headers["location"]))
        raise AssertionError(f"too many redirects, the last to {answer.url}")

    # ------------------------------------------------------------ at the kiosk

    def picker(self, path: str = "/clock-in") -> httpx.Response:
        """The kiosk's Clock in (or the manager page), up to the provider's sign-in page."""
        page = self.follow(self.get(path))
        assert PROVIDER.at_provider(page.url) and 'id="pk"' in page.text, page.text[:300]
        return page

    def passkey(self, page: httpx.Response, held: Phone) -> httpx.Response:
        """Press "Sign in with a passkey" on the sign-in page and let the phone answer. The
        provider's refusal (JSON) is the answer; else its `location`, followed back to the
        kiosk."""
        begun = self.script(data(page.text, "begin"), {"pending": data(page.text, "pending")})
        if begun.is_error:
            return begun
        self.options = begun.json()["publicKey"]
        done = self.script(data(page.text, "finish"), {"credential": held.get(self.options)})
        if done.is_error:
            return done
        answer = self.get(urljoin(ISSUER, done.json()["location"]))
        return self.follow(PROVIDER.through(self, answer))

    def clock_in(self, held: Phone) -> httpx.Response:
        return self.passkey(self.picker(), held)

    def locked_out(self) -> bool:
        """Whether passkey sign-in from this machine is locked (the last test does that, for 15
        minutes). A passkey the provider never saw counts for no one, so asking locks nothing."""
        stranger = phone()
        stranger.create({"rp": {"id": "localhost"}, "user": {"id": "c3RyYW5nZXI"}, "challenge": ""})
        return self.clock_in(stranger).status_code == 429

    def clock_in_with_password(self, username: str) -> httpx.Response:
        """Clock in the other way the provider's page offers: a login and password."""
        return self.follow(PROVIDER.fill_in(self, self.picker(), username))

    def manager_sign_in(self, username: str = "dana") -> httpx.Response:
        return self.follow(PROVIDER.fill_in(self, self.picker("/manager"), username))

    def manager_sign_in_with_passkey(self, held: Phone) -> httpx.Response:
        return self.passkey(self.picker("/manager"), held)

    def staff(self) -> dict:
        """The manager's page as JSON: the staff with their passkeys, and who clocked in."""
        return self.get("/manager", headers={"Accept": "application/json"}).raise_for_status().json()

    def passkeys(self, username: str) -> list[dict]:
        [person] = [p for p in self.staff()["staff"] if p["username"] == username]
        return person["passkeys"]

    def enrolment_link(self, username: str) -> httpx.Response:
        return self.post("/manager/link", data={"username": username}, headers={"Origin": KIOSK})

    def remove_passkeys(self, username: str) -> httpx.Response:
        return self.post("/manager/remove", data={"username": username}, headers={"Origin": KIOSK})

    def desk_token(self, held: Phone) -> str:
        """An access token for the night desk, as the kiosk gets one at its manager page, but
        kept here: the kiosk would turn anyone but the manager away before using it."""
        verifier = secrets.token_urlsafe(32)
        challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        redirect = f"{KIOSK}/callback"
        page = self.get(PROVIDER.endpoints["authorization_endpoint"], params={
            "response_type": "code", "client_id": "kiosk", "redirect_uri": redirect,
            "scope": "openid", "state": "s", "nonce": "n", "code_challenge": challenge,
            "code_challenge_method": "S256"})
        page = PROVIDER.through(self, page)
        begun = self.script(data(page.text, "begin"), {"pending": data(page.text, "pending")})
        done = self.script(data(page.text, "finish"),
                           {"credential": held.get(begun.json()["publicKey"])})
        where = urljoin(ISSUER, done.json()["location"])
        if not where.startswith(redirect):
            back = PROVIDER.through(self, self.get(where), stop_at=redirect)
            where = urljoin(ISSUER, back.headers["location"])
        code = httpx.URL(where).params["code"]
        return httpx.post(PROVIDER.endpoints["token_endpoint"], data={
            "grant_type": "authorization_code", "code": code, "client_id": "kiosk",
            "client_secret": "demo-only-kiosk-client-secret-never-reuse",
            "redirect_uri": redirect, "code_verifier": verifier,
        }).raise_for_status().json()["access_token"]

    # ------------------------------------------------------------ the enrolment link

    def enrol(self, link: str, held: Phone) -> httpx.Response:
        """Open the manager's link, and let the phone make a passkey on it."""
        page = self.get(link)
        if page.is_error:
            return page
        begun = self.script(data(page.text, "begin"), {})
        if begun.is_error:
            return begun
        return self.script(data(page.text, "finish"),
                           {"credential": held.create(begun.json()["publicKey"]), "name": ""})
