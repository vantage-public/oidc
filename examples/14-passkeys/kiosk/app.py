"""The night shift's kiosk: one shared screen by the staff door. Staff clock in by signing in
with the passkey on their phone: no name to type, no password. The kiosk keeps no session for
them: each clock-in is a sign-in of its own. The night manager signs in here too (with her
password), and makes enrolment links for new staff and takes a lost phone's passkeys away, at
the provider's night desk.

    python3 kiosk/app.py         # http://127.0.0.1:8114

ISSUER names the provider (http://localhost:8214), DESK_URL its night desk,
SECRET_OIDC_CLIENT the kiosk's client secret there."""

from __future__ import annotations

import html
import json
import os
import secrets
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from hashlib import sha256
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

ISSUER = os.environ.get("ISSUER", "http://localhost:8214")
DESK = os.environ.get("DESK_URL", "http://127.0.0.1:8414/desk")
HERE = os.environ.get("KIOSK_URL", "http://127.0.0.1:8114")
CLIENT_ID = "kiosk"
CLIENT_SECRET = os.environ["SECRET_OIDC_CLIENT"]
SKEW = 5                         # seconds the provider's clock may be behind this one
PENDING_FOR = 600                # seconds a sign-in may take
SESSION_FOR, IDLE_FOR = 8 * 3600, 30 * 60
LOGIN_COOKIE, SESSION_COOKIE = "kiosk_login", "kiosk_manager"

provider = httpx.get(f"{ISSUER}/.well-known/openid-configuration", timeout=10).json()
pending: dict[str, dict] = {}    # state → the sign-in under way
managers: dict[str, dict] = {}   # cookie → the night manager's session
clock_ins: list[dict] = []       # kept in memory: a restart empties it


def claims(jwt: str) -> dict:
    body = jwt.split(".")[1]
    return json.loads(urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def forget_stale() -> None:
    now = time.monotonic()
    for key in [k for k, p in pending.items() if now - p["started"] > PENDING_FOR]:
        pending.pop(key, None)
    for key in [k for k, s in managers.items()
                if now - s["started"] > SESSION_FOR or now - s["used"] > IDLE_FOR]:
        managers.pop(key, None)


class Kiosk(BaseHTTPRequestHandler):
    def handle_one_request(self) -> None:
        self.headers_out: list[tuple[str, str]] = []
        super().handle_one_request()

    def end_headers(self) -> None:
        for name, value in self.headers_out:
            self.send_header(name, value)
        self.headers_out = []
        super().end_headers()

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/clock-in":
            return self.login("clock")
        if url.path == "/callback":
            return self.callback(parse_qs(url.query))
        if url.path == "/manager":
            manager = self.manager()
            if not manager:
                return self.login("manager")
            return self.manager_page(manager)
        if url.path != "/":
            return self.page(404, "<p>Not here.</p>")
        self.page(200, '<p><a href="/clock-in">Clock in</a> with the passkey on your phone.</p>'
                       '<p><small><a href="/manager">Night manager</a></small></p>')

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path not in ("/manager/link", "/manager/remove"):
            return self.page(404, "<p>Not here.</p>")
        # The manager's cookie is SameSite=Lax, so another site can't post with it; a browser
        # that says where the form came from must say it came from here.
        if self.headers.get("Origin") not in (None, HERE):
            return self.page(403, "<p>Not from here.</p>")
        manager = self.manager()
        if not manager:
            return self.answer(401, {"detail": "Sign in as the night manager first."})
        length = int(self.headers.get("Content-Length") or 0)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        person = form.get("username", "")
        desk = httpx.Client(base_url=DESK, timeout=10,
                            headers={"Authorization": f"Bearer {manager['access_token']}"})
        with desk:
            if path == "/manager/link":
                done = desk.post("/enrolment_link", json={"person": person})
                body = done.json() if done.content else {}
                if done.is_success:          # the desk gives the path; the link is the provider's
                    body["link"] = f"{ISSUER}{body['link']}"
                return self.answer(done.status_code, body)
            # Lost phone: every passkey of theirs goes, and with them the sessions they made.
            found = desk.get("/passkeys", params={"kind": "passkey", "person": person})
            if found.is_error:
                return self.answer(found.status_code, found.json() if found.content else {})
            removed = 0
            for row in found.json()["data"]:
                desk.delete(f"/passkeys/{row['id']}").raise_for_status()
                removed += 1
            self.answer(200, {"removed": removed})

    # ------------------------------------------------------------------ sign-in

    def login(self, purpose: str) -> None:
        """Start a sign-in. A clock-in asks the provider for a new one whatever it remembers
        (`prompt=login`): the kiosk is shared, and the last person's session isn't the next
        one's. The state is bound to this browser by a cookie (login CSRF)."""
        forget_stale()
        state, verifier = secrets.token_urlsafe(16), secrets.token_urlsafe(32)
        browser = secrets.token_urlsafe(32)
        pending[state] = {"verifier": verifier, "nonce": secrets.token_urlsafe(16),
                          "browser": browser, "started": time.monotonic(),
                          "asked_at": time.time(), "purpose": purpose}
        challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        params = {"response_type": "code", "client_id": CLIENT_ID,
                  "redirect_uri": f"{HERE}/callback", "scope": "openid profile",
                  "state": state, "nonce": pending[state]["nonce"],
                  "code_challenge": challenge, "code_challenge_method": "S256"}
        if purpose == "clock":
            params["prompt"] = "login"
        self.headers_out.append(("Set-Cookie", f"{LOGIN_COOKIE}={browser}; Path=/callback; "
                                               f"Max-Age={PENDING_FOR}; HttpOnly; SameSite=Lax"))
        self.redirect(f"{provider['authorization_endpoint']}?{urlencode(params)}")

    def callback(self, query: dict) -> None:
        forget_stale()
        self.headers_out.append(("Set-Cookie", f"{LOGIN_COOKIE}=; Path=/callback; Max-Age=0; "
                                               "HttpOnly; SameSite=Lax"))
        started = pending.pop(query.get("state", [""])[0], None)
        mine = SimpleCookie(self.headers.get("Cookie") or "").get(LOGIN_COOKIE)
        if not started or not mine or not secrets.compare_digest(mine.value, started["browser"]):
            return self.page(400, "<p>Not signed in: this sign-in wasn't started here. "
                                  '<a href="/">Start again</a>.</p>')
        if "code" not in query:
            said = query.get("error_description") or query.get("error") or ["no code"]
            return self.page(400, f"<p>The provider said: {html.escape(said[0])}</p>")
        tokens = httpx.post(provider["token_endpoint"], timeout=10, data={
            "grant_type": "authorization_code", "code": query["code"][0], "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET, "redirect_uri": f"{HERE}/callback",
            "code_verifier": started["verifier"]})
        if tokens.is_error:
            return self.page(502, f"<p>The provider said: {html.escape(tokens.text)}</p>")
        tokens = tokens.json()
        # Demo only: a real app checks the ID token's signature. Here it came straight from
        # the token endpoint, over a connection this app opened.
        person = claims(tokens["id_token"])
        audience = person.get("aud")
        if (person.get("iss") != provider["issuer"] or person.get("nonce") != started["nonce"]
                or CLIENT_ID not in (audience if isinstance(audience, list) else [audience])):
            return self.page(400, "<p>Not signed in: the ID token isn't for this sign-in.</p>")
        name = person.get("name") or person["sub"]
        if started["purpose"] == "clock":
            return self.clocked_in(person, name, started["asked_at"])
        if "manager" not in (person.get("roles") or []):
            return self.page(403, f"<p>{html.escape(name)}, only the night manager signs in here.</p>")
        cookie, now = secrets.token_urlsafe(32), time.monotonic()
        managers[cookie] = {"name": name, "access_token": tokens["access_token"],
                            "started": now, "used": now}
        self.headers_out.append(("Set-Cookie", f"{SESSION_COOKIE}={cookie}; Path=/; "
                                               f"Max-Age={SESSION_FOR}; HttpOnly; SameSite=Lax"))
        self.redirect("/manager", 303)

    def clocked_in(self, person: dict, name: str, asked_at: float) -> None:
        """A clock-in counts only with a passkey (`hwk` in `amr`), used just now."""
        if "hwk" not in (person.get("amr") or []):
            return self.page(403, f"<p>{html.escape(name)}: the kiosk takes passkeys only. "
                                  '<a href="/clock-in">Try again</a> with your phone.</p>')
        if not isinstance(person.get("auth_time"), int) or person["auth_time"] < asked_at - SKEW:
            return self.page(403, "<p>That was an old sign-in: clock in with your phone.</p>")
        at = time.strftime("%H:%M", time.localtime(person["auth_time"]))
        clock_ins.append({"sub": person["sub"], "name": name, "at": person["auth_time"]})
        self.page(200, f"<p><strong>{html.escape(name)}</strong> clocked in at {at}.</p>"
                       '<p><a href="/">Done</a></p>')

    def manager(self) -> dict | None:
        forget_stale()
        cookie = SimpleCookie(self.headers.get("Cookie") or "").get(SESSION_COOKIE)
        found = managers.get(cookie.value) if cookie else None
        if found:
            found["used"] = time.monotonic()
        return found

    def staff(self, manager: dict) -> tuple[int, list[dict]]:
        """The staff from the night desk, each with their passkeys (links not yet used aren't
        passkeys yet)."""
        with httpx.Client(base_url=DESK, timeout=10,
                          headers={"Authorization": f"Bearer {manager['access_token']}"}) as desk:
            people, keys = desk.get("/staff"), desk.get("/passkeys", params={"kind": "passkey"})
        if people.is_error or keys.is_error:
            return (people if people.is_error else keys).status_code, []
        held: dict[str, list[dict]] = {}
        for row in sorted(keys.json()["data"], key=lambda r: r.get("created_at") or 0):
            if row.get("subject"):
                held.setdefault(row["person"], []).append(
                    {"created_at": row.get("created_at"), "last_used_at": row.get("last_used_at"),
                     "enabled": row.get("enabled") is not False})
        return 200, [{"username": p["id"], "name": p["name"], "passkeys": held.get(p["id"], [])}
                     for p in people.json()["data"]]

    def manager_page(self, manager: dict) -> None:
        status, staff = self.staff(manager)
        if "application/json" in (self.headers.get("Accept") or ""):
            return self.answer(status, {"staff": staff, "clock_ins": clock_ins})
        rows = "".join(f"<li>{html.escape(p['name'])}: {len(p['passkeys'])} passkey(s)</li>"
                       for p in staff)
        last = "".join(f"<li>{html.escape(c['name'])} at "
                       f"{time.strftime('%H:%M', time.localtime(c['at']))}</li>"
                       for c in clock_ins[-10:])
        self.page(200, f"<p>Signed in as {html.escape(manager['name'])}.</p><ul>{rows}</ul>"
                       '<form method="post" action="/manager/link"><input name="username" '
                       'placeholder="username"> <button>Enrolment link</button></form>'
                       '<form method="post" action="/manager/remove"><input name="username" '
                       'placeholder="username"> <button>Lost phone: remove passkeys</button></form>'
                       f"<h2>Clocked in</h2><ul>{last}</ul>")

    # ------------------------------------------------------------------ answers

    def redirect(self, to: str, status: int = 302) -> None:
        self.send_response(status)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def answer(self, status: int, body) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def page(self, status: int, body: str) -> None:
        data = f"<!doctype html><title>Night shift</title><h1>Night shift</h1>{body}".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_) -> None:
        pass


if __name__ == "__main__":
    host, port = HERE.removeprefix("http://").split(":")
    print(f"kiosk at {HERE}", flush=True)
    ThreadingHTTPServer((host, int(port)), Kiosk).serve_forever()
