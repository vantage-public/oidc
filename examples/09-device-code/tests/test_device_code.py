"""What the example promises. Needs the app: ./start.sh."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from phone import USER_AGENT, Phone, pages
from printer import FLOOR, Refused

PRINTER = Path(__file__).parent.parent / "printer.py"
DESK_ONLY = "the device desk runs beside Vantage's full provider only (CONCERNS.md C17)"


def claims(jwt: str) -> dict:
    body = jwt.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def labels(printer) -> list[dict]:
    answer = httpx.get(f"{FLOOR}/labels", timeout=10,
                       headers={"Authorization": f"Bearer {printer.access_token()}"})
    return answer.raise_for_status().json()["data"]


def test_the_printer_shows_a_short_code_to_type_or_scan(printer):
    code = printer(None).ask_for_code()
    assert re.fullmatch(r"[A-Z]{4}-[A-Z]{4}", code["user_code"]), code
    assert code["user_code"] in code["verification_uri_complete"]
    assert code["interval"] == 5 and code["expires_in"] == 600


def test_a_picker_approves_and_the_labels_carry_their_name(printer):
    maya = printer("maya")
    printed = maya.print_label("4411-B", "C-14", 3)
    assert printed.status_code == 200, printed.text
    assert printed.json()["text"] == "3 x 4411-B from C-14, picked by Maya Lind"
    # Once the code is approved, the printer said what to do and nothing else.
    assert len(maya.shown) == 1 and "enter" in maya.shown[0]
    # Each label belongs to the picker the printer is signed in as.
    assert printed.json()["id"] in {label["id"] for label in labels(maya)}


def test_a_restarted_printer_is_still_signed_in(printer):
    maya = printer("maya")
    tokens = maya.sign_in()
    first = maya.state_file.read_text()
    if pages.PROVIDER == "keycloak":
        assert claims(tokens["refresh_token"])["typ"] == "Offline"
    else:
        assert "osid" in claims(tokens["access_token"])     # an offline session, not an SSO one
        assert "sid" not in claims(tokens["access_token"])
    # A new process with the same state file: no code, a label straight away.
    run = subprocess.run([sys.executable, str(PRINTER), "7302-A", "F-02", "1"],
                         capture_output=True, text=True, timeout=30,
                         env=os.environ | {"PRINTER_STATE": str(maya.state_file),
                                           "ISSUER": pages.issuer("vantage-oidc")})
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == "1 x 7302-A from F-02, picked by Maya Lind"
    assert "enter" not in run.stdout + run.stderr
    if pages.PROVIDER != "keycloak":
        assert maya.state_file.read_text() != first, "the refresh token turns at every use"


def test_a_denied_code_signs_nobody_in(printer):
    with pytest.raises(Refused, match="The code was turned down."):
        printer("maya", approve=False).sign_in()


def test_someone_who_doesnt_pick_gets_no_label(printer):
    noor = printer("noor")
    printed = noor.print_label("4411-B", "C-14", 1)
    # A plain 401: over REST the floor doesn't pass on why `picker` refused (CONCERNS.md C19).
    assert printed.status_code == 401
    assert printed.json()["detail"] == "invalid credentials"
    assert noor.state_file.exists(), "the sign-in itself worked"


@pages.runs_on("idp", "idp-mock", why="Keycloak's code page doesn't take a typed code here "
               "(see the README), and its limit on wrong codes is its own")
def test_five_wrong_codes_lock_the_person_out(printer):
    code = printer(None).ask_for_code()
    phone = Phone("ines")
    page = phone.open(code["verification_uri"])       # typed, not scanned
    wrong = ("C" if code["user_code"][0] == "B" else "B") + code["user_code"][1:]
    for _ in range(5):    # Fewer, when an earlier run in the last 15 minutes locked them already.
        answer = phone.enter(page, wrong)
        if answer.status_code == 429:
            break
        assert answer.status_code == 400 and "unknown, expired or already used" in answer.text
    # Locked for 15 minutes: even the right code is refused, before it is looked up.
    answer = phone.enter(page, code["user_code"])
    assert answer.status_code == 429 and "Too many attempts" in answer.text


@pages.runs_on("idp", why=DESK_ONLY)
def test_a_supervisor_sees_the_printer_and_forgets_it(printer, desk):
    maya = printer("maya")
    maya.sign_in()
    omar = desk("omar")
    listed = omar.printers()
    assert listed.status_code == 200, listed.text
    [mine] = [p for p in listed.json()["printers"] if p["id"] == claims(maya._access)["osid"]]
    assert mine["person"] == "Maya Lind"
    assert mine["approved_on"] == USER_AGENT       # Maya's phone, not the printer (C18)

    assert omar.forget(mine["id"]).json() == {"forgotten": "Maya Lind"}
    assert mine["id"] not in {p["id"] for p in omar.printers().json()["printers"]}
    # The printer restarts: its refresh token is dead, so it shows a new code, and Maya
    # approves it again.
    again = printer("maya")
    assert again.print_label("4411-B", "C-14", 1).status_code == 200
    assert again.shown[0] == "This printer was signed out. Sign it in again."
    assert "enter" in again.shown[1]


@pages.runs_on("idp", why=DESK_ONLY)
def test_only_a_supervisor_gets_into_the_desk(printer, desk):
    refused = desk("maya").printers()     # Maya is a `member` of the desk, not a supervisor
    assert refused.status_code == 401     # with no reason given (C19)
    # A printer's token is for the floor, not for the desk.
    maya = printer("maya")
    answer = httpx.get("http://127.0.0.1:8199/printers", timeout=10,
                       headers={"Authorization": f"Bearer {maya.access_token()}"})
    assert answer.status_code == 401
    unknown = desk("omar").forget("no-such-printer")
    assert unknown.status_code == 422 and unknown.json()["detail"] == \
        "No printer is signed in with that id."
