from __future__ import annotations

import httpx
import pytest

from browser import PAYOUTS


@pytest.fixture(scope="session", autouse=True)
def running_app():
    try:
        problem = None if httpx.get(PAYOUTS, timeout=2).is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"nothing at {PAYOUTS}, start it with ./start.sh: {problem}", pytrace=False)
