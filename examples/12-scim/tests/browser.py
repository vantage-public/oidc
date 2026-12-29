"""A browser as far as signing in to the rota needs one (see provider/pages.py), and the HR
system's commands."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "provider"))
import pages  # noqa: E402

ROTA = "http://127.0.0.1:8113"
REALM = "vantage-oidc"
HERE = Path(__file__).resolve().parents[1]


def run_hr(*command: str) -> str:
    """Run hr/hr.py as HR would; what it printed."""
    done = subprocess.run([sys.executable, str(HERE / "hr" / "hr.py"), *command],
                          capture_output=True, text=True, timeout=30,
                          env={**os.environ, "ISSUER": pages.issuer(REALM)})
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout.strip()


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
            time.sleep(float(answer.headers["retry-after"]))
        return answer

    def follow(self, answer: httpx.Response) -> httpx.Response:
        for _ in range(10):
            if not answer.is_redirect:
                return answer
            answer = self.get(urljoin(str(answer.url), answer.headers["location"]))
        raise AssertionError(f"too many redirects, the last to {answer.url}")

    def sign_in(self, username: str) -> httpx.Response:
        """The rota's /login, the provider's pages, and back."""
        page = pages.through(self, self.get("/login"))
        if not page.is_redirect:
            page = pages.fill_in(self, page, username, REALM)
        return self.follow(page)

    def me(self) -> httpx.Response:
        return self.get("/me", headers={"Accept": "application/json"})
