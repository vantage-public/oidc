"""The device desk, for a floor supervisor: which label printers are signed in, as whom, and
forgetting one. It talks to the desk Vantage's provider serves beside the realm
(provider/idp/api/desk.yaml), so it works with PROVIDER=idp only.

    python3 desk.py              # the printers
    python3 desk.py forget ID    # sign one out: it shows a new code the next time it starts

The desk signs in with the device grant too, without `offline_access`: it keeps nothing, and
asks for a code each time. DESK_URL names the desk, ISSUER the provider."""

from __future__ import annotations

import os
import sys
import time

import httpx

from printer import DeviceSignIn, Refused

DESK = os.environ.get("DESK_URL", "http://127.0.0.1:8199")


class Desk(DeviceSignIn):
    def __init__(self, **kw) -> None:
        super().__init__("device-desk", "openid", **kw)

    def _call(self, method: str, path: str, **kw) -> httpx.Response:
        return httpx.request(method, f"{DESK}{path}", timeout=10, **kw,
                             headers={"Authorization": f"Bearer {self.access_token()}"})

    def printers(self) -> httpx.Response:
        return self._call("GET", "/printers")

    def forget(self, printer: str) -> httpx.Response:
        return self._call("POST", "/forget_printer", json={"id": printer})


def main(argv: list[str]) -> int:
    desk = Desk()
    try:
        answer = desk.forget(argv[1]) if argv[:1] == ["forget"] and len(argv) == 2 \
            else desk.printers() if not argv else None
    except Refused as why:
        print(why, file=sys.stderr)
        return 1
    if answer is None:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    if answer.is_error:
        print(answer.json().get("detail", answer.text), file=sys.stderr)
        return 1
    found = answer.json()
    if "forgotten" in found:
        print(f"Forgotten: the printer {found['forgotten']} signed in.")
    for p in found.get("printers", []):
        used = time.strftime("%H:%M", time.localtime(p["last_used_at"]))
        print(f"{p['id']}  {p['person']}, last used {used}, approved on {p['approved_on']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
