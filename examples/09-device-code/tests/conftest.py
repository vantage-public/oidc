from __future__ import annotations

import httpx
import pytest

from phone import Phone, pages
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


@pytest.fixture
def printer(running_app, tmp_path):
    """printer(username): a printer of its own, with its own state file, whose code `username`
    approves on their phone. Its display is `.shown`."""
    state = tmp_path / "printer.json"

    def make(username: str | None, approve: bool = True) -> Printer:
        phone = Phone(username) if username else None
        made = Printer(state=state, issuer=pages.issuer("vantage-oidc"),
                       approve=(lambda code: phone.approve(code, approve)) if phone else None)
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
        return Desk(issuer=pages.issuer("vantage-oidc"), show=lambda _: None,
                    approve=phone.approve)
    return make
