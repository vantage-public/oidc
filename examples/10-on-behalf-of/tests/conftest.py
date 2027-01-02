from __future__ import annotations

import httpx
import pytest


@pytest.fixture(scope="session", autouse=True)
def running_apps():
    # Imported here: browser.py skips the test module under PROVIDER=keycloak, which pytest
    # allows from a test module, not from conftest.py.
    from browser import EXPENSES, PAYROLL
    for url in (EXPENSES, PAYROLL.rsplit("/", 1)[0] + "/v1/ready"):
        try:
            problem = None if httpx.get(url, timeout=2).is_success else "it isn't ready"
        except httpx.HTTPError as error:
            problem = error
        if problem:
            pytest.fail(f"nothing at {url}, start it with ./start.sh: {problem}", pytrace=False)
