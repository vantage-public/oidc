"""What the examples' tests know of the provider they run against: PROVIDER, as in start.sh.

- `keycloak` (the default): Keycloak's sign-in form, and its admin API for changes.
- `idp-mock`: Vantage's identity provider in its local mode. Its page lists the realm's people;
  a pick signs one in. Nothing about them can change while it runs.
- `idp`: Vantage's identity provider. It sends people to sign in at the idp-mock (its upstream),
  then shows "Continue as" before it gives a public client its code. Its people and grants are
  rows in idp/data/directory.db, which the tests change as Keycloak's admin would.

Each example's tests/browser.py imports this file."""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from functools import cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
import pytest

PROVIDER = os.environ.get("PROVIDER", "keycloak")
KEYCLOAK = "http://localhost:8180"
PASSWORD = "demo"
DIRECTORY = Path(__file__).parent / "idp" / "data" / "directory.db"
# The last digit of each realm's port, as in provider.sh.
_REALMS = {"vantage-oidc": 1, "emea": 2, "america": 3, "safe": 4, "kiosk": 5}
# 14: the full provider of realm `kiosk` is on `localhost` (passkeys need a host name), so its
# upstream is reached as 127.0.0.1. No Keycloak realm has that name.
_ON_LOCALHOST = {"kiosk"}

if PROVIDER not in ("keycloak", "idp", "idp-mock"):
    raise SystemExit(f"PROVIDER={PROVIDER}: use keycloak, idp or idp-mock")


def issuer(realm: str) -> str:
    """The issuer of a realm, as the apps are told it."""
    if PROVIDER == "keycloak":
        return f"{KEYCLOAK}/realms/{realm}"
    if PROVIDER == "idp" and realm in _ON_LOCALHOST:
        return f"http://localhost:819{_REALMS[realm]}"
    return f"http://127.0.0.1:{'818' if PROVIDER == 'idp-mock' else '819'}{_REALMS[realm]}"


def upstream(realm: str) -> str:
    """Where the full provider sends people to sign in: the realm's idp-mock. It is reached as
    `localhost`, so that its cookies and the provider's on 127.0.0.1 don't overwrite each other
    (the other way round for a provider on `localhost`)."""
    host = "127.0.0.1" if realm in _ON_LOCALHOST else "localhost"
    return f"http://{host}:818{_REALMS[realm]}"


def app(address: str) -> str:
    """An app's address. The IdP takes only 127.0.0.1, localhost and [::1] as this machine, so an
    example with a host name of its own (groups.localhost) is opened at 127.0.0.1 there."""
    if PROVIDER == "keycloak":
        return address
    parts = urlsplit(address)
    if parts.hostname and parts.hostname.endswith(".localhost"):
        return f"{parts.scheme}://127.0.0.1:{parts.port}{parts.path}"
    return address


def runs_on(*providers: str, why: str):
    """Skip a test on the providers it can't run on, saying why."""
    return pytest.mark.skipif(PROVIDER not in providers, reason=f"{PROVIDER}: {why}")


def _provider_hosts(realm: str | None) -> set[str]:
    realms = [realm] if realm else list(_REALMS)
    if PROVIDER == "keycloak":
        return {urlsplit(KEYCLOAK).netloc}
    hosts = {urlsplit(issuer(r)).netloc for r in realms}
    if PROVIDER == "idp":
        hosts |= {urlsplit(upstream(r)).netloc for r in realms}
    return hosts


def at_provider(url, realm: str | None = None) -> bool:
    """Whether `url` is one of the provider's pages: the realm's, or any realm's."""
    url = str(url)
    if PROVIDER == "keycloak":
        return url.startswith(f"{KEYCLOAK}/realms/{realm}/" if realm else f"{KEYCLOAK}/realms/")
    return urlsplit(url).netloc in _provider_hosts(realm)


def at_sign_in(page: httpx.Response, realm: str | None = None) -> bool:
    """Whether `page` is where someone says who they are: Keycloak's form, or the mock's list."""
    if not at_provider(page.url, realm):
        return False
    if PROVIDER == "keycloak":
        return 'id="kc-form-login"' in page.text
    return any(action.endswith("/authorize/pick") for action, _ in forms(page.text))


@cache
def endpoints(realm: str) -> dict:
    """The realm's discovery document."""
    url = f"{issuer(realm)}/.well-known/openid-configuration"
    return httpx.get(url, timeout=4).raise_for_status().json()


def fill_in(browser, page: httpx.Response, username: str, realm: str | None = None) -> httpx.Response:
    """Sign in as `username` on the provider's page, up to the redirect back to the app.
    `browser` has get() and post() that take absolute URLs and follow no redirect."""
    assert at_provider(page.url, realm), f"not the provider's page: {page.url}"
    if PROVIDER == "keycloak":
        [action] = [a for a, _ in forms(page.text, form_id="kc-form-login")] or [None]
        assert action, f"no sign-in form in: {page.text[:300]}"
        return browser.post(action, data={"username": username, "password": PASSWORD})
    picks = [a for a, _ in forms(page.text) if a.endswith("/authorize/pick")]
    assert picks, f"no list of people in: {page.text[:300]}"
    # The mock lists only its realm's people. Picking someone else is what a forged form would
    # do: the mock answers with an error page.
    answer = browser.post(urljoin(str(page.url), picks[0]), data={"identity": username})
    return through(browser, answer)


def through(browser, answer: httpx.Response, stop_at: str | None = None) -> httpx.Response:
    """Follow the provider's own redirects, and press what its pages ask between them (the
    upstream picker, "Continue as"), up to the redirect that leaves it or points at `stop_at`.
    A page it can't pass (a list of people, an error) is the answer."""
    for _ in range(12):
        if answer.is_redirect:
            target = urljoin(str(answer.url), answer.headers["location"])
            if stop_at and target.startswith(stop_at) or not at_provider(target):
                return answer
            answer = browser.get(target)
            continue
        found = forms(answer.text)
        button = next(((a, h) for a, h in found if a.endswith("/authorize/continue")), None) \
            or next(((a, h) for a, h in found if a.endswith("/authorize/upstream")), None)
        if not button or not at_provider(answer.url):
            return answer
        action, hidden = button
        answer = browser.post(urljoin(str(answer.url), action), data=hidden)
    raise AssertionError(f"the provider kept the browser, the last at {answer.url}")


def continue_page(page: httpx.Response) -> bool:
    return any(a.endswith("/authorize/continue") for a, _ in forms(page.text))


def signed_in_at_provider(cookies: httpx.Cookies, realm: str) -> bool:
    """Whether the browser still has a session at the Vantage provider of `realm`."""
    host = urlsplit(issuer(realm)).hostname
    return any(c.name == "idp_sso" and c.value and host in c.domain for c in cookies.jar)


def forms(page: str, form_id: str | None = None) -> list[tuple[str, dict[str, str]]]:
    """Each form of a page: where it posts, and its hidden fields."""
    found: list[tuple[str, dict[str, str]]] = []

    class Forms(HTMLParser):
        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "form" and (form_id is None or attrs.get("id") == form_id):
                found.append((attrs.get("action") or "", {}))
            elif tag == "input" and attrs.get("type") == "hidden" and found:
                found[-1][1][attrs["name"]] = attrs.get("value") or ""

    Forms().feed(page)
    return found


# ------------------------------------------------------------ the full provider's directory

def directory() -> sqlite3.Connection:
    return closing(sqlite3.connect(f"{DIRECTORY.as_uri()}?mode=rw", uri=True))


def _table(realm: str, what: str) -> str:
    return f"{realm.replace('-', '_')}_{what}"


def person_id(realm: str, username: str) -> str:
    with directory() as db:
        [found] = db.execute(f"SELECT id FROM {_table(realm, 'person')} WHERE username = ?",
                             (username,)).fetchone()
    return found


def change_email(realm: str, username: str, new: str):
    """The person's email in the directory; returns what undoes it."""
    table, person = _table(realm, "person"), person_id(realm, username)
    with directory() as db, db:
        [old] = db.execute(f"SELECT email FROM {table} WHERE id = ?", (person,)).fetchone()
        db.execute(f"UPDATE {table} SET email = ? WHERE id = ?", (new, person))

    def undo() -> None:
        with directory() as db, db:
            db.execute(f"UPDATE {table} SET email = ? WHERE id = ?", (old, person))
    return undo


def groups(realm: str, client: str, username: str) -> list[str]:
    """The groups of the person's grant row in `client` (none without a row)."""
    with directory() as db:
        row = db.execute(f"SELECT groups FROM {_table(realm, 'grant')} WHERE client = ? AND person = ?",
                         (client, person_id(realm, username))).fetchone()
    return (row[0] or "").split() if row else []


def set_groups(realm: str, client: str, username: str, new: list[str]):
    """The person's groups in `client`, written into their grant row (made when they have none,
    as the policy's implicit grant would be); returns what undoes it."""
    table, person = _table(realm, "grant"), person_id(realm, username)
    grant = f"g-{client}-{username}"
    with directory() as db, db:
        old = db.execute(f"SELECT id, client, person, role, groups FROM {table} "
                         "WHERE client = ? AND person = ?", (client, person)).fetchone()
        if old:
            db.execute(f"UPDATE {table} SET groups = ? WHERE id = ?", (" ".join(new), old[0]))
        else:
            db.execute(f"INSERT INTO {table} (id, client, person, role, groups) VALUES (?, ?, ?, ?, ?)",
                       (grant, client, person, "member", " ".join(new)))

    def undo() -> None:
        with directory() as db, db:
            if old:
                db.execute(f"UPDATE {table} SET groups = ? WHERE id = ?", (old[4], old[0]))
            else:
                db.execute(f"DELETE FROM {table} WHERE id = ?", (grant,))
    return undo


def end_session(realm: str, id_token: str) -> None:
    """Ends the provider's session the ID token was issued in, from outside the browser: a
    logout with the token as the hint. Its back-channel logout then reaches the app."""
    answer = httpx.get(endpoints(realm)["end_session_endpoint"], params={"id_token_hint": id_token},
                       timeout=4)
    assert answer.status_code in (200, 302, 303), answer.text[:300]
