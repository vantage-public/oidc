from __future__ import annotations

import httpx
import pytest

from browser import HANDBOOK, WIKI


@pytest.fixture(scope="session", autouse=True)
def running_apps():
    for url in (WIKI, HANDBOOK):
        try:
            problem = None if httpx.get(url, timeout=2).is_success else "it isn't ready"
        except httpx.HTTPError as error:
            problem = error
        if problem:
            pytest.fail(f"nothing at {url}, start it with ./start.sh: {problem}", pytrace=False)
