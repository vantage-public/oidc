"""A browser as far as the kiosk needs one (see provider/pages.py), and what its page script
does with a phone's passkeys (tests/authenticator.py)."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urljoin

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "provider"))
import pages  # noqa: E402
from authenticator import Phone  # noqa: E402

KIOSK = "http://127.0.0.1:8117"
REALM = "kiosk"
ISSUER = pages.issuer(REALM)


def phone() -> Phone:
    return Phone(ISSUER)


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

    def picker(self) -> httpx.Response:
        """The kiosk's Clock in, up to the provider's "Choose how to sign in"."""
        page = self.follow(self.get("/clock-in"))
        assert pages.at_provider(page.url, REALM) and 'id="pk"' in page.text, page.text[:300]
        return page

    def passkey(self, page: httpx.Response, held: Phone) -> httpx.Response:
        """Press "Sign in with a passkey" on the picker and let the phone answer. The provider's
        refusal (JSON) is the answer; else its `location`, followed back to the kiosk."""
        [pending] = re.findall(r'data-pending="([^"]+)"', page.text)
        begun = self.script("/passkey/begin", {"pending": pending})
        if begun.is_error:
            return begun
        self.options = begun.json()["publicKey"]
        done = self.script("/passkey/finish", {"credential": held.get(self.options)})
        if done.is_error:
            return done
        answer = self.get(urljoin(ISSUER, done.json()["location"]))
        return self.follow(pages.through(self, answer))

    def clock_in(self, held: Phone) -> httpx.Response:
        return self.passkey(self.picker(), held)

    def locked_out(self) -> bool:
        """Whether passkey sign-in from this machine is locked (the last test does that, for 15
        minutes). A passkey the provider never saw counts for no one, so asking locks nothing."""
        stranger = phone()
        stranger.create({"rp": {"id": "localhost"}, "user": {"id": "c3RyYW5nZXI"}, "challenge": ""})
        return self.clock_in(stranger).status_code == 429

    def clock_in_upstream(self, username: str) -> httpx.Response:
        """Clock in the other way the picker offers: the upstream sign-in, no passkey."""
        page = pages.through(self, self.get("/clock-in"))
        return self.follow(pages.fill_in(self, page, username, REALM))

    def manager_sign_in(self, username: str = "dana") -> httpx.Response:
        page = pages.through(self, self.get("/manager"))
        if not page.is_redirect:
            page = pages.fill_in(self, page, username, REALM)
        return self.follow(page)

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

    # ------------------------------------------------------------ the enrolment link

    def enrol(self, link: str, held: Phone, name: str = "My phone") -> httpx.Response:
        """Open the manager's link, and let the phone make a passkey on it."""
        page = self.get(link)
        if page.is_error:
            return page
        begun = self.script(f"{link}/begin", {})
        if begun.is_error:
            return begun
        return self.script("/passkeys/register/finish",
                           {"credential": held.create(begun.json()["publicKey"]), "name": name})
