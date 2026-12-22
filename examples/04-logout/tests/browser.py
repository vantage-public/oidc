"""A browser as far as signing in needs one: cookies, redirects one at a time, Keycloak's form."""

from __future__ import annotations

import json
import re
import time
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin
from uuid import uuid4

import httpx
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

APP = "http://127.0.0.1:8104"
PROVIDER = "http://localhost:8180"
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

    def restart_login(self, form_page: httpx.Response) -> httpx.Response:
        """Press "Restart login" beside the name Keycloak remembers, to sign in as someone else."""
        link = re.search(r"location\.href='([^']+/login-actions/restart[^']+)'", form_page.text)
        assert link, "no restart button on the provider's form"
        return self.follow(self.get(urljoin(str(form_page.url), unescape(link[1]))))

    def sign_in(self, username: str) -> httpx.Response:
        """The whole way: the app's /v1/login, the provider's form, and back to the app."""
        return self.follow(self.fill_in(self.follow(self.get("/v1/login")), username))

    def sign_out(self) -> httpx.Response:
        """The page's form, up to the redirect it answers."""
        return self.post("/v1/logout", headers={"Origin": APP})

    def open_page(self) -> Socket:
        """What the page's script does first: a socket, with the browser's cookies."""
        return Socket(self.session_cookie())

    def session_cookie(self) -> str | None:
        return next((c.value for c in self.http.cookies.jar if c.name == SESSION_COOKIE), None)


class Socket:
    """The page's socket. `welcome` says who the server takes it for."""

    def __init__(self, cookie: str | None) -> None:
        headers = {"Cookie": f"{SESSION_COOKIE}={cookie}"} if cookie else {}
        address = APP.replace("http://", "ws://") + "/v1/ws"
        self.ws = connect(address, origin=APP, additional_headers=headers)
        self.welcome = self.ask(t="hello", protocol=1)

    def ask(self, **frame) -> dict:
        """Send a request and wait for its answer."""
        self.ws.send(json.dumps({"id": 1, **frame}))
        while True:
            answer = json.loads(self.ws.recv(timeout=4))
            if answer.get("id") == 1:
                return answer

    def run(self, action: str) -> dict:
        """Run an action and wait for what it returns."""
        self.ask(t="invoke", run=str(uuid4()), action=action, args={})
        while True:
            frame = json.loads(self.ws.recv(timeout=4))
            assert "error" not in frame, frame
            if frame.get("status") == "done":
                return frame["result"]

    def signed_in(self) -> bool:
        return not self.welcome["anonymous"]

    def closed_with(self) -> tuple[int, str]:
        """Wait for the server to close the socket: the code and the reason."""
        try:
            while True:
                self.ws.recv(timeout=4)
        except ConnectionClosed as closed:
            return closed.rcvd.code, closed.rcvd.reason


def asks_for(form_page: httpx.Response) -> set[str]:
    """Which of the two Keycloak's form asks for."""
    return {"username", "password"} & set(re.findall(r'<input[^>]*name="(\w+)"', form_page.text))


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
