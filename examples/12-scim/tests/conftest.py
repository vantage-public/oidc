from __future__ import annotations

import os
import sys

import httpx
import pytest

from browser import HERE, REALM, ROTA, pages


def pytest_collection_modifyitems(items):
    """Every test needs Vantage's full provider (CONCERNS.md C29)."""
    if pages.PROVIDER != "idp":
        skip = pytest.mark.skip(reason=f"{pages.PROVIDER}: SCIM is only in Vantage's full "
                                       "provider (CONCERNS.md C29)")
        for item in items:
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def running_apps():
    if pages.PROVIDER != "idp":
        return
    try:
        problem = None if httpx.get(f"{ROTA}/", timeout=2).is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"nothing at {ROTA}, start it with ./start.sh: {problem}", pytrace=False)


@pytest.fixture(scope="session")
def hr_system():
    """hr/hr.py as a module, for its SCIM client."""
    os.environ["ISSUER"] = pages.issuer(REALM)
    sys.path.insert(0, str(HERE / "hr"))
    import hr
    return hr
