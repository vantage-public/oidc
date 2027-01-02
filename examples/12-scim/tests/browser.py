"""A browser as far as signing in to the rota needs one (the provider's pages: see
provider/pages.py), the HR system's commands, and the provider's admin desk."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import httpx

EXAMPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXAMPLE.parents[1] / "provider"))
import pages  # noqa: E402

ROTA = "http://localhost:8112"
PROVIDER = pages.Provider(EXAMPLE, 12)    # Vantage's only: there is no keycloak/realm.json


def hr(*command: str, check: bool = True) -> subprocess.CompletedProcess:
    """Run hr/hr.py as HR would."""
    done = subprocess.run([sys.executable, str(EXAMPLE / "hr" / "hr.py"), *command],
                          capture_output=True, text=True, timeout=30,
                          env={**os.environ, "ISSUER": PROVIDER.issuer})
    if check:
        assert done.returncode == 0, done.stdout + done.stderr
    return done


def run_hr(*command: str) -> str:
    """What hr/hr.py printed."""
    return hr(*command).stdout.strip()


class Browser:
    def __init__(self) -> None:
        self.http = httpx.Client(timeout=10, headers={"Accept": "text/html"})

    def get(self, url: str, **kw) -> httpx.Response:
        return self._send("GET", url, **kw)

    def post(self, url: str, **kw) -> httpx.Response:
        return self._send("POST", url, **kw)

    def _send(self, method: str, url: str, **kw) -> httpx.Response:
        """One request, no redirect followed. The rota limits sign-in requests per address (ten,
        then one a second), and a run of these tests reaches that: wait as long as it says."""
        for _ in range(6):
            answer = self.http.request(method, urljoin(ROTA, url), **kw)
            if answer.status_code != 429:
                break
            time.sleep(float(answer.headers.get("retry-after", "1")))
        return answer

    def follow(self, answer: httpx.Response) -> httpx.Response:
        for _ in range(10):
            if not answer.is_redirect:
                return answer
            answer = self.get(urljoin(str(answer.url), answer.headers["location"]))
        raise AssertionError(f"too many redirects, the last to {answer.url}")

    def sign_in(self, login: str, password: str = pages.PASSWORD) -> httpx.Response:
        """The rota's /login, the provider's password form, and back. The provider's own answer
        when it doesn't let them through."""
        page = self.follow(self.get("/login"))
        if PROVIDER.at_sign_in(page):
            page = PROVIDER.fill_in(self, page, login, password)
        return self.follow(page)

    def me(self) -> httpx.Response:
        return self.get("/me", headers={"Accept": "application/json"})

    def accept_invite(self, mail: dict, password: str) -> httpx.Response:
        """What a hire does with the invite's mail: open the link, press Continue (signed in at
        the provider, only there), and set a password on the page it goes on to."""
        issuer = PROVIDER.issuer
        link = self.get(f"{issuer}/setup", params={
            "code": mail["code"], "return_to": f"{issuer}/setup/{mail['setup']}"})
        if link.is_error:
            return link
        [action] = [a for a, _ in pages.forms(link.text) if a.startswith("/setup?")]
        form = self.follow(self.post(urljoin(issuer, action), headers={"Origin": issuer}))
        [(action, hidden)] = pages.forms(form.text)
        return self.post(urljoin(str(form.url), action), headers={"Origin": issuer},
                         data={**hidden, "password": password, "confirm": password})


def admin() -> httpx.Client:
    """The provider's admin desk (idp/api/admin.yaml)."""
    return PROVIDER.idp_admin()
