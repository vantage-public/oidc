from __future__ import annotations

import httpx
import pytest

from phone import PROVIDER, Phone
from printer import FLOOR, Printer
from desk import Desk


@pytest.fixture(scope="session")
def running_app():
    try:
        answer = httpx.get(f"{FLOOR}/v1/ready", timeout=2)
        problem = None if answer.is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"no floor API at {FLOOR}, start it with ./start.sh: {problem}", pytrace=False)


def approver(phone: Phone, approve: bool = True):
    """What the phone does with a tool's code. A test waits at most 30 seconds for the tool to
    get its tokens after that, not the code's 10 minutes: an approval that failed shows soon."""
    def step(code: dict) -> None:
        phone.approve(code, approve)
        code["expires_in"] = min(code["expires_in"], 30)
    return step


@pytest.fixture
def printer(running_app, tmp_path):
    """printer(username): a printer of its own, with its own state file, whose code `username`
    approves on their phone. Its display is `.shown`."""
    state = tmp_path / "printer.json"

    def make(username: str | None, approve: bool = True) -> Printer:
        phone = Phone(username) if username else None
        made = Printer(state=state, issuer=PROVIDER.issuer,
                       approve=approver(phone, approve) if phone else None)
        made.shown = []
        made.show = made.shown.append
        made.state_file = state
        return made
    return make


@pytest.fixture
def desk(running_app):
    """desk(username): the device desk, signed in by `username` on their phone."""
    def make(username: str) -> Desk:
        phone = Phone(username)
        return Desk(issuer=PROVIDER.issuer, show=lambda _: None,
                    approve=approver(phone))
    return make
