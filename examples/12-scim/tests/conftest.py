from __future__ import annotations

import os
import sys

import httpx
import pytest

# browser.py is imported in the fixtures, not here: with PROVIDER=keycloak, pages.Provider skips
# the test module (this example has no Keycloak realm), and a skip while conftest.py loads would
# stop pytest instead.


@pytest.fixture(scope="session", autouse=True)
def running_apps():
    from browser import PROVIDER, ROTA
    for url in (f"{ROTA}/v1/ready", f"{PROVIDER.issuer}/.well-known/openid-configuration"):
        try:
            problem = None if httpx.get(url, timeout=2).is_success else "it isn't ready"
        except httpx.HTTPError as error:
            problem = error
        if problem:
            pytest.fail(f"nothing at {url}, start it with PROVIDER=idp ./start.sh: {problem}",
                        pytrace=False)


@pytest.fixture(scope="session")
def hr_system():
    """hr/hr.py as a module, for its SCIM client."""
    from browser import EXAMPLE, PROVIDER
    os.environ["ISSUER"] = PROVIDER.issuer
    sys.path.insert(0, str(EXAMPLE / "hr"))
    import hr
    return hr
