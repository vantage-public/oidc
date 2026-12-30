"""The payouts app: someone with the `finance` role sees the payouts waiting and approves them.
A payout over 10,000 needs a stronger sign-in than the one they came in with: approving it sends
them back to the provider, which must sign them in again (`max_age=0`) and, where the provider
can tell, with a second factor (`acr_values=mfa`). Only an ID token that says so approves it.

    python3 payouts/app.py         # http://127.0.0.1:8112

ISSUER names the provider. STEP_UP says what a big payout asks of it: `mfa` (a fresh sign-in
with a second factor, `acr` must be `mfa`) or `fresh` (a fresh sign-in, judged by `auth_time`).
CLIENT_SECRET is the app's secret at Keycloak. A small Python app, because a Vantage app asks
every sign-in for the same thing (CONCERNS.md C26)."""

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
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

ISSUER = os.environ.get("ISSUER", "http://localhost:8180/realms/vantage-oidc")
HERE = os.environ.get("PAYOUTS_URL", "http://127.0.0.1:8112")
STEP_UP = os.environ.get("STEP_UP", "mfa")
CLIENT_ID = "payouts"
CLIENT_SECRET = os.environ.get("CLIENT_SECRET", "")
LIMIT = 10_000                   # euros; above it, a payout needs a step-up
SKEW = 5                         # seconds the provider's clock may be behind this one
PENDING_FOR = 600                # seconds a sign-in may take
LOGIN_COOKIE = "payouts_login"   # binds a sign-in to the browser that started it
SESSION_FOR = 8 * 3600           # seconds a session lasts at most
IDLE_FOR = 30 * 60               # seconds a session lasts unused

if STEP_UP not in ("mfa", "fresh"):
    raise SystemExit(f"STEP_UP={STEP_UP}: use mfa or fresh")

provider = httpx.get(f"{ISSUER}/.well-known/openid-configuration", timeout=10).json()
pending: dict[str, dict] = {}    # state → the sign-in under way
sessions: dict[str, dict] = {}   # cookie → who is signed in
payouts = {                      # demo data, kept in memory: a restart puts it back
    "p-1": {"to": "Bean Brothers", "amount": 4_200, "approved_by": None},
    "p-2": {"to": "Roastworks GmbH", "amount": 18_500, "approved_by": None},
    "p-3": {"to": "Kettle & Co", "amount": 9_990, "approved_by": None},
    "p-4": {"to": "Harbour Freight", "amount": 26_000, "approved_by": None},
    "p-5": {"to": "Milk Run Dairy", "amount": 1_350, "approved_by": None},
    "p-6": {"to": "Green Bean Imports", "amount": 41_000, "approved_by": None},
}


def claims(jwt: str) -> dict:
    body = jwt.split(".")[1]
    return json.loads(urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def forget_stale_sign_ins() -> None:
    """Sign-ins started more than PENDING_FOR seconds ago can't be finished any more."""
    now = time.monotonic()
    for state in [s for s, p in pending.items() if now - p["started"] > PENDING_FOR]:
        pending.pop(state, None)


def strong_enough(person: dict, asked_at: float) -> str | None:
    """Why the ID token of a step-up doesn't approve a big payout, or None when it does."""
    auth_time = person.get("auth_time")
    if not isinstance(auth_time, int) or auth_time < asked_at - SKEW:
        return "the provider didn't sign you in again"
    if STEP_UP == "mfa" and person.get("acr") != "mfa":
        return f"the sign-in wasn't with a second factor (acr {person.get('acr')!r})"
    return None


class Payouts(BaseHTTPRequestHandler):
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
        if url.path == "/payouts":
            if not who or "finance" not in who["roles"]:
                return self.answer(401 if not who else 403, {"detail": "Not for you."})
            return self.answer(200, payouts)
        if url.path != "/":
            return self.page(404, "<p>Not here.</p>")
        if not who:
            return self.page(200, '<p><a href="/login">Sign in</a> to see the payouts.</p>')
        if "finance" not in who["roles"]:
            return self.page(403, f"<p>{html.escape(who['name'])}, you have no grant for "
                                  "payouts. Ask finance for one.</p>")
        rows = "".join(
            f"<tr><td>{html.escape(p['to'])}</td><td>{p['amount']:,}</td><td>"
            + (f"approved by {html.escape(p['approved_by'])}" if p["approved_by"] else
               f'<form method="post" action="/payouts/{key}/approve"><button>Approve'
               f'{" (asks you to sign in again)" if p["amount"] > LIMIT else ""}</button></form>')
            + "</td></tr>" for key, p in payouts.items())
        self.page(200, f"<p>Signed in as {html.escape(who['name'])}. Payouts over "
                       f"{LIMIT:,} need a stronger sign-in.</p><table>{rows}</table>")

    def do_POST(self) -> None:
        parts = urlsplit(self.path).path.strip("/").split("/")
        if len(parts) != 3 or parts[0] != "payouts" or parts[2] != "approve":
            return self.page(404, "<p>Not here.</p>")
        # The session cookie is SameSite=Lax, so another site can't post with it; a browser
        # that says where the form came from must say it came from here.
        if self.headers.get("Origin") not in (None, HERE):
            return self.page(403, "<p>Not from here.</p>")
        who, payout = self.session(), payouts.get(parts[1])
        if not who:
            return self.page(401, '<p><a href="/login">Sign in</a> first.</p>')
        if "finance" not in who["roles"]:
            return self.page(403, "<p>You have no grant for payouts.</p>")
        if not payout:
            return self.page(404, "<p>No such payout.</p>")
        if payout["approved_by"]:
            return self.page(409, "<p>That one is approved already.</p>")
        if payout["amount"] <= LIMIT:
            payout["approved_by"] = who["name"]
            return self.redirect("/", 303)
        # Too big for the sign-in they have: one more sign-in, for this payout only.
        self.login(step_up={"payout": parts[1], "sub": who["sub"]})

    # ------------------------------------------------------------------ sign-in

    def login(self, step_up: dict | None = None) -> None:
        """Start a sign-in, or a step-up for one payout. The state goes to the provider; a
        random value bound to it goes to this browser in a cookie, so a code someone else's
        browser started (login CSRF) is refused at the callback."""
        forget_stale_sign_ins()
        state, verifier = secrets.token_urlsafe(16), secrets.token_urlsafe(32)
        browser = secrets.token_urlsafe(32)
        pending[state] = {"verifier": verifier, "nonce": secrets.token_urlsafe(16),
                          "browser": browser, "started": time.monotonic(),
                          "asked_at": time.time(), "step_up": step_up}
        challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        params = {"response_type": "code", "client_id": CLIENT_ID,
                  "redirect_uri": f"{HERE}/callback", "scope": "openid profile",
                  "state": state, "nonce": pending[state]["nonce"],
                  "code_challenge": challenge, "code_challenge_method": "S256"}
        if step_up:
            # The provider must sign them in now, whatever session it has, and with a second
            # factor where it can say so.
            params["max_age"] = "0"
            if STEP_UP == "mfa":
                params["acr_values"] = "mfa"
        self.headers_out.append(("Set-Cookie", f"{LOGIN_COOKIE}={browser}; Path=/callback; "
                                               f"Max-Age={PENDING_FOR}; HttpOnly; SameSite=Lax"))
        self.redirect(f"{provider['authorization_endpoint']}?{urlencode(params)}")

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
            said = query.get("error_description") or query.get("error") or ["no code"]
            return self.page(400, f"<p>The provider said: {html.escape(said[0])}</p>"
                                  '<p><a href="/">Back to the payouts</a></p>')
        form = {"grant_type": "authorization_code", "code": query["code"][0],
                "redirect_uri": f"{HERE}/callback", "code_verifier": started["verifier"],
                "client_id": CLIENT_ID}
        if CLIENT_SECRET:
            form["client_secret"] = CLIENT_SECRET
        tokens = httpx.post(provider["token_endpoint"], timeout=10, data=form)
        if tokens.is_error:
            return self.page(502, f"<p>The provider said: {html.escape(tokens.text)}</p>")
        # Demo only: a real app checks the ID token's signature. Here it came straight from
        # the token endpoint, over a connection this app opened.
        person = claims(tokens.json()["id_token"])
        audience = person.get("aud")
        if (person.get("iss") != provider["issuer"] or person.get("nonce") != started["nonce"]
                or CLIENT_ID not in (audience if isinstance(audience, list) else [audience])):
            return self.page(400, "<p>Not signed in: the ID token isn't for this sign-in.</p>")
        if started["step_up"]:
            return self.stepped_up(started, person)
        cookie = secrets.token_urlsafe(32)
        now = time.monotonic()
        sessions[cookie] = {"sub": person["sub"], "name": person.get("name") or person["sub"],
                            "roles": person.get("roles") or [], "started": now, "used": now}
        self.headers_out.append(("Set-Cookie", f"payouts={cookie}; Path=/; Max-Age={SESSION_FOR}; "
                                               "HttpOnly; SameSite=Lax"))
        self.redirect("/", 303)

    def stepped_up(self, started: dict, person: dict) -> None:
        """The end of a step-up: approve the one payout it was for, if the new sign-in is the
        same person's and as strong as a big payout needs."""
        who, key = self.session(), started["step_up"]["payout"]
        if not who or who["sub"] != started["step_up"]["sub"] or person["sub"] != who["sub"]:
            return self.page(403, "<p>That sign-in was someone else's: nothing approved.</p>")
        # The new token says what she may do now: a grant taken away since she signed in
        # counts, here and for the rest of the session.
        who["roles"] = person.get("roles") or []
        if "finance" not in who["roles"]:
            return self.page(403, "<p>Not approved: you have no grant for payouts any more.</p>")
        why = strong_enough(person, started["asked_at"])
        if why:
            return self.page(403, f"<p>Not approved: {html.escape(why)}.</p>"
                                  '<p><a href="/">Back to the payouts</a></p>')
        if not payouts[key]["approved_by"]:
            payouts[key]["approved_by"] = who["name"]
        self.redirect("/", 303)

    def session(self) -> dict | None:
        """The session of this browser's cookie: none after SESSION_FOR seconds, or IDLE_FOR
        seconds unused."""
        cookie = SimpleCookie(self.headers.get("Cookie") or "").get("payouts")
        found = sessions.get(cookie.value) if cookie else None
        now = time.monotonic()
        if found and (now - found["started"] > SESSION_FOR or now - found["used"] > IDLE_FOR):
            sessions.pop(cookie.value, None)
            return None
        if found:
            found["used"] = now
        return found

    # ------------------------------------------------------------------ answers

    def redirect(self, to: str, status: int = 302) -> None:
        self.send_response(status)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def answer(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def page(self, status: int, body: str) -> None:
        data = f"<!doctype html><title>Payouts</title><h1>Payouts</h1>{body}".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_) -> None:
        pass


if __name__ == "__main__":
    host, port = HERE.removeprefix("http://").split(":")
    print(f"payouts at {HERE}, step-up: {STEP_UP}", flush=True)
    ThreadingHTTPServer((host, int(port)), Payouts).serve_forever()
    sys.exit(0)
