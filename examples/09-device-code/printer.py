"""The label printer on the warehouse floor. It has no keyboard and no browser, so it signs in
with the device grant (RFC 8628): it shows a short code, and a picker approves it on their phone.
Then it prints labels in that picker's name, through the floor's API.

It asks for `offline_access`, so the provider gives it an offline session: the refresh token in
its state file keeps it signed in when it restarts, until a supervisor forgets it at the device
desk (desk.py) or it goes unused for 30 days.

    python3 printer.py SKU BIN QUANTITY      # print one label, signing in first if need be

ISSUER names the provider (Keycloak's realm by default; http://127.0.0.1:8209 for Vantage's), FLOOR_URL the floor's API, and
PRINTER_STATE the file the refresh token is kept in."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable

import httpx

DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
ISSUER = os.environ.get("ISSUER", "http://localhost:8180/realms/09-device-code")
FLOOR = os.environ.get("FLOOR_URL", "http://127.0.0.1:8109")
STATE = Path(os.environ.get("PRINTER_STATE", Path(__file__).parent / "data" / "printer.json"))


class Refused(Exception):
    """The provider said no: the code was turned down or ran out, or the printer was forgotten."""


class DeviceSignIn:
    """A tool that signs in with the device grant. The printer keeps its refresh token in a file;
    the desk (desk.py) keeps nothing."""

    def __init__(self, client_id: str, scope: str, issuer: str = ISSUER,
                 state: Path | None = None, show: Callable[[str], None] = print,
                 approve: Callable[[dict], None] | None = None) -> None:
        """`show` puts a message on the tool's display. `approve` stands in for the person with
        the phone, in tests; without it, someone has to enter the code."""
        self.client_id, self.scope, self.issuer = client_id, scope, issuer
        self.state, self.show, self.approve = state, show, approve
        self.http = httpx.Client(timeout=10, headers={"User-Agent": f"{client_id}/1.0"})
        self._access: str | None = None
        self._endpoints: dict | None = None

    @property
    def endpoints(self) -> dict:
        if self._endpoints is None:
            url = f"{self.issuer}/.well-known/openid-configuration"
            self._endpoints = self.http.get(url).raise_for_status().json()
        return self._endpoints

    def _post(self, url: str, data: dict) -> httpx.Response:
        """A post to the provider. Vantage's limits each address's asks for a code (each one
        holds a pending code) and failed token requests: wait as long as it says."""
        for _ in range(5):
            answer = self.http.post(url, data=data)
            if answer.status_code != 429 or "retry-after" not in answer.headers:
                return answer
            time.sleep(float(answer.headers["retry-after"]))
        return answer

    def ask_for_code(self) -> dict:
        """RFC 8628 §3.1: a device code for the tool, and a user code for the person."""
        answer = self._post(self.endpoints["device_authorization_endpoint"],
                            data={"client_id": self.client_id, "scope": self.scope})
        if answer.is_error:
            raise Refused(f"{answer.status_code}: {answer.text}")
        code = answer.json()
        self.show(f"On your phone, open {code['verification_uri']} and enter {code['user_code']}"
                  f"\n(or scan {code.get('verification_uri_complete', code['verification_uri'])})")
        return code

    def wait_for_approval(self, code: dict) -> dict:
        """RFC 8628 §3.4: ask every `interval` seconds until the person decides. `slow_down`
        means wait 5 seconds longer from then on."""
        interval = code.get("interval", 5)
        deadline = time.monotonic() + code["expires_in"]
        while time.monotonic() < deadline:
            time.sleep(interval)
            answer = self._post(self.endpoints["token_endpoint"], data={
                "grant_type": DEVICE_GRANT, "device_code": code["device_code"],
                "client_id": self.client_id})
            if answer.is_success:
                return self._keep(answer.json())
            error = answer.json().get("error")
            if error == "authorization_pending":
                continue
            if error == "slow_down":
                interval += 5
                continue
            raise Refused({"access_denied": "The code was turned down.",
                           "expired_token": "Nobody entered the code in time."}.get(error, error))
        raise Refused("Nobody entered the code in time.")

    def sign_in(self) -> dict:
        """The whole device grant: show a code, wait for someone to approve it."""
        code = self.ask_for_code()
        if self.approve:
            self.approve(code)
        return self.wait_for_approval(code)

    def access_token(self) -> str:
        """An access token: the one in hand, or one from the kept refresh token. Without either,
        sign in."""
        if self._access:
            return self._access
        kept = self._load()
        if kept.get("refresh_token"):
            answer = self._post(self.endpoints["token_endpoint"], data={
                "grant_type": "refresh_token", "refresh_token": kept["refresh_token"],
                "client_id": self.client_id})
            if answer.is_success:
                return self._keep(answer.json())["access_token"]
            # Forgotten at the desk, unused for too long, or the provider restarted: start over.
            self._save({})
            self.show("This printer was signed out. Sign it in again.")
        return self.sign_in()["access_token"]

    def _keep(self, tokens: dict) -> dict:
        self._access = tokens["access_token"]
        if tokens.get("refresh_token"):
            self._save({"refresh_token": tokens["refresh_token"]})   # it turns at every use
        return tokens

    def _load(self) -> dict:
        if self.state and self.state.exists():
            return json.loads(self.state.read_text())
        return {}

    def _save(self, kept: dict) -> None:
        """Write the state file atomically, readable by this account only from the start: a
        new 0600 file beside it (mkstemp opens with O_EXCL, so it never follows a planted
        symlink), synced, then renamed over the old one."""
        if not self.state:
            return
        self.state.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=self.state.parent, prefix=".printer-")
        try:
            with os.fdopen(fd, "w") as file:
                file.write(json.dumps(kept))
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, self.state)
        except BaseException:
            os.unlink(temporary)
            raise


class Printer(DeviceSignIn):
    def __init__(self, state: Path = STATE, **kw) -> None:
        super().__init__("label-printer", "openid offline_access", state=state, **kw)

    def print_label(self, sku: str, bin: str, quantity: int) -> httpx.Response:
        """POST /print_label at the floor, as the picker who signed the printer in."""
        return httpx.post(f"{FLOOR}/print_label", timeout=10,
                          headers={"Authorization": f"Bearer {self.access_token()}"},
                          json={"sku": sku, "bin": bin, "quantity": quantity})


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.split("\n\n")[2], file=sys.stderr)
        return 2
    sku, bin, quantity = argv
    try:
        answer = Printer().print_label(sku, bin, int(quantity))
    except Refused as why:
        print(why, file=sys.stderr)
        return 1
    if answer.is_error:
        print(answer.json().get("detail", answer.text), file=sys.stderr)
        return 1
    print(answer.json()["text"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
