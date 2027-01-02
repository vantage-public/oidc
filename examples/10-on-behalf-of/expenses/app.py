"""The expense app: an employee signs in, files an expense, and the app asks payroll to pay it
back with the next salary, for that employee. It has no payroll credentials of its own to do
that with: it trades the employee's access token for one made for payroll (RFC 8693 token
exchange), which says in `act` that the expense app acts for them.

    python3 expenses/app.py         # http://127.0.0.1:8110

It proves to the provider who it is with its service account token (workload/issuer.py writes
it to data/tokens/expenses), at sign-in and at each exchange. It keeps no client secret.
ISSUER names the provider, PAYROLL_URL payroll. A small Python app, because a Vantage app
can't exchange tokens yet (CONCERNS.md C23)."""

from __future__ import annotations

import html
import json
import os
import secrets
import sys
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from hashlib import sha256
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

ISSUER = os.environ.get("ISSUER", "http://127.0.0.1:8210")
PAYROLL = os.environ.get("PAYROLL_URL", "http://127.0.0.1:8410/payroll")
HERE = os.environ.get("EXPENSES_URL", "http://127.0.0.1:8110")
TOKEN_FILE = Path(os.environ.get("EXPENSES_TOKEN", Path(__file__).parent.parent / "data" / "tokens" / "expenses"))
CLIENT_ID = "expenses"
JWT_BEARER = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
ACCESS = "urn:ietf:params:oauth:token-type:access_token"

provider = httpx.get(f"{ISSUER}/.well-known/openid-configuration", timeout=10).json()
pending: dict[str, dict] = {}    # state → the sign-in under way
PENDING_FOR = 600                # seconds a sign-in may take
LOGIN_COOKIE = "expenses_login"  # binds a sign-in to the browser that started it
sessions: dict[str, dict] = {}   # cookie → the employee's tokens


def proof() -> dict:
    """How the app proves itself at /token: its platform's token, read afresh each time, since
    the platform renews it."""
    return {"client_id": CLIENT_ID, "client_assertion_type": JWT_BEARER,
            "client_assertion": TOKEN_FILE.read_text().strip()}


def claims(jwt: str) -> dict:
    body = jwt.split(".")[1]
    return json.loads(urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def on_behalf_of(access_token: str) -> httpx.Response:
    """RFC 8693: the employee's token for this app, traded for one for payroll."""
    return httpx.post(provider["token_endpoint"], timeout=10, data={
        **proof(), "grant_type": EXCHANGE, "subject_token": access_token,
        "subject_token_type": ACCESS, "resource": PAYROLL})


def forget_stale_sign_ins() -> None:
    """Sign-ins started more than PENDING_FOR seconds ago can't be finished any more."""
    now = time.monotonic()
    for state in [s for s, p in pending.items() if now - p["started"] > PENDING_FOR]:
        pending.pop(state, None)


class Expenses(BaseHTTPRequestHandler):
    def handle_one_request(self) -> None:
        self.headers_out: list[tuple[str, str]] = []   # added to whatever the answer is
        super().handle_one_request()

    def end_headers(self) -> None:
        for name, value in self.headers_out:
            self.send_header(name, value)
        self.headers_out = []
        super().end_headers()

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/login":
            return self.login()
        if url.path == "/callback":
            return self.callback(parse_qs(url.query))
        who = self.session()
        if not who:
            return self.page(200, '<p><a href="/login">Sign in</a> to file an expense.</p>')
        self.page(200, f"<p>Signed in as {html.escape(who['name'])}.</p>"
                       '<form method="post" action="/expenses">'
                       '<label>Amount, in cents <input name="amount" type="number"></label> '
                       '<label>What for <input name="note"></label> <button>File</button></form>')

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/expenses":
            return self.page(404, "<p>Not here.</p>")
        who = self.session()
        if not who:
            return self.answer(401, {"detail": "Sign in first."})
        length = int(self.headers.get("Content-Length") or 0)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        traded = on_behalf_of(who["access_token"])
        if traded.is_error:
            return self.answer(502, {"detail": "Payroll can't be asked for you.",
                                     "provider": traded.json()})
        paid = httpx.post(f"{PAYROLL}/reimburse", timeout=10,
                          headers={"Authorization": f"Bearer {traded.json()['access_token']}"},
                          json={"amount": int(form.get("amount") or 0), "note": form.get("note", "")})
        self.answer(paid.status_code, paid.json())

    # ------------------------------------------------------------------ sign-in

    def login(self) -> None:
        """Start a sign-in. The state goes to the provider; a random value bound to it goes
        to this browser in a cookie, so a code someone else's browser started (login CSRF)
        is refused at the callback."""
        forget_stale_sign_ins()
        state, verifier = secrets.token_urlsafe(16), secrets.token_urlsafe(32)
        browser = secrets.token_urlsafe(32)
        pending[state] = {"verifier": verifier, "nonce": secrets.token_urlsafe(16),
                          "browser": browser, "started": time.monotonic()}
        challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        query = urlencode({"response_type": "code", "client_id": CLIENT_ID,
                           "redirect_uri": f"{HERE}/callback", "scope": "openid profile",
                           "state": state, "nonce": pending[state]["nonce"],
                           "code_challenge": challenge, "code_challenge_method": "S256"})
        self.headers_out.append(("Set-Cookie", f"{LOGIN_COOKIE}={browser}; Path=/callback; "
                                               f"Max-Age={PENDING_FOR}; HttpOnly; SameSite=Lax"))
        self.redirect(f"{provider['authorization_endpoint']}?{query}")

    def callback(self, query: dict) -> None:
        forget_stale_sign_ins()
        # Whatever happens, the sign-in is used up: clear this browser's half.
        self.headers_out.append(("Set-Cookie", f"{LOGIN_COOKIE}=; Path=/callback; Max-Age=0; "
                                               "HttpOnly; SameSite=Lax"))
        started = pending.pop(query.get("state", [""])[0], None)
        mine = SimpleCookie(self.headers.get("Cookie") or "").get(LOGIN_COOKIE)
        if not started or not mine or not secrets.compare_digest(mine.value, started["browser"]):
            return self.page(400, "<p>Not signed in: this sign-in wasn't started in this "
                                  'browser. <a href="/login">Sign in</a> again.</p>')
        if "code" not in query:
            return self.page(400, f"<p>Not signed in: {html.escape(str(query.get('error')))}</p>")
        tokens = httpx.post(provider["token_endpoint"], timeout=10, data={
            **proof(), "grant_type": "authorization_code", "code": query["code"][0],
            "redirect_uri": f"{HERE}/callback", "code_verifier": started["verifier"]})
        if tokens.is_error:
            return self.page(502, f"<p>The provider said: {html.escape(tokens.text)}</p>")
        tokens = tokens.json()
        # Demo only: a real app checks the ID token's signature. Here it came straight from
        # the token endpoint, over a connection this app opened.
        person = claims(tokens["id_token"])
        if person.get("nonce") != started["nonce"]:
            return self.page(400, "<p>Not signed in: the nonce doesn't match.</p>")
        cookie = secrets.token_urlsafe(32)
        sessions[cookie] = {"access_token": tokens["access_token"],
                            "name": person.get("name") or person["sub"]}
        self.headers_out.append(("Set-Cookie", f"expenses={cookie}; Path=/; HttpOnly; SameSite=Lax"))
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()

    def session(self) -> dict | None:
        cookie = SimpleCookie(self.headers.get("Cookie") or "").get("expenses")
        return sessions.get(cookie.value) if cookie else None

    # ------------------------------------------------------------------ answers

    def redirect(self, to: str) -> None:
        self.send_response(302)
        self.send_header("Location", to)
        self.end_headers()

    def answer(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def page(self, status: int, body: str) -> None:
        data = f"<!doctype html><title>Expenses</title><h1>Expenses</h1>{body}".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_) -> None:
        pass


if __name__ == "__main__":
    host, port = HERE.removeprefix("http://").split(":")
    print(f"expenses at {HERE}", flush=True)
    ThreadingHTTPServer((host, int(port)), Expenses).serve_forever()
    sys.exit(0)
