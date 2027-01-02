"""What the examples' tests know of the provider they run against: PROVIDER, as in start.sh.

- `keycloak` (the default): the example's realm (keycloak/realm.json) in Keycloak: its sign-in
  form, and its admin API for changes.
- `idp`: Vantage's identity provider, the example's own project in idp/: its password form, and
  its admin desk (idp/api/admin.yaml, on 83NN) for changes.

Each example's tests/browser.py imports this file and makes a `Provider` for its example. A
person's username at Keycloak is their row id at the Vantage provider, and their password is
`demo` at both."""

from __future__ import annotations

import json
import os
from functools import cached_property
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin

import httpx
import pytest

PROVIDER = os.environ.get("PROVIDER", "keycloak")
KEYCLOAK = "http://localhost:8180"
PASSWORD = "demo"
ADMIN_TOKEN = "demo-only-admin-token-never-reuse"   # idp/api/admin.yaml

if PROVIDER not in ("keycloak", "idp"):
    raise SystemExit(f"PROVIDER={PROVIDER}: use keycloak or idp")


class Provider:
    """The provider of one example, as provider.sh's `provider_start NN` starts it: Keycloak's
    realm from `keycloak/<realm_file>`, or the example's idp/ on 127.0.0.1:82NN (`port`, `host`
    to differ) with its admin desk on 83NN.

    An example with no Keycloak realm skips its test module under PROVIDER=keycloak, from here.
    pytest allows that from a test module, not from conftest.py: build the Provider in a test
    module or a fixture, and have conftest.py import browser.py inside its fixtures."""

    def __init__(self, example: Path, number: int, *, realm_file: str = "realm.json",
                 port: int | None = None, host: str = "127.0.0.1", admin_port: int | None = None):
        self.example = Path(example)
        self.realm = json.loads((self.example / "keycloak" / realm_file).read_text())["realm"] \
            if (self.example / "keycloak" / realm_file).exists() else None
        if PROVIDER == "keycloak":
            if self.realm is None:
                pytest.skip(f"{self.example.name} has no Keycloak realm: run it with PROVIDER=idp",
                            allow_module_level=True)
            self.issuer = f"{KEYCLOAK}/realms/{self.realm}"
        else:
            self.issuer = f"http://{host}:{port or 8200 + number}"
        self.admin_url = f"http://127.0.0.1:{admin_port or 8300 + number}/admin"

    def at_provider(self, url) -> bool:
        return str(url).startswith(f"{self.issuer}/")

    def at_sign_in(self, page: httpx.Response) -> bool:
        """Whether `page` is where someone says who they are."""
        if not self.at_provider(page.url):
            return False
        if PROVIDER == "keycloak":
            return 'id="kc-form-login"' in page.text
        return any(action.endswith("/password") for action, _ in forms(page.text))

    @cached_property
    def endpoints(self) -> dict:
        """The discovery document."""
        url = f"{self.issuer}/.well-known/openid-configuration"
        return httpx.get(url, timeout=4).raise_for_status().json()

    def fill_in(self, browser, page: httpx.Response, username: str,
                password: str = PASSWORD) -> httpx.Response:
        """Sign in as `username` on the provider's page, up to the redirect back to the app.
        `browser` has get() and post() that take absolute URLs and follow no redirect."""
        assert self.at_sign_in(page), f"not the provider's sign-in page: {page.url}"
        if PROVIDER == "keycloak":
            [action] = [a for a, _ in forms(page.text, form_id="kc-form-login")] or [None]
            return browser.post(action, data={"username": username, "password": password})
        [(action, hidden)] = [(a, h) for a, h in forms(page.text) if a.endswith("/password")]
        answer = browser.post(urljoin(str(page.url), action),
                              data={**hidden, "login": username, "password": password},
                              headers={"Origin": self.issuer})
        return self.through(browser, answer)

    def through(self, browser, answer: httpx.Response, stop_at: str | None = None) -> httpx.Response:
        """Follow the provider's own redirects, and press "Continue" where it asks, up to the
        redirect that leaves it or points at `stop_at`. Any other page is the answer."""
        for _ in range(12):
            if answer.is_redirect:
                target = urljoin(str(answer.url), answer.headers["location"])
                if stop_at and target.startswith(stop_at) or not self.at_provider(target):
                    return answer
                answer = browser.get(target)
                continue
            button = next(((a, h) for a, h in forms(answer.text)
                           if a.endswith("/authorize/continue")), None)
            if not button or not self.at_provider(answer.url):
                return answer
            action, hidden = button
            answer = browser.post(urljoin(str(answer.url), action), data=hidden,
                                  headers={"Origin": self.issuer})
        raise AssertionError(f"the provider kept the browser, the last at {answer.url}")

    # ------------------------------------------------------------- changes, as an admin would

    def keycloak_admin(self) -> httpx.Client:
        """Keycloak's administrator, on the realm's admin API. The token lasts about a minute."""
        token = httpx.post(
            f"{KEYCLOAK}/realms/master/protocol/openid-connect/token",
            data={"grant_type": "password", "client_id": "admin-cli",
                  "username": "admin", "password": "demo-admin"},
        ).raise_for_status().json()["access_token"]
        return httpx.Client(base_url=f"{KEYCLOAK}/admin/realms/{self.realm}",
                            headers={"Authorization": f"Bearer {token}"}, timeout=4)

    def idp_admin(self) -> httpx.Client:
        """The Vantage provider's admin desk (idp/api/admin.yaml)."""
        return httpx.Client(base_url=self.admin_url, timeout=4,
                            headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})

    def change_person(self, username: str, **changes) -> Callable[[], None]:
        """Change a person at the provider (Keycloak's user fields, or the people row's
        columns), and check the provider now holds the change; returns what undoes it."""
        if PROVIDER == "keycloak":
            with self.keycloak_admin() as admin:
                [user] = admin.get("/users", params={"username": username, "exact": "true"}).json()
                admin.put(f"/users/{user['id']}", json={**user, **changes}).raise_for_status()
                after = admin.get(f"/users/{user['id']}").raise_for_status().json()
                for key, value in changes.items():
                    assert after.get(key) == value, f"Keycloak kept {key}={after.get(key)!r}"

            def undo() -> None:
                with self.keycloak_admin() as admin:
                    admin.put(f"/users/{user['id']}", json=user).raise_for_status()
            return undo
        with self.idp_admin() as admin:
            before = admin.get(f"/people/{username}").raise_for_status().json()
            admin.patch(f"/people/{username}", json=changes).raise_for_status()
            after = admin.get(f"/people/{username}").raise_for_status().json()
            for key, value in changes.items():
                assert after.get(key) == value, f"the provider kept {key}={after.get(key)!r}"

        def undo() -> None:
            with self.idp_admin() as admin:
                admin.patch(f"/people/{username}",
                            json={k: before[k] for k in changes}).raise_for_status()
        return undo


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
