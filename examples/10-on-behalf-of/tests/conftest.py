from __future__ import annotations

import httpx
import pytest

from browser import EXPENSES, PAYROLL, pages


def pytest_collection_modifyitems(items):
    """Every test needs Vantage's full provider (CONCERNS.md C25)."""
    if pages.PROVIDER != "idp":
        skip = pytest.mark.skip(reason=f"{pages.PROVIDER}: apps calling apps need Vantage's full "
                                       "provider (CONCERNS.md C25)")
        for item in items:
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def running_apps():
    if pages.PROVIDER != "idp":
        return
    for url in (EXPENSES, PAYROLL.rsplit("/", 1)[0] + "/v1/ready"):
        try:
            problem = None if httpx.get(url, timeout=2).is_success else "it isn't ready"
        except httpx.HTTPError as error:
            problem = error
        if problem:
            pytest.fail(f"nothing at {url}, start it with ./start.sh: {problem}", pytrace=False)
