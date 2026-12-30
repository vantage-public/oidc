from __future__ import annotations

import httpx
import pytest

from browser import HANDBOOK, WIKI, pages


def pytest_collection_modifyitems(items):
    """An idp-mock has no SAML (CONCERNS.md C30)."""
    if pages.PROVIDER == "idp-mock":
        skip = pytest.mark.skip(reason="idp-mock: no SAML in the mock (CONCERNS.md C30)")
        for item in items:
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def running_apps():
    if pages.PROVIDER == "idp-mock":
        return
    for url in (WIKI, HANDBOOK):
        try:
            problem = None if httpx.get(url, timeout=2).is_success else "it isn't ready"
        except httpx.HTTPError as error:
            problem = error
        if problem:
            pytest.fail(f"nothing at {url}, start it with ./start.sh: {problem}", pytrace=False)
